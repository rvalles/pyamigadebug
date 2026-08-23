import struct
import time
from contextlib import contextmanager
from .crc import Crc
from .floppyutils import findsyncbit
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
#Raster lines to wait per step inside the snippet, at 63.5us each. 3ms, the rate trackdisk itself steps at, and well clear of the 1ms FlashFloppy takes to latch one.
STEPLINES = 48
#The HxC selector gives up recalibrating here too; a drive that never asserts TRK0 is not going to.
STEPLIMIT = 1024
DASIG = b"HxCFEDA"
#One revolution of raw MFM, the same capture size floppyutils uses.
RAWTRACKBYTES = 0x3200
#What is actually captured: a sector straddling the end of a one-revolution capture is lost, and a window read wants all eight of them at once. TD_RAWREAD allows about 32K.
CAPTUREBYTES = RAWTRACKBYTES * 2
SECTORSIZE = 512
ccitt = Crc(model="CRC-16/IBM-3740")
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
def mfmtobin(word):
    #MFM interleaves a clock bit before each data bit, so the data is every other bit; this is the usual compaction of them.
    value = word & 0x5555
    value = (value | (value >> 1)) & 0x3333
    value = (value | (value >> 2)) & 0x0F0F
    return (value | (value >> 4)) & 0x00FF
def _word(track, bit):
    return int.from_bytes(track[bit // 8:bit // 8 + 3], "big") >> (8 - bit % 8) & 0xFFFF
def _bytes(track, bit, count):
    return bytes(mfmtobin(_word(track, bit + 16 * n)) for n in range(count))
def _sectors(track):
    #Yields (mark, payload) for every sync run that decodes, leaving the caller to judge the marks. Sync runs are three 0xA1 on this format, but skipping however many there are costs nothing and assumes less.
    bit = findsyncbit(track, 0)
    while bit is not None:
        skipped = bit
        while skipped + 16 <= len(track) * 8 and mfmtobin(_word(track, skipped)) == 0xA1:
            skipped += 16
        marks = (skipped - bit) // 16
        if marks and skipped + 16 * (4 + SECTORSIZE + 2) <= len(track) * 8:
            mark = mfmtobin(_word(track, skipped))
            #The CRC covers the sync bytes and the mark as well, which is why they are rebuilt here rather than skipped.
            body = bytes([0xA1] * 3) + _bytes(track, skipped, 1 + (SECTORSIZE + 2 if mark == 0xFB else 4 + 2))
            yield (mark, body)
        bit = findsyncbit(track, bit + 16)
def findsector(track, sector):
    #Returns the 512 data bytes of that sector, or None. The IDAM names the sector and the DAM that follows it carries the data.
    wanted = None
    for (mark, body) in _sectors(track):
        if mark == 0xFE and len(body) >= 10:
            (cyl, head, sec, size) = body[4:8]
            if ccitt.crc(body[:8]) == struct.unpack(">H", body[8:10])[0] and cyl == DACYL and sec == sector:
                wanted = True
        elif mark == 0xFB and wanted:
            data = body[4:4 + SECTORSIZE]
            if ccitt.crc(body[:4 + SECTORSIZE]) == struct.unpack(">H", body[4 + SECTORSIZE:4 + SECTORSIZE + 2])[0]:
                return data
            wanted = None
    return None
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
def directaccess(session, unit, size=CAPTUREBYTES):
    #trackdisk only steps when the asked-for track differs from the one it thinks it is on, so seeding that and then moving the head underneath makes it DMA whatever is really there. Measured 2026-08-23.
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
        yield _Track(session, floppy, buf, size)
    finally:
        #Always, including the failure paths: leaving the head where trackdisk does not think it is makes the next ordinary read return the wrong cylinder silently.
        steprange(session, unit, inward=False)
        floppy.motoroff()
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
    def status(self):
        if (data := findsector(self.read(), 0)) is None:
            return None
        status = parsestatus(data)
        return status if status["signature"] == DASIG else None
def readstatus(session, unit):
    with directaccess(session, unit) as track:
        return track.status()
