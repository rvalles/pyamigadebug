from AmigaDebugger import AmigaDebugger
import time
import struct
import traceback
class SAD(AmigaDebugger):
    #Four more than the base: exec v39+'s Debug() consumes a longword of user stack, see call().
    CALLFRAMESIZE = 20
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
        self.serper = 372
        self.baudrate = 9600
        self.serial.baudrate = self.baudrate
        #self.serial.stopbits = 1
        self.needsync = False
        self._sync()
        self.sadbug = self.checksadbug()
        if self.sadbug and self.debug:
            print("Bugged SAD. Enabling workarounds.")
        self.sadcmd = {name: struct.pack(">B", value - (1 if (self.sadbug and value) else 0)) for (name, value) in self.sadcmdbook}
        self.execbase = self.peek32(0x4)
        self.execdebug = self.execbase - 114
        self.checkcallframe()
        self._ctxframe = self._get_context_frame()
        return
    def _sync(self):
        self.serial.timeout=0.1
        while True:
            if self.syncabort:
                if self.syncabort.is_set():
                    exit(1)
            if (c := self.serial.read(1)) != b'S':
                #print(c)
                continue
            if self.serial.read(1) != b'A':
                continue
            if self.serial.read(1) != b'D':
                continue
            c = self.serial.read(1)
            if c == b'\xBF':
                self.entry = "NMI"
                break
            elif c == b'\x3F':
                self.entry = "Debug()"
                break
            elif c == b'\x21':
                self.entry = "Crash"
                break
            continue
        self.serial.timeout=None
        self.needsync = False
        return
    def sync(self):
        self._sync()
        return
    def checksadbug(self):
        self.serial.write(b"\xAF\x05\x00\xFC\x00\x00")
        self.serial.flush()
        bugged = False
        response = self.serial.read(2)
        if self.debug:
            print(f"SAD test response: {response}")
        if response == b"\x00\x06":
            bugged = True
        self._sync()
        return bugged
    def _flush(self):
        #Only resume() leaves a sync owing, and draining will not do since the banner may not have arrived yet, leaving the next command to read it as its own reply -- observed as $5341443F in the context frame's register fields.
        #Every command path reaches _flush() first, so this is the one place to honour it.
        if self.needsync:
            self._sync()
        while self.serial.in_waiting:
            while self.serial.in_waiting:
                self.serial.read(1)
            time.sleep(0.002)
        return
    def peek32(self, addr):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['READ_LONG'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        value = struct.unpack(">I", self.serial.read(4))[0]
        self._sync()
        return value
    def peek16(self, addr):
        if self.sadbug:
            valuebytes = self._readmem(addr, 2)
            value = struct.unpack(">H", valuebytes)[0]
            return value
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['READ_WORD'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        value = struct.unpack(">H", self.serial.read(2))[0]
        self._sync()
        return value
    def peek8(self, addr):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['READ_BYTE'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        value = struct.unpack(">B", self.serial.read(1))[0]
        self._sync()
        return value
    def poke32(self, addr, value):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['WRITE_LONG'])
        self.serial.write(struct.pack(">I", addr))
        if value < 0:
            self.serial.write(struct.pack(">i", value))
        else:
            self.serial.write(struct.pack(">I", value))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        self._sync()
        return
    def poke16(self, addr, value):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['WRITE_WORD'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.write(struct.pack(">H", value))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        self._sync()
        return
    def poke8(self, addr, value):
        if self.sadbug:
            valuebytes = struct.pack(">B", value)
            self._writemem(addr, valuebytes)
            return
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['WRITE_BYTE'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.write(struct.pack(">B", value))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        self._sync()
        return
    def _readmem(self, addr, size):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['READ_ARRAY'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.write(struct.pack(">I", size))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        buf = self.serial.read(size)
        self._sync()
        return buf
    def _writemem(self, addr, buf):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['WRITE_ARRAY'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.write(struct.pack(">I", len(buf)))
        self.serial.flush()
        ack = self.serial.read(2)
        self.serial.write(buf)
        self.serial.flush()
        res1 = self.serial.read(2)
        self._sync()
        return buf
    def nop(self):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['NOP'])
        self.serial.flush()
        return
    def _jsr(self, addr):
        self._flush()
        if self.debug:
            print(f"Calling {hex(addr)}.")
        self.serial.write(b'\xAF' + self.sadcmd['CALL_ADDRESS'])
        self.serial.write(struct.pack(">I", addr))
        self.serial.flush()
        ack = self.serial.read(2)
        return
    def resume(self):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['RETURN_TO_SYSTEM'] + b'\0\0\0\0')
        ack = self.serial.read(2)
        #No _sync() here unlike every other command: the machine is running, and its banner only arrives if something re-enters the debugger. Owe it instead.
        self.needsync = True
        return
    def reboot(self):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['RESET'] + b'\xFF\xFF\xFF\xFF')
        #Command is only ACK'd if the CPU is slow enough (68000@7 is), as SAD doesn't wait for TSRE before rebooting.
        #Therefore, do not bother waiting.
        #ack = self.serial.read(1)
        return
    def go(self, addr):
        ctx = self._ctxframe
        self.poke32(ctx + self.SAD_PC, addr)
        self.resume()
        return
    def call(self, addr):
        if self.debug:
            print(f"SAD Calling {hex(addr)}.")
        #v39+'s Debug() takes the longword above the caller's stack as the PC its RTE will use, so without a spare one it eats the real return address and USP climbs 4 bytes a call.
        #Feed it the PC the frame already had and the call is transparent.
        resumepc = self.getreg("pc")
        sp = self.getreg("sp") - self.CALLFRAMESIZE
        self.setreg("sp", sp)
        self._writemem(sp, self._callframe(sp) + struct.pack(">I", resumepc))
        self.go(addr)
        return
    def _get_context_frame(self):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['GET_CONTEXT_FRAME'])
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        addr = struct.unpack(">I", self.serial.read(4))[0]
        if self.debug:
            print(f"Context frame at {hex(addr)}")
        self._sync()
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
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['TURN_ON_SINGLE'])
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        clobbered = self.serial.read(4)
        self._sync()
        return oldvec
    def _turnoffsingle(self, oldvec):
        self._flush()
        self.serial.write(b'\xAF' + self.sadcmd['TURN_OFF_SINGLE'])
        self.serial.write(struct.pack(">I", oldvec))
        self.serial.flush()
        ack = self.serial.read(2)
        res1 = self.serial.read(2)
        value = struct.unpack(">I", self.serial.read(4))[0]
        self._sync()
        return value
    def _stubaddr(self):
        #SAD has no breakpoint command, so we borrow the entry stub it installs on the trace vector.
        vbr = self._vbr()
        oldvec = self._turnonsingle()
        stub = self.peek32(vbr + self.VEC_TRACE)
        self._turnoffsingle(oldvec)
        return stub
    def _armbreak(self, addr):
        if self._oldtrap15 is None:
            vbr = self._vbr()
            self._oldtrap15 = self.peek32(vbr + self.VEC_TRAP15)
            #Every TRAP #15 in the machine enters SAD while this is hooked, not just ours.
            self.poke32(vbr + self.VEC_TRAP15, self._stubaddr())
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
        if self._oldtrap15 is None:
            return
        self.poke32(self._vbr() + self.VEC_TRAP15, self._oldtrap15)
        self._oldtrap15 = None
        return
    def _stepraw(self, timeout=None):
        oldvec = self._turnonsingle()
        self.resume()
        self._waitstop(timeout)
        self._turnoffsingle(oldvec)
        return
    def _waitstop(self, timeout=None):
        #timeout is ignored: _sync() blocks until the banner arrives, bounded only by syncabort.
        self._sync()
        #Every re-entry builds a fresh frame on the supervisor stack, so the cached address is stale.
        self._ctxframe = self._get_context_frame()
        return
    def _stopcause(self, state):
        cause = state["xcpt"]
        if cause == 0x3F:
            return ("ambiguous", cause)
        return ("exception", cause)
