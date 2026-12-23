import sys
import struct
import time
import zlib
from . import blockpack
from .callproxy import crctable
from .debugger import DebuggerLinkError
from .doslibrary import DosLibrary
from .resources import asmdata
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
    #And a second between askings while the volume validates, for as long as it does.
    VALIDTICKS = 50
    #Which stage of an open failed. Bit 16 marks a device error so it cannot be read as one of these.
    FXOPEN = {1: "no memory for the reply port", 2: "no signal bit free", 3: "no memory for the io request"}
    FXOPEN_DEVERR = 0x10000
    UNKNOWNCOMMAND = 0x21
    #fxsend.o's second entry, which packs.
    FXSEND_PACKED = 4
    #fxrecv.o's entries by the way each unpacks, in the order of its slots.
    FXRECV = {"lz4": 0, "deflate": 4}
    def __init__(self, snip):
        self.snip = snip
        self.floppyxfer = self.snip.getaddrasm("floppyxfer.o")
        if not self.floppyxfer:
            raise BufferError()
        self.serial = self.snip.serial
        self.amiga = self.snip.amiga
        self.length = 0
        self.lastcrc = None
        #Placed while the debugger still has the wire. usr is the caller's routine and current what floppyxfer has: recvbuffer() puts an entry of fxsend.o there, sendbuffer() one of fxrecv.o, and callusr() the caller's back.
        #Only where the call proxy runs: through it the two and what they call are placed in under a second, by a debugger's own calls in minutes, so without it every buffer goes as it did before them.
        (self.fxsend, self.fxrecv, self.readways, self.writeways) = (None, {}, None, {})
        #What they need besides, for floppyxfer to free as it goes: a call then is the debugger's own, seconds long.
        self.owed = []
        if getattr(self.amiga, "live", False):
            #fxrecv.o twice, checked and not, since each buffer's verify picks one and nothing can be placed once floppyxfer has the wire.
            (self.fxsend, self.fxrecv) = (self._fxsend(), {checked: self._fxrecv(checked) for checked in (False, True)})
            self.owed = self.snip.disown()
        (self.usr, self.current, self.switch, self.empty) = (None, None, 0.0, False)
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
    def _giveback(self):
        (owed, self.owed) = (self.owed, [])
        try:
            for (addr, size) in owed:
                self.setbuffer(addr)
                self.freebuf(size)
        except DebuggerLinkError:
            #What is left stays taken until a reboot.
            self._recover(self.IOTIMEOUT)
        return
    def exit(self):
        try:
            if self.pending:
                self._recover(self.IOTIMEOUT)
            self._giveback()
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
        began = time.monotonic()
        self._begin(command, "host")
        self.sendlong(value)
        self.sync()
        #What five exchanges take, which is what pointing floppyxfer at another routine costs.
        self.switch = time.monotonic() - began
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
        self.usr = usr
        self._usr(usr)
        return
    def _usr(self, usr):
        if self.current != usr:
            #Unknown until the prompt: a set cut short may or may not have taken.
            self.current = None
            self._setlong(self.FX_SETUSR, usr)
            self.current = usr
        return
    def _fxsend(self):
        #fxsend.o with its slots filled: blockpack.o, the cruncher, its slots and step, room for a chunk's stream and the chunk's size, the CRC routine and the first of its tables.
        #With no memory for the packer the first six are 0, which makes both entries send every buffer as it lies; there is then nothing to choose.
        snip = self.snip
        try:
            pack = (snip.getaddrasm("blockpack.o"), snip._build("lz4pack"), snip.getbuffer("lz4pack", 16384, True), snip.packstep, snip.getbuffer("blockstream", blockpack.packedsize(snip.CHUNK), True), snip.CHUNK)
        except BufferError:
            pack = None
        self.readways = snip.readchoosers(("lz4", "raw"), snip.baudrate) if pack else None
        return snip.getaddr(asmdata("fxsend.o")[:-32] + struct.pack(">8I", *(pack or (0,) * 6), snip.amigacrc, snip.amigacrc + crctable(snip.crcname)), passing=True)
    def _fxrecv(self, checked):
        #fxrecv.o with its slots filled: for each entry an unpacker and the memory for its a3; room for a stream and how much; the CRC routine and the first of its tables.
        #Checked, the CRC routine checks each stream before the unpackers that trust it take it; unchecked, there is none and the unpackers are the ones no stream can lead astray, for a caller whose check comes after the transfer.
        #None with no memory for them: every buffer then goes as it lies.
        #The ways start from "raw", which gives the line's pace: a stream is tried once its bytes alone would cross sooner than the buffer's.
        snip = self.snip
        self.writeways[checked] = blockpack.Chooser(tuple(self.FXRECV) + ("raw",), lean="raw")
        try:
            unpackers = [snip._unpacker(way, checked) for way in self.FXRECV]
            room = snip.getbuffer("blockstream", blockpack.packedsize(snip.CHUNK), True)
            return snip.getaddr(asmdata("fxrecv.o")[:-32] + struct.pack(">8I", *(each for pair in unpackers for each in pair), room, blockpack.packedsize(snip.CHUNK), snip.amigacrc if checked else 0, snip.amigacrc + crctable(snip.crcname)), passing=True)
        except BufferError:
            return None
    def settrack(self, track):
        self._setlong(self.FX_SETTRACK, track)
        return
    def callusr(self):
        self._usr(self.usr)
        self._begin(self.FX_CALLUSR)
        result = struct.unpack(">I", self._result(4, "callusr result"))[0]
        self.sync()
        return result
    def sendbuffer(self, buf, verify=False, pack=True):
        #The caller's choice here: writing a floppy and verifying it by reading it back afterwards deliberately skips this and saves the time.
        #pack False sends the buffer as it lies whatever it holds: with nothing checked at all, only a stream could take the Amiga's memory astray, and then only through a decoder.
        #The snippet waits GAP for each byte of the track and says T where one does not come; nothing is fed in a lost byte's place. _begin starts each attempt from the prompt.
        #Whole units that are all of the buffer, a chunk at most, go the cheapest so far of as they lie ("raw") and the streams made of them here, chosen as packedwritemem chooses, with what pointing floppyxfer at another routine costs counted against a way. Units that all fill or repeat go as an LZ4 block, which nothing here unpacks faster.
        #A stream goes by its entry of fxrecv.o as floppyxfer's usr(): S; the stream's length in a word and that word complemented, and where verified the stream's CRC; S; the stream; A and the unpacker's 0 for exactly the buffer; the prompt. T for the second S or for the A, with a long of nothing, is the stream not taken.
        #Verified, a stream is unpacked only once its CRC is the one sent, by the unpacker that trusts it; unverified, by the one no stream can lead astray, whose 0 still resends a stream that did not make exactly the buffer.
        size = len(buf)
        fxrecv = self.fxrecv.get(bool(verify)) if pack else None
        weighed = fxrecv is not None and size == self.length and 0 < size <= self.snip.CHUNK and not size % blockpack.UNIT
        crc = self.snip.keysum(buf) if verify or weighed else None
        (ways, streams, chosen, head) = (self.writeways.get(bool(verify)), {}, False, 8 if verify else 4)
        if weighed:
            plain = blockpack.pack(buf, crc, rle=False)
            chosen = plain is None or blockpack.RAW in plain[4:4 + size // blockpack.UNIT]
            streams = {each: self.snip._packed(each, buf) for each in (self.FXRECV if chosen else ("lz4",))}
            #A stream has its head to save before it saves anything.
            streams = {each: packed for (each, packed) in streams.items() if packed is not None and len(packed) + head < size}
            sizes = {each: len(streams[each]) + head if each in streams else size for each in ways.ways}
        for attempt in range(self.snip.retries):
            try:
                way = "lz4" if weighed and not chosen else "raw"
                if chosen:
                    extra = {each: self.switch for each in streams if self.current != fxrecv + self.FXRECV[each]}
                    if verify and self.current != self.usr:
                        extra["raw"] = self.switch
                    way = ways.pick(sizes, size, extra)
                    #A way that made no stream of this buffer is the buffer as it lies.
                    way = way if way in streams else "raw"
                if way == "raw":
                    self._begin(self.FX_RECVBUFFER, "host")
                    if not self._heard(b"S", self.quiet):
                        raise DebuggerLinkError("floppyxfer: no S for the track, which was not sent")
                    began = time.monotonic()
                    self._send(buf)
                    (end, heard) = self.snip._answer(b"?T", self.sent, self.snip.GIVENUP)
                    if end == b"?":
                        self.pending = None
                        if verify:
                            #Before the CRC is timed: extra has counted what this takes.
                            self._usr(self.usr)
                            work = time.monotonic()
                            self.lastcrc = self.callusr()
                        if not verify or self.lastcrc == crc:
                            if chosen:
                                ways.crossed(way, size, heard - began)
                                ways.worked(way, size, time.monotonic() - work if verify else 0.0)
                            return
                        problem = "CRC mismatch"
                    elif end == b"T":
                        #It has given the track up and wants only the lone character now.
                        self.pending = "work"
                        problem = "floppyxfer waited for a byte of the track past its limit"
                    else:
                        problem = "floppyxfer answered neither its prompt nor a T after the track"
                else:
                    packed = streams[way]
                    self._usr(fxrecv + self.FXRECV[way])
                    self._begin(self.FX_CALLUSR, "host")
                    if not self._heard(b"S", self.quiet):
                        raise DebuggerLinkError("floppyxfer: no S for the stream's length, which was not sent")
                    began = time.monotonic()
                    self._send(struct.pack(">HH", len(packed), len(packed) ^ 0xFFFF) + (struct.pack(">I", self.snip.keysum(packed)) if verify else b""))
                    end = self._heard(b"ST", self.snip.GIVENUP)
                    if end == b"S":
                        self._send(packed)
                        (end, heard) = self.snip._answer(b"AT", self.sent, self.snip.GIVENUP)
                    if end is None:
                        raise DebuggerLinkError("floppyxfer: fxrecv.o answered neither S, A nor T")
                    tail = self.amiga._read(5, "unpacker's answer and the prompt", self.quiet, "floppyxfer")
                    if tail[4:] != b"?":
                        raise DebuggerLinkError("floppyxfer: no prompt behind fxrecv.o's long")
                    self.pending = None
                    if end == b"A":
                        if not struct.unpack(">I", tail[:4])[0]:
                            #What the Amiga checked where it did: the stream's CRC, or nothing.
                            self.lastcrc = self.snip.keysum(packed) if verify else None
                            if chosen:
                                #Timed whole, from the words to the A: the stream's bytes are taken to cross as fast as a buffer as it lies does, and the rest is the unpacker's work.
                                ways.lagged(way, size, len(packed) + head, heard - began)
                            return
                    problem = "the stream did not make exactly the track" if end == b"A" else "fxrecv.o would not take the stream, its CRC was not the one sent, or it waited for a byte of it past its limit"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"floppyxfer sendbuffer: {problem} (attempt {attempt + 1} of {self.snip.retries})", file=sys.stderr)
        raise BufferError(f"Track transfer to the Amiga failed {self.snip.retries} times.")
    def recvbuffer(self):
        #Always verified, unlike sendbuffer: a dump that skipped it could be quietly wrong, and the transfer retries without re-reading the disk.
        #One exchange, fxsend.o being floppyxfer's usr(): a word, then a stream of that length or, the word 0, the buffer as it lies; the CRC the send loop took of those bytes; the prompt.
        #Whole units, a chunk at most, go the cheaper so far of packed ("lz4") and as they lie ("raw"), chosen as packedreadmem chooses, with what pointing floppyxfer at the other entry costs counted against it. Any other buffer goes by the entry that is there, which sends it as it lies.
        if self.fxsend is None:
            return self._blast()
        size = self.length
        entries = {"raw": self.fxsend, "lz4": self.fxsend + self.FXSEND_PACKED}
        weighed = self.readways is not None and 0 < size <= self.snip.CHUNK and not size % blockpack.UNIT
        for attempt in range(self.snip.retries):
            try:
                if weighed:
                    ways = self.readways[self.empty]
                    way = ways.pick(size=size, extra={each: self.switch for each in entries if entries[each] != self.current})
                else:
                    way = "lz4" if self.current == entries["lz4"] else "raw"
                self._usr(entries[way])
                self._begin(self.FX_CALLUSR)
                began = self.sent
                (length,) = struct.unpack(">H", self._result(2, "buffer's length"))
                headed = time.monotonic()
                if length and not (weighed and way == "lz4" and length < size):
                    raise ValueError(f"a stream of {length} bytes")
                crossed = self.amiga._read(length or size, "buffer", self.quiet, "floppyxfer")
                tail = self.amiga._read(5, "buffer's CRC and the prompt", self.quiet, "floppyxfer")
                ended = time.monotonic()
                if tail[4:] != b"?":
                    raise ValueError("no prompt behind the CRC")
                self.pending = None
                (crc, data, key) = (struct.unpack(">I", tail[:4])[0], crossed, self.snip.keysum(crossed))
                if crc == key and length:
                    #The stream is what the Amiga sent; what it holds is checked against the CRC blockpack.o took of the units before it packed them.
                    (crc, data) = blockpack.unpack(crossed, size // blockpack.UNIT)
                    key = self.snip.keysum(data)
                if crc == key:
                    if weighed:
                        if way == "raw":
                            ways.crossed(way, size, ended - began)
                            ways.worked(way, size, 0.0)
                        else:
                            #The wait for the word is the cruncher's work, the rest the line's.
                            ways.worked(way, size, headed - began)
                            ways.crossed(way, len(crossed), ended - headed)
                        ways.left("raw", size, size)
                        #As packedreadmem gauges it: what the cruncher leaves is known where it was the way, and guessed elsewhere from zlib's fastest level.
                        ways.gauged("lz4", size, len(crossed) if way == "lz4" else None, len(zlib.compress(data, 1)))
                        plain = blockpack.pack(data, key, rle=False)
                        self.empty = plain is not None and blockpack.RAW not in plain[4:4 + size // blockpack.UNIT]
                    self.lastcrc = key
                    return data
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            except ValueError as e:
                problem = f"an answer fxsend.o cannot have made: {e}"
            print(f"floppyxfer recvbuffer: {problem} (attempt {attempt + 1} of {self.snip.retries})", file=sys.stderr)
        raise BufferError(f"Track transfer from the Amiga failed its CRC {self.snip.retries} times.")
    def _blast(self):
        #recvbuffer() without fxsend.o: floppyxfer's own send, then the caller's routine for the CRC.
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
            answer = None
            for attempt in range(self.SETTLETRIES):
                answer = self.recvbuffer() if self.dospacket(dosbase, name, DosLibrary.ACTION_DISK_INFO, info >> 2) else None
                if answer is None or struct.unpack_from(">I", answer, DosLibrary.id_DiskType)[0] != DosLibrary.ID_BUSY:
                    break
                self.delay(dosbase, self.SETTLETICKS)
            #A validating volume would hold the flush that follows inside the snippet's dospacket, past the host's wait for its frame, so it is waited out here, aloud.
            #Only a DOS disk validates: 3.2.2's handler answered ID_VALIDATING for ten minutes of a disk that is none, typed by its own first long.
            #And only a volume: 1.3's handler answers ID_VALIDATING for good of an FFS floppy, a DOS disk by its first long, and gives it no volume node.
            began = None
            while answer is not None and struct.unpack_from(">I", answer, DosLibrary.id_DiskState)[0] == DosLibrary.ID_VALIDATING and struct.unpack_from(">I", answer, DosLibrary.id_DiskType)[0] >> 8 == DosLibrary.ID_DOS_DISK >> 8 and struct.unpack_from(">I", answer, DosLibrary.id_VolumeNode)[0]:
                if began is None:
                    began = time.monotonic()
                    print("The floppy is validating; waiting for it to finish.", file=sys.stderr)
                self.delay(dosbase, self.VALIDTICKS)
                answer = self.recvbuffer() if self.dospacket(dosbase, name, DosLibrary.ACTION_DISK_INFO, info >> 2) else None
            if began is not None:
                print(f"It finished validating after {time.monotonic() - began:.1f}s.", file=sys.stderr)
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
        #io_Flags for the raw operations only; the others write a literal zero.
        self._setlong(self.FX_SETFLAGS, flags)
        return
    def rawread(self):
        #io_Offset is the track number itself for a raw operation, not a byte offset, so settrack sets it directly.
        return self._doio(self.FX_RAWREAD, "rawread")
    def rawwrite(self):
        return self._doio(self.FX_RAWWRITE, "rawwrite")
