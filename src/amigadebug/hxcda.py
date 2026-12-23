import struct
import time
from contextlib import contextmanager
from .fat32 import ATTRDIR, ATTRHIDDEN, Fat32
from .floppyxferio import FloppyXferIO
from .floppyutils import IBMSECTORSIZE, IBMSYNCWORD, IBMGAPBYTES, RAWTRACKBYTES, bintomfm, ibmcrc, ibmfindsector, ibmsectormap, rawerror, rawlimit
from .trackdiskdevice import TrackdiskDevice
#HxC Direct Access, the in-band channel a Gotek exposes on a cylinder past the end of the disk. FlashFloppy implements the same protocol for compatibility, so this drives either.
#A selection only ever names something in the directory the device is already showing, and HxC DA 1.2 has no command that leaves one: the way back out is the device's own buttons, or a power cycle.
#Every control line is on the CIAs and active low. CIA-A PRA's inputs only mean anything for the drive currently selected.
(CIABPRB, CIAAPRA) = (0xBFD100, 0xBFE001)
(STEP, DIR, SEL0, MTR) = (0x01, 0x02, 0x08, 0x80)
(TRK0, RDY, CHNG, WPRO) = (0x10, 0x20, 0x04, 0x08)
#PRA carries the fire buttons, the power LED and OVL as well, so a test for "nothing from the drive" has to mask to these four.
DISKLINES = TRK0 | RDY | CHNG | WPRO
#254 is the FM cylinder, 255 the MFM one; both are past any real drive.
DACYL = 255
#SEL0 to SEL3, every unit the Amiga can address.
UNITS = 4
PROBECYL = 90
SPINDOWN = 0.6
#A mount asserts disk change and trackdisk re-seeks on one, so a read across that moment succeeds while returning the wrong track.
SETTLE = 3.0
SELECTTRIES = 3
#Raster lines per step at 63.5us, so 3ms: trackdisk's own rate, and clear of the 1ms the firmware takes to latch one.
STEPLINES = 48
STEPLIMIT = 1024
DASIG = b"HxCFEDA"
#The device's selector offers a FILTERED subset of what is on the stick, so a listing that does not say so implies more is reachable than is.
#Taken from FlashFloppy v3.44: native_dir_next() in src/main.c and image_valid() in src/image/image.c.
IMAGEEXTS = ("adf", "atr", "d1m", "d2m", "d4m", "d81", "dsk", "hdm", "hfe", "img", "ima", "out", "sf7", "st", "adl", "adm", "mbd", "mgt", "fdi", "trd", "opd", "ssd", "dsd", "sdu", "jvc", "vdk", "v9t9", "xdf")
#On a Shugart target an .adf is judged by its size rather than by that table: two sides, eleven sectors, 512 bytes.
ADFCYLBYTES = 2*11*512
def unselectable(name, attrs, size, depth):
    #Answers why the selector will not offer this entry, or None when it will.
    #A FOLDER ALSO NEEDS AN LCD OR OLED, since navigation is gated on display_type, and the host cannot read that: None is the best that can be said.
    if name.startswith("."):
        return "dot file"
    if attrs & ATTRHIDDEN:
        return "hidden"
    if attrs & ATTRDIR:
        if name == "__MACOSX":
            return "zip resource-fork folder"
        if depth == 0 and name == "FF":
            return "FlashFloppy's own config folder, skipped at the root"
        return None
    if not size:
        return "empty file"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext == "adf":
        return None if size % ADFCYLBYTES == 0 else f"adf size is not a multiple of {ADFCYLBYTES}"
    return None if ext in IMAGEEXTS else "not an image extension"
