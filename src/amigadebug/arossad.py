import sys
from .debugger import AmigaDebugger, DebuggerCallError, DebuggerLinkError
from .stublayout import AROSMAGIC, AROSVBRTAG, AROS_HELDVBR, AROS_GIVEVBR, AROS_MAGIC, AROS_FRAME, AROS_CAUSE, AROS_USP, AROS_RETURN, AROS_PROMOTE, AROS_TRAP, AROS_TRACE, AROS_ORIGTRAP, AROS_ORIGTRACE, AROS_STACK, AROS_STACKSIZE, AROSFRAME_REGS, AROSFRAME_SR, AROSFRAME_PC, CALLSTACKSIZE
import re
import struct
import time
class NoFrame(DebuggerCallError):
    #An entry without our stub's frame has no registers to reach. Nothing went wrong on the wire, so the CLI gives the message alone.
    pass
class AROSSAD(AmigaDebugger):
    #AROS m68k's own debugger, which calls itself SAD. Nothing to do with Commodore's SAD in sad.py: that one speaks a binary $AF protocol at 9600, this is line-oriented ASCII at 115200 and shares only the three letters.
    #The name is theirs, not ours: it appears throughout its own output and once in the autodoc for exec.library/Debug(), "Runs SAD - internal debuger".
    #Whole source is rom/exec/debug_internal.c, small enough to read, and documented nowhere in the AROS tree.
    #A parked AROS SAD is SILENT: unlike Commodore's it never re-prompts, so nothing arrives unbidden and every read is the answer to something we sent.
    CALLPADCAUSE = 47
    #A kicked AROS on a 7 MHz A500: a peek 11 ms, a call 396 ms, the move 0.73s.
    (MOVEAFTER, EXCHANGEBYTES, CALLEXCHANGES) = (66, 13, 36)
    #The pad returns through TRAP #15, which under AROS belongs to its own exception table, so the vector is borrowed for the duration of a call exactly as SAD borrows it.
    autoclears = False
    #DebugInit() programs SERPER for 115200 and nothing resets it per entry, so this is the resting rate for the whole session.
    serper = 30
    baudrate = 115200
    synctimeout = 6.0
    #A bare CR at the prompt is an empty command: every strcmp fails and it answers with the unknown-command line, which makes it the safe way to provoke a silent debugger.
    WAKECHAR = 0x0D
    #One character is 87us at this rate and the echo costs at least that, so a per-character deadline this size is already thousands of character times.
    echotimeout = 1.0
    #A dump line is three characters per byte plus a header, so the line limit has to clear the largest RA we ask for.
    readlimit = 16384
    #The most bytes asked of one RA. Sixteen per output line, and the reply is about three times the payload.
    #Sized from measurement rather than guessed: RA loops over its count with no cap and echoes nothing back on the reply, so a read costs a round trip per command character and nothing per byte returned.
    READCHUNK = 1024
    PROMPT = re.compile(rb'SAD\((-?\d+),(-?\d+)\)>$')
    VEC_TRAP15 = 0xBC
    VEC_TRACE = 0x24
    #Bit 15 of SR on a 68000 and 68010, which trace every instruction; a 68020 splits it into T1/T0 and this is still its trace-all.
    TRACEBIT = 0x8000
    MEMF_PUBLIC = 1
    #RI is the only thing that reports where Debug's own return address sits, which is the slot promotion has to overwrite.
    RETURNSLOT = re.compile(r"Return address after SAD exit: ([0-9A-Fa-f]+) \(on stack address ([0-9A-Fa-f]+)\)")
    ALLOCATED = re.compile(r"Allocated at 0x([0-9A-Fa-f]+)")
    FREED = re.compile(r"Freed at 0x([0-9A-Fa-f]+)")
    #More than the twenty characters of the longest command we send, so no half-typed line can survive a sync.
    SYNCERASE = 24
    def __init__(self, **kwargs):
        super().__init__()
        if not "serial" in kwargs:
            raise ValueError()
        self.serial = kwargs["serial"]
        if "Debug" in kwargs:
            self.debug = kwargs["Debug"]
        else:
            self.debug = False
        if "syncabort" in kwargs:
            self.syncabort = kwargs["syncabort"]
        else:
            self.syncabort = False
        self.debugger = "AROSSAD"
        self.readmem = self._readmem
        self.writemem = self._writemem
        self.serial.baudrate = self.baudrate
        self.needsync = False
        self.entry = None
        self.banner = None
        self._oldtrap15 = None
        self._trap15doubt = False
        self.promoted = None
        self._oldtrace = None
        self._ownscallstack = False
        self.stub = None
        self.frame = None
        self.cause = None
        self.nestprompt = None
        self.sync()
        self.execbase = self.peek32(0x4)
        #AROS's Debug is AROS_SLIB_ENTRY(Debug,Exec,19), and 19 * 6 is the same LVO the Commodore ROMs use.
        self.execdebug = self.execbase - 114
        self._locateframe()
        self._snapshot()
        self._checknestcounts()
        self._checkstrandedpad()
        return
    def _ready(self):
        if self.needsync:
            self.sync()
        return
    def _backout(self, accepted):
        #A half-sent command that a CR then commits would write garbage to real memory, so the accepted characters are erased one at a time.
        #Exactly as many as were accepted and no more: a backspace at column zero produces no echo at all and would strand the pacing waiting for one.
        for _ in range(accepted):
            self.serial.write(b'\x08')
            self.serial.flush()
            try:
                self._read(3, "backspace echo", self.echotimeout)
            except DebuggerLinkError:
                return False
        self.serial.write(b'\r')
        self.serial.flush()
        return True
    def _sendline(self, text, at=None):
        try:
            return self._typeline(text, at)
        except KeyboardInterrupt:
            #A break leaves the line half typed, where the next command's CR would commit it; the sync it now owes erases it first.
            self.needsync = True
            raise
    def _typeline(self, text, at=None):
        #One character at a time, each waiting for its own echo. GetK polls RawMayGetChar with no buffering and the receive register holds a single byte, so anything sent while the debugger echoes the previous character is dropped.
        #With at, a time.time(), the CR that makes the line act is held until half the last echo's round trip before it, and how late it went is answered.
        accepted = 0
        for char in text.encode("ascii"):
            sent = time.monotonic()
            self.serial.write(bytes([char]))
            self.serial.flush()
            try:
                back = self._read(1, f"echo of {text!r}", self.echotimeout)
            except DebuggerLinkError:
                #A stall leaves everything the editor did accept sitting in the line, where the next CR would commit it as a command.
                self._backout(accepted)
                raise
            if back != bytes([char]):
                self._backout(accepted)
                raise DebuggerLinkError(f"AROSSAD: sent {bytes([char])!r} in {text!r} and got {back!r} back, so the line editor is not where we think it is.")
            accepted += 1
        late = None
        if at is not None:
            due = at - (time.monotonic() - sent) / 2
            if (wait := due - time.time()) > 0:
                time.sleep(wait)
            late = time.time() - due
        #The terminating CR is never echoed: the reader breaks out of its loop before echoing, and answers with CR LF instead.
        self.serial.write(b'\r')
        self.serial.flush()
        return late
    def _readprompt(self, what, timeout=None, deadline=None):
        old = self._bounded(timeout)
        buf = b''
        try:
            while True:
                #One blocking byte to make progress, then whatever else has already landed. Reading a byte at a time is free when each costs a round trip, but on a local port it is about 0.22ms per reply byte and is what stops a large RA scaling with its payload.
                chunk = self.serial.read(1)
                if not chunk:
                    raise DebuggerLinkError(f"AROSSAD: no prompt after {what} in {len(buf)} bytes, ending {buf[-32:]!r}")
                #A peer that keeps sending something else never lets the timeout run out.
                if deadline is not None and time.monotonic() > deadline:
                    raise DebuggerLinkError(f"AROSSAD: no prompt after {what} in time, among {len(buf)} bytes of something else ending {buf[-32:]!r}")
                if waiting := self.serial.in_waiting:
                    chunk += self.serial.read(waiting)
                buf += chunk
                if len(buf) > self.readlimit:
                    raise DebuggerLinkError(f"AROSSAD: {len(buf)} bytes and no prompt after {what}, ending {buf[-32:]!r}")
                if b'>' in chunk and (found := self.PROMPT.search(buf)):
                    #The prompt carries SysBase's two nesting counters on every command, so nothing has to ask for them separately.
                    self.nestprompt = (int(found.group(2)), int(found.group(1)))
                    return buf[:found.start()]
        except KeyboardInterrupt:
            #The rest of this reply would be read as the next command's echo.
            self.needsync = True
            raise
        finally:
            self._settimeout(old)
    def _command(self, text, what=None, timeout=None):
        self._ready()
        self._sendline(text)
        return self._readprompt(what or repr(text), timeout).decode("ascii", "replace")
    def sync(self):
        #Nothing arrives unbidden from a parked AROS SAD, so the drain only clears what a previous command left, and the bare CR is what proves the line editor is listening.
        self._drain()
        #An abandoned session leaves its half-typed command in the line editor, where a bare CR would commit it, and a stranded WB/WW/WL prefix commits a write to whatever address it had got as far as.
        #Erased one at a time like everything else we send: a burst is swallowed by the same single-byte receive register that makes the pacing necessary at all, so most of it never arrives.
        #Three characters come back for a backspace that erased something and none at all for one at column zero, so the first silent one is the proof the line is clean.
        for _ in range(self.SYNCERASE):
            self.serial.write(b'\x08')
            self.serial.flush()
            try:
                self._read(3, "backspace echo", self.echotimeout)
            except DebuggerLinkError:
                break
        self._sendline("")
        reply = self._readprompt("sync", self.synctimeout, deadline=time.monotonic() + self.synctimeout)
        if b"Type HE for help" not in reply:
            raise DebuggerLinkError(f"AROSSAD: a bare CR answered {reply[-64:]!r} rather than the unknown-command line, so this is not an AROS SAD prompt.")
        self.needsync = False
        return
    def _readnestcounts(self):
        #The prompt already reported them, in the opposite order to the one the base wants.
        return self.nestprompt
    def _value(self, reply, what, width):
        #Every read echoes back the address it was given, so a reply that does not name what we asked for is a stale one rather than an answer.
        if not (found := re.search(r"at 0x([0-9A-Fa-f]+): ([0-9A-Fa-f]+)", reply)):
            raise DebuggerLinkError(f"Unparseable {what}: {reply!r}")
        return (int(found.group(1), 16), int(found.group(2), 16))
    def _readat(self, command, addr, what, width):
        reply = self._command(f"{command} {addr:X}", what)
        (got, value) = self._value(reply, what, width)
        if got != addr:
            raise DebuggerLinkError(f"Unparseable {what}: asked for {addr:08X} and the reply names {got:08X}")
        return value
    def _writeat(self, command, addr, value, what, width, at=None):
        self._ready()
        late = self._sendline(f"{command} {addr:X} {value:X}", at)
        reply = self._readprompt(what).decode("ascii", "replace")
        (got, back) = self._value(reply, what, width)
        if got != addr or back != value:
            raise DebuggerLinkError(f"Unparseable {what}: wrote {value:0{width * 2}X} to {addr:08X} and the reply names {back:X} at {got:08X}")
        return late
    def peek8(self, addr):
        return self._insist(f"peek8 {hex(addr)}", lambda: self._readat("RB", addr, "peek8", 1))
    def peek16(self, addr):
        if addr & 1:
            #RW dereferences a UWORD pointer, so an odd address would address-error the machine on a 68000 or 68010. RA reads bytes and does not care.
            return int.from_bytes(self._readmem(addr, 2), "big")
        return self._insist(f"peek16 {hex(addr)}", lambda: self._readat("RW", addr, "peek16", 2))
    def peek32(self, addr):
        if addr & 1:
            return int.from_bytes(self._readmem(addr, 4), "big")
        return self._insist(f"peek32 {hex(addr)}", lambda: self._readat("RL", addr, "peek32", 4))
    def poke8(self, addr, value):
        return self._insist(f"poke8 {hex(addr)}", lambda: self._writeat("WB", addr, value & 0xFF, "poke8", 1))
    def poke8at(self, addr, value, at):
        #As poke8, landing as near at, a time.time(), as the link allows: AROS SAD writes when the command line's CR arrives. Answers how late the CR went, in seconds.
        return self._insist(f"poke8 {hex(addr)}", lambda: self._writeat("WB", addr, value & 0xFF, "poke8", 1, at))
    def poke16(self, addr, value):
        if addr & 1:
            return self._writemem(addr, struct.pack(">H", value & 0xFFFF))
        return self._insist(f"poke16 {hex(addr)}", lambda: self._writeat("WW", addr, value & 0xFFFF, "poke16", 2))
    def poke32(self, addr, value):
        if addr & 1:
            return self._writemem(addr, struct.pack(">I", value & 0xFFFFFFFF))
        return self._insist(f"poke32 {hex(addr)}", lambda: self._writeat("WL", addr, value & 0xFFFFFFFF, "poke32", 4))
    def allocatememory(self, size, requirements=None):
        #AM is AllocVec inside SAD's own handler, which is what lets an entry with no register frame get memory at all: nothing has to be called on the Amiga's behalf.
        #AllocMem guards the free lists with an inline Forbid taken before the first list dereference, so TDNestCnt at rest is proof that nobody is part way through editing one.
        tdnest = self._readnestcounts()[1]
        if tdnest != -1:
            raise DebuggerCallError(f"AROSSAD: refusing to allocate with TDNestCnt {tdnest}: the interrupted code holds a Forbid, which may be AllocMem's own, and allocating there would edit a half-updated free list. Re-enter somewhere else.")
        reply = self._command(f"AM {size:X} {self.MEMF_PUBLIC if requirements is None else requirements:X}", "AM")
        if not (found := self.ALLOCATED.search(reply)):
            raise DebuggerLinkError(f"AROSSAD: AM answered {reply[-64:]!r} rather than naming an address.")
        addr = int(found.group(1), 16)
        if not addr:
            raise BufferError(f"AROSSAD: AM could not allocate {size} bytes.")
        return addr
    def freememory(self, addr):
        #FreeVec, so the block carries its own size and passing one would be wrong.
        reply = self._command(f"FM {addr:X}", "FM")
        if not (found := self.FREED.search(reply)) or int(found.group(1), 16) != addr:
            raise DebuggerLinkError(f"AROSSAD: FM answered {reply[-64:]!r} rather than confirming {addr:08X}.")
        return
    def _readmemonce(self, addr, size):
        reply = self._command(f"RA {addr:X} {size:X}", f"readmem {hex(addr)} {hex(size)}")
        if not (found := re.search(r"from 0x([0-9A-Fa-f]+) \(size=0x([0-9A-Fa-f]+)\)", reply)):
            raise DebuggerLinkError(f"Unparseable readmem header: {reply[:64]!r}")
        if (int(found.group(1), 16), int(found.group(2), 16)) != (addr, size):
            raise DebuggerLinkError(f"Unparseable readmem: asked for {size:X} at {addr:08X} and the reply names {found.group(2)} at {found.group(1)}")
        octets = re.findall(r"\b([0-9A-Fa-f]{2})\b", reply[found.end():])
        if len(octets) != size:
            raise DebuggerLinkError(f"Unparseable readmem: wanted {size} bytes at {addr:08X} and got {len(octets)}")
        return bytes(int(each, 16) for each in octets)
    def _readmem(self, addr, size):
        out = b''
        while len(out) < size:
            want = min(self.READCHUNK, size - len(out))
            here = addr + len(out)
            out += self._insist(f"readmem {hex(here)} {hex(want)}", lambda: self._readmemonce(here, want))
        return out
    def _writemem(self, addr, buf):
        #Longwords wherever alignment allows, since each command costs a round trip per character and the payload rate is the whole cost of a write.
        #Read first and skip what already agrees: a byte read in bulk costs a fraction of a byte written, and the structures we write are largely zeros over memory that is already zero. The 110-byte call task is 27 longwords of which 12 are zero.
        have = self._readmem(addr, len(buf))
        offset = 0
        while offset < len(buf):
            here = addr + offset
            left = len(buf) - offset
            size = 4 if not here & 1 and left >= 4 else 2 if not here & 1 and left >= 2 else 1
            want = buf[offset:offset + size]
            if want != have[offset:offset + size]:
                if size == 4:
                    self.poke32(here, struct.unpack(">I", want)[0])
                elif size == 2:
                    self.poke16(here, struct.unpack(">H", want)[0])
                else:
                    self.poke8(here, want[0])
            offset += size
        return
    def _locateframe(self):
        #The stub deposits a pointer to the frame it built, because AROS offers nothing: RI prints et_RegFrame, the saved frame, which is all zeros for a task that has never been switched out.
        self.stub = None
        self.frame = None
        self.cause = None
        self.entry = None
        vector = self.peek32(0x7C)
        if not vector or vector & 1:
            print(f"NOTE: {self.debugger}: no entry stub of ours is installed, so this entry carries no register frame. Registers read zero and calls are refused. Install one with 'nmi install'.", file=sys.stderr)
            return None
        #Magic, frame and cause are consecutive, and this runs at every stop, so one RA is worth more than the three reads it replaces.
        #Sliced by the offsets rather than by hand, so moving a field in stublayout changes what is read instead of silently reading the wrong thing.
        blob = self._readmem(vector + AROS_MAGIC, AROS_CAUSE + 4 - AROS_MAGIC)
        (magic, frame, cause) = (struct.unpack_from(">I", blob, off - AROS_MAGIC)[0] for off in (AROS_MAGIC, AROS_FRAME, AROS_CAUSE))
        if magic != AROSMAGIC:
            print(f"NOTE: {self.debugger}: no entry stub of ours is installed, so this entry carries no register frame. Registers read zero and calls are refused. Install one with 'nmi install'.", file=sys.stderr)
            return None
        self.stub = vector
        #Zero means the stub is installed but we did not come in through it, and the longword below a frame of ours is the jsr's return address, which tells a live frame from a stale pointer.
        if not frame or self.peek32(frame - 4) != vector + AROS_RETURN:
            print(f"NOTE: {self.debugger}: the entry stub is installed at {vector:#x} but this entry did not come in through it, so it carries no register frame until a session that calls promotes it.", file=sys.stderr)
            return None
        self.frame = frame
        self.cause = cause
        self.entry = {9: "trace", 31: "NMI", 47: "TRAP #15"}.get(cause, hex(cause))
        return frame
    def getmachinestate(self):
        #One RA covers the movem area and the exception frame's SR and PC together, which is the whole state in a single command.
        if self.frame is None:
            #An entry that did not come through our stub has no frame to read, which the attach said out loud: the base only needs the keys to exist until a call or a resume asks for real ones.
            return {"d": [0] * 8, "a": [0] * 7, "usp": 0, "pc": 0, "sr": 0, "xcpt": 0}
        blob = self._readmem(self.frame, AROSFRAME_PC + 4)
        regs = list(struct.unpack(">15I", blob[AROSFRAME_REGS:AROSFRAME_REGS + 60]))
        state = {"d": regs[0:8], "a": regs[8:15]}
        state["sr"] = struct.unpack(">H", blob[AROSFRAME_SR:AROSFRAME_SR + 2])[0]
        state["pc"] = struct.unpack(">I", blob[AROSFRAME_PC:AROSFRAME_PC + 4])[0]
        state["usp"] = self.peek32(self.stub + AROS_USP)
        state["xcpt"] = self.cause
        return state
    def calledbytask(self):
        #A plain Debug() entry has no frame to tell by, nor one to call from.
        return self.frame is not None and super().calledbytask()
    def _debugreturn(self):
        #A promoted entry's frame is the caller's own, stopped after its call.
        return self.context["pc"]
    def _writecontext(self, ctx):
        if self.frame is None:
            #A frameless entry never handed us registers to change, so there is nothing to put back.
            return
        #One RA covers the whole frame, and at a round trip per character a resume that changed nothing must not pay for seventeen writes.
        want = struct.pack(">15IHI", *ctx["d"], *ctx["a"], ctx["sr"], ctx["pc"])
        have = self._readmem(self.frame, len(want))
        for index in range(15):
            span = slice(index * 4, index * 4 + 4)
            if want[span] != have[span]:
                self.poke32(self.frame + AROSFRAME_REGS + index * 4, struct.unpack(">I", want[span])[0])
        if want[AROSFRAME_SR:AROSFRAME_SR + 2] != have[AROSFRAME_SR:AROSFRAME_SR + 2]:
            self.poke16(self.frame + AROSFRAME_SR, ctx["sr"])
        if want[AROSFRAME_PC:AROSFRAME_PC + 4] != have[AROSFRAME_PC:AROSFRAME_PC + 4]:
            self.poke32(self.frame + AROSFRAME_PC, ctx["pc"])
        if self.peek32(self.stub + AROS_USP) != ctx["usp"]:
            self.poke32(self.stub + AROS_USP, ctx["usp"])
        return
    def _regaddr(self, reg):
        if self.frame is None:
            raise NoFrame(f"AROSSAD: no register frame to reach {reg} through. This entry did not come in through our stub, so install one and enter again.")
        reg = reg.lower()
        if reg in ("sp", "a7", "usp"):
            #A7 in the frame is the supervisor stack we are standing on; the register the interrupted code will resume with is the USP the stub saved.
            return (self.stub + AROS_USP, 4)
        if reg == "pc":
            return (self.frame + AROSFRAME_PC, 4)
        if reg == "sr":
            return (self.frame + AROSFRAME_SR, 2)
        if reg[0] in "da" and reg[1:].isdigit():
            index = int(reg[1:]) + (0 if reg[0] == "d" else 8)
            if 0 <= index < 15:
                return (self.frame + AROSFRAME_REGS + index * 4, 4)
        raise DebuggerCallError(f"AROSSAD: {reg} is not a register this frame holds.")
    def getreg(self, reg):
        (addr, width) = self._regaddr(reg)
        return self.peek16(addr) if width == 2 else self.peek32(addr)
    def setreg(self, reg, value):
        self.frameregs = None
        (addr, width) = self._regaddr(reg)
        return self.poke16(addr, value) if width == 2 else self.poke32(addr, value)
    def promote(self):
        #A plain Debug() entry, from the bootblock or an AROS crash or "Debug" typed at a CLI, arrives with no exception frame at all: no registers to read, and no stack of ours to build a call pad on.
        #Pointing Debug's own return slot at the stub's trap pad and quitting brings the machine straight back through TRAP #15, which builds a frame at the depth the caller was already using, and that frame is what makes calls reachable from an entry that had none.
        if self.frame is not None:
            return self.frame
        if self.stub is None:
            raise DebuggerCallError("AROSSAD: no entry stub is installed, so there is nothing to promote through. Install one with 'nmi install'.")
        reply = self._command("RI", "RI")
        if not (found := self.RETURNSLOT.search(reply)):
            raise DebuggerLinkError(f"AROSSAD: RI did not report where Debug's return address sits, so there is no slot to promote through: {reply[-120:]!r}")
        (ret, slot) = (int(found.group(1), 16), int(found.group(2), 16))
        if self.peek32(slot) != ret:
            raise DebuggerLinkError(f"AROSSAD: RI names {ret:08X} at {slot:08X} but that address holds {self.peek32(slot):08X}, so the slot is not what it says.")
        #Borrowed before the pad is armed, since reaching the stub's trap entry is the pad's whole purpose.
        self._trap15hook()
        self.poke32(slot, self.stub + AROS_PROMOTE)
        self._resume()
        try:
            self._waitstop(timeout=self.synctimeout)
        except (DebuggerLinkError, TimeoutError) as error:
            self._endstopscan()
            raise DebuggerLinkError(f"{error}. If VBR has moved, as AROS's C:SetPatch moves it on a 68010 or later unless run with NOVBRMOVE, the pad's TRAP #15 reached AROS's own handler instead of the stub.") from None
        if self.frame is None:
            raise DebuggerLinkError("AROSSAD: the promote pad did not come back through the stub, so the machine is sitting on a trap that never arrived.")
        #The pad's second instruction branches to itself, so resuming without this would spin there forever, and Debug() returns like any other call, so its caller expects only the registers the ABI preserves.
        self.setreg("pc", ret)
        self._snapshot()
        self.promoted = ret
        return self.frame
    def _borrowedstacktop(self):
        #An entry with no frame of ours reports zeros for every register, and a zero is not a stack pointer to build a return pad under.
        if self.frame is None:
            raise DebuggerCallError("AROSSAD: refusing to call from an entry that carries no register frame. Install the stub with 'nmi install' and enter through it.")
        return super()._borrowedstacktop()
    def _findcallstack(self):
        #The stack installed alongside the stub, which is what a supervisor entry calls on: the interrupted task's own is not free below its USP.
        if self.stub is None:
            return None
        (addr, size) = (self.peek32(self.stub + AROS_STACK), self.peek32(self.stub + AROS_STACKSIZE))
        if not addr or not size:
            return None
        self.callstackbase = addr
        self.callstack = addr + size
        return self.callstack
    def _ownedstackrange(self):
        #Also when this session made no call of its own: the stub's stack is where an earlier session's calls ran, and a resume is usually a separate invocation from the work.
        if (owned := super()._ownedstackrange()) is not None:
            return owned
        if self.stub is None:
            return None
        (addr, size) = (self.peek32(self.stub + AROS_STACK), self.peek32(self.stub + AROS_STACKSIZE))
        if not addr or not size:
            return None
        return (addr, addr + size)
    def _makecallstack(self):
        #Only reached when the stub carries no stack of its own, since AM allocates inside the debugger's handler and needs no call to do it.
        if self.callstack is not None:
            raise RuntimeError("AROSSAD: a call stack is already open.")
        addr = self.allocatememory(CALLSTACKSIZE)
        (self.callstackbase, self.callstack, self._ownscallstack) = (addr, addr + CALLSTACKSIZE, True)
        return self.callstack
    def releasecallstack(self):
        #Only what _makecallstack() allocated is ours to give back; the stub's own stack belongs to whoever installed it.
        if not self._ownscallstack:
            return
        self.freememory(self.callstackbase)
        (self.callstack, self.callstackbase, self._ownscallstack) = (None, None, False)
        return
    def _trap15hook(self):
        #The call pad returns through TRAP #15, which under AROS reaches its own exception dispatcher and then an Alert, so the vector is borrowed exactly as SAD borrows it.
        #Absolute: AROS's own C:SetPatch moves VBR on a 68010+ unless given NOVBRMOVE, and the stub and our tools zero it around AROS's Debug(), which keeps it.
        if self._oldtrap15 is not None and not self._trap15doubt:
            return
        if self.stub is None:
            raise DebuggerCallError("AROSSAD: no entry stub is installed, so there is nothing to point TRAP #15 at. Install one with 'nmi install'.")
        if self._oldtrap15 is None:
            current = self.peek32(self.VEC_TRAP15)
            if current == self.stub + AROS_TRAP:
                #Already ours, from a session that died before it could give the vector back. Saving what is there now would record the stub as the original and lose the real one for good.
                self._oldtrap15 = self.peek32(self.stub + AROS_ORIGTRAP)
                return
            self._oldtrap15 = current
        #A break inside these writes, or the unhook's, leaves nobody knowing which vector is there, so the next hook writes its own again rather than take it for done, as SAD's does (#386).
        self._trap15doubt = True
        #Kept in the stub as well, so a session that dies mid-call leaves the next one something to put back.
        self.poke32(self.stub + AROS_ORIGTRAP, self._oldtrap15)
        #Every TRAP #15 in the machine enters the debugger while this is hooked, not just ours.
        self.poke32(self.VEC_TRAP15, self.stub + AROS_TRAP)
        self._trap15doubt = False
        return
    def _trap15unhook(self):
        if self._oldtrap15 is None:
            return
        self._trap15doubt = True
        self.poke32(self.VEC_TRAP15, self._oldtrap15)
        #None after a failed call's re-entry found the vector at 0 rewritten, which AROS's own handler did to the moved-VBR NMI stays of #391.
        if self.stub is not None:
            self.poke32(self.stub + AROS_ORIGTRAP, 0)
        self._oldtrap15 = None
        self._trap15doubt = False
        return
    def _tracehook(self):
        #Vector 9, borrowed the same way and for the same reason as TRAP #15: the stub already has a trace entry point that stamps cause 9.
        if self._oldtrace is not None:
            return
        if self.stub is None:
            raise DebuggerCallError("AROSSAD: no entry stub is installed, so there is nothing to point the trace vector at. Install one with 'nmi install'.")
        current = self.peek32(self.VEC_TRACE)
        if current == self.stub + AROS_TRACE:
            #Ours already, from a session that died before giving it back. Saving it now would record the stub as the original.
            self._oldtrace = self.peek32(self.stub + AROS_ORIGTRACE)
            return
        self._oldtrace = current
        self.poke32(self.stub + AROS_ORIGTRACE, self._oldtrace)
        self.poke32(self.VEC_TRACE, self.stub + AROS_TRACE)
        return
    def _traceunhook(self):
        if self._oldtrace is None:
            return
        self.poke32(self.VEC_TRACE, self._oldtrace)
        if self.stub is not None:
            self.poke32(self.stub + AROS_ORIGTRACE, 0)
        self._oldtrace = None
        return
    def _stepraw(self, timeout=None):
        #AROS has no single-step command of its own, so the T bit in the frame we are about to rte from is the entire mechanism, and vector 9 has to be ours before it can fire.
        self._tracehook()
        self.setreg("sr", self.getreg("sr") | self.TRACEBIT)
        try:
            self._resume()
            self._waitstop(timeout)
        finally:
            #Given back straight away: a trace vector left borrowed sends the next stray trace anywhere.
            self._traceunhook()
        #The frame the trace built carries the T bit that produced it, and rte'ing from that would step again forever.
        if self.frame is not None:
            self.setreg("sr", self.getreg("sr") & ~self.TRACEBIT)
        return
    def _armbreak(self, addr):
        #A breakpoint is the same TRAP #15 the call pad uses, so it needs the same vector, and the hook is already the session's.
        self._trap15hook()
        saved = self.peek16(addr)
        self.poke16(addr, self.BREAKOPCODE)
        if self.peek16(addr) != self.BREAKOPCODE:
            raise RuntimeError(f"AROSSAD: breakpoint at {hex(addr)} did not take; not writable RAM?")
        return saved
    def _disarmbreak(self, addr, saved):
        self.poke16(addr, saved)
        return
    def _callsetup(self):
        self._trap15hook()
        return
    def _callteardown(self):
        #Deliberately nothing. The vector is borrowed for the session rather than per call, since hooking and unhooking it costs five commands, a fifth of a call, and between calls the machine is parked and executing nothing at all, so holding it open exposes no window that was not already open while our own called code ran.
        #restorecontext() is what gives it back, and both ways out of a session pass through there.
        return
    def restorecontext(self, registers=True):
        #Kept while a breakpoint is registered, which is the same TRAP #15 and may fire after the hand-back.
        if not self.breakpoints:
            self._trap15unhook()
        return super().restorecontext(registers)
    def _handback(self):
        #A VBR our stub held at entry goes back on this exit alone; a stub of an older build has neither slot, and a frameless stay does not leave through the stub at all.
        if self.frame is None:
            return
        (held, _, tag) = struct.unpack(">III", self._readmem(self.stub + AROS_HELDVBR, 12))
        if tag == AROSVBRTAG and held:
            self.poke32(self.stub + AROS_GIVEVBR, held)
        return
    def _resume(self):
        #QT compares its argument with strcmp against "00000000", so the zeros are not decoration and a bare QT is simply not the quit command.
        self._sendline("QT 00000000")
        #Read here rather than left in flight: QT announces itself before KrnReleaseInput hands the port back, and a snippet transfer reads a fixed count straight off the wire, so those bytes would be taken as the first of the data.
        #A write survived it only because it handshakes for an S first, which skips whatever precedes it; a read has no such marker and silently returns the banner followed by short data.
        self._readuntil(b"Quitting SAD...\r\n", "the quit banner", who="QT")
        #No prompt follows: the machine runs on, so the sync is owed until something re-enters.
        self.needsync = True
        #The frame lived on the supervisor stack we just returned through, and the stub cleared its own pointer on the way out.
        (self.frame, self.cause, self.entry) = (None, None, None)
        return
    def go(self, addr):
        self.setreg("pc", addr)
        self._resume()
        return
    def _waitstop(self, timeout=None):
        #Waiting for the machine to re-enter, not for a reply, so a timeout of None genuinely means as long as the resumed code runs.
        #Nothing is put back until the prompt is whole: a polled caller comes back after a TimeoutError, as from ROM-Wack and SAD, and what has arrived of the banner has to survive to its next slice.
        self._beginstopscan(timeout)
        while not (found := self.PROMPT.search(self._stopscan)):
            if not (chunk := self.serial.read(1)):
                raise TimeoutError("Timed out waiting for AROS's SAD to stop.")
            if waiting := self.serial.in_waiting:
                chunk += self.serial.read(waiting)
            self._stopscan += chunk
            if len(self._stopscan) > self.readlimit:
                (seen, tail) = (len(self._stopscan), self._stopscan[-32:])
                self._endstopscan()
                raise DebuggerLinkError(f"AROSSAD: {seen} bytes and no prompt after re-entry, ending {tail!r}")
        self.nestprompt = (int(found.group(2)), int(found.group(1)))
        self.banner = self._stopscan[:found.start()].decode("ascii", "replace")
        self._endstopscan()
        self.needsync = False
        #Every entry builds its own frame at whatever depth it interrupted, so the one the last entry left is stale.
        self._locateframe()
        return
    def _waitcall(self):
        self._waitstop()
        return
    def _stopcause(self, state):
        #The same numbers ROM-Wack reports because they are the vector numbers themselves, one per entry point of the stub.
        cause = state["xcpt"]
        if cause == 47:
            return ("breakpoint", cause)
        if cause == 9:
            return ("step", cause)
        return ("exception", cause)
    def reboot(self):
        self._sendline("RE AAAAAAAA")
        self.needsync = True
        return
    def coldreboot(self):
        return self.reboot()
