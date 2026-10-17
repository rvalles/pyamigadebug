import struct
import time
from .crc import Crc
from .debugger import AmigaDebugger, DebuggerCallError, DebuggerLinkError
from .resources import asmdata
#Mirrors callproxy.S, as floppyxferio.py mirrors floppyxfer.S.
(SYNCREQ, SYNCREP) = (0xA5, 0x5A)
(PING, CALL, READ8, READ16, READ32, WRITE8, WRITE16, WRITE32, EXIT) = range(9)
(OK, ACCEPTED, NAK, BADCMD) = range(4)
PROTOCOL = 1
#The workspace up to its frame buffer, plus that buffer's header and CRC around the payload.
WSHEAD = 72 + 8
REGS = ("d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "a0", "a1", "a2", "a3", "a4", "a5", "a6")
#What a read of the port waits before the deadlines kept here look again; set once for the proxy's life, since a reconfigure while bytes are in flight loses them.
PORTTIMEOUT = 0.1
#The proxy drops a frame after a second without a byte; a retry waits that out so it starts on a proxy that is hunting again.
FRAMEDEADLINE = 1.2
REPLYWAIT = 1.0
#Stray bytes past one damaged reply's worth that mean the debugger is talking: a crash took the machine there, and ROM-Wack's banner at our rate is hundreds of them.
NOISE = 16
#What each debugger says on entering, which a socket port carries intact: SAD's banner and AROS's prompt both start SAD.
MARKS = (b"SAD", b"rom-wack")
class _Talking(Exception):
    pass
class CallProxy(object):
    #Session's debugger while --proxy is on: memory access and synchronous calls go to callproxy.o while it runs, anything else exits it first and goes to the debugger, whose own internals never see the proxy.
    OWN = frozenset(("_debugger", "live", "snip", "serial", "limit", "seq", "regs", "resting", "crc", "retries", "retried", "exits", "noise", "heard", "noisecap"))
    def __init__(self, debugger):
        object.__setattr__(self, "_debugger", debugger)
        self.live = False
        self.crc = Crc(model="CRC-32/ISO-HDLC", reciprocal=True)
        (self.seq, self.retried, self.exits) = (0, 0, [])
        return
    def __getattr__(self, name):
        if name == "_debugger":
            raise AttributeError(name)
        attr = getattr(self._debugger, name)
        if not self.live or not callable(attr):
            return attr
        def exited(*args, **kwargs):
            self._leave(name)
            return getattr(self._debugger, name)(*args, **kwargs)
        return exited
    def __setattr__(self, name, value):
        if name in self.OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self._debugger, name, value)
        return
    def start(self, snip, limit=4096):
        if self.live:
            return
        placed = (snip.getaddrasm("callproxy.o"), snip.getaddrasm("crc32.o"), snip.getbuffer("callproxy", WSHEAD + limit))
        self._launch(snip, limit, *placed)
        #Through the proxy, now it runs; a rebuilt callproxy.o replaces what a stale one pinned.
        snip.pin([(key, addr, size) for ((key, size), addr) in zip(self._needs(snip, limit), placed)])
        return
    def startpinned(self, snip, limit=4096):
        #From the directory's head, before its table is read, so the table comes through the proxy (#339).
        if [(key, size) for (key, addr, size) in snip.pinned] != self._needs(snip, limit):
            return
        self._launch(snip, limit, *(addr for (key, addr, size) in snip.pinned))
        return
    def _needs(self, snip, limit):
        return [(snip.keysum(data), len(data)) for data in (asmdata("callproxy.o"), asmdata("crc32.o"))] + [(snip.bufferkey("callproxy", WSHEAD + limit), WSHEAD + limit)]
    def _launch(self, snip, limit, proxy, crc, work):
        (self.snip, self.serial, self.limit, self.retries) = (snip, snip.serial, limit, snip.retries)
        debugger = self._debugger
        #At the mask a synchronous call gets, so the calls the proxy makes run as they would through the debugger.
        debugger.callargs(addr=proxy, d0=snip.serper | (debugger.serper << 16), d1=limit, a0=crc, a1=work, wait=False, ipl=debugger.SYNCIPL)
        self.resting = self.serial.timeout
        self.serial.baudrate = snip.baudrate
        debugger._settimeout(PORTTIMEOUT)
        #Any byte starts it, as floppyxfer's NUL does; one that reached Paula before its rate changed still counts, and a lost answer is what the PING below settles.
        for attempt in range(self.retries):
            self.serial.write(b"P")
            self.serial.flush()
            if self._get(1, time.monotonic() + 0.5) == bytes([SYNCREP]):
                break
        self.live = True
        (protocol, answered) = struct.unpack(">HI", self._transact(PING, b"", 6))
        if protocol != PROTOCOL or answered != limit:
            self.stop()
            raise DebuggerCallError(f"callproxy: protocol {protocol} with limit {answered}, where {PROTOCOL} with {limit} was asked for; callproxy.o is stale, so run make.")
        self.regs = list(debugger.context["d"][:8]) + list(debugger.context["a"][:7])
        return
    def stop(self):
        if not self.live:
            return
        self.live = False
        try:
            self._transact(EXIT, b"", 0)
        except _Talking:
            #EXIT ran and its answer was lost, so a retry was the byte that ended it.
            self._todebugger(byte=False)
            return
        except DebuggerLinkError:
            #EXIT's answer may be what was lost, and the proxy then waits at the debugger's rate for the F that nothing else gives it.
            pass
        self._todebugger()
        return
    def _todebugger(self, byte=True):
        #EXIT's answer proves it arrived, so the rate changes at once; then an F at the debugger's rate takes the proxy to its pad, unless the debugger has the line already.
        self.live = False
        debugger = self._debugger
        debugger._settimeout(self.resting)
        self.serial.baudrate = debugger.baudrate
        #Again while nothing comes back, since every debugger speaks on entering through the pad and a lost F would leave the machine in the proxy for good; what it says is left for endcall().
        for attempt in range(self.retries if byte else 0):
            self.serial.write(b"F")
            self.serial.flush()
            until = time.monotonic() + REPLYWAIT
            while not self.serial.in_waiting and time.monotonic() < until:
                time.sleep(0.01)
            if self.serial.in_waiting:
                break
        try:
            debugger.endcall()
        except DebuggerLinkError:
            debugger.strandedsnippet = True
            raise
        return
    def _leave(self, why):
        if self.live:
            self.exits.append(why)
            self.stop()
        return
    def _get(self, n, until):
        buf = b""
        while len(buf) < n:
            if time.monotonic() > until:
                return None
            buf += self.serial.read(n - len(buf))
        return buf
    def _answer(self, seq, replysize, until):
        #The next frame answering seq, (NAK, b"") for a NAK or a frame that does not check, or None for silence. Only a header that could answer this request starts a frame; any other byte is noise.
        (buf, noisy) = (b"", False)
        while True:
            #A byte at a time up to a SYNC, so a debugger's few bytes count as they come.
            need = 5 if buf[:1] == bytes([SYNCREP]) else 1
            if len(buf) < need:
                if (more := self._get(need - len(buf), until)) is None:
                    return (NAK, b"") if noisy else None
                buf += more
                continue
            (got, status, length) = struct.unpack(">BBH", buf[1:5]) if need == 5 else (None, None, None)
            #A NAK's number is whatever the proxy made of a frame that did not check.
            if need == 1 or status > BADCMD or (got != seq and status != NAK) or length != (replysize if status == OK else 0):
                self._noise(buf[:1])
                #A reply with its header damaged is noise and then quiet, and is asked for again rather than waited on.
                (buf, noisy, until) = (buf[1:], True, min(until, time.monotonic() + REPLYWAIT + 30 * (replysize + 9) / self.serial.baudrate))
                continue
            #The proxy sends a frame back to back, so one cut short has lost a byte rather than being slow.
            rest = self._get(length + 4, time.monotonic() + REPLYWAIT + 30 * (length + 4) / self.serial.baudrate)
            if rest is None or self.crc.crc(buf[1:] + rest[:length]) != struct.unpack(">I", rest[length:])[0]:
                return (NAK, b"")
            return (status, rest[:length])
    def _noise(self, byte):
        self.noise += 1
        self.heard = (self.heard + byte)[-max(map(len, MARKS)):]
        if self.noise > self.noisecap or any(mark in self.heard for mark in MARKS):
            raise _Talking()
        return
    def _late(self, replysize):
        #Out past the proxy's in-frame deadline, so a retry starts on a proxy hunting again; an answer that turns up meanwhile still counts.
        until = time.monotonic() + FRAMEDEADLINE
        while (answer := self._answer(self.seq, replysize, until)) is not None:
            if answer[0] != NAK:
                return answer
        return None
    def _transact(self, code, payload, replysize):
        while True:
            self.seq = self.seq % 255 + 1
            body = struct.pack(">BBH", self.seq, code, len(payload)) + payload
            frame = bytes([SYNCREQ]) + body + struct.pack(">I", self.crc.crc(body))
            #An F ends EXIT's wait at the debugger's rate, so an EXIT retried after its answer was lost must carry none.
            if code != EXIT or b"F" not in frame:
                break
        wire = (len(frame) + replysize + 9) * 10 / self.serial.baudrate
        #Counted over every try, since SAD's banner comes back only every few seconds; a call answers twice, ACCEPTED and its result.
        (self.noise, self.heard, self.noisecap) = (0, b"", NOISE + replysize + 18)
        try:
            for attempt in range(self.retries):
                self._debugger._writeall(frame)
                answer = self._answer(self.seq, replysize, time.monotonic() + REPLYWAIT + 3 * wire)
                if answer is None or answer[0] == NAK:
                    self.retried += 1
                    answer = self._late(replysize)
                if answer is not None and answer[0] == ACCEPTED:
                    #A call that blocks leaves us blind until it returns, so silence past syncdeadline is reported; a result that does not check is asked for again, and answered from the kept registers.
                    answer = self._answer(self.seq, replysize, time.monotonic() + self._debugger.syncdeadline)
                    if answer is None:
                        raise DebuggerLinkError(f"callproxy: call {self.seq} did not finish within {self._debugger.syncdeadline}s.")
                if answer is not None and answer[0] not in (NAK, ACCEPTED):
                    if answer[0] == BADCMD:
                        raise DebuggerCallError(f"callproxy: command {code} refused; callproxy.o is stale, so run make.")
                    return answer[1]
        except _Talking:
            #EXIT's own answer can be the one lost, leaving the proxy gone and the debugger talking, and stop() hands the machine back either way.
            if code == EXIT:
                raise
            #A crash in a call, or a bus error in a read, took the machine into the debugger; endcall() reports it as a call that did not come back through its pad.
            self._todebugger(byte=False)
            raise DebuggerCallError("callproxy: the debugger answered where the proxy should have.")
        raise DebuggerLinkError(f"callproxy: no answer to command {code} in {self.retries} tries.")
    #Not _read: that is the debugger's own serial read, which memsend and the rest reach through this wrapper once the proxy has gone.
    def _fetch(self, addr, size):
        data = b""
        while len(data) < size:
            n = min(size - len(data), self.limit)
            data += self._transact(READ8, struct.pack(">IH", addr + len(data), n), n)
        return data
    def _store(self, addr, data):
        for start in range(0, len(data), self.limit - 4):
            self._transact(WRITE8, struct.pack(">I", addr + start) + data[start:start + self.limit - 4], 0)
        return
    def peek8(self, addr):
        if not self.live:
            return self._debugger.peek8(addr)
        return self._fetch(addr, 1)[0]
    def peek16(self, addr):
        if not self.live:
            return self._debugger.peek16(addr)
        #A 68000 or 68010 takes an address error on an odd word (#337), so those go as bytes, as ROM-Wack's peek16 splits them.
        return struct.unpack(">H", self._fetch(addr, 2) if addr & 1 else self._transact(READ16, struct.pack(">I", addr), 2))[0]
    def peek32(self, addr):
        if not self.live:
            return self._debugger.peek32(addr)
        return struct.unpack(">I", self._fetch(addr, 4) if addr & 1 else self._transact(READ32, struct.pack(">I", addr), 4))[0]
    def poke8(self, addr, value):
        if not self.live:
            return self._debugger.poke8(addr, value)
        self._store(addr, bytes([value & 0xFF]))
        return
    def poke16(self, addr, value):
        if not self.live:
            return self._debugger.poke16(addr, value)
        if addr & 1:
            self._store(addr, struct.pack(">H", value & 0xFFFF))
        else:
            self._transact(WRITE16, struct.pack(">IH", addr, value & 0xFFFF), 0)
        return
    def poke32(self, addr, value):
        if not self.live:
            return self._debugger.poke32(addr, value)
        if addr & 1:
            self._store(addr, struct.pack(">I", value & 0xFFFFFFFF))
        else:
            self._transact(WRITE32, struct.pack(">II", addr, value & 0xFFFFFFFF), 0)
        return
    #The debugger's own, which reach the routed methods here through self.
    speek8 = AmigaDebugger.speek8
    speek16 = AmigaDebugger.speek16
    speek32 = AmigaDebugger.speek32
    readstrn = AmigaDebugger.readstrn
    getregs = AmigaDebugger.getregs
    libcall = AmigaDebugger.libcall
    def readmem(self, addr, size):
        if not self.live:
            return self._debugger.readmem(addr, size)
        return self._fetch(addr, size)
    def writemem(self, addr, data):
        if not self.live:
            return self._debugger.writemem(addr, data)
        self._store(addr, bytes(data))
        return
    def _readmem(self, addr, size):
        if not self.live:
            return self._debugger._readmem(addr, size)
        return self._fetch(addr, size)
    def _writemem(self, addr, data):
        if not self.live:
            return self._debugger._writemem(addr, data)
        self._store(addr, bytes(data))
        return
    def readstr(self, addr):
        if not self.live:
            return self._debugger.readstr(addr)
        #To the next 64-byte boundary at a time, so a read never runs into whatever is mapped past the region the string is in.
        s = b""
        while True:
            chunk = self._fetch(addr, 64 - (addr & 63))
            if b"\0" in chunk:
                return s + chunk.split(b"\0", 1)[0]
            (s, addr) = (s + chunk, addr + len(chunk))
    def getreg(self, reg):
        #After a call, d0-a6 are its own registers, as the pad's frame gives them today.
        if self.live and reg.lower() in REGS:
            return self.regs[REGS.index(reg.lower())]
        self._leave("getreg")
        return self._debugger.getreg(reg)
    def callargs(self, **kwargs):
        regs = {key.lower(): value for (key, value) in kwargs.items() if self._debugger.isreg(key)}
        if self.live and (kwargs.get("wait") is False or kwargs.get("ipl") is not None or kwargs.get("carry") or self._debugger.codedirty or not set(regs) <= set(REGS)):
            self._leave("callargs")
        if not self.live:
            return self._debugger.callargs(**kwargs)
        #A register the caller does not name keeps the previous call's result, as the frame does today.
        image = [regs.get(reg, self.regs[n]) & 0xFFFFFFFF for (n, reg) in enumerate(REGS)]
        began = time.monotonic()
        self.regs = list(struct.unpack(">15I", self._transact(CALL, struct.pack(">16I", kwargs["addr"], *image), 60)))
        if kwargs.get("time"):
            print(f'Call took {time.monotonic() - began}s')
        if kwargs.get("result"):
            return self.regs[REGS.index(kwargs["result"].lower())]
        return