CMD_NOP = 0 #Does nothing, but is still counted, so it is the smallest proof the write path works
CMD_SET_LBA = 1 #Moves the mass storage window; p0-3 the LBA, p4 the HxC write enable, p5 the sector count
CMD_SET_CYL = 2 #Reported head position of drives A and B; unused here
CMD_SET_RPM = 3 #300rpm toggle, defined by the spec and never implemented by the firmware
CMD_SELECT_IMAGE = 4 #Mount by slot number, little endian, within the directory being shown
CMD_SELECT_NAME = 10 #Mount by name, prefix matched; an extension beyond HxC DA 1.2
MAXNAME = 255
#The firmware scans a written track for a sync run, this mark, then the sector number, which frees a write from having to land on a rotational position.
NAMEDMARK = 0x01
CMDSECTOR = 0
#The lba_base the firmware reads as "no window", which turns sector 1 into the mounted image's name.
NOWINDOW = 0xFFFFFFFF
#One revolution always splits the sector straddling the wrap; a revolution plus a sector covers every phase. Measured: 1.0x lost a sector in 2 captures of 6, nothing from 1.1x up.
CAPTUREBYTES = RAWTRACKBYTES * 5 // 4
#Sectors 1 upwards are the mass storage, at lba_base + n - 1, and this is how many of them one visit exposes.
WINDOW = 8
#Where the firmware records the path of the image it mounted: its config directory when that exists, else the volume root.
IMAGECFG = "IMAGE_A.CFG"
CFGDIR = "FF"
#The eject flag the firmware appends to that path and skips when reading it back.
EJECTFLAG = "\\EJ"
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
    #Stepping the whole range one way lands on that end whatever cylinder the head was on: the firmware refuses a step past max-cyl or below zero, so neither a recalibrate nor TRK0 polling is needed.
    session.amiga.callargs(addr=session.snip.getaddrasm("floppystep.o"), d0=unit, d1=DACYL, d2=1 if inward else 0, d3=STEPLINES)
def probedrive(amiga, unit):
    #A real head stops at its innermost cylinder and loses the rest of the steps; an emulator counts pulses and has no stop, so its two counts match.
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
    #The write form the firmware parses: a sync run, mark 0x01, then the sector number, which lets a write name its target instead of having to land on it.
    #The CRC covers the sync bytes and the mark as well, which is why they are rebuilt here rather than skipped.
    body = bytes([0xA1] * 3 + [NAMEDMARK, sector]) + bytes(data)
    (lead, previous) = bintomfm(bytes([0x4E] * gap))
    (encoded, previous) = bintomfm(body[3:] + ibmcrc.crc(body).to_bytes(2, "big"), previous=1)
    #The sync words go in raw: their missing clock bit is the encoding violation that makes them findable, so the encoder cannot produce them.
    (tail, previous) = bintomfm(bytes([0x4E] * gap), previous=previous)
    return lead + IBMSYNCWORD * 3 + encoded + tail
def parsestatus(data):
    #Field for field the da_status_sector of inc/da.h. Little endian, as an ARM wrote it.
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
    #trackdisk only steps when the asked-for track differs from the one it thinks it is on, so seeding that and moving the head underneath makes it DMA whatever is really there. Measured 2026-08-23.
    #Before either route opens the unit or allocates the capture, which could otherwise land over $8000.
    with rawlimit(session.amiga, session.execlib):
        if batch:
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
            #The seed read is what leaves trackdisk believing it is on track 0, so its error matters: unacknowledged, the next read seeks for real.
            _seed(session, unit, floppy, buf, size)
            steprange(session, unit, inward=True)
            try:
                yield _Track(session, floppy, buf, size)
            finally:
                #Always, including the failure paths: leaving the head where trackdisk does not think it is makes the next read return the wrong cylinder silently.
                steprange(session, unit, inward=False)
                floppy.motoroff()
        finally:
            execlib.FreeMem(buf, size)
            execlib.CloseDevice(ioaddr)
            execlib.deleteiorequest(ioaddr)
            execlib.deletemsgport(msgport)
