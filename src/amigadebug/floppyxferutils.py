from .doslibrary import DosLibrary
from .dosutils import DosUtils
from .floppyxferio import FloppyXferIO
class FloppyXferUtils(object):
    tracksize = 512*11
    def __init__(self, snip, unit=0, buffersize=None):
        self.snip = snip
        self.unit = unit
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
        #Only trackdisk's own decoded reads land here, so chip is needed only where every buffer must be.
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
