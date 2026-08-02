import struct
class AmigaDebugger(object):
    BREAKOPCODE = 0x4E4F
    #True when the debugger itself restores the opcode and backs the PC up before we see the stop.
    autoclears = False
    maxbreaks = None
    def __init__(self):
        self.readmem = self._fallbackreadmem
        self.writemem = self._fallbackwritemem
        self.readstr = self._fallbackreadstr
        self.breakpoints = {}
        return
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
    def callargs(self, **kwargs):
        addr = kwargs["addr"]
        #The callee's rts falls into Debug(), which needs a6 still holding ExecBase. The plain
        #ExecBase-114 execdebug does not reload it, so a non-exec base reaches Debug() as garbage.
        if "a6" in kwargs and kwargs["a6"] != self.execbase and self.execdebug == (self.execbase - 114):
            raise ValueError(f"Refusing to call with a6={hex(kwargs['a6'])}: returning into Debug() needs a6=ExecBase ({hex(self.execbase)}). Build an AmigaSnippets first, which installs asm/debug.o as execdebug and reloads a6.")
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
        #SAD reports the same reason byte for a Debug() call, a trace and our own TRAP #15, and the
        #wire carries nothing else to tell them apart. Stopping exactly two bytes past one of our
        #breakpoints for any other reason will therefore be misread as that breakpoint firing.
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