def _seed(session, unit, floppy, buf, size, tries=3):
    #A selection changes the disk under trackdisk, and the drive latches that on /CHNG until something steps.
    for attempt in range(tries):
        floppy.clear()
        if not (ioerr := floppy.rawread(buf, size, 0, 0)):
            return
        if ioerr != TrackdiskDevice.TDERR_DiskChanged:
            raise RuntimeError(f"TD_RAWREAD of track 0 failed with io_Error {ioerr}{rawerror(ioerr, session.execlib.version)}, so trackdisk's idea of the head position cannot be trusted")
        _clearchange(session.amiga, unit)
    raise RuntimeError(f"trackdisk still reports a disk change after {tries} attempts, so the drive is telling it there is no disk")
class _Track:
    def __init__(self, session, floppy, buf, size):
        (self.session, self.floppy, self.buf, self.size) = (session, floppy, buf, size)
    def read(self):
        self.floppy.clear()
        if (ioerr := self.floppy.rawread(self.buf, self.size, 0, 0)):
            raise RuntimeError(f"TD_RAWREAD of the direct access cylinder failed with io_Error {ioerr}{rawerror(ioerr, self.session.execlib.version)}")
        return self.session.amiga.readmem(self.buf, self.size)
    def write(self, data, verify=True):
        #Verifying costs an Amiga-side CRC call, about half the write's time: worth it for a command confirmed only by counters, redundant for one the following read re-checks.
        (self.session.snip.verifiedwritemem if verify else self.session.amiga.writemem)(self.buf, data)
        self.floppy.clear()
        if (ioerr := self.floppy.rawwrite(self.buf, len(data), 0, 0)):
            raise RuntimeError(f"TD_RAWWRITE to the direct access cylinder failed: io_Error {ioerr}{rawerror(ioerr, self.session.execlib.version)}")
    def status(self):
        if (data := ibmfindsector(self.read(), 0, DACYL)) is None:
            return None
        status = parsestatus(data)
        return status if status["signature"] == DASIG else None
class _XferTrack(_Track):
    #The same three operations from inside the floppyxfer snippet, a serial exchange each rather than a DoIO. Measured 2026-08-25: a window costs libcall overhead, not disk or wire.
    def __init__(self, fxio, size):
        (self.fxio, self.size) = (fxio, size)
    def read(self):
        #d6 is at once io_Length, the count blasted back and the length CRCed, so a stale one returns a capture too short to hold a status sector.
        self.fxio.setlength(self.size)
        if (ioerr := self.fxio.rawread()):
            raise RuntimeError(f"TD_RAWREAD of the direct access cylinder failed with io_Error {ioerr}{rawerror(ioerr, self.fxio.snip.execlib.version)}")
        return self.fxio.recvbuffer()
    def write(self, data, verify=True):
        self.fxio.setlength(len(data))
        self.fxio.sendbuffer(data, verify=verify)
        if (ioerr := self.fxio.rawwrite()):
            raise RuntimeError(f"TD_RAWWRITE to the direct access cylinder failed: io_Error {ioerr}{rawerror(ioerr, self.fxio.snip.execlib.version)}")
def _xferseed(fxio, tries=3):
    #rawread clears trackdisk's buffer first, so this is the same clear-then-read. /CHNG is cleared by stepping inside the snippet, the host having no way to reach the CIAs while the snippet owns the wire.
    for attempt in range(tries):
        if not (ioerr := fxio.rawread()):
            return
        if ioerr != fxio.TDERR_DiskChanged:
            raise RuntimeError(f"TD_RAWREAD of track 0 failed with io_Error {ioerr}{rawerror(ioerr, fxio.snip.execlib.version)}, so trackdisk's idea of the head position cannot be trusted")
        fxio.clearchange()
    raise RuntimeError(f"trackdisk still reports a disk change after {tries} attempts, so the drive is telling it there is no disk")
