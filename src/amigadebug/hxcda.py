import struct
import time
from contextlib import contextmanager
from .floppyxferio import FloppyXferIO
from .floppyutils import IBMSECTORSIZE, IBMSYNCWORD, IBMGAPBYTES, RAWTRACKBYTES, bintomfm, ibmcrc, ibmfindsector
from .trackdiskdevice import TrackdiskDevice
#Every floppy control line is on the CIAs and every one is active low. CIA-A PRA's inputs only mean anything for the drive currently selected.
(CIABPRB, CIAAPRA) = (0xBFD100, 0xBFE001)
(STEP, DIR, SEL0, MTR) = (0x01, 0x02, 0x08, 0x80)
(TRK0, RDY, CHNG, WPRO) = (0x10, 0x20, 0x04, 0x08)
#Where FlashFloppy answers on an MFM machine. 254 is the FM one, and both are past any real drive.
DACYL = 255
#Far enough past a real drive's 80 cylinders to be unambiguous, close enough that a real head only grinds the difference. Only the slow probe uses it.
PROBECYL = 90
#Long enough for a drive that was spinning to have stopped, so the ready test below means what it says.
SPINDOWN = 0.6
#Long enough for FlashFloppy to have mounted what was asked for and asserted the change: trackdisk re-seeks on one, and a read across that moment succeeds while returning the wrong track.
SETTLE = 3.0
#How many times the confirming visit is made before giving up on it.
SELECTTRIES = 3
#Raster lines to wait per step inside the snippet, at 63.5us each. 3ms, the rate trackdisk itself steps at, and well clear of the 1ms FlashFloppy takes to latch one.
STEPLINES = 48
#The HxC selector gives up recalibrating here too; a drive that never asserts TRK0 is not going to.
STEPLIMIT = 1024
DASIG = b"HxCFEDA"
#Every command the firmware implements, from src/image/da.c. SET_CYL and SET_RPM are listed for completeness; nothing here issues them.
(CMD_NOP, CMD_SET_LBA, CMD_SET_CYL, CMD_SET_RPM, CMD_SELECT_IMAGE, CMD_SELECT_NAME) = (0, 1, 2, 3, 4, 10)
#A name may run from the command byte to the end of the sector, and FatFs is built with FF_MAX_LFN 255.
MAXNAME = 255
#What the firmware scans a written track for: a sync run, then this mark, then the sector number. Writing the number is what frees the write from having to land on a rotational position.
NAMEDMARK = 0x01
#The sector 0 command sector is the only one this writes. Data sectors would reach the mass storage and are deliberately never touched.
CMDSECTOR = 0
#The lba_base the firmware reads as "no window", which turns sector 1 into the mounted image's name instead.
NOWINDOW = 0xFFFFFFFF
#A capture starts at whatever rotational phase the DMA catches, so one revolution always splits the sector straddling the wrap and can never yield all nine at once. One revolution plus a sector covers every phase; measured 1.0x losing a sector in 2 captures of 6, and nothing lost from 1.1x up. The margin over that is for rotational speed, not coverage.
CAPTUREBYTES = RAWTRACKBYTES * 5 // 4
def _prb(amiga, value):
    amiga.poke8(CIABPRB, value)
def _idle(unit, motor):
    #Selected, DIR outward, STEP high.
    return 0xFF & ~((SEL0 << unit) | (MTR if motor else 0))
def deselect(amiga):
    _prb(amiga, 0xFF)
def select(amiga, unit, motor):
    #A drive latches the motor line on the falling edge of its own select and keeps it after deselect, so the level has to be settled while nothing is selected.
    _prb(amiga, 0xFF & ~(MTR if motor else 0))
    _prb(amiga, _idle(unit, motor))
def motoroff(amiga, unit):
    select(amiga, unit, motor=False)
    deselect(amiga)
def attrk0(amiga, unit):
    #Motor on: an external drive can gate its inputs while it is stopped.
    select(amiga, unit, motor=True)
    low = not (amiga.peek8(CIAAPRA) & TRK0)
    motoroff(amiga, unit)
    return low
