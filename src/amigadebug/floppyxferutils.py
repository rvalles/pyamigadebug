import contextlib
import sys
from .doslibrary import DosLibrary
from .floppyxferio import FloppyXferIO
from .floppyutils import IBMIMAGEBYTES, IBMSECTORSIZE, IBMSECTORSPERTRACK, IBMTRACKBYTES, RAWTRACKBYTES, ibmidoffset, ibmsectormap, ibmtrack, rawerror, rawlimit, readbackadvice
from .trackdiskdevice import TrackdiskDevice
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
        #Opening dos.library and placing the device name are host work and have to precede the snippet, which owns the wire from the moment it runs. The packets themselves do not, and that is where the time went.
        (self.dosbase, self.dosname) = self._opendos()
        #Nothing past here has an owner until __init__ returns, and _unwind gives back only what was reached.
        self.fxio = None
        self.opened = False
        self.inhibited = False
        self.trackbuffer = None
        self.settles = False
        self.limit = contextlib.ExitStack()
        try:
            #Before floppyxfer owns the wire, as AllocAbs is a library call, and before the unit or the buffer can be allocated over $8000.
            if raw:
                self.limit.enter_context(rawlimit(snip.amiga, snip.execlib))
            self.fxio = FloppyXferIO(snip) #from here, floppyxfer is running exclusively.
            self.trackbuffer = self.fxio.allocbuf(self.buffersize, self._bufferflags())
            if not self.trackbuffer:
                raise BufferError(f"no {self.buffersize} bytes of memory for the track buffer")
            self.fxio.setlength(self.tracksize)
            self.fxio.setusr(self.snip.amigacrc)
            self.settles = True
            #The drive before DOS hears of it: a unit with no drive is refused by trackdisk, not looked for by DOS.
            self.fxio.setunit(unit)
            if (err := self.fxio.opendev()):
                raise OSError(self.fxio.openerror(err, unit))
            self.opened = True
            #Settled before the Inhibit too: a handler still reading a disk something else gave back would keep the old disk's books.
            if self.dosbase:
                self.fxio.settle(self.dosbase, self.dosname, self.trackbuffer)
                #A filesystem refuses an Inhibit while writes wait in its buffers, so it is told to write them first; 1.3's answers a flush FALSE and does it all the same.
                self.fxio.dospacket(self.dosbase, self.dosname, self.doslib.ACTION_FLUSH, 0)
                if not self._inhibit(self.doslib.DOSTRUE):
                    raise OSError(f"DF{unit}:'s filesystem would not be inhibited, so it may still be using the disk: nothing was read or written")
                self.inhibited = True
        except BaseException:
            self._unwind()
            raise
        return
    def _unwind(self):
        #What close() gives back, minus whatever construction never reached. A failed opendev has already given back everything it took.
        if self.opened:
            self.fxio.closedev()
        #The handler is asked through the track buffer only where construction got as far as the CRC routine that reads it back.
        if self.inhibited:
            self.fxio.release(self.dosbase, self.dosname, self.trackbuffer if self.settles else None)
        if self.trackbuffer:
            self.fxio.freebuf(self.buffersize)
        if self.fxio is not None:
            self.fxio.exit()
            self.snip.amiga.sync()
        if self.dosbase:
            #Put back what was there rather than cleared: the field belongs to whatever process the session borrowed.
            self.snip.amiga.poke32(self.process + DosLibrary.pr_WindowPtr, self.windowptr)
            self.snip.execlib.CloseLibrary(self.dosbase)
        self.limit.close()
        return
    def _opendos(self):
        #Both halves want the wire before floppyxfer takes it: a library to open, and a string to place where the snippet can reach it.
        if not self.snip.execlib.is_process():
            print("DOSInhibit skipped, as ThisTask is not a Process.", file=sys.stderr)
            return (None, 0)
        dosbase = self.snip.execlib.OldOpenLibrary(self.snip.getaddrstr("dos.library"))
        if not dosbase:
            print("DOSInhibit skipped, as dos.library could not be opened.", file=sys.stderr)
            return (None, 0)
        self.doslib = DosLibrary(debugger=self.snip.amiga, base=dosbase, execlib=self.snip.execlib)
        #The snippet's packets go through DeviceProc, and a name DOS cannot find is asked for in a requester nobody at a park can answer; -1 makes it answer the error instead.
        self.process = self.snip.amiga.peek32(self.snip.execlib.base + self.snip.execlib.CurTask)
        self.windowptr = self.snip.amiga.peek32(self.process + DosLibrary.pr_WindowPtr)
        self.snip.amiga.poke32(self.process + DosLibrary.pr_WindowPtr, 0xFFFFFFFF)
        return (dosbase, self.snip.getaddrstr(f"DF{self.unit}:"))
    def _inhibit(self, flag):
        #Raw track writes bypass DOS, which otherwise keeps stale cached blocks and asks to validate a disk it never saw change.
        #Through the snippet rather than as host library calls: MEASURED at 40s per inhibit on 1.3, where the pre-v36 arm hand-builds the packet over twenty-one calls on the 9600 command channel.
        return bool(self.fxio.dospacket(self.dosbase, self.dosname, self.doslib.ACTION_INHIBIT, flag))
    def _bufferflags(self):
        #Only trackdisk's own decoded reads land here, so chip is needed only where every buffer must be -- unless the raw commands DMA it, which is chip on every exec.
        if self.raw:
            return self.snip.execlib.MEMF_CHIP|self.snip.execlib.MEMF_PUBLIC|self.snip.execlib.MEMF_CLEAR
        if self.snip.execlib.version >= 36:
            return self.snip.execlib.MEMF_PUBLIC
        return self.snip.execlib.MEMF_CHIP|self.snip.execlib.MEMF_PUBLIC
    def close(self):
        self.fxio.closedev()
        #Before the buffer goes: the handler's answer about its disk is read back through it.
        if self.inhibited:
            self.fxio.release(self.dosbase, self.dosname, self.trackbuffer)
        self.fxio.freebuf(self.buffersize)
        self.fxio.exit()
        self.snip.amiga.sync()
        if self.dosbase:
            self.snip.amiga.poke32(self.process + DosLibrary.pr_WindowPtr, self.windowptr)
            self.snip.execlib.CloseLibrary(self.dosbase)
        self.limit.close()
        return
    def readfloppy(self):
        diskdump = bytearray()
        #trackdisk's own motor-off timer never fires while the machine is halted, so a failure would leave the drive spinning.
        try:
            for track in range(0, 160):
                print(f'Reading Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                self.fxio.settrack(track)
                ioerr = self.fxio.trackread()
                if ioerr:
                    print(f"DISK IO ERROR. {hex(ioerr)}", file=sys.stderr)
                    raise BufferError()
                #recvbuffer verifies and retries itself, so a check here would only cost a second Amiga-side CRC pass.
                diskdump += self.fxio.recvbuffer()
            print("Done    ", file=sys.stderr)
        finally:
            self.fxio.motoroff()
        return bytes(diskdump)
    #Verify 0:None, every track as it lies/1:CRCxfer/2:CRCread once the whole disk is written, which sees that it held the data/3:Both.
    def writefloppy(self, diskdump, verify):
        if len(diskdump) != self.tracksize*160:
            print("Data isn't a standard DD floppy ADF image.", file=sys.stderr)
            raise ValueError()
        #trackdisk's own motor-off timer never fires while the machine is halted, so a failure would leave the drive spinning.
        try:
            for track in range(0, 160):
                print(f'Writing   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                startpos = track*self.tracksize
                endpos = startpos+self.tracksize
                trackdump = diskdump[startpos:endpos]
                self.fxio.settrack(track)
                self.fxio.sendbuffer(trackdump, verify=verify % 2, pack=verify > 0)
                ioerr = self.fxio.trackformat()
                if ioerr:
                    print(f"WRITE IO ERROR. {hex(ioerr)}", file=sys.stderr)
                    raise BufferError()
            if verify&2:
                for track in range(0, 160):
                    print(f'Verifying Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                    startpos = track*self.tracksize
                    endpos = startpos+self.tracksize
                    trackdump = diskdump[startpos:endpos]
                    self.fxio.settrack(track)
                    ioerr = self.fxio.trackread()
                    if ioerr:
                        print(f"VERIFY IO ERROR. {hex(ioerr)}", file=sys.stderr)
                        raise BufferError()
                    if self.fxio.callusr() != self.snip.keysum(trackdump):
                        print(f"VERIFY CRC ERROR on track {track}. {readbackadvice(verify & 1)}", file=sys.stderr)
                        raise BufferError()
            print("Done     ", file=sys.stderr)
        finally:
            self.fxio.motoroff()
        return
    def _ioerrwords(self, ioerr):
        return {self.fxio.TDERR_WriteProt: " (write protected)", self.fxio.TDERR_DiskChanged: " (no disk in the drive)"}.get(ioerr, "") or rawerror(ioerr, self.snip.execlib.version)
    def _writepctrack(self, track, data, verify):
        self.fxio.settrack(track)
        #d6 is io_Length and the blast count both, so the length goes in before the transfer, not just before the DoIO.
        self.fxio.setlength(RAWTRACKBYTES)
        self.fxio.sendbuffer(ibmtrack(track // 2, track % 2, data), verify=verify % 2, pack=verify > 0)
        if (ioerr := self.fxio.rawwrite()):
            raise BufferError(f"TD_RAWWRITE of track {track} failed with io_Error {ioerr}{self._ioerrwords(ioerr)}.")
    def _readpctrack(self, track, attempts=3):
        #Every sector the captures of this track decode, by number, and where the first ID address mark sat, which with IOTDF_INDEXSYNC is measured from the index pulse.
        #A capture holds each sector whole somewhere, so a second attempt is for a marginal read, not for a straddle.
        (cyl, head) = divmod(track, 2)
        self.fxio.settrack(track)
        self.fxio.setlength(self.buffersize)
        sectors = {}
        firstid = None
        for attempt in range(attempts):
            #A failed TD_RAWREAD leaves the previous capture in the buffer.
            if (ioerr := self.fxio.rawread()):
                if ioerr == self.fxio.TDERR_DiskChanged:
                    raise BufferError(f"TD_RAWREAD of track {track} failed with io_Error {ioerr}{self._ioerrwords(ioerr)}.")
                continue
            capture = self.fxio.recvbuffer()
            sectors.update(ibmsectormap(capture, cyl, head))
            if (at := ibmidoffset(capture)) is not None:
                firstid = at
            if len(sectors) == IBMSECTORSPERTRACK:
                break
        return (sectors, firstid)
    def _pctrackmatches(self, track, data):
        (sectors, firstid) = self._readpctrack(track)
        return (all(sectors.get(n + 1) == data[n * IBMSECTORSIZE:(n + 1) * IBMSECTORSIZE] for n in range(IBMSECTORSPERTRACK)), firstid)
    def _reportalignment(self, aligns):
        #Where the first ID mark fell in each capture. The reads are index synced, so this is each track's position relative to the index pulse: one value repeated across the disk means the writes landed aligned, a spread of a revolution means they did not.
        if not aligns:
            return
        print(f"first ID mark {min(aligns):.0f} to {max(aligns):.0f} decoded bytes into the capture over {len(aligns)} track(s)", file=sys.stderr)
    def writepc(self, image, verify):
        #A 720K PC disk as IBM MFM through TD_RAWWRITE. Verify as writefloppy takes it: 1 CRCs each transfer, 2 reads every track back and decodes it against the image. Returns the tracks that still differed after a second write.
        if len(image) != IBMIMAGEBYTES:
            raise ValueError(f"{len(image)} bytes is not a 720K PC disk image ({IBMIMAGEBYTES}).")
        #The write must start at the index pulse, or the track lands at whatever rotational phase the command fired at and whichever sector straddles the index is unreadable to anything that captures one revolution from it, which is what a PC does. MEASURED: without this, 130 of 160 tracks carried such a sector.
        self.fxio.setflags(TrackdiskDevice.IOTDF_INDEXSYNC)
        bad = []
        aligns = []
        #trackdisk's own motor-off timer never fires while the machine is halted, so a failure would leave the drive spinning.
        try:
            for track in range(0, 160):
                print(f'Writing   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                self._writepctrack(track, image[track*IBMTRACKBYTES:(track+1)*IBMTRACKBYTES], verify)
            if verify&2:
                for track in range(0, 160):
                    print(f'Verifying Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                    data = image[track*IBMTRACKBYTES:(track+1)*IBMTRACKBYTES]
                    (ok, firstid) = self._pctrackmatches(track, data)
                    if firstid is not None:
                        aligns.append(firstid / 16)
                    if ok:
                        continue
                    #Once more before it is given up on: a marginal spot may take the second write.
                    self._writepctrack(track, data, verify)
                    (ok, firstid) = self._pctrackmatches(track, data)
                    if not ok:
                        bad.append(track)
            print("Done     ", file=sys.stderr)
            self._reportalignment(aligns)
        finally:
            self.fxio.motoroff()
        return bad
    def readpc(self):
        #Returns the image and every (track, sector) that never decoded, zero filled in the image so the rest keeps its place.
        self.fxio.setflags(TrackdiskDevice.IOTDF_INDEXSYNC)
        image = bytearray()
        missing = []
        aligns = []
        try:
            for track in range(0, 160):
                print(f'Reading   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                (sectors, firstid) = self._readpctrack(track)
                if firstid is not None:
                    aligns.append(firstid / 16)
                for n in range(IBMSECTORSPERTRACK):
                    if (data := sectors.get(n + 1)) is None:
                        missing.append((track, n + 1))
                        data = bytes(IBMSECTORSIZE)
                    image += data
            print("Done    ", file=sys.stderr)
            self._reportalignment(aligns)
        finally:
            self.fxio.motoroff()
        return (bytes(image), missing)
