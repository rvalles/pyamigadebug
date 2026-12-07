import sys
from .debugger import AmigaDebugger, DebuggerCallError, DebuggerLinkError
import time
import struct
class SAD(AmigaDebugger):
    #SAD only re-sends its banner every few seconds, so a short abort lands between two of them.
    synctimeout = 30.0
    serper = 372
    baudrate = 9600
    WAKECHAR = 0x11
    #Every entry stub reports $3F, our borrowed TRAP #15 included.
    CALLPADCAUSE = 0x3F
    #A kicked 40.63 on a 7 MHz A500: a peek 19 ms, a call 444 ms, the move 2.2s.
    (MOVEAFTER, EXCHANGEBYTES, CALLEXCHANGES) = (114, 18, 23)
    #Its write commands call CacheClearU between their acknowledge and their status (confirmed on the wire on 40.63).
    clearsonwrite = True
    #SAD drops a command short of a byte after one receive wait, two when the byte was the command's own: 6 and 12 s on the rig, 7.6 and 15.2 s under fs-uae.
    abortwait = 30.0
    #Two of those waits under fs-uae, the slower: after a break mid-exchange this much silence leaves SAD nothing half read and nothing of its own in flight.
    breakquiet = 16.0
    #An idle prompt that crosses a command arrives at once; a drop's banner comes only a receive wait later.
    idlewait = 2.0
    #A silence this long at attach is a SAD between prompts, asked for one at most this many times before the idle prompt is waited for.
    (PROMPTQUIET, PROMPTS) = (0.3, 3)
    cmdretries = 3
    #The last acknowledge's round trip, half of which is how long a byte takes to reach SAD.
    rtt = 0.0
    sadcmdbook = [("ALLOCATE_MEMORY", 0x0A),
                ("CALL_ADDRESS", 0x07),
                ("FREE_MEMORY", 0x0B),
                ("GET_CONTEXT_FRAME", 0x09),
                ("NOP", 0x00),
                ("READ_ARRAY", 0x0F),
                ("READ_BYTE", 0x04),
                ("READ_LONG", 0x06),
                ("READ_WORD", 0x05), #V40+
                ("RESET", 0x10),
                ("RETURN_TO_SYSTEM", 0x08),
                ("TURN_OFF_SINGLE", 0x0D),
                ("TURN_ON_SINGLE", 0x0C),
                ("WRITE_ARRAY", 0x0E),
                ("WRITE_BYTE", 0x01), #V40+
                ("WRITE_LONG", 0x03),
                ("WRITE_WORD", 0x02),
                ("INVALID", 0x77)
                ]
    BANNERS = {0xBF: "NMI", 0x3F: "Debug()", 0x21: "Crash"}
    SAD_VBR = 0
    SAD_USP = 12
    SAD_D0 = 16
    SAD_A0 = 48
    SAD_MAGIC = 76
    SAD_SR = 80
    SAD_PC = 82
    SAD_FRAMESIZE = 86
    VEC_TRACE = 0x24
    VEC_TRAP15 = 0xBC
    MEMF_PUBLIC = 1
    def __init__(self, **kwargs):
        super().__init__()
        self.debugger = "SAD"
        if not "serial" in kwargs:
            raise ValueError()
        self.serial = kwargs["serial"]
        if "Debug" in kwargs:
            self.debug = kwargs["Debug"]
        else:
            self.debug = False
        if "syncabort" in kwargs: #Meant to be a threading.Event
            self.syncabort = kwargs["syncabort"]
        else:
            self.syncabort = False
        self.readmem = self._readmem
        self.writemem = self._writemem
        self.entry = None
        self._oldtrap15 = None
        self._trap15doubt = False
        self._sadstub = None
        self.serial.baudrate = self.baudrate
        #self.serial.stopbits = 1
        self.needsync = False
        self.needquiet = False
        #Drain to empty before provoking: a re-attach starts with banners already queued, and locking onto a stale one leaves the provoking command's reply unread.
        self._sync(prompt=True)
        self._drain()
        self.sadbug = self.checksadbug()
        if self.sadbug and self.debug:
            print("Bugged SAD. Enabling workarounds.", file=sys.stderr)
        self.sadcmd = {name: struct.pack(">B", value - (1 if (self.sadbug and value) else 0)) for (name, value) in self.sadcmdbook}
        #Handlers report themselves one higher than their table index and the V39 shift is applied to the byte sent, so the reply carries the V40 number either way.
        self.sadreply = {name: struct.pack(">B", value) for (name, value) in self.sadcmdbook}
        #SAD polls Paula's one-byte receive buffer at the entry's own mask, 0 for a task's Debug(), so an interrupt server outlasting a byte time loses the host's next byte.
        self._holdinterrupts()
        try:
            self.execbase = self.peek32(0x4)
            self.execdebug = self.execbase - 114
            self._ctxframe = self._get_context_frame()
            self._snapshot()
            self._checknestcounts()
            self._checkstrandedpad()
        except BaseException:
            #No object reaches the caller to release them through.
            try:
                self.releaseinterrupts()
            except Exception as error:
                print(f"NOTE: SAD: the attach failed and so did switching interrupts back on: {error}", file=sys.stderr)
            raise
        return
    def _debugreturn(self):
        #SAD's frame is the caller's own, stopped at the instruction after its call.
        return self.context["pc"]
    def _sync(self, timeout=None, prompt=False):
        #Scanning rather than framed, so only for joining mid-flight: attach, a re-entry owed by resume(), and _waitstop(). Everything else uses _banner().
        #Nothing is put back until the banner is whole: a polled caller comes back after a TimeoutError, and pyserial reconfiguring the port between slices would eventually drop a byte of what it is waiting for.
        deadline = None if timeout is None else time.monotonic() + timeout
        #A named timeout keeps TimeoutError, which _waitstop's pollers expect; the backstop raises the link error _insist retries on.
        backstop = time.monotonic() + self.syncdeadline if timeout is None else None
        #An attach asks for the prompt rather than waiting up to six seconds for an idle one (#339): SAD discards an unknown command and re-prompts at once, and the pair ends in that discard whether SAD sees its $AF as the prefix or, after a lost $77, as the command byte.
        (quiet, prompts) = (time.monotonic(), self.PROMPTS if prompt else 0)
        self._beginstopscan(0.1)
        while not (len(self._stopscan) == 4 and self._stopscan[0:3] == b'SAD' and self._stopscan[3] in self.BANNERS):
            if self.syncabort:
                if self.syncabort.is_set():
                    #Not exit(): that is the interactive interpreter's, and it raises SystemExit past every caller to kill the process with no message at all. A caller probing whether SAD is even there has to be able to catch this.
                    raise DebuggerLinkError("SAD: no entry banner before the sync was aborted. The machine is not parked in the debugger, or it is part way through a command.")
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError("Timed out waiting for SAD to stop.")
            if backstop is not None and time.monotonic() > backstop:
                raise DebuggerLinkError(f"SAD: no entry banner in {self.syncdeadline}s. The machine is not parked in the debugger, or it is part way through a command.")
            if c := self.serial.read(1):
                self._stopscan = (self._stopscan + c)[-4:]
                quiet = time.monotonic()
            elif prompts and time.monotonic() - quiet > self.PROMPTQUIET:
                self.serial.write(b'\xAF' + struct.pack(">B", dict(self.sadcmdbook)["INVALID"]))
                self.serial.flush()
                (quiet, prompts) = (time.monotonic(), prompts - 1)
        self.entry = self.BANNERS[self._stopscan[3]]
        self._endstopscan()
        self.needsync = False
        return
    def sync(self):
        self._sync()
        return
    def _banner(self, what):
        got = self._read(4, f"{what} banner", self.abortwait)
        if got[0:3] != b'SAD' or got[3] not in self.BANNERS:
            raise DebuggerLinkError(f"SAD: {what} should be followed by a banner, got {got.hex()}")
        self.entry = self.BANNERS[got[3]]
        return
    def _ackorbanner(self, acks, what, sent):
        #Every handler reads all its arguments before it acknowledges and drops the command after a receive wait without them, so its banner in the acknowledge's place means nothing ran.
        #Nothing may go out meanwhile: SAD still short of an argument takes the next bytes for it, which is how a WRITE_LONG once landed with the following READ_LONG's first byte in it.
        old = self._bounded(0.1)
        seen = b''
        try:
            while time.monotonic() < sent + self.abortwait:
                if not (c := self.serial.read(1)):
                    continue
                seen += c
                if seen in acks:
                    return seen
                if len(seen) == 4 and seen[:3] == b'SAD' and seen[3] in self.BANNERS:
                    if time.monotonic() - sent >= self.idlewait:
                        return None
                    seen = b''
                elif not (b'SAD'.startswith(seen) or any(ack.startswith(seen) for ack in acks)):
                    raise DebuggerLinkError(f"SAD: {what} should be {' or '.join(ack.hex() for ack in acks)}, got {seen.hex()}")
        finally:
            self._settimeout(old)
        raise DebuggerLinkError(f"SAD: neither {what} nor a banner in {self.abortwait}s{', only ' + seen.hex() if seen else ''}. The machine is not parked in the debugger.")
    def _send(self, frame, acks, what, hold=None):
        #Sent again only on SAD's own word that it dropped the command, so nothing can run twice.
        #With hold, the last byte, the one a command acts on, waits for it to return.
        try:
            for attempt in range(self.cmdretries):
                self._flush()
                if hold:
                    self.serial.write(frame[:-1])
                    self.serial.flush()
                    hold()
                self.serial.write(frame[-1:] if hold else frame)
                self.serial.flush()
                sent = time.monotonic()
                if (ack := self._ackorbanner(acks, f"{what} acknowledge", sent)) is not None:
                    self.rtt = time.monotonic() - sent
                    return ack
                print(f"NOTE: SAD: dropped {what} short of a byte, sending it again ({attempt + 1} of {self.cmdretries}).", file=sys.stderr)
        except KeyboardInterrupt:
            self.needquiet = True
            raise
        raise DebuggerLinkError(f"SAD: dropped {what} {self.cmdretries} times running.")
    def checksadbug(self):
        #Command $05 is READ_WORD on V40, acknowledging $0005; V39 walks one entry further onto READ_LONG, which acknowledges $0006 and sends four data bytes not two.
        ack = self._send(b"\xAF\x05\x00\xFC\x00\x00", (b"\x00\x05", b"\x00\x06"), "the sadbug probe")
        if self.debug:
            print(f"SAD test response: {ack.hex()}", file=sys.stderr)
        (bugged, datalen) = (False, 2) if ack == b"\x00\x05" else (True, 4)
        if (status := self._read(2, "sadbug probe status", self.abortwait)) != b'\x1f' + ack[1:]:
            raise DebuggerLinkError(f"SAD: sadbug probe status should be 1f{ack[1:].hex()}, got {status.hex()}")
        self._read(datalen, "sadbug probe data", self.abortwait)
        self._banner("sadbug probe")
        return bugged
    def _quiet(self):
        #A break leaves SAD short of a command's bytes, which the next command's would complete with the wrong data, as they put $AF77AF77 in a frame's d1 (#198).
        self._endstopscan()
        old = self._bounded(0.5)
        try:
            until = time.monotonic() + self.breakquiet
            while time.monotonic() < until:
                self.serial.read(256)
        finally:
            self._settimeout(old)
        (self.needquiet, self.needsync) = (False, True)
        return
    def _flush(self):
        #Only resume() leaves a sync owing, and draining will not do since the banner may not have arrived yet, leaving the next command to read it as its own reply -- observed as $5341443F in the context frame's register fields.
        #Every command path reaches _flush() first, so this is the one place to honour it.
        if self.needquiet:
            self._quiet()
        if self.needsync:
            self._sync(prompt=self._callpad is not None and self._callfed)
        #A parked SAD re-prompts about every six seconds, so spare banners here are expected; anything else is a desync now that every command eats its own reply.
        #Gated on in_waiting so an active session never pays the settle.
        residue = self._drain(0.01) if self.serial.in_waiting else b''
        for i in range(0, len(residue), 4):
            chunk = residue[i:i + 4]
            if len(chunk) != 4 or chunk[0:3] != b'SAD' or chunk[3] not in self.BANNERS:
                raise DebuggerLinkError(f"SAD: {len(residue)} bytes before a command are not idle banners: {residue.hex()}")
        return
    def _cmd(self, name, payload=b'', datalen=0, postack=None, hold=None):
        reply = self.sadreply[name]
        try:
            for attempt in range(self.cmdretries):
                #A mangled command gets no acknowledge, only a banner, so it goes again instead of what follows being read as its data.
                self._send(b'\xAF' + self.sadcmd[name] + payload, (b'\x00' + reply,), name, None if postack else hold)
                if postack is not None:
                    if hold:
                        hold()
                    self.serial.write(postack)
                    self.serial.flush()
                status = self._read(2, f"{name} status", self.abortwait)
                if postack is not None and status == b'SA':
                    #WRITE_ARRAY's data follows its acknowledge, so a byte lost there drops it part written, with the banner where the status was due; writing it all again is harmless.
                    self._read(2, f"{name} drop banner", self.abortwait)
                    print(f"NOTE: SAD: dropped the data of {name} short of a byte, sending it again ({attempt + 1} of {self.cmdretries}).", file=sys.stderr)
                    continue
                if status != b'\x1f' + reply:
                    raise DebuggerLinkError(f"SAD: {name} status should be 1f{reply.hex()}, got {status.hex()}")
                data = self._read(datalen, f"{name} data", self.abortwait) if datalen else b''
                self._banner(name)
                return data
        except KeyboardInterrupt:
            self.needquiet = True
            raise
        raise DebuggerLinkError(f"SAD: dropped the data of {name} {self.cmdretries} times running.")
    def peek32(self, addr):
        if addr & 1:
            #SAD's own word and long accesses address-error a 68000 or 68010 at an odd address, and exec's handler then reboots (measured on 40.63); the array commands copy bytes.
            return struct.unpack(">I", self._readmem(addr, 4))[0]
        return struct.unpack(">I", self._cmd('READ_LONG', struct.pack(">I", addr), 4))[0]
    def peek16(self, addr):
        if self.sadbug or addr & 1:
            return struct.unpack(">H", self._readmem(addr, 2))[0]
        return struct.unpack(">H", self._cmd('READ_WORD', struct.pack(">I", addr), 2))[0]
    def peek8(self, addr):
        return struct.unpack(">B", self._cmd('READ_BYTE', struct.pack(">I", addr), 1))[0]
    def poke32(self, addr, value):
        if addr & 1:
            self._writemem(addr, struct.pack(">I", value & 0xFFFFFFFF))
            return
        self._cmd('WRITE_LONG', struct.pack(">I", addr) + struct.pack(">i" if value < 0 else ">I", value))
        return
    def poke16(self, addr, value):
        if addr & 1:
            self._writemem(addr, struct.pack(">H", value & 0xFFFF))
            return
        self._cmd('WRITE_WORD', struct.pack(">IH", addr, value))
        return
    def poke8(self, addr, value):
        if self.sadbug:
            self._writemem(addr, struct.pack(">B", value))
            return
        self._cmd('WRITE_BYTE', struct.pack(">IB", addr, value))
        return
    def poke8at(self, addr, value, at):
        #As poke8, landing as near at, a time.time(), as the link allows: SAD writes once the byte arrives that completes the command, WRITE_ARRAY's data after its acknowledge. Answers how late that byte went, in seconds.
        due = at - self.rtt / 2
        sent = []
        def hold():
            if (wait := due - time.time()) > 0:
                time.sleep(wait)
            sent.append(time.time())
            return
        if self.sadbug:
            self._cmd('WRITE_ARRAY', struct.pack(">II", addr, 1), postack=struct.pack(">B", value), hold=hold)
        else:
            self._cmd('WRITE_BYTE', struct.pack(">IB", addr, value), hold=hold)
        return sent[-1] - due
    def _readmem(self, addr, size):
        return self._cmd('READ_ARRAY', struct.pack(">II", addr, size), size)
    def _writemem(self, addr, buf):
        #The only command whose argument arrives after the acknowledge rather than before it.
        self._cmd('WRITE_ARRAY', struct.pack(">II", addr, len(buf)), postack=buf)
        return buf
    def nop(self):
        self._flush()
        #Measured on 40.63, 2026-08-16: nothing acknowledges a NOP on either generation, so there is never a reply to read.
        self.serial.write(b'\xAF' + self.sadcmd['NOP'])
        self.serial.flush()
        return
    def _resume(self, release=True):
        self._flush()
        if release:
            self.releaseinterrupts()
        self._send(b'\xAF' + self.sadcmd['RETURN_TO_SYSTEM'] + b'\0\0\0\0', (b'\x00' + self.sadreply['RETURN_TO_SYSTEM'],), "RETURN_TO_SYSTEM")
        #No banner here unlike every other command: the machine is running, and one only arrives if something re-enters the debugger. Owe it instead.
        self.needsync = True
        self._endstopscan()
        return
    def reboot(self):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['RESET'] + b'\xFF\xFF\xFF\xFF')
        #Command is only ACK'd if the CPU is slow enough (68000@7 is), as SAD doesn't wait for TSRE before rebooting.
        #Therefore, do not bother waiting.
        #ack = self.serial.read(1)
        return
    def coldreboot(self):
        #SAD's own reset goes through exec's ColdReboot vector already.
        return self.reboot()
    def go(self, addr):
        ctx = self._ctxframe
        self.frameregs = None
        self.poke32(ctx + self.SAD_PC, addr)
        #A call or the debug loop is ours and comes back to talk, so interrupts stay held.
        self._resume(release=False)
        return
    def restorecontext(self, registers=True):
        super().restorecontext(registers)
        #Left parked, the next attach has to find INTEN as this one did, or it never switches them back on.
        self.releaseinterrupts()
        return
    def _writecontext(self, ctx):
        frame = self._ctxframe
        #USP, D0-D7 and A0-A6 are contiguous and stop exactly at the magic longword, which is also the command loop's keep-running flag.
        self._writemem(frame + self.SAD_USP, struct.pack(">16I", ctx["usp"], *ctx["d"], *ctx["a"]))
        self.poke16(frame + self.SAD_SR, ctx["sr"])
        self.poke32(frame + self.SAD_PC, ctx["pc"])
        return
    def _makecallstack(self):
        return self.allocatecallstack()
    def allocatecallstack(self, size=1024):
        #ALLOCATE_MEMORY is AllocVec inside SAD's own handler, so a supervisor entry needs no bootstrap call and no stack to make one on.
        if self.callstack is not None:
            raise RuntimeError("SAD: a call stack is already open.")
        #AllocMem guards the free lists with an inline Forbid, addq.b #1,TDNestCnt(a6), taken before the first list dereference and released by Permit after the edit; the autodocs say outright that it may not be called from interrupts. So TDNestCnt at rest is proof no one is mid-edit, and an NMI that caught a Forbid could well have caught that one.
        tdnest = self._readnestcounts()[1]
        if tdnest != -1:
            raise DebuggerCallError(f"SAD: refusing to allocate a call stack with TDNestCnt {tdnest}: the interrupted code holds a Forbid, which may be AllocMem's own, and allocating there would edit a half-updated free list. Re-enter somewhere else, or enter through Debug() where a stack comes free.")
        addr = struct.unpack(">I", self._cmd('ALLOCATE_MEMORY', struct.pack(">II", size, self.MEMF_PUBLIC), 4))[0]
        if not addr:
            raise RuntimeError(f"SAD: ALLOCATE_MEMORY({size}) returned null.")
        self.callstackbase = addr
        self.callstack = addr + size
        return self.callstack
    def releasecallstack(self):
        #Keyed on the base rather than on callstack, which a caller may have pointed at a stack of their own that is not ours to free.
        if self.callstackbase is None:
            return
        self._cmd('FREE_MEMORY', struct.pack(">I", self.callstackbase))
        self.callstack = None
        self.callstackbase = None
        return
    def _get_context_frame(self):
        addr = struct.unpack(">I", self._cmd('GET_CONTEXT_FRAME', datalen=4))[0]
        if self.debug:
            print(f"Context frame at {hex(addr)}", file=sys.stderr)
        return addr
    def _getregaddr(self, reg):
        ctx = self._ctxframe
        if reg[0] == 'a':
            addr = ctx + self.SAD_A0 + int(reg[1]) * 4
        elif reg[0] == 'd':
            addr = ctx + self.SAD_D0 + int(reg[1]) * 4
        elif reg == "usp":
            addr = ctx + self.SAD_USP
        elif reg == "pc":
            addr = ctx + self.SAD_PC
        elif reg == "sr":
            addr = ctx + self.SAD_SR
        return addr
    def getreg(self, reg):
        self._flush()
        reg = reg.lower()
        if not self.isreg(reg):
            raise ValueError("Bad register name.")
        if reg == "a7" or reg == "sp":
            reg = "usp"
        addr = self._getregaddr(reg)
        value = self.peek16(addr) if self.regwidth(reg) == 2 else self.peek32(addr)
        return value
    def setreg(self, reg, value):
        self.frameregs = None
        self._flush()
        reg = reg.lower()
        if not self.isreg(reg):
            raise ValueError("Bad register name.")
        if reg == "a7" or reg == "sp":
            reg = "usp"
        addr = self._getregaddr(reg)
        if self.regwidth(reg) == 2:
            self.poke16(addr, value)
        else:
            self.poke32(addr, value)
        return
    def getmachinestate(self):
        frame = self.readmem(self._ctxframe, self.SAD_FRAMESIZE)
        machinestate = {}
        machinestate["vbr"] = struct.unpack_from(">I", frame, self.SAD_VBR)[0]
        machinestate["usp"] = struct.unpack_from(">I", frame, self.SAD_USP)[0]
        machinestate["d"] = list(struct.unpack_from(">8I", frame, self.SAD_D0))
        machinestate["a"] = list(struct.unpack_from(">7I", frame, self.SAD_A0))
        machinestate["xcpt"] = struct.unpack_from(">I", frame, self.SAD_MAGIC)[0] & 0xFF
        machinestate["sr"] = struct.unpack_from(">H", frame, self.SAD_SR)[0]
        machinestate["pc"] = struct.unpack_from(">I", frame, self.SAD_PC)[0]
        return machinestate
    def _vbr(self):
        return self.peek32(self._ctxframe + self.SAD_VBR)
    def _turnonsingle(self):
        #TURN_ON_SINGLE is meant to return the previous trace vector, but sad_cacheclear_then_status
        #opens with move.l D0,D2 and so destroys it before the handler sends D2: what comes back is
        #the command number. Read the vector ourselves and ignore the reply's longword.
        oldvec = self.peek32(self._vbr() + self.VEC_TRACE)
        self._cmd('TURN_ON_SINGLE', datalen=4)
        return oldvec
    def _turnoffsingle(self, oldvec):
        return struct.unpack(">I", self._cmd('TURN_OFF_SINGLE', struct.pack(">I", oldvec), 4))[0]
    def _stubaddr(self):
        #SAD has no breakpoint command, so we borrow the entry stub it installs on the trace vector.
        if self._sadstub is None:
            vbr = self._vbr()
            oldvec = self._turnonsingle()
            self._sadstub = self.peek32(vbr + self.VEC_TRACE)
            self._turnoffsingle(oldvec)
        return self._sadstub
    def _trap15hook(self):
        if self._oldtrap15 is not None and not self._trap15doubt:
            return
        vbr = self._vbr()
        if self._oldtrap15 is None:
            self._oldtrap15 = self.peek32(vbr + self.VEC_TRAP15)
        #Every TRAP #15 in the machine enters SAD while this is hooked, not just ours.
        self._trap15poke(vbr, self._stubaddr())
        return
    def _trap15unhook(self):
        if self._oldtrap15 is None:
            return
        self._trap15poke(self._vbr(), self._oldtrap15)
        self._oldtrap15 = None
        return
    def _trap15poke(self, vbr, vector):
        #A break inside the write leaves nobody knowing which vector is there, so the next hook writes its own again rather than take it for done: a call whose pad then traps into exec's handler is a crash (#386).
        self._trap15doubt = True
        self.poke32(vbr + self.VEC_TRAP15, vector)
        self._trap15doubt = False
        return
    def _callsetup(self):
        self._trap15hook()
        return
    def _callteardown(self):
        #Breakpoints and an in-flight call's return pad are both TRAP #15, so the vector only goes back when neither wants it.
        if not self.breakpoints:
            self._trap15unhook()
        return
    def _armbreak(self, addr):
        self._trap15hook()
        saved = self.peek16(addr)
        self.poke16(addr, self.BREAKOPCODE)
        if self.peek16(addr) != self.BREAKOPCODE:
            #Give the vector back rather than leaving it hooked for a breakpoint that never armed.
            if not self.breakpoints:
                self._breakteardown()
            raise RuntimeError(f"Breakpoint at {hex(addr)} did not take; not writable RAM?")
        return saved
    def _disarmbreak(self, addr, saved):
        self.poke16(addr, saved)
        return
    def _breakteardown(self):
        if self._callpad is None:
            self._trap15unhook()
        return
    def _stepraw(self, timeout=None):
        oldvec = self._turnonsingle()
        try:
            self._resume()
            self._waitstop(timeout)
        finally:
            #A timeout here would leave the trace vector borrowed.
            self._turnoffsingle(oldvec)
        return
    def _waitcall(self):
        #A snippet short of the byte that ends it, or that took it for the byte that starts it, waits for good while this wait says nothing: a break in a transfer leaves both, and a prompt's two bytes bring either home (#386).
        self._waitstop(prompt=self._callfed)
        return
    def _waitstop(self, timeout=None, prompt=False):
        #Waiting for the machine to re-enter, not for a reply, so iotimeout has no business here.
        self._sync(timeout, prompt=prompt)
        #Every re-entry builds a fresh frame on the supervisor stack, so the cached address is stale.
        self._ctxframe = self._get_context_frame()
        return
    def _stopcause(self, state):
        cause = state["xcpt"]
        if cause == 0x3F:
            return ("ambiguous", cause)
        return ("exception", cause)