@contextmanager
def _xfervisit(session, unit, size):
    fxio = FloppyXferIO(session.snip)
    try:
        fxio.setunit(unit)
        if (err := fxio.opendev()):
            raise RuntimeError(fxio.openerror(err, unit))
        try:
            if not fxio.allocbuf(size, session.execlib.MEMF_CHIP|session.execlib.MEMF_PUBLIC):
                raise BufferError(f"no {size} bytes of chip memory for the direct access capture")
            try:
                fxio.setusr(session.snip.amigacrc)
                fxio.setflags(0)
                #A raw offset is the track number, and trackdisk believing it is still on 0 is the whole clamp.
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
    #The da_cmd_sector of inc/da.h: the signature, the command byte, and the parameters from offset 9.
    if len(params) > MAXNAME:
        raise ValueError(f"{len(params)} bytes of parameters, and the firmware reads at most {MAXNAME}")
    return (DASIG + b"\x00" + bytes([cmd]) + bytes(params)).ljust(IBMSECTORSIZE, b"\x00")
def sendcommand(track, cmd, params=b""):
    #Every command bumps cmd_cnt, so the device says whether it parsed: one that never parsed leaves the count alone, which tells a bad write from a rejected one.
    #Both counters zero each time the head arrives, so before and after have to be read within the one visit.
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
    #Takes effect inside the write handler, so the window moves without ever leaving the cylinder.
    #Deliberately unverified: windowread and sectorwriter check the status sector's own lbabase, so a write that did not land is caught by what it was issued for.
    track.write(namedsector(CMDSECTOR, commandsector(CMD_SET_LBA, lba.to_bytes(4, "little"))), verify=False)
def windowread(track, base):
    #The status sector rides in the same capture, so the command is confirmed by the read it was issued for.
    setwindow(track, base)
    #Decoded once and returned as a map: a window wants nine sectors out of the one capture.
    sectors = ibmsectormap(track.read(), DACYL)
    if (data := sectors.get(0)) is None:
        raise RuntimeError(f"no status sector in the capture, so the window at {base:#x} cannot be trusted")
    if (reported := parsestatus(data)["lbabase"]) != base:
        raise RuntimeError(f"asked for the window at {base:#x} but the device reports {reported:#x}")
    return sectors
def currentname(track):
    #NOWINDOW is the firmware's "no window", which puts the mounted image's name in sector 1 instead.
    data = windowread(track, NOWINDOW).get(1)
    return None if data is None else data.split(b"\x00")[0].decode("ascii", "replace")
def sectorreader(track, end=None, cache=None):
    #A read(lba, count) for Fat32. One visit yields eight sectors whatever is asked for, so all eight are kept: a directory walk returns to the same ones constantly.
    #Nothing may read past the volume: an unsatisfiable disk_read is an F_die, which faults the device and holds it on an error screen until a button is pressed.
    cache = {} if cache is None else cache
    def read(lba, count):
        if end is not None and lba + count > end:
            raise RuntimeError(f"refusing to read lba {lba}+{count}, past the {end} sectors of the volume: the device faults rather than refusing")
        out = bytearray()
        for wanted in range(lba, lba + count):
            if wanted not in cache:
                base = wanted - wanted % WINDOW
                sectors = windowread(track, base)
                for n in range(WINDOW):
                    if (data := sectors.get(n + 1)) is not None:
                        cache[base + n] = data
                if wanted not in cache:
                    raise RuntimeError(f"lba {wanted} did not come back from the window at {base}")
            out += cache[wanted]
        return bytes(out)
    return read
def _statusretry(track, when, tries=3):
    #A capture taken while the firmware is still flushing a burst of writes to its stick can come back without the status sector. Reading it again costs one capture and changes nothing.
    for attempt in range(tries):
        if (status := track.status()) is not None:
            return status
    raise RuntimeError(f"no status sector came back in {tries} captures {when}")
