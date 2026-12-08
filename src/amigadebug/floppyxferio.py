import sys
import struct
import time
from .debugger import DebuggerLinkError
from .doslibrary import DosLibrary
class FloppyXferIO(object):
    FX_NOP = 0x00
    FX_EXIT = 0xff
    FX_SETBUFFER = 0x01
    FX_SETLENGTH = 0x02
    FX_SETIOREQ = 0x03
    FX_SETTRACK = 0x04
    FX_SETUSR = 0x05
    FX_SETFLAGS = 0x06
    FX_SETUNIT = 0x07
    FX_PROTOCOL = 0x0f
    FX_ALLOCBUF = 0x10
    FX_FREEBUF = 0x11
    FX_OPENDEV = 0x12
    FX_CLOSEDEV = 0x13
    FX_STEPIN = 0x14
    FX_STEPOUT = 0x15
    FX_CLEARCHANGE = 0x16
    FX_GETDEV = 0x17
    FX_SETDEV = 0x18
    FX_SENDBUFFER = 0x20
    FX_RECVBUFFER = 0x21
    FX_CALLUSR = 0x25
    FX_TRACKREAD = 0x30
    FX_TRACKFORMAT = 0x31
    FX_TRACKSEEK = 0x32
    FX_RAWREAD = 0x33
    FX_RAWWRITE = 0x34
    FX_MOTOROFF = 0x40
    FX_DOSPACKET = 0x50
    FX_DELAY = 0x51
    #What the snippet answers for a zero dosbase, "NDOS" as a longword. Checked rather than returned, because it is TRUE and every caller tests the result for truth.
    FXDOS_NOBASE = 0x4e444f53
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
    #What a command at work gets before its answer has to have begun. Generous because a DoIO waits on a physical floppy, where trackdisk's own retries take seconds.
    IOTIMEOUT = 30.0
    #What FX_PROTOCOL must answer. The snippet object is gitignored package data, so a .S edited without a make is the likely mismatch, and an unknown command answers '!' rather than nothing.
    PROTOCOL = 1
    #settle()'s pace: a fifth of a second of running between askings, ten seconds at most.
    SETTLETICKS = 10
    SETTLETRIES = 50
    #Which stage of an open failed. Bit 16 marks a device error so it cannot be read as one of these.
    FXOPEN = {1: "no memory for the reply port", 2: "no signal bit free", 3: "no memory for the io request"}
    FXOPEN_DEVERR = 0x10000
    UNKNOWNCOMMAND = 0x21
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
        self.resting = ser.timeout
        #One timeout for the session, the silence that ends a blast: changing it reconfigures the port while the Amiga answers, and a byte lost there is read as a command rather than as data. Longer waits are polled.
        self.quiet = self.snip.QUIETWAIT
        self.amiga.callargs(addr=self.floppyxfer, d0=serper, wait=False)
        #What a command not seen through to its prompt may have left the snippet in: "work", it takes nothing more from the host (a blast, a DoIO, an answer on its way); "host", it may be waiting for a byte of a parameter or of a track. _begin settles either before it sends anything.
        (self.pending, self.sent) = ("work", time.monotonic())
        #The snippet is running and owns the wire, so anything raised from here has to hand the machine back before it propagates: otherwise the debugger is unreachable and even the caller's cleanup cannot run.
        try:
            ser.baudrate = self.snip.baudrate
            self.amiga._settimeout(self.quiet)
            self._send(b"\0")
            self.sync()
            self.protocol()
        except BaseException:
            self.exit()
            raise
        return
    def _send(self, data):
        #The debugger's bulk writer, which paces a network link at the line's rate: when it returns the data has left, a track included.
        self.amiga._writeall(data)
        self.sent = time.monotonic()
        return
    def _begin(self, command, pending="work"):
        if self.pending:
            self._recover(self.IOTIMEOUT)
        self.pending = pending
        self._send(struct.pack(">B", command))
        return
    def _heard(self, wanted, limit):
        #The first of wanted to come within limit seconds of the last byte sent, None where none does.
        return self.snip._answer(wanted, self.sent, limit)[0]
    def _listen(self, enough=b"", until=0):
        #Drops what arrives until the line has been quiet for self.quiet, and until `until` unless the last byte heard is one of enough. Answers that byte.
        (last, still) = (b"", time.monotonic())
        while time.monotonic() < still + self.quiet or (not (last and last in enough) and time.monotonic() < until):
            if (waiting := self.serial.in_waiting):
                (last, still) = (self.serial.read(waiting)[-1:] or last, time.monotonic())
            else:
                time.sleep(0.001)
        return last
    def _recover(self, limit):
        #A snippet cut off in a command leaves it by itself: a blast ends, a command at work answers, one waiting for the host gives up after its GAP and says T. Nothing is sent before that: a byte sent sooner could be taken for a parameter's or a track's.
        #Then one NUL: FX_NOP at the prompt, the lone character after a T. limit is how long the prompt may take, since a command still at work answers first.
        for attempt in range(self.snip.retries):
            self._listen(b"T?", self.sent + self.snip.GIVENUP if self.pending == "host" else 0)
            self._send(struct.pack(">B", self.FX_NOP))
            heard = self._heard(b"?T", limit)
            if heard == b"?":
                #A command that was at work has answered with a prompt of its own before this one.
                self._listen()
                self.pending = None
                return
            if heard is None:
                break
            self.pending = "work"
        raise DebuggerLinkError("floppyxfer does not come back to its prompt.")
    def _result(self, size, what):
        #A command at work says nothing until it is done, for longer than the port's timeout.
        while not self.serial.in_waiting:
            if time.monotonic() > self.sent + self.IOTIMEOUT:
                raise DebuggerLinkError(f"floppyxfer: nothing in {self.IOTIMEOUT:.0f}s where the {what} was due")
            time.sleep(0.001)
        return self.amiga._read(size, what, self.quiet, "floppyxfer")
    def sync(self):
        self.amiga._readuntil(b'?', "floppyxfer prompt", self.quiet, "floppyxfer")
        self.pending = None
        return
    def exit(self):
        try:
            if self.pending:
                self._recover(self.IOTIMEOUT)
            #cmdexit answers A before it restores SERPER, so the port's rate changes only once the byte has gone and been taken: an rfc2217 flush only reaches the network.
            #Unanswered, it is sent once more and nothing else is: a snippet whose A was lost takes whatever comes for its last character, and a NUL after it would be the debugger's.
            for attempt in range(2):
                self.pending = "work"
                self._send(struct.pack(">B", self.FX_EXIT))
                if self._heard(b"A", self.quiet):
                    break
        except DebuggerLinkError:
            pass
        finally:
            #cmdexit now waits for one more character at the debugger's rate. Where it never answered there is nothing better left to send.
            self.pending = None
            self.amiga._settimeout(self.resting)
            self.serial.baudrate = self.amiga.baudrate
            self.serial.write(b"F")
            self.serial.flush()
            self.amiga.endcall()
        return
    def nop(self):
        self._begin(self.FX_NOP)
        self.sync()
        return
    def sendlong(self, value):
        #recvlong prompts for each byte in turn, so this is a handshake rather than a blind write.
        for (prompt, byte) in zip((b'H', b'h', b'L', b'l'), struct.pack(">I", value)):
            self.amiga._readuntil(prompt, f"sendlong prompt {prompt.decode()}", self.quiet, "floppyxfer")
            self._send(bytes([byte]))
        return
    def _setlong(self, command, value):
        self._begin(command, "host")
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
        self._begin(self.FX_CALLUSR)
        result = struct.unpack(">I", self._result(4, "callusr result"))[0]
        self.sync()
        return result
    def sendbuffer(self, buf, verify=False):
        #The caller's choice here: writing a floppy and verifying it by reading it back afterwards deliberately skips this and saves the time.
        #The snippet waits GAP for each byte of the track and says T where one does not come; nothing is fed in a lost byte's place. _begin starts each attempt from the prompt.
        for attempt in range(self.snip.retries):
            try:
                self._begin(self.FX_RECVBUFFER, "host")
                if not self._heard(b"S", self.quiet):
                    raise DebuggerLinkError("floppyxfer: no S for the track, which was not sent")
                self._send(buf)
                end = self._heard(b"?T", self.snip.GIVENUP)
                if end == b"?":
                    self.pending = None
                    if not verify:
                        return
                    self.lastcrc = self.callusr()
                    if self.lastcrc == self.snip.keysum(buf):
                        return
                    problem = "CRC mismatch"
                elif end == b"T":
                    #It has given the track up and wants only the lone character now.
                    self.pending = "work"
                    problem = "floppyxfer waited for a byte of the track past its limit"
                else:
                    problem = "floppyxfer answered neither its prompt nor a T after the track"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"floppyxfer sendbuffer: {problem} (attempt {attempt + 1} of {self.snip.retries})", file=sys.stderr)
        raise BufferError(f"Track transfer to the Amiga failed {self.snip.retries} times.")
    def recvbuffer(self):
        #Always verified, unlike sendbuffer: a dump that skipped it could be quietly wrong, and the transfer retries without re-reading the disk.
        #A blast is continuous, so a silence in it is a byte lost; the snippet is at its prompt by then, and _begin finds it there.
        for attempt in range(self.snip.retries):
            try:
                self._begin(self.FX_SENDBUFFER)
                data = self.amiga._read(self.length, "track buffer", self.quiet, "floppyxfer")
                self.sync()
                self.lastcrc = self.callusr()
                if self.lastcrc == self.snip.keysum(data):
                    return data
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"floppyxfer recvbuffer: {problem} (attempt {attempt + 1} of {self.snip.retries})", file=sys.stderr)
        raise BufferError(f"Track transfer from the Amiga failed its CRC {self.snip.retries} times.")
    def _doio(self, command, what):
        self._begin(command)
        ioerr = struct.unpack(">B", self._result(1, f"{what} result"))[0]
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
    def setunit(self, unit):
        self._setlong(self.FX_SETUNIT, unit)
        return
    def dospacket(self, dosbase, name, action, arg):
        #DeviceProc, the reply port and the packet all happen inside the snippet, so this is one round trip where the host needed twenty-one library calls to hand-build the same packet over the 9600 command channel.
        #dosbase and the name are the host's because opening a library and placing a string both want the wire before the snippet takes it. Answers dp_Res1, zero if anything failed.
        self._begin(self.FX_DOSPACKET, "host")
        self.sendlong(dosbase)
        self.sendlong(name)
        self.sendlong(action)
        self.sendlong(arg & 0xffffffff)
        res1 = struct.unpack(">I", self._result(4, "dospacket result"))[0]
        self.sync()
        if res1 == self.FXDOS_NOBASE:
            raise ValueError(f"dospacket was handed a zero dosbase and answered NDOS ({res1:#x}); the snippet declined rather than jumping through it.")
        return res1
    def delay(self, dosbase, ticks):
        #dos.library's Delay() run by the snippet: at a park the machine runs only inside a call that waits.
        self._begin(self.FX_DELAY, "host")
        self.sendlong(dosbase)
        self.sendlong(ticks)
        self._result(1, "delay end")
        self.sync()
        return
    def settle(self, dosbase, name, info):
        #Returns once the handler has a disk to speak of: 1.3's answers an Inhibit's lifting first and reads the disk after, saying BUSY meanwhile (MEASURED in fs-uae: about 1.5s of running), and a verb or DOS call that comes sooner finds the old disk or none.
        #info is a longword-aligned buffer the snippet owns, the track buffer, through which ACTION_DISK_INFO's answer is read back.
        length = self.length
        self.setlength(DosLibrary.id_sizeof)
        try:
            for attempt in range(self.SETTLETRIES):
                if not self.dospacket(dosbase, name, DosLibrary.ACTION_DISK_INFO, info >> 2) or struct.unpack_from(">I", self.recvbuffer(), DosLibrary.id_DiskType)[0] != DosLibrary.ID_BUSY:
                    break
                self.delay(dosbase, self.SETTLETICKS)
        finally:
            self.setlength(length)
        return
    def release(self, dosbase, name, info=None):
        #Lifts an Inhibit and, given the track buffer, settles; the flush last, as it is what lets a handler that has its disk stop the motor.
        self.dospacket(dosbase, name, DosLibrary.ACTION_INHIBIT, DosLibrary.DOSFALSE)
        if info:
            self.settle(dosbase, name, info)
        self.dospacket(dosbase, name, DosLibrary.ACTION_FLUSH, 0)
        return
    def allocbuf(self, size, flags):
        #The flags are the caller's because a raw read is DMAd straight into this and needs chip, where a decoded track does not. Answers the address, or zero.
        self._begin(self.FX_ALLOCBUF, "host")
        self.sendlong(size)
        self.sendlong(flags)
        addr = struct.unpack(">I", self._result(4, "allocbuf result"))[0]
        self.sync()
        return addr
    def freebuf(self, size):
        self._setlong(self.FX_FREEBUF, size)
        return
    def opendev(self):
        self._begin(self.FX_OPENDEV)
        err = struct.unpack(">I", self._result(4, "opendev result"))[0]
        self.sync()
        return err
    def openerror(self, err, unit):
        if err & self.FXOPEN_DEVERR:
            return f"OpenDevice trackdisk.device unit {unit} failed inside the snippet with io_Error {err & 0xFF}"
        return f"the snippet could not open trackdisk.device unit {unit}: {self.FXOPEN.get(err, err)}"
    def closedev(self):
        self._acked(self.FX_CLOSEDEV, "closedev")
        return
    def getdev(self):
        #Both halves, because closedev frees the port from whatever setdev last put there.
        self._begin(self.FX_GETDEV)
        (ioreq, port) = struct.unpack(">II", self._result(8, "getdev result"))
        self.sync()
        return (ioreq, port)
    def setdev(self, ioreq, port):
        self._begin(self.FX_SETDEV, "host")
        self.sendlong(ioreq)
        self.sendlong(port)
        self.sync()
        return
    def protocol(self):
        #A command that answers nothing cannot be told from one the snippet does not know, since sync() reads past the '!' looking for the prompt. This one answers, so it settles the question for every command at once.
        answer = self._doio(self.FX_PROTOCOL, "protocol")
        if answer == self.UNKNOWNCOMMAND:
            raise DebuggerLinkError("floppyxfer does not know FX_PROTOCOL, so the resident object predates it: run make -C src/amigadebug/asm")
        if answer != self.PROTOCOL:
            raise DebuggerLinkError(f"floppyxfer answers protocol {answer}, not {self.PROTOCOL}: the object and this file disagree, so run make -C src/amigadebug/asm")
        return answer
    def _acked(self, command, what):
        #These cannot fail, so the byte says the command was recognised: without it a stale object steps nowhere and the visit reads the wrong cylinder without a word.
        if (answer := self._doio(command, what)):
            raise DebuggerLinkError(f"floppyxfer answered {answer} to {what}, which should acknowledge with zero")
        return
    def stepin(self):
        self._acked(self.FX_STEPIN, "stepin")
        return
    def stepout(self):
        self._acked(self.FX_STEPOUT, "stepout")
        return
    def clearchange(self):
        self._acked(self.FX_CLEARCHANGE, "clearchange")
        return
    def setflags(self, flags):
        #io_Flags for the raw operations only; the others write a literal zero. IOTDB_WORDSYNC is what a raw read wants.
        self._setlong(self.FX_SETFLAGS, flags)
        return
    def rawread(self):
        #io_Offset is the track number itself for a raw operation, not a byte offset, so settrack sets it directly.
        return self._doio(self.FX_RAWREAD, "rawread")
    def rawwrite(self):
        return self._doio(self.FX_RAWWRITE, "rawwrite")
