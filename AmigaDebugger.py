import struct
class DebuggerLinkError(RuntimeError):
    #The link stalled mid-reply, or a reply did not match framing that was known in advance.
    pass
class AmigaDebugger(object):
    #A halted debugger answers in milliseconds or never, and this bounds the gap between bytes rather than the whole read, so no size-aware budget is needed.
    iotimeout = 5.0
    BREAKOPCODE = 0x4E4F
    #Fake return address plus the 12-byte stub it points at, see _callframe().
    CALLFRAMESIZE = 16
    #True when the debugger itself restores the opcode and backs the PC up before we see the stop.
    autoclears = False
    maxbreaks = None
    #Set by checkcallframe() when Debug() could not be verified: attaching still works, calling does not.
    callframeerror = None
    DEBUGANCHOR = b'\x2f\x0d\x4b\xfa' #move.l a5,-(sp) / lea d(pc),a5
    DEBUGJMP = 0x4EEEFFE2 #jmp -30(a6), the form that leaves Supervisor's own return in place
    DEBUGJSR = 0x4EAEFFE2 #jsr -30(a6), the form whose landing consumes a user-stack longword
    def __init__(self):
        self.readmem = self._fallbackreadmem
        self.writemem = self._fallbackwritemem
        self.readstr = self._fallbackreadstr
        self.breakpoints = {}
        return
    def _settimeout(self, value):
        #pyserial reconfigures the port on every assignment, and a reconfigure mid-transfer loses bytes: setting an already-current value cost 244 bytes of a 4096-byte read.
        if self.serial.timeout != value:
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
    def _readuntil(self, marker, what, timeout=None, who=None):
        #who names whatever is actually talking, since a running snippet leaves the debugger out of the picture entirely.
        old = self._bounded(timeout)
        buf = b''
        try:
            while not buf.endswith(marker):
                c = self.serial.read(1)
                if not c:
                    raise DebuggerLinkError(f"{who or self.debugger}: link stalled waiting for {marker!r} in {what} after {len(buf)} bytes, ending {buf[-16:]!r}")
                buf += c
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
        old = self._bounded(settle)
        buf = b''
        try:
            while chunk := self.serial.read(256):
                buf += chunk
        finally:
            self._settimeout(old)
        return buf
    def _fallbackreadmem(self, addr, size):
        print(f"AmigaDebugger Fallback readmem {addr} {size}")
        if not size:
            return b''
        startaddr = addr & ~1
        buf = b''
        for pos in range(startaddr, addr + size, 2):
            buf += struct.pack(">H", self.peek16(pos))
            if not pos % 0x1000:
                print(f'{pos:x}')
        return buf[(addr & 1):(addr & 1) + size]
    def _fallbackwritemem(self, addr, buf):
        print(f"AmigaDebugger Fallback writemem {addr} {len(buf)}")
        if not len(buf):
            return
        if(addr & 1):
            self.poke8(addr, buf[0])
            buf = buf[1:]
            addr += 1
        for (w, i) in [(buf[i:i + 2], i) for i in range(0, len(buf) - 1, 2)]:
            self.poke16(addr + i, struct.unpack(">H", w)[0])
        if len(buf) & 1:
            print(addr, len(buf), buf[-1:])
            self.poke8(addr + len(buf) - 1, buf[-1])
        return
    def _fallbackreadstr(self, addr):
        s = b''
        while c := self.peek8(addr):
            s += bytes([c])
            addr += 1
        return s
    def isreg(self, reg):
        if reg.lower() in ['a0', 'a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7', 'sp', 'pc', 'sr', 'd0', 'd1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7']:
            return True
        return False
    def regwidth(self, reg):
        return 2 if reg.lower() == "sr" else 4
    def _callframe(self, sp):
        #Debug() reaches supervisor mode through Supervisor(), which needs a6 = ExecBase, so the callee's rts lands on a stub that reloads it rather than requiring a callee to preserve it.
        #Living on the user stack means nothing has to be allocated, and it drops its own bytes before jumping, so the stack ends where it started.
        return struct.pack(">IIII", sp + 4, 0x2C780004, 0x4FEF000C, 0x4EEEFF8E) #movea.l $4,a6 / lea 12(sp),sp / jmp -114(a6)
    def checkcallframe(self):
        #A crashed machine is exactly when a debugger is most wanted, and peeks still work when Debug() does not, so record the verdict and let callargs() refuse rather than blocking the attach.
        try:
            self._checkcallframe()
            self.callframeerror = None
        except RuntimeError as e:
            self.callframeerror = str(e)
            print(f"WARNING: {e}")
            print("WARNING: attaching read-only; calls are refused until this is resolved.")
        return
    def _checkcallframe(self):
        #CALLFRAMESIZE depends on what the running Debug() does to the user stack: v39 and v40 reach Supervisor() with a jsr whose landing eats the longword it pushed, every other version jmps and eats nothing.
        #Read it off the running machine rather than trusting the version pairing, since an unrecognised Debug() would corrupt USP four bytes per call and guru with the PC wandering to zero.
        if (lvo := self.peek16(self.execbase - 114)) != 0x4EF9:
            raise RuntimeError(f"Debug() LVO is {lvo:04x}, not a jmp abs.l; cannot verify the call frame.")
        debug = self.peek32(self.execbase - 112)
        code = self.readmem(debug, 10)
        if code[0:4] != self.DEBUGANCHOR:
            raise RuntimeError(f"Debug() at {debug:08x} opens with {code[0:4].hex()}, not the expected {self.DEBUGANCHOR.hex()}.")
        branch = struct.unpack(">I", code[6:10])[0]
        land = debug + 4 + struct.unpack(">H", code[4:6])[0]
        if branch == self.DEBUGJSR:
            wanted, shape = 20, self.readmem(land, 10)[8:10] == b'\x58\x8d' #addq.l #4,a5
        elif branch == self.DEBUGJMP:
            wanted, shape = 16, self.readmem(land, 2) == b'\x4e\x6d' #move.l usp,a5
        else:
            raise RuntimeError(f"Debug() at {debug:08x} reaches Supervisor() with {branch:08x}, neither jmp nor jsr -30(a6).")
        if not shape:
            raise RuntimeError(f"Debug()'s landing at {land:08x} does not match its {'jsr' if wanted == 20 else 'jmp'} entry; refusing to call.")
        if self.CALLFRAMESIZE != wanted:
            raise RuntimeError(f"Debug() at {debug:08x} wants CALLFRAMESIZE {wanted}, {type(self).__name__} uses {self.CALLFRAMESIZE}.")
        return
    def callargs(self, **kwargs):
        if self.callframeerror:
            raise RuntimeError(f"Refusing to call: {self.callframeerror}")
        addr = kwargs["addr"]
        if "result" in kwargs:
            resultreg = kwargs["result"]
        else:
            resultreg = False
        if "time" in kwargs:
            timecall = kwargs["time"]
        else:
            timecall = False
        for (reg, value) in kwargs.items():
            if not self.isreg(reg):
                continue
            self.setreg(reg, value)
        if timecall:
            self.calltime(addr)
        else:
            self.call(addr)
        if resultreg:
            self.sync()
            value = self.getreg(resultreg)
            return value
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
        self.breakpoints[addr] = (saved, sticky)
        return
    def clearbreak(self, addr):
        if addr not in self.breakpoints:
            raise ValueError(f"No breakpoint at {hex(addr)}.")
        (saved, sticky) = self.breakpoints.pop(addr)
        self._disarmbreak(addr, saved)
        if not self.breakpoints:
            self._breakteardown()
        return
    def clearallbreaks(self):
        for addr in list(self.breakpoints):
            self.clearbreak(addr)
        return
    def listbreaks(self):
        return {addr: sticky for (addr, (saved, sticky)) in self.breakpoints.items()}
    def _breakteardown(self):
        return
    def _stopped(self, expectstep=False):
        state = self.getmachinestate()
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
        sticky = None
        if reason == "breakpoint":
            bpaddr = pc if self.autoclears else pc - 2
            #A TRAP #15 nobody asked us to plant, or one already consumed, is not ours to unwind.
            if bpaddr not in self.breakpoints:
                reason = "trap"
            else:
                pc = bpaddr
                (saved, sticky) = self.breakpoints[pc]
                if not self.autoclears:
                    self.setreg("pc", pc)
                    self._disarmbreak(pc, saved)
                if not sticky:
                    del self.breakpoints[pc]
                    if not self.breakpoints:
                        self._breakteardown()
        return {"pc": pc, "reason": reason, "cause": cause, "sticky": sticky, "state": state}
    def _rearmpending(self):
        pc = self.getreg("pc")
        if pc not in self.breakpoints:
            return
        (saved, sticky) = self.breakpoints[pc]
        if not sticky:
            return
        #The real instruction has to execute before the trap can go back over it.
        self._stepraw()
        self._armbreak(pc)
        return
    def step(self, timeout=None):
        self._rearmpending()
        self._stepraw(timeout)
        return self._stopped(expectstep=True)
    def stepn(self, count, timeout=None):
        return [self.step(timeout) for i in range(count)]
    def cont(self, timeout=None):
        self._rearmpending()
        self.resume()
        self._waitstop(timeout)
        return self._stopped()
    def waitstop(self, timeout=None):
        self._waitstop(timeout)
        return self._stopped()
