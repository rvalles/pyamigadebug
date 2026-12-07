import sys
import struct
import time
import serial.rfc2217
class DebuggerLinkError(RuntimeError):
    #The link stalled mid-reply, or a reply did not match framing that was known in advance.
    pass
class DebuggerCallError(RuntimeError):
    #A call did not come back through its own return pad, so the machine is not where the caller thinks it is.
    pass
class AmigaDebugger(object):
    WRITECHUNK = 2048 #2.1s of wire at 9600, inside any socket send timeout, and free on a local port
    BITSPERBYTE = 10 #8N1: a start bit and a stop bit around the byte
    #A halted debugger answers in milliseconds or never, and this bounds the gap between bytes rather than the whole read, so no size-aware budget is needed.
    iotimeout = 5.0
    #syncabort is armed for the attach and cancelled once it lands, so the sync loops need a bound of their own.
    syncdeadline = 60.0
    syncabort = False
    #Set once a drain has met a silence, which a machine that only ever sends never grants.
    paused = False
    #Every marker read is a prompt, an echo or one line; this far past one the stream is not what the caller thinks.
    readlimit = 4096
    BREAKOPCODE = 0x4E4F
    #Return address plus the TRAP #15 pair it points at, see startcall().
    CALLPADSIZE = 8
    #How far below the pc an abandoned pad can hide: four bytes for a later attach that made a call, and two per resume that missed the strand.
    PADWINDOW = 32
    #Cause the debugger reports when the return pad traps.
    CALLPADCAUSE = None
    #Top of a stack the debugger owns, or None to build the pad on the interrupted task's.
    callstack = None
    #Bottom of that stack, so a captured context can be recognised by where its stack pointer lands.
    callstackbase = None
    #ExecBase ThisTask, and the TCB fields exec saves a switched-out context into.
    CURTASK = 276
    TC_SPREG = 54
    #The mask a synchronous call runs at. Nothing it needs can arrive as an interrupt, since the caller is waiting for the pad, and letting the scheduler in is what takes the hijacked context away mid-call.
    #3 is the least that does it, the scheduler running off VBlank at level 3. Masking higher would also block the disk and serial levels for no gain.
    SYNCIPL = 3
    #Session-wide override of that rule, None to follow it.
    callipl = None
    #Finishing a call is worth insisting on, see endcall().
    callretries = 3
    #Set at attach when a previous session left the machine parked on a pad it never finished with, or with a frame only half put back from one.
    strandedpad = False
    #A transfer that could not finish leaves a snippet running, so the machine is not at a prompt and listens at the transfer rate, not the debugger's.
    strandedsnippet = False
    #A drain that never meets a pause is an endless dump (#335), which nothing sent can stop: give up after this long, and fail every later drain at once rather than wait it out again.
    DRAINLIMIT = 60.0
    flooded = None
    #exec's Disable() is move.w #$4000,$dff09a / addq.b #1,294(a6), which is where these live.
    INTENA = 0xDFF09A
    INTENAR = 0xDFF01C
    INTEN = 0x4000
    INTENA_SET = 0x8000
    #Set while a backend holds INTEN off from its attach to its hand-back.
    _intenheld = False
    #For a session that may move onto a transport it finds: the debugger exchanges that buy the move, the bytes of a read or write that cost one more exchange, and the exchanges a call costs. Measured per debugger; None never moves.
    (MOVEAFTER, EXCHANGEBYTES, CALLEXCHANGES) = (None, 16, 1)
    #jsr _LVODebug(a6), as a task calls exec's Debug().
    DEBUGCALL = 0x4EAEFF8E
    IDNESTCNT = 294
    TDNESTCNT = 295
    nestcounts = None
    #True when the debugger itself restores the opcode and backs the PC up before we see the stop.
    autoclears = False
    #True when the debugger's own writes already clear the CPU caches, so a planted breakpoint needs nothing more.
    clearsonwrite = False
    maxbreaks = None
    def __init__(self):
        self.readmem = self._fallbackreadmem
        self.writemem = self._fallbackwritemem
        self.readstr = self._fallbackreadstr
        self.breakpoints = {}
        #Exec's cache clear, set by the session, and whether a breakpoint has been planted or restored since it last ran: a 68020's instruction cache does not see our writes.
        self.cacheclear = None
        self.codedirty = False
        self.context = None
        #The frame's registers as the machine last reported them, so writecontext() can skip a write that changes nothing; forgotten at every register write, call or resume.
        self.frameregs = None
        #The highest pc the CPU could have been executing at, once something knows which CPU it is. A 68000 or 68010 drives 24 address lines, so anything above that in a context frame is not a pc at all.
        self.maxpc = None
        self._callpad = None
        self._callfed = False
        #A wait for the machine to stop is resumable: a caller polling something else comes back after a TimeoutError, and both the partial banner match and the port's own timeout have to survive until the banner is whole.
        self._stopscan = b''
        self._stopscanwait = False
        self._stopscanold = None
        return
    def _writeall(self, data):
        #Chunked because a socket puts a timeout on sendall, which one large write outlasts while the Amiga drains at line rate.
        #Paced on a socket: a serial-over-network proxy has no flow control to the serial side, so anything faster than the line rate fills a buffer until it drops bytes.
        #Not on a native port, whose write() already blocks until the driver takes the data: sleeping the wire time again pays it twice, measured at 31%.
        pace = not isinstance(self.serial, serial.Serial)
        for start in range(0, len(data), self.WRITECHUNK):
            chunk = data[start:start + self.WRITECHUNK]
            self.serial.write(chunk)
            if pace:
                time.sleep(len(chunk) * self.BITSPERBYTE / self.serial.baudrate)
        self.serial.flush()
        return
    def _settimeout(self, value):
        #pyserial reconfigures the port on every assignment, and a reconfigure mid-transfer loses bytes: setting an already-current value cost 244 bytes of a 4096-byte read.
        if self.serial.timeout == value:
            return
        if isinstance(self.serial, serial.rfc2217.Serial):
            #That reconfigure renegotiates baud, bits, parity and stop bits with the server: 100ms against a 0.1ms round trip, for a purely local read deadline.
            self.serial._timeout = value
        else:
            self.serial.timeout = value
        return
    def _bounded(self, timeout=None):
        #Save and restore rather than leave a resting timeout: AmigaSnippets and FloppyXferIO share the port and read whole buffers expecting a blocking read.
        old = self.serial.timeout
        self._settimeout(self.iotimeout if timeout is None else timeout)
        return old
    def _read(self, n, what, timeout=None, who=None):
        old = self._bounded(timeout)
        buf = b''
        try:
            while len(buf) < n:
                chunk = self.serial.read(n - len(buf))
                if not chunk:
                    raise DebuggerLinkError(f"{who or self.debugger}: link stalled {len(buf)} of {n} bytes into {what}, ending {buf[-16:]!r}")
                buf += chunk
        finally:
            self._settimeout(old)
        return buf
    def _readuntil(self, marker, what, timeout=None, who=None, deadline=None):
        #who names whatever is actually talking, since a running snippet leaves the debugger out of the picture entirely.
        #The timeout bounds each silence, which a peer that keeps sending something else never lets run out; a deadline, a time.monotonic(), bounds the wait whatever arrives.
        old = self._bounded(timeout)
        buf = b''
        try:
            while not buf.endswith(marker):
                c = self.serial.read(1)
                if not c:
                    raise DebuggerLinkError(f"{who or self.debugger}: link stalled waiting for {marker!r} in {what} after {len(buf)} bytes, ending {buf[-16:]!r}")
                if deadline is not None and time.monotonic() > deadline:
                    raise DebuggerLinkError(f"{who or self.debugger}: no {marker!r} in {what} in time, among {len(buf)} bytes of something else ending {buf[-16:]!r}")
                buf += c
                if len(buf) > self.readlimit:
                    raise DebuggerLinkError(f"{who or self.debugger}: {len(buf)} bytes and no {marker!r} in {what}, ending {buf[-16:]!r}")
        finally:
            self._settimeout(old)
        return buf
    def _readline(self, what, timeout=None):
        return self._readuntil(b'\n', what, timeout)
    def _expect(self, want, what):
        got = self._read(len(want), what)
        if got != want:
            raise DebuggerLinkError(f"{self.debugger}: {what} should be {want.hex()}, got {got.hex()}")
        return got
    def _drain(self, settle=0.05):
        #Timing, not framing: only ever runs ahead of a marker that proves where the stream is.
        #The settle must outlast one character time so a reply caught mid-flight drains whole.
        if self.flooded:
            raise DebuggerLinkError(self.flooded)
        old = self._bounded(settle)
        (buf, giveup) = (b'', time.monotonic() + self.DRAINLIMIT)
        try:
            while chunk := self.serial.read(256):
                buf += chunk
                if time.monotonic() > giveup:
                    self.flooded = f"{self.debugger}: the machine has sent for {self.DRAINLIMIT:.0f}s without a pause, ending {buf[-40:]!r}. Nothing sent stops a dump that long: reset it."
                    raise DebuggerLinkError(self.flooded)
                #The caller's bound on an attach holds for its first drain: what has not paused once since is no debugger at its prompt. Later drains meet an abort that fired on an attach already answering, which a paced link makes slower than the bound.
                if not self.paused and self.syncabort and self.syncabort.is_set():
                    raise DebuggerLinkError(f"{self.debugger}: the machine was still sending when the sync was aborted, ending {buf[-40:]!r}. It is not parked in the debugger.")
        finally:
            self._settimeout(old)
        self.paused = True
        return buf
    def _fallbackreadmem(self, addr, size):
        print(f"AmigaDebugger Fallback readmem {addr} {size}", file=sys.stderr)
        if not size:
            return b''
        startaddr = addr & ~1
        buf = b''
        for pos in range(startaddr, addr + size, 2):
            buf += struct.pack(">H", self.peek16(pos))
            if not pos % 0x1000:
                print(f'{pos:x}', file=sys.stderr)
        return buf[(addr & 1):(addr & 1) + size]
    def _fallbackwritemem(self, addr, buf):
        print(f"AmigaDebugger Fallback writemem {addr} {len(buf)}", file=sys.stderr)
        if not len(buf):
            return
        if(addr & 1):
            self.poke8(addr, buf[0])
            buf = buf[1:]
            addr += 1
        for (w, i) in [(buf[i:i + 2], i) for i in range(0, len(buf) - 1, 2)]:
            self.poke16(addr + i, struct.unpack(">H", w)[0])
        if len(buf) & 1:
            print(addr, len(buf), buf[-1:], file=sys.stderr)
            self.poke8(addr + len(buf) - 1, buf[-1])
        return
    def _fallbackreadstr(self, addr):
        s = b''
        while c := self.peek8(addr):
            s += bytes([c])
            addr += 1
        return s
    def readstrn(self, addr, limit):
        #Bounded in the spirit of strlcpy: never reads past limit, and a result exactly limit long is how a caller sees that no terminator was found rather than losing the tail silently.
        #One readmem rather than readstr's per-character peek8, so this is the quicker way to read a string as well as the safe one for a pointer that has not been vouched for.
        return self.readmem(addr, limit).split(b"\0", 1)[0]
    def isreg(self, reg):
        if reg.lower() in ['a0', 'a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7', 'sp', 'pc', 'sr', 'd0', 'd1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7']:
            return True
        return False
    def regwidth(self, reg):
        return 2 if reg.lower() == "sr" else 4
    def _snapshot(self, state=None):
        #The interrupted context, captured at attach and refreshed at every stop that is not a call return.
        #resume() hands it back, and a call reads both its pad's stack and its restore values from here, so neither costs a round trip.
        if state is None:
            #The one read in an attach that had no retry, while every peek and poke around it has one: the stale byte that peek32(0x4) resyncs through was killing the whole session a line later, answering "unknown symbol" to regs.
            #A link error rather than the call error _insist raises by default, since a caller asking whether a machine is parked at all catches that and nothing else, and would otherwise get an exception instead of an answer.
            state = self._insist("read the machine", self.getmachinestate, fatal=DebuggerLinkError)
        self.context = {"d": list(state["d"]), "a": list(state["a"]), "usp": state["usp"], "pc": state["pc"], "sr": state["sr"], "xcpt": state["xcpt"]}
        self.frameregs = self._registers(self.context)
        return
    @staticmethod
    def _registers(regs):
        return (*regs["d"], *regs["a"], regs["usp"], regs["pc"], regs["sr"])
    def _readnestcounts(self):
        return tuple(self.speek8(self.execbase + off) for off in (self.IDNESTCNT, self.TDNESTCNT))
    def _checknestcounts(self):
        #Compared against attach rather than against -1: an NMI can perfectly well catch code that is already inside a Disable() or Forbid(), and that nesting is the interrupted code's to keep.
        self.nestcounts = self._readnestcounts()
        if self.nestcounts != (-1, -1):
            print(f"NOTE: {self.debugger}: attached with IDNestCnt {self.nestcounts[0]}, TDNestCnt {self.nestcounts[1]}; the interrupted code was inside a Disable() or Forbid().", file=sys.stderr)
        return
    def _padhit(self):
        #ROM-Wack backs the pc onto the trap; SAD reports the instruction after it.
        return self.context["pc"] if self.autoclears else self.context["pc"] - 2
    def _findstrandedpad(self):
        #An abandoned pad is a run of TRAP #15 words on a stack, a return longword just below the run pointing at its first word, and a pc somewhere inside it.
        #Searched from the pc, not usp: a session that died restoring the context may have put usp back already, and a pad on a call stack of our own was never near usp.
        #Every later attach that calls from the same usp lays a pad four bytes lower, whose TRAP pair overwrites the return longword that proved the old one; and every resume that misses the strand re-executes a trap and walks the pc on by a word. So the pc names no pad after the first look, which is what #120 measured.
        hit = self._padhit()
        #No stack is in the ROM and I/O space at $E00000-$FFFFFF, where ROM-Wack's Debug() entries stop, so most of its attaches read nothing here.
        if hit & 1 or hit < 8 or 0xE00000 <= hit < 0x1000000:
            return None
        words = {}
        def word(addr):
            if addr not in words:
                words[addr] = self.peek16(addr)
            return words[addr]
        #Nearest the pc first, and the run from the pad up to the pc is unbroken, so the first word that is no trap ends the search.
        for pad in range(hit, hit - self.PADWINDOW - 2, -2):
            if word(pad) != self.BREAKOPCODE:
                return None
            #A longword pointing at the longword after itself, followed by a TRAP pair, is not something ordinary stack data does.
            if word(pad + 2) == self.BREAKOPCODE and (word(pad - 4) << 16 | word(pad - 2)) == pad:
                return pad
        return None
    def _halfrestored(self):
        #A session that died between a call's register writes can leave its sr or usp under the real pc, which crashed the rig on resume on 2026-10-14.
        (sr, usp) = (self.context["sr"], self.context["usp"])
        #exec runs user mode at mask 0, so a masked user-mode frame is a call's.
        if not sr & 0x2000 and sr & 0x0700:
            return f"the frame is in user mode at interrupt mask {sr >> 8 & 7} (sr {sr:#06x}), which only a call of ours runs at"
        if usp & 1 or usp < 8:
            return None
        trappair = self.BREAKOPCODE << 16 | self.BREAKOPCODE
        top = self.peek32(usp)
        #The callee returned and trapped, and only the pc went back.
        if top == trappair:
            return f"usp {usp:#x} is on a call pad's TRAP pair"
        #A call was being started, and its stack pointer went in before it ran.
        if top == usp + 4 and self.peek32(usp + 4) == trappair:
            return f"usp {usp:#x} is on a call pad's return address"
        return None
    def _checkstrandedpad(self):
        if (pad := self._findstrandedpad()) is not None:
            self.strandedpad = True
            print(f"WARNING: {self.debugger}: parked on an abandoned call pad at {hex(pad)}, with the pc on the trap at {hex(self._padhit())}.", file=sys.stderr)
            print("WARNING: a previous session left a call unfinished, so the interrupted context is lost and resume() is refused.", file=sys.stderr)
        elif (why := self._halfrestored()) is not None:
            self.strandedpad = True
            print(f"WARNING: {self.debugger}: {why}.", file=sys.stderr)
            print("WARNING: a previous session left a call half undone, so this frame is partly the call's and resume() is refused.", file=sys.stderr)
        return
    def _capturedtask(self):
        #exec saves the running task's context into its own TCB on every switch, and our calls run as whatever task ThisTask names. A call that blocks therefore leaves that task's saved stack pointer inside OUR call stack, and dispatching it later runs a frame that finished long ago.
        #Only checkable against a stack we own: on a stack borrowed from the interrupted task, a captured context is where it always was.
        owned = self._ownedstackrange()
        if owned is None:
            return None
        task = self.peek32(self.execbase + self.CURTASK)
        if not task:
            return None
        spreg = self.peek32(task + self.TC_SPREG)
        if not owned[0] <= spreg < owned[1]:
            return None
        return (task, spreg)
    def checkcapturedtask(self):
        #Only answerable while the stack range is still known, which releasecallstack() forgets.
        if captured := self._capturedtask():
            owned = self._ownedstackrange()
            raise DebuggerCallError(f"{self.debugger}: refusing to resume: exec captured one of our calls into task {hex(captured[0])}, whose saved stack pointer {hex(captured[1])} now points into the call stack at {hex(owned[0])}..{hex(owned[1])}. That task no longer has a context to return to, and dispatching it is what gurus the machine seconds after a resume. Reboot the Amiga.")
        return
    def _ownedstackrange(self):
        if self.callstackbase is None or self.callstack is None:
            return None
        return (self.callstackbase, self.callstack)
    def ownedcallstack(self):
        #The range a call task's TCB should describe, or None where calls borrow the interrupted task's stack instead.
        #Resolved in startcall's own order, since resolving it earlier would change which stack a user-mode entry calls on.
        if self.callstack is None and self.context is not None and self.context["sr"] & 0x2000:
            self._findcallstack()
        return self._ownedstackrange()
    def reservecallstack(self, size):
        #Taken from the bottom, since the stack grows down from the top: the reservation is only in the way once a call nests deeper than what is left.
        #Raising the base also takes it out of _ownedstackrange(), so the capture guard does not read our own TCB as a captured context.
        if self.callstackbase is None or self.callstack is None:
            return None
        addr = self.callstackbase
        self.callstackbase += (size + 1) & ~1
        return addr
    def _resumefixups(self):
        #Anything the context needs bending before it goes back, which only ROM-Wack has.
        return
    def writecontext(self):
        #Without the hand-back that restorecontext() and resume() add, so the registers can go back before a session's Enable.
        #Not when the frame holds them already, as after the proxy's EXIT or no call at all: under ROM-Wack the write is a second (#339).
        if self.context and self._registers(self.context) != self.frameregs:
            self._writecontext(self.context)
            self.frameregs = self._registers(self.context)
        return
    def restorecontext(self, registers=True):
        if registers:
            self.writecontext()
        return
    def _holdinterrupts(self):
        #For SAD and ROM-Wack at their attach: both poll Paula's one-byte receive buffer at the entry's own mask, which nothing on the wire can raise, so INTEN it is. AROS's stub masks interrupts at the CPU itself.
        if self.peek16(self.INTENAR) & self.INTEN:
            #Flagged first: a write whose acknowledge is lost has still landed.
            self._intenheld = True
            self.poke16(self.INTENA, self.INTEN)
        return
    def releaseinterrupts(self):
        if self._intenheld:
            self.poke16(self.INTENA, self.INTENA_SET | self.INTEN)
            self._intenheld = False
        return
    def disableinterrupts(self):
        #exec/ables.i's DISABLE and ENABLE write INTENA directly, as exec's own Disable() and Enable() do.
        self.poke16(self.INTENA, self.INTEN)
        return
    def enableinterrupts(self):
        #While INTEN is held its release at the hand-back is the switch, so no command goes to the debugger with interrupts on before it.
        if not self._intenheld:
            self.poke16(self.INTENA, self.INTENA_SET | self.INTEN)
        return
    def calledbytask(self):
        #Whether a task's own call of Debug() is what stopped the machine: user mode, and that call before the address it returns to. The cause alone cannot say, since an earlier session's calls leave their pad's there whatever the entry was.
        ctx = self.context
        return ctx["xcpt"] in (0, self.CALLPADCAUSE) and not ctx["sr"] & 0x2000 and self.peek32(self._debugreturn() - 4) == self.DEBUGCALL
    def _debugreturn(self):
        #ROM-Wack stops inside Debug() itself, its caller's return address still on the user stack.
        return self.peek32(self.context["usp"])
    def _borrowedstacktop(self):
        #The interrupted code's own stack, usable for a pad only where it was in user mode: a supervisor entry's USP is not a high-water mark.
        if not self.context["sr"] & 0x2000:
            return self.context["usp"]
        return None
    def _findcallstack(self):
        #A stack the debugger can adopt without allocating one. Only ROM-Wack has such a thing.
        return None
    def _makecallstack(self):
        #A stack the debugger can allocate for itself, without needing a call to do it. Only SAD has such a command.
        return None
    def releasecallstack(self):
        #Only what _makecallstack() allocated has to be given back; an adopted stack belongs to whoever installed it.
        return
    #RomWack owns the TRAP #15 vector already; SAD's has to be borrowed for the duration.
    def _callsetup(self):
        return
    def _callteardown(self):
        return
    #The part of starting a call that can still fail before the callee runs, which only ROM-Wack has: typing the address and checking its echo.
    def _aimcall(self, addr):
        return
    def _gocall(self, addr):
        self.go(addr)
        return
    def _callmask(self, wait, ipl):
        #Per call rather than per session, because no one mask suits both halves: a start nobody waits for is the opposite case, floppyxfer blocking in DoIO on trackdisk, which completes through DSKBLK at level 1.
        if ipl is None:
            ipl = self.callipl
        if ipl is not None:
            return (ipl & 7) << 8
        if not wait:
            return self.context["sr"] & 0x0700
        return (self.SYNCIPL & 7) << 8
    def startcall(self, addr, wait=True, ipl=None, carry=None):
        #The pad is the callee's return address: its rts traps into the same entry a bus error uses, so no nested Debug() and no second session.
        #Entered with sp below the pad, the callee pushes underneath it and cannot reach it.
        #carry maps a register to data placed above the pad, out of the callee's reach in the same way, and written with it: a name for a call made before any memory of ours exists (#339).
        if self.strandedsnippet:
            raise DebuggerCallError(f"{self.debugger}: refusing to start a call while a snippet is still running from a transfer that could not finish. Writing registers into a machine that is not at a prompt is what executes garbage. Reboot the Amiga.")
        if self.context is None:
            self._snapshot()
        #A frame that cannot be real is worth refusing here rather than later: the pad goes wherever the frame says, and the call then never returns, which surfaces minutes afterwards as a hang rather than as an error. Measured 2026-08-24, a bootblock entry that had re-entered until the supervisor stack was gone reported pc 0xb200000 on a 68010 and hung every call made from it.
        if self.maxpc is not None and (self.context["pc"] > self.maxpc or self.context["pc"] & 1):
            raise DebuggerCallError(f"{self.debugger}: refusing to call from a context frame whose pc is {hex(self.context['pc'])}, which this CPU cannot have been executing. The entry is not one the machine really made, so reboot and enter again rather than trusting it.")
        if self.callstack is not None:
            top = self.callstack
        elif (borrowed := self._borrowedstacktop()) is not None:
            top = borrowed
        elif self._findcallstack() is not None:
            top = self.callstack
        elif self._makecallstack() is not None:
            top = self.callstack
        else:
            #A supervisor entry's USP is not a high-water mark: the 66 bytes below it are the interrupted task's saved context, and a pad there destroys the machine on resume.
            raise DebuggerCallError(f"{self.debugger}: refusing to call from a supervisor entry with no call stack of our own; the memory below usp {hex(self.context['usp'])} is the interrupted task's saved context. Install one with setnmi, or use a debugger that can allocate one.")
        carried = b"".join(data + bytes(len(data) & 1) for data in (carry or {}).values())
        sp = top - self.CALLPADSIZE - len(carried)
        if sp & 1:
            raise DebuggerCallError(f"Refusing to call: stack top {hex(top)} is odd.")
        self._callpad = sp + 4
        #A callee nobody waits for is a snippet that ends on a byte from the host, which a debugger that waits in silence has to know.
        self._callfed = not wait
        resumed = False
        self.frameregs = None
        try:
            self._callsetup()
            self._writemem(sp, struct.pack(">IHH", self._callpad, self.BREAKOPCODE, self.BREAKOPCODE) + carried)
            at = sp + self.CALLPADSIZE
            for (reg, data) in (carry or {}).items():
                self.setreg(reg, at)
                at += (len(data) + 1) & ~1
            self.setreg("sp", sp)
            #User mode on a stack we control is what makes this work from a supervisor entry.
            self.setreg("sr", self._callmask(wait, ipl))
            self._aimcall(addr)
            #_gocall() sends its resume and then reads, so a failure inside it has already let the callee run.
            resumed = True
            self._gocall(addr)
        except Exception:
            #Leaving SAD's TRAP #15 stolen sends every later one into the debugger instead of exec.
            self._callteardown()
            #Once the resume is out the pad is in flight, and endcall() is what finishes it.
            if not resumed:
                self._callpad = None
            raise
        return
    def _insist(self, what, fn, fatal=DebuggerCallError):
        #Whether the call reached its pad, and putting the context back, are about the machine rather than the link.
        #Giving up on a garbled read here strands it on the pad with the context unrestored, and no later session can recover that, so a bad exchange is worth another look.
        problem = None
        for attempt in range(self.callretries):
            try:
                return fn()
            except DebuggerLinkError as e:
                problem = e
                #Said out loud: a retry here means the wire lost something, and a silent recovery would hide a fault that is worth knowing about.
                print(f"NOTE: {self.debugger}: {what} came back garbled, resyncing and retrying ({attempt + 1} of {self.callretries}): {e}", file=sys.stderr)
                self.sync()
        raise fatal(f"{self.debugger}: could not {what} in {self.callretries} tries: {problem}")
    def _restoreresume(self):
        #The pc last: a session that dies in between then leaves the pc on the pad, which the next attach finds, rather than the call's sr or usp under the real pc.
        self.setreg("sp", self.context["usp"])
        self.setreg("sr", self.context["sr"])
        self.setreg("pc", self.context["pc"])
        return
    def endcall(self):
        if self._callpad is None:
            raise DebuggerCallError(f"{self.debugger}: endcall() with no call in flight.")
        self._waitcall()
        state = self._insist("read the machine after a call", self.getmachinestate)
        hit = state["pc"] if self.autoclears else state["pc"] - 2
        if state["xcpt"] != self.CALLPADCAUSE or hit != self._callpad:
            #The call is over either way; only the context is left alone.
            self._callteardown()
            raise DebuggerCallError(f"{self.debugger}: call did not return through its pad at {hex(self._callpad)}: xcpt {hex(state['xcpt'])}, pc {hex(state['pc'])}.")
        self._callpad = None
        self._callteardown()
        self._insist("restore the context after a call", self._restoreresume)
        #The callee's registers as the machine reports them, under the context's pc, sr and sp just put back.
        self.frameregs = (*state["d"], *state["a"], self.context["usp"], self.context["pc"], self.context["sr"])
        return
    def call(self, addr, ipl=None, carry=None):
        self.startcall(addr, ipl=ipl, carry=carry)
        self.endcall()
        return
    def calltime(self, addr, ipl=None, carry=None):
        self.startcall(addr, ipl=ipl, carry=carry)
        start = time.monotonic()
        self.endcall()
        print(f'Call took {time.monotonic()-start}s', file=sys.stderr)
        return
    def resume(self, registers=True, **regs):
        if self.nestcounts is not None and (now := self._readnestcounts()) != self.nestcounts:
            #Not fatal on the spot, which is why it goes unnoticed: the machine runs on and misbehaves later, and ROM-Wack restoring INTENA at every exit hides the hardware half entirely.
            print(f"WARNING: {self.debugger}: IDNestCnt {self.nestcounts[0]} -> {now[0]}, TDNestCnt {self.nestcounts[1]} -> {now[1]} since attach.", file=sys.stderr)
            print("WARNING: a Disable() or Forbid() went unmatched, so the interrupted code resumes at the wrong nesting.", file=sys.stderr)
        self._resumefixups()
        self.checkcapturedtask()
        if self.strandedpad:
            raise DebuggerCallError(f"{self.debugger}: refusing to resume at {hex(self.context['pc'])}: a previous session left a call unfinished, so the interrupted context is gone and resuming would run what the call left in the frame, as the WARNING at attach said. Reboot, or clear strandedpad to insist.")
        #Overrides go on top of the restore, since the point of one is to differ from the context that was found.
        self.restorecontext(registers)
        self.setregs(list(regs.items()))
        self.frameregs = None
        self._handback()
        self._resume()
        return
    def _handback(self):
        #The last thing before the resume that gives the machine back, as against a call's, a step's or a continue's, for a backend whose entry has to tell them apart.
        return
    def callargs(self, **kwargs):
        #Before any register is set, since the clear is a call of its own.
        self.flushcode()
        self.frameregs = None
        addr = kwargs["addr"]
        if "result" in kwargs:
            resultreg = kwargs["result"]
        else:
            resultreg = False
        if "time" in kwargs:
            timecall = kwargs["time"]
        else:
            timecall = False
        self.setregs([(reg, value) for (reg, value) in kwargs.items() if self.isreg(reg)])
        #A snippet that talks to the host over the same wire only returns once the host has finished with it, so waiting here would deadlock.
        if "wait" in kwargs and not kwargs["wait"]:
            self.startcall(addr, wait=False, ipl=kwargs.get("ipl"), carry=kwargs.get("carry"))
            return
        if timecall:
            self.calltime(addr, ipl=kwargs.get("ipl"), carry=kwargs.get("carry"))
        else:
            self.call(addr, ipl=kwargs.get("ipl"), carry=kwargs.get("carry"))
        if resultreg:
            return self.getreg(resultreg)
        return
    def libcall(self, **kwargs):
        if "a6" in kwargs or "addr" in kwargs:
            raise ValueError()
        kwargs["addr"] = kwargs["base"]+kwargs["lvo"]
        kwargs["a6"] = kwargs["base"]
        return self.callargs(**kwargs)
    def speek32(self, addr):
        value = self.peek32(addr)
        if value >= (2**31):
            value -= 2**32
        return value
    def speek16(self, addr):
        value = self.peek16(addr)
        if value >= (2**15):
            value -= 2**16
        return value
    def speek8(self, addr):
        value = self.peek8(addr)
        if value >= (2**7):
            value -= 2**8
        return value
    def getregs(self, regs):
        values = []
        for reg in regs:
            values.append((reg, self.getreg(reg)))
        return values
    def setregs(self, regs):
        for (reg, value) in regs:
            self.setreg(reg, value)
        return
    def setcontextreg(self, reg, value):
        #setreg() alone does not stick: every call return and close() put the snapshot back over the frame.
        #A call places its arguments with setreg() precisely so the snapshot does not follow them, which is why wanting it to is a separate ask.
        self.setreg(reg, value)
        if self.context is None:
            return
        reg = reg.lower()
        if reg in ("a7", "sp", "usp"):
            self.context["usp"] = value & 0xFFFFFFFF
        elif reg == "pc":
            self.context["pc"] = value & 0xFFFFFFFF
        elif reg == "sr":
            self.context["sr"] = value & 0xFFFF
        else:
            self.context["d" if reg[0] == "d" else "a"][int(reg[1:])] = value & 0xFFFFFFFF
        return
    def dumpregs(self):
        regs = self.getregs(["pc", "a0", "a1", "a2", "a3", "a4", "a5", "a6", "sp","d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7"])
        print(regs)
        return
    def setbreak(self, addr, sticky=True):
        if addr & 1:
            raise ValueError(f"Breakpoint address {hex(addr)} is odd.")
        if addr in self.breakpoints:
            raise ValueError(f"Breakpoint already set at {hex(addr)}.")
        if self.maxbreaks is not None and len(self.breakpoints) >= self.maxbreaks:
            raise ValueError(f"Out of breakpoint slots ({self.maxbreaks}).")
        saved = self._armbreak(addr)
        self.codedirty = True
        self.breakpoints[addr] = (saved, sticky)
        return
    def clearbreak(self, addr):
        if addr not in self.breakpoints:
            raise ValueError(f"No breakpoint at {hex(addr)}.")
        (saved, sticky) = self.breakpoints.pop(addr)
        self._disarmbreak(addr, saved)
        self.codedirty = True
        if not self.breakpoints:
            self._breakteardown()
        return
    def flushcode(self):
        #Once before the CPU runs again rather than per write: a breakpoint hit, restored and stepped over would otherwise run the TRAP the cache still holds.
        if self.codedirty:
            self.codedirty = False
            if not self.clearsonwrite and self.cacheclear is not None:
                #The clear is a call, which puts back only pc, sr and sp, so the whole live frame goes back after it: not the snapshot, which a continue's own step has already left behind.
                state = self._insist("read the machine before a cache clear", self.getmachinestate)
                self.cacheclear()
                self._writecontext(state)
        return
    def clearallbreaks(self):
        for addr in list(self.breakpoints):
            self.clearbreak(addr)
        return
    def listbreaks(self):
        return {addr: sticky for (addr, (saved, sticky)) in self.breakpoints.items()}
    def _breakteardown(self):
        return
    def _beginstopscan(self, timeout):
        if not self._stopscanwait:
            self._stopscanold = self.serial.timeout
            self._stopscanwait = True
        self._settimeout(timeout)
        return
    def _endstopscan(self):
        self._stopscan = b''
        if self._stopscanwait:
            self._settimeout(self._stopscanold)
            self._stopscanwait = False
        return
    def _stopped(self, expectstep=False):
        #The same gap _snapshot had before its retry: a garble here killed a whole rig trace mid-run on 2026-09-21, answering "unknown symbol" to regs at a breakpoint stop rather than at an attach.
        state = self._insist("read the machine at a stop", self.getmachinestate, fatal=DebuggerLinkError)
        pc = state["pc"]
        (reason, cause) = self._stopcause(state)
        #SAD reports one reason byte for a Debug() call, a trace and our own TRAP #15 alike, and the wire carries nothing else to separate them.
        #So stopping two bytes past one of our breakpoints for any other reason is misread as that breakpoint firing.
        if reason == "ambiguous":
            if expectstep:
                reason = "step"
            elif (pc - 2) in self.breakpoints:
                reason = "breakpoint"
            else:
                reason = "debug"
        #Our own return pad is not a breakpoint anyone set.
        if self._callpad is not None and (pc if self.autoclears else pc - 2) == self._callpad:
            return {"pc": self._callpad, "reason": "callreturn", "cause": cause, "sticky": None, "state": state}
        sticky = None
        if reason == "breakpoint":
            bpaddr = pc if self.autoclears else pc - 2
            #A TRAP #15 nobody asked us to plant, or one already consumed, is not ours to unwind.
            if bpaddr not in self.breakpoints:
                reason = "trap"
            else:
                pc = bpaddr
                (saved, sticky) = self.breakpoints[pc]
                #Restored by the debugger itself or just below, and the cache still holds the TRAP either way.
                self.codedirty = True
                if not self.autoclears:
                    self.setreg("pc", pc)
                    self._disarmbreak(pc, saved)
                if not sticky:
                    del self.breakpoints[pc]
                    if not self.breakpoints:
                        self._breakteardown()
        state["pc"] = pc
        #A stop inside a call we started is not a new interrupted context: the one to restore is still the one the call was made from.
        if self._callpad is None:
            self._snapshot(state)
        return {"pc": pc, "reason": reason, "cause": cause, "sticky": sticky, "state": state}
    def _rearmpending(self, timeout=None):
        #Answers whether it stepped: step() wants that as its step, startcont() wants it hidden.
        pc = self.getreg("pc")
        if pc not in self.breakpoints:
            return False
        (saved, sticky) = self.breakpoints[pc]
        if not sticky:
            return False
        #The real instruction has to execute before the trap can go back over it.
        self.flushcode()
        self._stepraw(timeout)
        self._armbreak(pc)
        self.codedirty = True
        return True
    def step(self, timeout=None):
        #One request, one instruction: the rearm's step is this one, when it happened.
        if not self._rearmpending(timeout):
            self.flushcode()
            self._stepraw(timeout)
        return self._stopped(expectstep=True)
    def stepn(self, count, timeout=None):
        return [self.step(timeout) for i in range(count)]
    def startcont(self):
        self._rearmpending()
        self.flushcode()
        self.frameregs = None
        self._resume()
        return
    def cont(self, timeout=None):
        self.startcont()
        return self.waitstop(timeout)
    def waitstop(self, timeout=None):
        self._waitstop(timeout)
        return self._stopped()