def _step(amiga, unit, count, inward):
    base = _idle(unit, True) & (~DIR if inward else 0xFF)
    select(amiga, unit, motor=True)
    _prb(amiga, base)
    for _ in range(count):
        _prb(amiga, base & ~STEP)
        _prb(amiga, base)
    motoroff(amiga, unit)
def recalibrate(amiga, unit):
    #There is no absolute position sense, so stepping out until TRK0 is the only way to know where the head is.
    base = _idle(unit, True)
    select(amiga, unit, motor=True)
    for steps in range(STEPLIMIT):
        if not (amiga.peek8(CIAAPRA) & TRK0):
            motoroff(amiga, unit)
            return steps
        _prb(amiga, base & ~STEP)
        _prb(amiga, base)
    motoroff(amiga, unit)
    raise RuntimeError(f"drive {unit} never asserted TRK0 in {STEPLIMIT} steps; is it connected and selectable?")
def _clearchange(amiga, unit):
    #/CHNG latches on a media change and clears only on a step, so a drive nothing has stepped since power-on always claims one. Stepping away from whichever end the head is on and straight back leaves it where it was.
    inward = attrk0(amiga, unit)
    _step(amiga, unit, 1, inward=inward)
    _step(amiga, unit, 1, inward=not inward)
def probeready(amiga, unit, spindown=SPINDOWN):
    #The quick test, and the one the HxC selector makes itself: a real drive needs hundreds of milliseconds of spin-up before it reports ready, while an emulator has no motor and answers the moment it is selected. A host round trip is far inside that margin, so this needs no snippet.
    _clearchange(amiga, unit)
    #The motor has to have been off long enough to have stopped, or a drive still coasting answers ready and reads as emulated.
    time.sleep(spindown)
    select(amiga, unit, motor=True)
    pra = 0xFF & ~amiga.peek8(CIAAPRA)
    motoroff(amiga, unit)
    #CHNG as well, so an empty drive is not taken for one that answered instantly.
    return (bool(pra & RDY) and not (pra & CHNG), pra)
def pranames(pra):
    #Takes the inverted PRA probeready returns, so a named line is one actually asserted.
    return " ".join(name for (name, bit) in (("RDY", RDY), ("CHNG", CHNG), ("TRK0", TRK0), ("WPRO", WPRO)) if pra & bit) or "none"
def steprange(session, unit, inward):
    #Every step in one direction across the whole range. FlashFloppy refuses one that would carry the cylinder past max-cyl (255 by default, which is the Direct Access cylinder) or below zero, so this lands on that end whatever cylinder the head was on, and needs neither a recalibrate nor TRK0 polling.
    session.amiga.callargs(addr=session.snip.getaddrasm("floppystep.o"), d0=unit, d1=DACYL, d2=1 if inward else 0, d3=STEPLINES)
def probedrive(amiga, unit):
    #A real drive's head stops at its innermost cylinder and loses the rest of the steps, so it comes home in fewer than it went out. An emulator counts pulses and has no stop, so the two match exactly.
    recalibrate(amiga, unit)
    _step(amiga, unit, PROBECYL, inward=True)
    base = _idle(unit, True)
    select(amiga, unit, motor=True)
    back = 0
    while back <= PROBECYL and (amiga.peek8(CIAAPRA) & TRK0):
        _prb(amiga, base & ~STEP)
        _prb(amiga, base)
        back += 1
    motoroff(amiga, unit)
    return (back == PROBECYL, back)
def namedsector(sector, data, gap=IBMGAPBYTES):
    #The write form the firmware parses at src/image/da.c:431: a sync run, mark 0x01, then the sector number, which is what lets a write name its target instead of having to land on it.
    #The CRC is seeded over the sync bytes and the mark exactly as the firmware seeds it, and covers the data; the firmware checks the whole lot comes out to the residue.
    body = bytes([0xA1] * 3 + [NAMEDMARK, sector]) + bytes(data)
    (lead, previous) = bintomfm(bytes([0x4E] * gap))
    (encoded, previous) = bintomfm(body[3:] + ibmcrc.crc(body).to_bytes(2, "big"), previous=1)
    #The sync words are written raw: their missing clock bit is the deliberate encoding violation that makes them findable, so they cannot come out of the encoder.
    (tail, previous) = bintomfm(bytes([0x4E] * gap), previous=previous)
    return lead + IBMSYNCWORD * 3 + encoded + tail
