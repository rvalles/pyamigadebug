#import sys
from AmigaDebugger import AmigaDebugger
import re
import time
import struct
class RomWack(AmigaDebugger):
    #ROM-Wack restores the opcode, backs the PC over the trap and frees the slot before the prompt.
    autoclears = True
    #The ROM has 16 slots; one is kept back for task #23's return pad.
    maxbreaks = 15
    #The private area holds the context frame pointer at +$84 on 34.5 and +$86 on 37.175. Probe both and let the match identify the ROM, which needs no version table.
    WACKBASE = 0x200
    FRAMEPTROFFSETS = (0x84, 0x86)
    def __init__(self, **kwargs):
        super().__init__()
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
        self.debugger = "RomWack"
        self.regsre1 = re.compile(r'PC: ([0-9A-F]{6,8}) +SR: ([0-9A-F]{4}) +USP: ([0-9A-F]{6,8}) +SSP: ([0-9A-F]{6,8}) +(XCPT|TRAP)+: ([0-9A-F]{4,8}) +TASK: ([0-9A-F]{6,8})')
        self.regsre2 = re.compile(r'DR:+((?: [0-9A-F]{8}){8})')
        self.regsre3 = re.compile(r'AR:+((?: [0-9A-F]{8}){7})')
        self.readmem = self._readmem
        self.writemem = self._writemem
        self.serper = 372 #romwack rawioinit() puts 372 in SERPER
        self.baudrate = 9600
        self.serial.baudrate = self.baudrate
        self.needsync = False
        self.frameptroff = None
        self.sync()
        self.execbase = self.peek32(0x4)
        self.execdebug = self.execbase - 114
        self.checkcallframe()
        return
    def _ready(self):
        #RawPutChar keeps only XOFF and DEL of what it polls while printing, so a command issued before the re-entry banner is out gets swallowed. sync() is the only proof the line editor is listening.
        if self.needsync:
            self.sync()
        return
    def sync(self):
        while self.serial.in_waiting:
            self.serial.read(1)
        while True:
            if self.serial.in_waiting:
                if self.serial.read(1) == b'_':
                    break
                else:
                    continue
            time.sleep(0.01)
            self.serial.write(b'_')
            self.serial.flush()
            if self.syncabort:
                if self.syncabort.is_set():
                    exit(1)
        while self.serial.in_waiting:
            self.serial.read(1)
        self.serial.write(b'\r')
        self.serial.flush()
        while self.serial.read(1) != b'\n':
            pass
        while self.serial.read(1) != b'\n':
            pass
        self.needsync = False
        return
    def _matchregs(self, regexp, what):
        line = self.serial.readline().decode(errors="replace")
        match = regexp.match(line)
        if not match:
            raise RuntimeError(f"Unparseable regs {what} line: {line!r}")
        return match
    def getmachinestate(self):
        machinestate = {}
        #regs is only parseable from a clean prompt, and a resumed session leaves an unread banner
        #and register dump behind it.
        self.sync()
        self.serial.write(b'regs\r')
        self.serial.readline()
        match = self._matchregs(self.regsre1, "header")
        (machinestate["pc"], machinestate["sr"], machinestate["usp"], machinestate["ssp"], machinestate["xcpt"], machinestate["task"]) = [int(x, 16) for x in match.group(1, 2, 3, 4, 6, 7)]
        machinestate["d"] = [int(x, 16) for x in self._matchregs(self.regsre2, "DR").group(1).split(' ')[1:]]
        machinestate["a"] = [int(x, 16) for x in self._matchregs(self.regsre3, "AR").group(1).split(' ')[1:]]
        self.serial.readline()
        return machinestate
    def peek16(self, addr):
        self._ready()
        self.serial.write(b':2\r')
        self.serial.readline()
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        value = int(self.serial.readline().split(b' ')[1], 16)
        return value
    def poke16(self, addr, value):
        self._ready()
        self.serial.write(b':0\r')
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        self.serial.write(b'=')
        self.serial.flush()
        while self.serial.read(1) != b'=':
            pass
        self.serial.write(f'{value:0>4x}\r'.encode("ascii"))
        self.serial.readline()
        return
    def peek32(self, addr):
        self._ready()
        self.serial.write(b':4\r')
        self.serial.readline()
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        value = int(b"".join(self.serial.readline().split(b' ')[1:3]), 16)
        return value
    def poke32(self, addr, value):
        self._ready()
        self.serial.write(b':0\r')
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        self.serial.write(b'alter\r')
        while (ch := self.serial.read(1)) != b'=':
            pass
        word = value >> 16
        self.serial.write(f'{word:0>4x}\r'.encode("ascii"))
        while self.serial.read(1) != b'=':
            pass
        word = value & 0xFFFF
        self.serial.write(f'{word:0>4x}\r'.encode("ascii"))
        while self.serial.read(1) != b'=':
            pass
        self.serial.write(b'\r')
        self.serial.readline()
        return
    def peek8(self, addr):
        if addr & 1:
            value = self.peek16(addr & 0xFFFFFFFE) & 0xFF
        else:
            value = self.peek16(addr) >> 8
        return value
    def poke8(self, addr, value):
        self._ready()
        self.serial.write(b':4\r')
        self.serial.readline()
        self.serial.readline()
        if addr & 1:
            self.serial.write(f'{hex(addr&0xFFFFFFFE)[2:]}\r'.encode("ascii"))
            self.serial.readline()
        else:
            self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
            self.serial.readline()
        old = self.serial.readline().split(b' ')[1]
        if addr & 1:
            new = old[:2] + "{0:0>2x}".format(value).encode("ascii")
        else:
            new = "{0:0>2x}".format(value).encode("ascii") + old[2:]
        self.serial.write(b'=')
        self.serial.flush()
        while self.serial.read(1) != b'=':
            pass
        self.serial.write(new + b'\r')
        self.serial.readline()
        self.serial.readline()
        return
    def _readmem(self, addr, size):
        self._ready()
        words = 0
        start = addr & ~1
        end = addr + size
        end += end & 1
        totalwords = (end - start) // 2
        if addr & 1 and not size & 1:
            workaround = 1
        else:
            workaround = 0
        self.serial.write(b':0\r')
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        buf = b''
        self.serial.write(f':{hex(size+workaround)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        for i in range(0, totalwords // 8):
            words = self.serial.readline().split(b' ')[1:]
            for j in range(0, 8):
                value = int(words[j], 16)
                buf += struct.pack(">H", value)
        remainingwords = totalwords % 8
        if remainingwords:
            words = self.serial.readline().split(b' ')[1:]
            for j in range(0, remainingwords):
                value = int(words[j], 16)
                buf += struct.pack(">H", value)
        self.serial.write(b':0\r')
        self.serial.readline()
        if start != addr:
            buf = buf[1:]
        if len(buf) == (size + 1):
            buf = buf[:-1]
        return buf
    def _writemem(self, addr, buf):
        self._ready()
        size = len(buf)
        endaddr = addr + size
        if self.debug:
            print(f"romwack writemem {addr} {size}")
        if(addr & 1):
            self.poke8(addr, buf[0])
            buf = buf[1:]
            addr += 1
        self.serial.write(b':0\r')
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        self.serial.write(b'alter\r')
        self.serial.readline()
        for word in [buf[i:i + 2] for i in range(0, len(buf) - 1, 2)]:
            word = struct.unpack(">H", word)[0]
            while self.serial.read(1) != b'=':
                pass
            self.serial.write(f'{word:0>4x}\r'.encode("ascii"))
            addr += 2
            self.serial.readline()
        while self.serial.read(1) != b'=':
            pass
        self.serial.write(b'\r')
        self.serial.readline()
        if addr != endaddr:
            if self.debug:
                print(f'romwack writemem even end poke8: {hex(addr)} {hex(endaddr)} {hex(buf[-1])}')
            self.poke8(addr, buf[-1])
        return
    def getreg(self, reg):
        self._ready()
        #The ! command only accepts D, A and U, so PC and SR have to come out of regs.
        if reg.lower() in ("pc", "sr"):
            return self.getmachinestate()[reg.lower()]
        if reg.lower() == "a7" or reg.lower() == "sp":
            reg = "u"
        self.serial.write(f'!{reg}'.encode("ascii"))
        self.serial.flush()
        buf = b""
        while (c := self.serial.read(1)) != b'=':
            buf += c
        self.serial.write(b'\r')
        self.serial.readline()
        value = int(buf.split(b' ')[1].decode("ascii"), 16)
        return value
    def setreg(self, reg, value):
        self._ready()
        if reg.lower() == "pc":
            self.poke32(self._framebase(), value)
            return
        if reg.lower() == "sr":
            self.poke16(self._framebase() + 4, value)
            return
        if reg.lower() == "a7" or reg.lower() == "sp":
            reg = "u"
        self.serial.write(f'!{reg}'.encode("ascii"))
        self.serial.flush()
        while self.serial.read(1) != b'=':
            pass
        self.serial.write(f'{value:0>8x}\r'.encode("ascii"))
        self.serial.readline()
        return
    def go(self, addr):
        self._ready()
        self.serial.write(b':0\r')
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        self.serial.write(b'go\r')
        while self.serial.read(1) != b'o':
            pass
        #Whatever runs now re-enters through Debug() and prints an unread banner and register dump, and anything sent before that is out gets eaten, so owe a sync.
        self.needsync = True
        return
    def __call(self, addr):
        if self.debug:
            print(f"RomWack calling {hex(addr)}.")
        sp = self.getreg("sp") - self.CALLFRAMESIZE
        self.setreg("sp", sp)
        self._writemem(sp, self._callframe(sp))
        self.go(addr)
        return
    def call(self, addr):
        self.__call(addr)
        return
    def calltime(self, addr):
        self.__call(addr)
        start = time.monotonic()
        print(f'Call start: {start}s')
        while not self.serial.in_waiting:
            pass
        end = time.monotonic()
        print(f'Call end: {end}s\ndiff {end-start}s')
        return
    def resume(self):
        self._ready()
        self.serial.write(b'resume\r')
        self.serial.read(6)
        #A resume that lands back in the debugger, on a nested entry or a breakpoint, leaves the same unread banner behind as a call does.
        self.needsync = True
        return
    def reboot(self):
        self._ready()
        self.serial.write(b'ig\r')
        self.serial.read(2)
        return
    def _framebase(self):
        #regs' SSP is the context frame's +$0A, which points at the exception frame's SR word, so the
        #frame starts $56 earlier. The exit path copies frame+$00 and frame+$04 into the RTE slots,
        #which makes them the only writable PC and SR.
        ssp = self.getmachinestate()["ssp"]
        base = ssp - 0x56
        if base & 1:
            raise ValueError(f"Refusing to touch the context frame: base {hex(base)} from ssp {hex(ssp)} is odd.")
        #Confirm against RomWack's own frame pointer rather than guessing where RAM is: the old range check assumed a 24-bit space and refused any accelerator with its stacks in fast RAM.
        #Still catches what that check was really for, a garbage ssp from a desynced regs read.
        if self.frameptroff is not None:
            if self.peek32(self.WACKBASE + self.frameptroff) == base:
                return base
            raise ValueError(f"Refusing to touch the context frame: base {hex(base)} from ssp {hex(ssp)} disagrees with RomWack's own pointer.")
        for off in self.FRAMEPTROFFSETS:
            if self.peek32(self.WACKBASE + off) == base:
                self.frameptroff = off
                return base
        #An unmapped ROM revision, so fall back to a plain sanity check over the full 32-bit space.
        if not 0x400 <= base < 0x100000000:
            raise ValueError(f"Refusing to touch the context frame: base {hex(base)} from ssp {hex(ssp)} is implausible.")
        return base
    def _setcurrent(self, addr):
        self._ready()
        self.serial.write(b':0\r')
        self.serial.readline()
        self.serial.write(f'{hex(addr)[2:]}\r'.encode("ascii"))
        self.serial.readline()
        return
    def _armbreak(self, addr):
        saved = self.peek16(addr)
        self._setcurrent(addr)
        self.serial.write(b'set\r')
        self.sync()
        #set writes over the target word, so it silently does nothing on ROM. The slot is taken
        #either way, so give it back before complaining.
        if self.peek16(addr) != self.BREAKOPCODE:
            self._disarmbreak(addr, saved)
            raise RuntimeError(f"Breakpoint at {hex(addr)} did not take; not writable RAM?")
        return saved
    def _disarmbreak(self, addr, saved):
        self._setcurrent(addr)
        self.serial.write(b'clear\r')
        self.sync()
        if self.peek16(addr) != saved:
            self.poke16(addr, saved)
        return
    def _stepraw(self, timeout=None):
        self._ready()
        self.serial.write(b'\t')
        self.serial.flush()
        self._waitstop(timeout)
        return
    def _waitstop(self, timeout=None):
        self.serial.timeout = timeout
        seen = b''
        while not seen.endswith(b'rom-wack'):
            c = self.serial.read(1)
            if not c:
                self.serial.timeout = None
                raise TimeoutError("Timed out waiting for RomWack to stop.")
            seen = (seen + c)[-8:]
        self.serial.timeout = None
        #The banner is followed by an unsolicited register dump; sync eats it.
        self.sync()
        return
    def _stopcause(self, state):
        cause = state["xcpt"]
        if cause == 0x2F:
            return ("breakpoint", cause)
        if cause == 9:
            return ("step", cause)
        if cause == 0:
            return ("debug", cause)
        return ("exception", cause)
