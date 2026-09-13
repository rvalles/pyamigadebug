from .doslibrary import DosLibrary
from .dosutils import DosUtils
from .floppyxferio import FloppyXferIO
from .floppyutils import IBMIMAGEBYTES, IBMSECTORSIZE, IBMSECTORSPERTRACK, IBMTRACKBYTES, RAWTRACKBYTES, ibmsectormap, ibmtrack
class FloppyXferUtils(object):
    tracksize = 512*11
    def __init__(self, snip, unit=0, buffersize=None, raw=False):
        self.snip = snip
        self.unit = unit
        self.raw = raw
        self.buffersize = self.tracksize if buffersize is None else buffersize
        #The snippet is told tracksize below and uses it for both the DMA and the copy. Larger is the point of the argument: raw work needs more than a decoded track.
        if self.buffersize < self.tracksize:
            raise ValueError(f"buffersize {self.buffersize} is below one track ({self.tracksize}); the snippet would overrun it.")
        #Inhibiting needs dos.library and so has to happen before the snippet, which owns the wire from the moment it runs.
        self.dosbase = self._inhibit()
        #Nothing past here has an owner until __init__ returns, and _unwind gives back only what was reached.
        self.fxio = None
        self.opened = False
        self.trackbuffer = None
        try:
            self.fxio = FloppyXferIO(snip) #from here, floppyxfer is running exclusively.
            self.fxio.setunit(unit)
            if (err := self.fxio.opendev()):
                raise OSError(self.fxio.openerror(err, unit))
            self.opened = True
            self.trackbuffer = self.fxio.allocbuf(self.buffersize, self._bufferflags())
            if not self.trackbuffer:
                raise BufferError(f"no {self.buffersize} bytes of memory for the track buffer")
            self.fxio.setlength(self.tracksize)
            self.fxio.setusr(self.snip.amigacrc)
        except BaseException:
            self._unwind()
            raise
        return
    def _unwind(self):
        #What close() gives back, minus whatever construction never reached. A failed opendev has already given back everything it took.
        if self.trackbuffer:
            self.fxio.freebuf(self.buffersize)
        if self.opened:
            self.fxio.closedev()
        if self.fxio is not None:
            self.fxio.exit()
            self.snip.amiga.sync()
        if self.dosbase:
            self.dosutil.inhibit(f"DF{self.unit}:", self.doslib.DOSFALSE)
            self.snip.execlib.CloseLibrary(self.dosbase)
        return
    def _inhibit(self):
        #Raw track writes bypass DOS, which otherwise keeps stale cached blocks and asks to validate a disk it never saw change.
        if not self.snip.execlib.is_process():
            print("DOSInhibit skipped, as current task is not a process.")
            return None
        dosbase = self.snip.execlib.OldOpenLibrary(self.snip.getaddrstr("dos.library"))
        if not dosbase:
            print("DOSInhibit skipped, as dos.library could not be opened.")
            return None
        self.doslib = DosLibrary(debugger=self.snip.amiga, base=dosbase, execlib=self.snip.execlib)
        self.dosutil = DosUtils(debugger=self.snip.amiga, execlib=self.snip.execlib, doslib=self.doslib, snippets=self.snip)
        if not self.dosutil.inhibit(f"DF{self.unit}:", self.doslib.DOSTRUE):
            print(f"DOSInhibit of DF{self.unit}: failed.")
            self.snip.execlib.CloseLibrary(dosbase)
            return None
        return dosbase
    def _bufferflags(self):
        #Only trackdisk's own decoded reads land here, so chip is needed only where every buffer must be -- unless the raw commands DMA it, which is chip on every exec.
        if self.raw:
            return self.snip.execlib.MEMF_CHIP|self.snip.execlib.MEMF_PUBLIC|self.snip.execlib.MEMF_CLEAR
        if self.snip.execlib.version >= 36:
            return self.snip.execlib.MEMF_PUBLIC
        return self.snip.execlib.MEMF_CHIP|self.snip.execlib.MEMF_PUBLIC
    def close(self):
        self.fxio.freebuf(self.buffersize)
        self.fxio.closedev()
        self.fxio.exit()
        self.snip.amiga.sync()
        if self.dosbase:
            self.dosutil.inhibit(f"DF{self.unit}:", self.doslib.DOSFALSE)
            self.snip.execlib.CloseLibrary(self.dosbase)
        return
    def readfloppy(self):
        diskdump = bytearray()
        for track in range(0, 160):
            print(f'Reading Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True)
            self.fxio.settrack(track)
            ioerr = self.fxio.trackread()
            if ioerr:
                print(f"DISK IO ERROR. {hex(ioerr)}")
                raise BufferError()
            #recvbuffer verifies and retries itself, so a check here would only cost a second Amiga-side CRC pass.
            diskdump += self.fxio.recvbuffer()
        print("Done    ")
        self.fxio.motoroff()
        return bytes(diskdump)
    #Verify 0:None/1:CRCxfer/2:CRCread/3:BothPointless.
    def writefloppy(self, diskdump, verify):
        if len(diskdump) != self.tracksize*160:
            print("Data isn't a standard DD floppy ADF image.")
            raise ValueError()
        for track in range(0, 160):
            print(f'Writing   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True)
            startpos = track*self.tracksize
            endpos = startpos+self.tracksize
            trackdump = diskdump[startpos:endpos]
            self.fxio.settrack(track)
            self.fxio.sendbuffer(trackdump, verify=verify % 2)
            ioerr = self.fxio.trackformat()
            if ioerr:
                print(f"WRITE IO ERROR. {hex(ioerr)}")
                raise BufferError()
        if verify&2:
            for track in range(0, 160):
                print(f'Verifying Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True)
                startpos = track*self.tracksize
                endpos = startpos+self.tracksize
                trackdump = diskdump[startpos:endpos]
                self.fxio.settrack(track)
                ioerr = self.fxio.trackread()
                if ioerr:
                    print(f"VERIFY IO ERROR. {hex(ioerr)}")
                    raise BufferError()
                if self.fxio.callusr() != self.snip.keysum(trackdump):
                    print("VERIFY CRC ERROR.")
                    raise BufferError()
        print("Done     ")
        self.fxio.motoroff()
        return
    def _ioerrwords(self, ioerr):
        return {self.fxio.TDERR_WriteProt: " (write protected)", self.fxio.TDERR_DiskChanged: " (no disk in the drive)"}.get(ioerr, "")
    def _writepctrack(self, track, data, verify):
        self.fxio.settrack(track)
        #d6 is io_Length and the blast count both, so the length goes in before the transfer, not just before the DoIO.
        self.fxio.setlength(RAWTRACKBYTES)
        self.fxio.sendbuffer(ibmtrack(track // 2, track % 2, data), verify=verify % 2)
        if (ioerr := self.fxio.rawwrite()):
            raise BufferError(f"TD_RAWWRITE of track {track} failed with io_Error {ioerr}{self._ioerrwords(ioerr)}.")
    def _readpctrack(self, track, attempts=3):
        #Every sector the captures of this track decode, by number. A capture holds each sector whole somewhere, so a second attempt is for a marginal read at another rotational phase, not for a straddle.
        (cyl, head) = divmod(track, 2)
        self.fxio.settrack(track)
        self.fxio.setlength(self.buffersize)
        sectors = {}
        for attempt in range(attempts):
            #A failed TD_RAWREAD leaves the previous capture in the buffer.
            if (ioerr := self.fxio.rawread()):
                if ioerr == self.fxio.TDERR_DiskChanged:
                    raise BufferError(f"TD_RAWREAD of track {track} failed with io_Error {ioerr}{self._ioerrwords(ioerr)}.")
                continue
            sectors.update(ibmsectormap(self.fxio.recvbuffer(), cyl, head))
            if len(sectors) == IBMSECTORSPERTRACK:
                break
        return sectors
    def _pctrackmatches(self, track, data):
        sectors = self._readpctrack(track)
        return all(sectors.get(n + 1) == data[n * IBMSECTORSIZE:(n + 1) * IBMSECTORSIZE] for n in range(IBMSECTORSPERTRACK))
    def writepc(self, image, verify):
        #A 720K PC disk as IBM MFM through TD_RAWWRITE. Verify as writefloppy takes it: 1 CRCs each transfer, 2 reads every track back and decodes it against the image. Returns the tracks that still differed after a second write.
        if len(image) != IBMIMAGEBYTES:
            raise ValueError(f"{len(image)} bytes is not a 720K PC disk image ({IBMIMAGEBYTES}).")
        self.fxio.setflags(0)
        bad = []
        #trackdisk's own motor-off timer never fires while the machine is halted, so a failure would leave the drive spinning.
        try:
            for track in range(0, 160):
                print(f'Writing   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True)
                self._writepctrack(track, image[track*IBMTRACKBYTES:(track+1)*IBMTRACKBYTES], verify)
            if verify&2:
                for track in range(0, 160):
                    print(f'Verifying Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True)
                    data = image[track*IBMTRACKBYTES:(track+1)*IBMTRACKBYTES]
                    if self._pctrackmatches(track, data):
                        continue
                    #Once more before it is given up on: a marginal spot may take the second write.
                    self._writepctrack(track, data, verify)
                    if not self._pctrackmatches(track, data):
                        bad.append(track)
            print("Done     ")
        finally:
            self.fxio.motoroff()
        return bad
    def readpc(self):
        #Returns the image and every (track, sector) that never decoded, zero filled in the image so the rest keeps its place.
        self.fxio.setflags(0)
        image = bytearray()
        missing = []
        try:
            for track in range(0, 160):
                print(f'Reading   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True)
                sectors = self._readpctrack(track)
                for n in range(IBMSECTORSPERTRACK):
                    if (data := sectors.get(n + 1)) is None:
                        missing.append((track, n + 1))
                        data = bytes(IBMSECTORSIZE)
                    image += data
            print("Done    ")
        finally:
            self.fxio.motoroff()
        return (bytes(image), missing)