def parsestatus(data):
    #Field for field the da_status_sector of FlashFloppy's inc/da.h, which is public domain. Little endian, as an ARM wrote it.
    (sig, fwver) = (data[0:8].split(b"\x00")[0], data[8:20].split(b"\x00")[0])
    (lbabase,) = struct.unpack_from("<I", data, 20)
    (cmdcnt, readcnt, writecnt, laststatus, writelocked, keys, sdstatus, sdwp, sdcd, nrsec) = data[24:34]
    (index,) = struct.unpack_from("<H", data, 34)
    return {"signature": sig, "firmware": fwver, "lbabase": lbabase, "commands": cmdcnt,
            "reads": readcnt, "writes": writecnt, "laststatus": laststatus, "writelocked": writelocked,
            "keys": keys, "sdstatus": sdstatus, "sdwriteprotect": sdwp, "sdpresent": sdcd,
            "sectors": nrsec, "index": index}
@contextmanager
def directaccess(session, unit, size=CAPTUREBYTES, batch=False):
    #trackdisk only steps when the asked-for track differs from the one it thinks it is on, so seeding that and then moving the head underneath makes it DMA whatever is really there. Measured 2026-08-23.
    if batch:
        #The snippet owns the whole visit, so none of the plumbing below runs.
        with _xfervisit(session, unit, size) as track:
            yield track
        return
    (amiga, execlib) = (session.amiga, session.execlib)
    msgport = execlib.createmsgport()
    ioaddr = execlib.createiorequest(msgport)
    if (err := execlib.OpenDevice(session.snip.getaddrstr("trackdisk.device"), unit, ioaddr, 0)):
        execlib.deleteiorequest(ioaddr)
        execlib.deletemsgport(msgport)
        raise RuntimeError(f"OpenDevice trackdisk.device unit {unit} failed: {err:#x}")
    floppy = TrackdiskDevice(debugger=amiga, execlib=execlib, ioreqaddr=ioaddr)
    buf = execlib.AllocMem(size, execlib.MEMF_CHIP)
    try:
        #The seed read is what leaves trackdisk believing it is on track 0, so its error matters: unacknowledged, the next read seeks for real and the head ends up nowhere near where the stepping put it.
        _seed(session, unit, floppy, buf, size)
        steprange(session, unit, inward=True)
        try:
            yield _Track(session, floppy, buf, size)
        finally:
            #Always, including the failure paths: leaving the head where trackdisk does not think it is makes the next ordinary read return the wrong cylinder silently.
            steprange(session, unit, inward=False)
            floppy.motoroff()
    finally:
        execlib.FreeMem(buf, size)
        execlib.CloseDevice(ioaddr)
        execlib.deleteiorequest(ioaddr)
        execlib.deletemsgport(msgport)
def _seed(session, unit, floppy, buf, size, tries=3):
    #A selection changes the disk under trackdisk, and the drive latches that on /CHNG until something steps, so a retry on its own would report the change forever.
    for attempt in range(tries):
        floppy.clear()
        if not (ioerr := floppy.rawread(buf, size, 0, 0)):
            return
        if ioerr != TrackdiskDevice.TDERR_DiskChanged:
            raise RuntimeError(f"TD_RAWREAD of track 0 failed with io_Error {ioerr}, so trackdisk's idea of the head position cannot be trusted")
        _clearchange(session.amiga, unit)
    raise RuntimeError(f"trackdisk still reports a disk change after {tries} attempts, so the drive is telling it there is no disk")