def sectorwriter(track, end=None, cache=None):
    #A write(lba, data) for Fat32, through the same window the reader uses, a windowful at a time.
    #Checked against the device's own write counter, because the firmware drops a sector whose CRC fails or whose lba is outside the volume silently, and a refused write is otherwise indistinguishable from a good one.
    def write(lba, data):
        (count, done) = (len(data) // IBMSECTORSIZE, 0)
        if end is not None and lba + count > end:
            raise RuntimeError(f"refusing to write lba {lba}+{count}, past the {end} sectors of the volume")
        while done < count:
            target = lba + done
            base = target - target % WINDOW
            span = min(count - done, base + WINDOW - target)
            setwindow(track, base)
            before = _statusretry(track, "before the write")
            if before["lbabase"] != base:
                raise RuntimeError(f"asked for the window at {base:#x} but the device reports {before['lbabase']:#x}: stopped before the write at lba {target}")
            for n in range(span):
                track.write(namedsector(target - base + 1 + n, data[(done + n) * IBMSECTORSIZE:(done + n + 1) * IBMSECTORSIZE]), verify=False)
            after = _statusretry(track, "after the write")
            #The counter is a byte and wraps.
            if (landed := (after["writes"] - before["writes"]) % 256) != span:
                raise RuntimeError(f"the device counted {landed} of {span} sectors written at lba {target}: one was refused for a bad CRC or an lba outside the volume")
            if cache is not None:
                for n in range(span):
                    cache.pop(target + n, None)
            done += span
    return write
def volume(track, writable=False):
    #The volume's own end is the read bound and is only known once the BPB has been read, so the reader is rebuilt around it over the same cache.
    cache = {}
    fs = Fat32(sectorreader(track, cache=cache))
    fs.read = sectorreader(track, end=fs.end, cache=cache)
    if writable:
        fs.write = sectorwriter(track, end=fs.end, cache=cache)
    return fs
def mountedpath(fs):
    #Slash separated, and what the firmware itself walks to rebuild its current directory at startup.
    for directory in (CFGDIR, ""):
        if (entry := fs.find(f"{directory}/{IMAGECFG}" if directory else IMAGECFG)) is not None:
            path = fs.readfile(entry[2], entry[3]).split(b"\x00")[0].decode("ascii", "replace").strip()
            return path[:-len(EJECTFLAG)].strip() if path.endswith(EJECTFLAG) else path
    return None
def selectimage(session, unit, cmd, params=b"", batch=False):
    #Unlike CMD_SET_LBA, a selection is only a dirty flag until the firmware's main loop runs, and that happens once the floppy layer exits: leaving the cylinder is part of issuing it, not cleanup after it.
    with directaccess(session, unit, batch=batch) as track:
        sendcommand(track, cmd, params)
    #The change can land in the middle of the confirming visit, so it is given time to arrive and a visit that catches it anyway is simply made again.
    for attempt in range(SELECTTRIES):
        time.sleep(SETTLE)
        try:
            with directaccess(session, unit, batch=batch) as track:
                if (status := track.status()) is None:
                    raise RuntimeError("nothing answered on the direct access cylinder")
                #By name: a selection that matched nothing still leaves a valid index behind and would otherwise look like it took.
                status["name"] = currentname(track)
                return status
        except RuntimeError as error:
            if attempt == SELECTTRIES - 1:
                raise RuntimeError(f"the selection was accepted, but the device never settled enough to confirm it: {error}")
def parts(path):
    return [part for part in path.replace("\\", "/").split("/") if part]
def selectpath(session, unit, path, batch=False):
    #A selection has no notion of a path: a name is matched against the directory being shown, and a directory name steps into it rather than mounting it, so a path is walked a component at a time.
    if not (walk := parts(path)):
        raise RuntimeError(f"there is nothing to select in {path!r}: a path needs at least one component")
    for part in walk:
        status = selectimage(session, unit, CMD_SELECT_NAME, part.encode() + b"\x00", batch=batch)
    return status
