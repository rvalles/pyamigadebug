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
        self.trackbuffer = self._getbuffer(self.buffersize)
        print(f"Trackbuffer: {hex(self.trackbuffer)}")
        (self.ioreq, self.msgport) = self._getioreq(unit)
        if not self.ioreq:
            self.snip.execlib.FreeMem(self.trackbuffer, self.buffersize)
            raise OSError(f"could not open trackdisk.device unit {unit}")
        #Nothing acquired past here has an owner until __init__ returns.
        self.dosbase = None
        try:
            self.dosbase = self._inhibit()
            self.fxio = FloppyXferIO(snip) #from here, floppyxfer is running exclusively.
            self.fxio.setbuffer(self.trackbuffer)
            self.fxio.setlength(self.tracksize)
            self.fxio.setioreq(self.ioreq)
            self.fxio.setusr(self.snip.amigacrc)
        except BaseException:
            self._unwind()
            raise
        return
    def _unwind(self):
        #What close() gives back, minus the snippet, which either never started or left on its own.
        self.snip.execlib.CloseDevice(self.ioreq)
        self.snip.execlib.deleteiorequest(self.ioreq)
        self.snip.execlib.deletemsgport(self.msgport)
        if self.dosbase:
            self.dosutil.inhibit(f"DF{self.unit}:", self.doslib.DOSFALSE)
            self.snip.execlib.CloseLibrary(self.dosbase)
        self.snip.execlib.FreeMem(self.trackbuffer, self.buffersize)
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
    def _getbuffer(self, size):
        if self.snip.execlib.version >= 36:
            bufaddr = self.snip.execlib.AllocMem(size, self.snip.execlib.MEMF_PUBLIC)
        else:
            bufaddr = self.snip.execlib.AllocMem(size, self.snip.execlib.MEMF_CHIP|self.snip.execlib.MEMF_PUBLIC)
        return bufaddr
    def _getioreq(self, unit):
        msgport = self.snip.execlib.createmsgport()
        print(f"msgport: {hex(msgport)}")
        ioaddr = self.snip.execlib.createiorequest(msgport)
        print(f"ioreq: {hex(ioaddr)}")
        devname = self.snip.getaddrstr("trackdisk.device")
        err = self.snip.execlib.OpenDevice(devname, unit, ioaddr, 0)
        if err:
            print(f"OpenDevice err: {hex(err)}")
            self.snip.execlib.deleteiorequest(ioaddr)
            self.snip.execlib.deletemsgport(msgport)
            return (None, None)
        return (ioaddr, msgport)
    def close(self):
        self.fxio.exit()
        self.snip.amiga.sync()
        self.snip.execlib.CloseDevice(self.ioreq)
        print(f"ioreq: {hex(self.ioreq)}")
        self.snip.execlib.deleteiorequest(self.ioreq)
        print("ioreq deleted")
        self.snip.execlib.deletemsgport(self.msgport)
        print("msgport deleted")
        if self.dosbase:
            self.dosutil.inhibit(f"DF{self.unit}:", self.doslib.DOSFALSE)
            self.snip.execlib.CloseLibrary(self.dosbase)
        self.snip.execlib.FreeMem(self.trackbuffer, self.buffersize)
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