class _Track:
    #The one buffer and device the direct access track is read and written through, so callers that do several exchanges in one visit do not each carry four things around.
    def __init__(self, session, floppy, buf, size):
        (self.session, self.floppy, self.buf, self.size) = (session, floppy, buf, size)
    def read(self):
        self.floppy.clear()
        if (ioerr := self.floppy.rawread(self.buf, self.size, 0, 0)):
            raise RuntimeError(f"TD_RAWREAD of the direct access cylinder failed with io_Error {ioerr}")
        return self.session.snip.readmem(self.buf, self.size)
    def write(self, data, verify=True):
        #Verifying costs an Amiga-side CRC call, which is a whole libcall and about half the write's time. Worth it for a command whose only confirmation is the device's own counters, redundant for one the following read re-checks.
        (self.session.snip.verifiedwritemem if verify else self.session.snip.writemem)(self.buf, data)
        self.floppy.clear()
        if (ioerr := self.floppy.rawwrite(self.buf, len(data), 0, 0)):
            raise RuntimeError(f"TD_RAWWRITE to the direct access cylinder failed: io_Error {ioerr}")
    def status(self):
        if (data := ibmfindsector(self.read(), 0, DACYL)) is None:
            return None
        status = parsestatus(data)
        return status if status["signature"] == DASIG else None
class _XferTrack(_Track):
    #The same three operations driven from inside the floppyxfer snippet, where each is a serial exchange rather than a DoIO through the debugger. Measured 2026-08-25: a window costs libcall overhead, not disk or wire.
    def __init__(self, fxio, size):
        (self.fxio, self.size) = (fxio, size)
    def read(self):
        #The snippet's d6 is at once io_Length, the count it blasts back and the length it CRCs, so a stale one from the last write returns a capture too short to hold a status sector.
        self.fxio.setlength(self.size)
        if (ioerr := self.fxio.rawread()):
            raise RuntimeError(f"TD_RAWREAD of the direct access cylinder failed with io_Error {ioerr}")
        return self.fxio.recvbuffer()
    def write(self, data, verify=True):
        self.fxio.setlength(len(data))
        self.fxio.sendbuffer(data, verify=verify)
        if (ioerr := self.fxio.rawwrite()):
            raise RuntimeError(f"TD_RAWWRITE to the direct access cylinder failed: io_Error {ioerr}")
def _xferseed(fxio, tries=3):
    #The snippet's own seed. Its rawread already clears trackdisk's buffer first, so this is the same clear-then-read the library path makes, and /CHNG is cleared by stepping inside the snippet because the host cannot reach the CIAs while it owns the wire.
    for attempt in range(tries):
        if not (ioerr := fxio.rawread()):
            return
        if ioerr != fxio.TDERR_DiskChanged:
            raise RuntimeError(f"TD_RAWREAD of track 0 failed with io_Error {ioerr}, so trackdisk's idea of the head position cannot be trusted")
        fxio.clearchange()
    raise RuntimeError(f"trackdisk still reports a disk change after {tries} attempts, so the drive is telling it there is no disk")
@contextmanager
def _xfervisit(session, unit, size):
    #Port, io request, buffer, seed and stepping all happen inside the snippet, a serial exchange each rather than a library call.
    fxio = FloppyXferIO(session.snip)
    try:
        fxio.setunit(unit)
        if (err := fxio.opendev()):
            raise RuntimeError(fxio.openerror(err, unit))
        try:
            #setbuffer and setioreq have nothing to say here: the snippet holds both itself.
            if not fxio.allocbuf(size):
                raise BufferError(f"no {size} bytes of chip memory for the direct access capture")
            try:
                fxio.setusr(session.snip.amigacrc)
                fxio.setflags(0)
                #Never anything else: a raw offset is the track number, and trackdisk believing it is still on 0 is the whole clamp.
                fxio.settrack(0)
                fxio.setlength(size)
                _xferseed(fxio)
                fxio.stepin()
                try:
                    yield _XferTrack(fxio, size)
                finally:
                    fxio.stepout()
                    fxio.motoroff()
            finally:
                fxio.freebuf(size)
        finally:
            fxio.closedev()
    finally:
        fxio.exit()
