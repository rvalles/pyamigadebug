import struct
import time
from .debugger import DebuggerLinkError
class FloppyXferIO(object):
    FX_NOP = 0x00
    FX_EXIT = 0xff
    FX_SETBUFFER = 0x01
    FX_SETLENGTH = 0x02
    FX_SETIOREQ = 0x03
    FX_SETTRACK = 0x04
    FX_SETUSR = 0x05
    FX_SETFLAGS = 0x06
    FX_SENDBUFFER = 0x20
    FX_RECVBUFFER = 0x21
    FX_CALLUSR = 0x25
    FX_TRACKREAD = 0x30
    FX_TRACKFORMAT = 0x31
    FX_TRACKSEEK = 0x32
    FX_RAWREAD = 0x33
    FX_RAWWRITE = 0x34
    FX_MOTOROFF = 0x40
    TDERR_NotSpecified = 20
    TDERR_NoSecHdr = 21
    TDERR_BadSecPreamble = 22
    TDERR_BadSecID = 23
    TDERR_BadHdrSum = 24
    TDERR_BadSecSum = 25
    TDERR_TooFewSecs = 26
    TDERR_BadSecHdr = 27
    TDERR_WriteProt = 28
    TDERR_DiskChanged = 29
    TDERR_SeekError = 30
    TDERR_NoMem = 31
    TDERR_BadUnitNum = 32
    TDERR_BadDriveType = 33
    TDERR_DriveInUse = 34
    TDERR_PostReset = 35
    #Generous because a DoIO waits on a physical floppy, where trackdisk's own retries take seconds.
    #One value for the whole session: changing it reconfigures the port while the Amiga is answering, and a byte lost there is read as a command rather than as data.
    IOTIMEOUT = 30.0
    #Long enough for a byte written at the snippet's rate to have left the server before the port is reconfigured. An rfc2217 flush only reaches the network, and a rate change is a negotiated round trip, so the scale here is the link's latency rather than the byte's own 20us.
    EXITSETTLE = 0.25
    def __init__(self, snip):
        self.snip = snip
        self.floppyxfer = self.snip.getaddrasm("floppyxfer.o")
        if not self.floppyxfer:
            raise BufferError()
        self.serial = self.snip.serial
        self.amiga = self.snip.amiga
        self.length = 0
        self.lastcrc = None
        ser = self.serial
        serper = self.snip.serper | (self.amiga.serper << 16)
        self.amiga.callargs(addr=self.floppyxfer, d0=serper, wait=False)
        ser.baudrate = self.snip.baudrate
        #Bound the session up front rather than per call, since cmdsendbuffer starts blasting the instant its command byte lands.
        self.resting = ser.timeout
        self.amiga._settimeout(self.IOTIMEOUT)
        ser.write(b"\0")
        ser.flush()
        self.sync()
        return
    def sync(self):
        self.amiga._readuntil(b'?', "floppyxfer prompt", self.IOTIMEOUT, "floppyxfer")
        return
    def resync(self):
        #A NUL is FX_NOP as a command and harmless as data, so a bufferful both satisfies a store loop still counting down and walks the main loop back to its prompt.
        #Drain what that produced, then one more NUL answers with exactly one prompt.
        for attempt in range(self.snip.retries):
            self.serial.write(bytes(max(self.length, 1)))
            self.serial.flush()
            self.amiga._drain(0.1)
            self.serial.write(struct.pack(">B", self.FX_NOP))
            self.serial.flush()
            try:
                self.sync()
                return
            except DebuggerLinkError:
                continue
        raise DebuggerLinkError(f"floppyxfer did not answer its prompt in {self.snip.retries} tries.")
    def exit(self):
        try:
            self.serial.write(struct.pack(">B", self.FX_EXIT))
            self.serial.flush()
            #Nothing may touch port settings until this byte has actually gone: measured 2026-08-25, without the wait the snippet never sees FX_EXIT, stays at its prompt at the fast rate, and endcall waits for a return that never comes. Three runs of three hung, and three of three were clean with it.
            time.sleep(self.EXITSETTLE)
        finally:
            #cmdexit restores SERPER and waits for one more character, so this ends it either way.
            self.amiga._settimeout(self.resting)
            self.serial.baudrate = self.amiga.baudrate
            self.serial.write(b"F")
            self.serial.flush()
            self.amiga.endcall()
        return
    def nop(self):
        self.serial.write(struct.pack(">B", self.FX_NOP))
        self.serial.flush()
        self.sync()
        return
    def sendlong(self, value):
        #recvlong prompts for each byte in turn, so this is a handshake rather than a blind write.
        for (prompt, byte) in zip((b'H', b'h', b'L', b'l'), struct.pack(">I", value)):
            self.amiga._readuntil(prompt, f"sendlong prompt {prompt.decode()}", self.IOTIMEOUT, "floppyxfer")
            self.serial.write(bytes([byte]))
            self.serial.flush()
        return
    def _setlong(self, command, value):
        self.serial.write(struct.pack(">B", command))
        self.serial.flush()
        self.sendlong(value)
        self.sync()
        return
    def setbuffer(self, bufaddr):
        self._setlong(self.FX_SETBUFFER, bufaddr)
        return
    def setlength(self, length):
        self._setlong(self.FX_SETLENGTH, length)
        self.length = length
        return
    def setioreq(self, ioreq):
        self._setlong(self.FX_SETIOREQ, ioreq)
        return
    def setusr(self, usr):
        self._setlong(self.FX_SETUSR, usr)
        return
    def settrack(self, track):
        self._setlong(self.FX_SETTRACK, track)
        return
    def callusr(self):
        self.serial.write(struct.pack(">B", self.FX_CALLUSR))
        self.serial.flush()
        result = struct.unpack(">I", self.amiga._read(4, "callusr result", self.IOTIMEOUT, "floppyxfer"))[0]
        self.sync()
        return result
    def sendbuffer(self, buf, verify=False):
        #The caller's choice here: writing a floppy and verifying it by reading it back afterwards deliberately skips this and saves the time.
        for attempt in range(self.snip.retries):
            try:
                self.serial.write(struct.pack(">B", self.FX_RECVBUFFER))
                self.serial.flush()
                self.amiga._readuntil(b'S', "recvbuffer ready", self.IOTIMEOUT, "floppyxfer")
                self.serial.write(buf)
                self.serial.flush()
                self.sync()
                if not verify:
                    return
                self.lastcrc = self.callusr()
                if self.lastcrc == self.snip.keysum(buf):
                    return
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
                self.resync()
            print(f"floppyxfer sendbuffer: {problem} (attempt {attempt + 1} of {self.snip.retries})")
        raise BufferError(f"Track transfer to the Amiga failed {self.snip.retries} times.")
    def recvbuffer(self):
        #Always verified, unlike sendbuffer: a dump that skipped it could be quietly wrong, and the transfer retries without re-reading the disk.
        for attempt in range(self.snip.retries):
            try:
                self.serial.write(struct.pack(">B", self.FX_SENDBUFFER))
                self.serial.flush()
                data = self.amiga._read(self.length, "track buffer", self.IOTIMEOUT, "floppyxfer")
                self.sync()
                self.lastcrc = self.callusr()
                if self.lastcrc == self.snip.keysum(data):
                    return data
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
                self.resync()
            print(f"floppyxfer recvbuffer: {problem} (attempt {attempt + 1} of {self.snip.retries})")
        raise BufferError(f"Track transfer from the Amiga failed its CRC {self.snip.retries} times.")
    def _doio(self, command, what):
        self.serial.write(struct.pack(">B", command))
        self.serial.flush()
        ioerr = struct.unpack(">B", self.amiga._read(1, f"{what} result", self.IOTIMEOUT, "floppyxfer"))[0]
        self.sync()
        return ioerr
    def trackread(self):
        return self._doio(self.FX_TRACKREAD, "trackread")
    def trackformat(self):
        return self._doio(self.FX_TRACKFORMAT, "trackformat")
    def motoroff(self):
        return self._doio(self.FX_MOTOROFF, "motoroff")
    def seek(self):
        return self._doio(self.FX_TRACKSEEK, "seek")
    def setflags(self, flags):
        #io_Flags for the raw operations only; the others write a literal zero. IOTDB_WORDSYNC is what a raw read wants.
        self._setlong(self.FX_SETFLAGS, flags)
        return
    def rawread(self):
        #io_Offset is the track number itself for a raw operation, not a byte offset, so settrack sets it directly.
        return self._doio(self.FX_RAWREAD, "rawread")
    def rawwrite(self):
        return self._doio(self.FX_RAWWRITE, "rawwrite")