def readstatus(session, unit, batch=False):
    with directaccess(session, unit, batch=batch) as track:
        return track.status()
def commandsector(cmd, params=b""):
    #The da_cmd_sector of inc/da.h: the signature the firmware compares against its own, the command byte, and its parameters from offset 9.
    if len(params) > MAXNAME:
        raise ValueError(f"{len(params)} bytes of parameters, and the firmware reads at most {MAXNAME}")
    return (DASIG + b"\x00" + bytes([cmd]) + bytes(params)).ljust(IBMSECTORSIZE, b"\x00")
def sendcommand(track, cmd, params=b""):
    #Every command bumps cmd_cnt and sets last_cmd_status, so the device itself says whether it took: a command that was never parsed leaves the count alone, which is what tells a bad write from a rejected one.
    #Both counters are zeroed each time the head arrives on the track, so before and after have to be read within the one visit.
    if (before := track.status()) is None:
        raise RuntimeError(f"nothing answering on cylinder {DACYL}, so there is nothing to command")
    track.write(namedsector(CMDSECTOR, commandsector(cmd, params)))
    if (after := track.status()) is None:
        raise RuntimeError("the direct access track stopped answering after the write")
    if after["commands"] == before["commands"]:
        raise RuntimeError(f"the device never counted command {cmd}: it saw {after['reads'] - before['reads']} reads but no command, so the sector it was given did not parse")
    if after["laststatus"]:
        raise RuntimeError(f"the device rejected command {cmd} with status {after['laststatus']}")
    return after
def setwindow(track, lba):
    #Unlike a selection, this takes effect inside the write handler, so the window moves and is read again without ever leaving the cylinder.
    #It is not confirmed the way other commands are: the read that follows is the confirmation, since the window is what the sectors it returns come from, and a status read either side would triple the cost of the one command a directory walk sends constantly.
    #Unverified on purpose: windowread checks the status sector's own lbabase against what was asked for, so a write that did not land is caught by the read it was issued for rather than by a CRC beforehand.
    track.write(namedsector(CMDSECTOR, commandsector(CMD_SET_LBA, lba.to_bytes(4, "little"))), verify=False)
def windowread(track, base):
    #The status sector rides in the same capture as the data and reports the window it came from, so the command is confirmed by the very read it was issued for.
    setwindow(track, base)
    sectors = track.read()
    if (data := ibmfindsector(sectors, 0, DACYL)) is None:
        raise RuntimeError(f"no status sector in the capture, so the window at {base:#x} cannot be trusted")
    if (reported := parsestatus(data)["lbabase"]) != base:
        raise RuntimeError(f"asked for the window at {base:#x} but the device reports {reported:#x}")
    return sectors
def currentname(track):
    #A window of 0xFFFFFFFF is the firmware's "no window", and it puts the mounted image's name in sector 1.
    data = ibmfindsector(windowread(track, NOWINDOW), 1, DACYL)
    return None if data is None else data.split(b"\x00")[0].decode("ascii", "replace")
def selectimage(session, unit, cmd, params=b"", batch=False):
    #Unlike CMD_SET_LBA, a selection is only a dirty flag until FlashFloppy's main loop runs, and that only happens once the floppy layer exits: leaving the cylinder is part of issuing it, not cleanup after it.
    with directaccess(session, unit, batch=batch) as track:
        sendcommand(track, cmd, params)
    #The change can land in the middle of the confirming visit, so it is given time to arrive first, and a visit that catches it anyway is simply made again: the next one re-seeds trackdisk and re-steps the head.
    for attempt in range(SELECTTRIES):
        time.sleep(SETTLE)
        try:
            with directaccess(session, unit, batch=batch) as track:
                if (status := track.status()) is None:
                    raise RuntimeError("nothing answered on the direct access cylinder")
                #The name, because a selection that matched nothing still leaves a valid index behind and would otherwise look like it took.
                status["name"] = currentname(track)
                return status
        except RuntimeError as error:
            if attempt == SELECTTRIES - 1:
                raise RuntimeError(f"the selection was accepted, but the device never settled enough to confirm it: {error}")
