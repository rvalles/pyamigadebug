#import sys
import sys
from .debugger import AmigaDebugger, DebuggerCallError, DebuggerLinkError
from .stublayout import CALLSTACKSIZE, NMIMAGIC, NMI_MAGIC, NMI_STACK, NMI_STACKSIZE
import collections
import re
import struct
import time
class RomWack(AmigaDebugger):
    #ROM-Wack restores the opcode, backs the PC over the trap and frees the slot before the prompt.
    autoclears = True
    maxbreaks = 16
    CALLPADCAUSE = 0x2F
    #The ROM's 1.3 on a 7 MHz A500: a peek 74 ms, a call 1.7s, the move 2.7s; a kicked 37.175 within 6% of each.
    (MOVEAFTER, EXCHANGEBYTES, CALLEXCHANGES) = (36, 14, 23)
    #Context frame offsets: PC and SR are the copies the exit path feeds its RTE, +$16 is the movem area it reloads D0-D7/A0-A6 from.
    FRAME_PC = 0x00
    FRAME_SR = 0x04
    FRAME_USP = 0x06
    FRAME_REGS = 0x16
    #Index into that movem area, which is D0-D7 then A0-A6 in order.
    #Built from a list of pairs rather than merged displays: MicroPython does not implement ** inside a display, and this tree is kept portable to it (#84).
    REGINDEX = dict([(f"d{n}", n) for n in range(8)] + [(f"a{n}", 8 + n) for n in range(7)])
    #Bootstrapping a stack means calling exec for it, so the constants that needs live here, as SAD's MEMF_PUBLIC does.
    MEMF_PUBLIC = 1
    LVOALLOCMEM = -198
    LVOFREEMEM = -210
    #The scratch the bootstrap call itself stands on, taken out of the bottom of exec's own system stack.
    SCRATCHSIZE = 512
    SYSSTKUPPER = 54
    SYSSTKLOWER = 58
    #The private area holds the context frame pointer at +$7E on 0.7, +$84 on 34.5 and +$86 on 37.175. Probe them all and let the match identify the ROM, which needs no version table.
    WACKBASE = 0x200
    FRAMEPTROFFSETS = (0x7e, 0x84, 0x86)
    #Where each ROM keeps INTENAR & $8801 from its entry, keyed like the frame pointer: 34.5 fc23f0, 37.175 f82dd6. 0.7 is unread, so it keeps ROM-Wack's own behaviour.
    INTENASAVEOFFSETS = {0x84: 0xea, 0x86: 0xec}
    #The custom chips, whose write-only registers latch the floating bus when the CPU reads them.
    CUSTOM = 0xDFF000
    #The character whose break-in leaves the stale D0 that _resumefixups() has to clear.
    DELCHAR = 0x7F
    #34.5 and later cancel the typed line with ^X, which also backs out of a value prompt or alter mode without answering it.
    #0.7 has no line-cancel and makes ^X single step, so there a CR has to run the '_' as a command instead.
    SYNCESCAPES = (b'_\x18', b'_\r')
    #A letter after the '_' tells one ping's echo from another's. None is a hex digit and no symbol starts with one, so a ping that loses its '_' still runs nothing.
    PINGMARKS = b'hjkmnopqtvwxyz'
    #Attempts per escape before trying the next: a ROM that knows one answers it at once.
    escaperetries = 4
    #Same dialect split: 34.5 and later step on TAB, which 0.7 does not know, and 0.7 steps on ^X.
    STEPCHARS = {b'_\x18': b'\t', b'_\r': b'\x18'}
    #A ping is answered straight away, so an attach that has not landed in this long is not going to.
    synctimeout = 6.0
    #Interrupts may be on: from the attach until the hold has read or switched them off, and again from its release.
    _live = True
    serper = 372 #romwack rawioinit() puts 372 in SERPER
    baudrate = 9600
    #What to poke at a machine that will enter through a bootblock. optdebug tests SERDATR's RBF, which any byte sets, and only RawPutChar cares which: a DEL left pending when the bootblock calls Debug() is taken as a fresh request, and since it re-tests a stale D0 without ever reading the port, the entries nest a frame deeper each time until the supervisor stack is gone. Measured 2026-08-24: DEL gave pc 0xb200000.
    #Not NUL either: one reaching a parked line editor faults ROM-Wack at a wild address, and the alert that follows reboots the machine. XON is the byte RawPutChar's flow control already expects to mean nothing, and a parked ROM-Wack answers it with silence.
    WAKECHAR = 0x11
    #How long sync() waits for one ping to come back before sending another, not a deadline: see _ping().
    #Scaled like the drain: a fixed bound under the round trip retries on a reply that was only late, and off-LAN measures 278ms against this floor.
    PINGTIMEOUT = 0.2
    PINGTIMEOUTRTT = 3.0
    #Quiet a drain treats as proof the ROM has stopped talking, never below this multiple of the measured round trip.
    #A relay ships whole batches, so a settle shorter than the gap between them ends inside the stream; the floor only binds on transports fast enough not to batch.
    SYNCSETTLE = 0.02
    SYNCSETTLERTT = 1.5
    #Held over a window: one slow sample would otherwise set the floor for every drain left in the session.
    SYNCRTTSAMPLES = 8
    #Silence after a go that means no banner is coming soon: a recovery already read it, or the call runs long. Only then does pinging take over.
    CALLQUIET = 3.0
    CALLQUIETRTT = 10.0
    #An entry banner is the rom-wack line, on 37.175 a blank line, then the dump's PC:, DR:, AR: and SF: lines.
    BANNERLINES = 8
    BANNERSTARTS = (b'PC:', b'DR:', b'AR:', b'SF:')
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
        self.readstr = self._readstr
        self.serial.baudrate = self.baudrate
        self.needsync = False
        self.frameptroff = None
        self._intena = None
        self._intenadirty = False
        self.syncescape = None
        (self.pingmark, self.pinged) = (0, b'_')
        self.linkrtt = 0.0
        #Positional, because MicroPython's deque rejects maxlen as a keyword and this spelling is valid on both.
        self.rttwindow = collections.deque((), self.SYNCRTTSAMPLES)
        self._ssp = None
        self._verifiedssp = None
        self._verifiedbase = None
        self._ownstack = None
        #A host killed between a word and its CR leaves the word open, and the sync escape's ^X would make an open ':' dump with that host's last address.
        self._endword("attach")
        self.sync()
        #ROM-Wack polls Paula's one-byte receive buffer at the entry's own mask, as SAD does, so an interrupt server outlasting a byte time loses a typed character.
        #The frame size change after its read of INTENAR dumps from there, at most that and INTREQR, which read without effect.
        self._holdinterrupts()
        self._live = False
        try:
            self.execbase = self.peek32(0x4)
            self.execdebug = self.execbase - 114
            self._snapshot()
            self._checknestcounts()
            self._checkstrandedpad()
        except BaseException:
            #No object reaches the caller to release them through.
            try:
                self.releaseinterrupts()
            except Exception as error:
                print(f"NOTE: RomWack: the attach failed and so did switching interrupts back on: {error}", file=sys.stderr)
            raise
        return
    def _ready(self):
        #RawPutChar keeps only XOFF and DEL of what it polls while printing, so a command issued before the re-entry banner is out gets swallowed. sync() is the only proof the line editor is listening.
        if self.needsync:
            self.sync()
        return
    def _insist(self, what, fn, fatal=DebuggerCallError):
        try:
            return super()._insist(what, fn, fatal)
        except KeyboardInterrupt:
            #A break leaves a reply unread or a value prompt open, and the next command would take the one for its echo and type into the other.
            self.needsync = True
            raise
    def _ping(self, what):
        #'_' is echoed only by the line editor, never by RawPutChar's output loop, and the escape that follows it answers one line terminator at the main prompt at any frame size.
        #Sent as one unit the reply is a marker only our own exchange can have produced, and swallowing any part of it just costs another round.
        #A bare '_' is not a synchronisation point on its own: one ping's echo is another's to the letter, so an answer still on its way passes for the next ping's. The mark makes each echo its own ping's.
        #Match the LF alone and let the caller check what precedes it, since 37.175 terminates a line with CR CR LF and Hyperion 47.111 with CR LF.
        #Once an escape has answered, stay on it: sending the ^X one to 0.7 single steps the target.
        candidates = (self.syncescape,) if self.syncescape else self.SYNCESCAPES
        giveup = time.monotonic() + self.syncdeadline
        while True:
            for escape in candidates:
                outstanding = 0
                for _attempt in range(self.escaperetries):
                    #The line cancel takes the mark; 0.7's CR would run it as a word, so there the '_' goes alone.
                    self.pingmark = (self.pingmark + 1) % len(self.PINGMARKS)
                    self.pinged = b'_' + (self.PINGMARKS[self.pingmark:self.pingmark + 1] if escape.endswith(b'\x18') else b'')
                    sent = time.monotonic()
                    self.serial.write(self.pinged + escape[1:])
                    self.serial.flush()
                    outstanding += 1
                    try:
                        #Whatever comes before this ping's own echo is older, the tail of a reply or the answer to a ping given up on: a silence does not show a reply is over where a link holds part of it back.
                        while True:
                            echoed = self._readuntil(b'\n', what, self._pingtimeout(), deadline=sent + self._pingtimeout())[:-1]
                            if echoed.rstrip(b'\r').endswith(self.pinged) or self._isbanner(echoed):
                                break
                    except DebuggerLinkError:
                        #No answer means the machine is running, not that the link is bad, so this is a poll interval and not a deadline.
                        continue
                    if self._isbanner(echoed):
                        #The machine re-entered while pinging: nothing more goes out until its banner is over.
                        self._finishbanner(echoed + b'\n')
                        continue
                    if outstanding == 1:
                        #Only a ping answered at the first asking times the link.
                        self.rttwindow.append(time.monotonic() - sent)
                        self.linkrtt = max(self.rttwindow)
                    self.syncescape = escape
                    if escape.endswith(b'\r'):
                        #This escape runs the '_' as a command, so the ROM's complaint trails the terminator.
                        self._drain(max(0.05, self._syncsettle()))
                    return echoed
            #A whole rotation always completes before giving up, so a short timeout cannot hide the fallback escape.
            if self.syncabort:
                if self.syncabort.is_set():
                    raise DebuggerLinkError(f"RomWack: no reply to any sync escape in {what}. The machine is not at a prompt, or this ROM's line editor answers neither {b' nor '.join(candidates)!r}.")
            if time.monotonic() > giveup:
                raise DebuggerLinkError(f"RomWack: no reply to any sync escape in {what} after {self.syncdeadline}s. The machine is not at a prompt, or this ROM's line editor answers neither {b' nor '.join(candidates)!r}.")
    def sync(self, tries=4):
        #Residue outlives a drain when a transport batches: silence is not proof the ROM has stopped talking.
        #The check stays strict; repeating the exchange lets a merely late stream settle instead of failing the session.
        for attempt in range(tries):
            if self._synconce():
                return
        raise DebuggerLinkError(f"RomWack: sync could not get a clean pair of pings in {tries} tries. The machine may not be at a prompt.")
    def _pingtimeout(self):
        return max(self.PINGTIMEOUT, self.PINGTIMEOUTRTT * self.linkrtt)
    def _isbanner(self, line):
        return b'rom-wack' in line or line.strip(b'\r\n ').startswith(self.BANNERSTARTS)
    def _readbanner(self, seen=b''):
        #Nothing may be sent until an entry banner is over: RawPutChar discards what it polls while printing, so an escape can lose its second byte there and leave a lone ^X at the prompt.
        #It ends with the line after AR:, which getmachinestate reads as the dump's last and which is SF: on 34.5 and 37.175. seen is whatever of it has already been read, a partial last line included.
        lines = seen.split(b'\n')
        (partial, after) = (lines.pop(), False)
        for line in lines:
            if after or line.strip(b'\r ').startswith(b'SF:'):
                return
            after = line.strip(b'\r ').startswith(b'AR:')
        for _ in range(self.BANNERLINES):
            line = partial + self._readline("entry banner")
            if after or line.strip(b'\r\n ').startswith(b'SF:'):
                return
            (partial, after) = (b'', line.strip(b'\r\n ').startswith(b'AR:'))
        raise DebuggerLinkError(f"RomWack: no end to an entry banner within {self.BANNERLINES} lines, the last {line!r}")
    def _finishbanner(self, buf):
        #From the last rom-wack line, or else the first dump line: a drain can hold the end of one banner and the start of the next.
        lines = buf.split(b'\n')
        marks = [n for (n, line) in enumerate(lines) if b'rom-wack' in line]
        dumps = [n for (n, line) in enumerate(lines) if self._isbanner(line)]
        if not dumps:
            return
        try:
            self._readbanner(b'\n'.join(lines[marks[-1] if marks else dumps[0]:]))
        except DebuggerLinkError:
            #Not a banner after all, or one of a shape not seen before: the pings sort it out as they always have.
            pass
        return
    def _syncsettle(self):
        return max(self.SYNCSETTLE, self.SYNCSETTLERTT * self.linkrtt)
    def _synconce(self):
        #The drain can end inside a banner, as an attach that lands while one prints does.
        self._finishbanner(self._drain(self._syncsettle()))
        #^X also cancels a value prompt or alter mode at the cost of a second CR LF, so the first exchange only gets us back to the main prompt, where the second one's reply length is known exactly.
        #0.7's CR escape cannot: catching that ROM mid-prompt answers the prompt instead of escaping it.
        #The drain must wait for silence rather than sample in_waiting: those leftover bytes have not started arriving when the first exchange returns.
        self._ping("sync escape")
        self._drain(self._syncsettle())
        #Both ROMs end a line with one or more CRs then the LF, never a bare LF, so requiring a CR is what catches a spurious one: matching the LF alone would take the injected LF as the terminator.
        echoed = self._ping("sync terminator")
        if (typed := echoed.rstrip(b'\r')) == echoed or typed != self.pinged:
            return False
        self.needsync = False
        return True
    def _hex(self, fields, line, what, count, width=4):
        #A short or garbled reply has to read as a link fault: only DebuggerLinkError reaches sync() and the retries above it, so a ValueError here kills the session outright instead of being resynced.
        #A slice short by one still joins to a valid number, so only the count catches a truncated dump.
        if len(fields) != count:
            raise DebuggerLinkError(f"Unparseable {what}, wanted {count} field(s) and got {len(fields)}: {line!r}")
        #Every dump word is four digits: one lost on its way here still leaves a valid number, a smaller one, and a lost space joins two words into one no word can hold.
        if width and any(len(field) != width for field in fields):
            raise DebuggerLinkError(f"Unparseable {what}, a word not {width} digits long: {line!r}")
        try:
            return int(b"".join(fields), 16)
        except ValueError:
            raise DebuggerLinkError(f"Unparseable {what}: {line!r}") from None
    def _word(self, text, what):
        #RawPutChar's look after it writes an echo throws away a character that has arrived by then, and with interrupts on a server makes that echo late: there each character waits for the echo of the one before.
        if not self._live:
            self.serial.write(text)
            self.serial.flush()
            return self._read(len(text), what)
        echo = b''
        for at in range(len(text)):
            self.serial.write(text[at:at + 1])
            self.serial.flush()
            echo += self._read(1, what)
        return echo
    def _typed(self, text, what, at=None):
        #The line editor echoes a line as it took it, CR CR LF on 37.175 and CR LF on 47.111, so a character lost on the way in shows here before anything acts on the line: an address short of a digit has only moved the current location.
        #With at, a time.time(), the CR that makes the line act is held until half the echo's round trip before it, and how late it went is answered; a bad echo sends it at once, as it would have gone with the line.
        late = None
        if at is None and self._live:
            line = self._typedwhole(text, what)
        elif at is None:
            self.serial.write(text + b'\r')
            line = self._readline(what)
        else:
            sent = time.monotonic()
            self.serial.write(text)
            self.serial.flush()
            try:
                echo = self._read(len(text), what)
            except DebuggerLinkError:
                self.serial.write(b'\r')
                raise
            due = at - (time.monotonic() - sent) / 2
            if echo == text and (wait := due - time.time()) > 0:
                time.sleep(wait)
            late = time.time() - due
            self.serial.write(b'\r')
            line = echo + self._readline(what)
        if line.rstrip(b'\r\n') != text or not line.endswith(b'\r\n'):
            raise DebuggerLinkError(f"RomWack: {what}: typed {text!r}, the line editor took {line!r}")
        return late
    def _typedwhole(self, text, what, cr=True):
        #The CR goes only once text has echoed whole, and anything that stops short of the line's end, a lost character or an interrupt, ends the word through _endword: no partial line ever runs.
        #cr=False leaves the CR to the caller, for the commands that hand the machine over and print nothing after it.
        try:
            if (echo := self._word(text, what)) != text:
                raise DebuggerLinkError(f"RomWack: {what}: typed {text!r}, the line editor took {echo!r}")
            if not cr:
                return echo
            self.serial.write(b'\r')
            return echo + self._readline(what)
        except BaseException:
            self._endword(what)
            raise
    def _framesize(self, size, what):
        #':' takes the last number parsed as its frame size even when its own fails, usually the last address typed: a lost digit, or a lost CR met by the sync escape's ^X, dumps for hours.
        text = f':{size:x}'.encode("ascii")
        line = self._typedwhole(text, what)
        if line.rstrip(b'\r\n') != text or not line.endswith(b'\r\n'):
            raise DebuggerLinkError(f"RomWack: {what}: typed {text!r}, the line editor took {line!r}")
        return
    def _endword(self, what):
        #A '_' fails the parse, and every ROM-Wack from 1.0 on keeps the digits before it: a ':' ends no larger than asked, a word at the prompt only answers "unknown symbol". 0.7 keeps nothing, so there it dumps all the same.
        #Sent alone onto a quiet line, so its echo proves it in before the CR goes: a CR alone after a lost digit is the dump itself.
        self._finishbanner(self._drain(self._syncsettle()))
        if self._answered(b'_', b'_', what):
            self._answered(b'\r', b'unknown symbol', what)
        return
    def _answered(self, byte, reply, what):
        for _attempt in range(self.escaperetries):
            self.serial.write(byte)
            self.serial.flush()
            try:
                self._readuntil(reply, what, self._pingtimeout(), deadline=time.monotonic() + self._pingtimeout())
                return True
            except DebuggerLinkError:
                pass
        return False
    def _prompt(self, addr, what):
        #A value prompt names the word it will write, 0020310C xxxx =, so a wrong location shows before any value is typed. Compared as a value: 34.5 prints six digits.
        fields = self._readuntil(b'=', what).split(b'\n')[-1].split()
        try:
            here = int(fields[0], 16)
        except (IndexError, ValueError):
            raise DebuggerLinkError(f"RomWack: {what}: unparseable value prompt {fields!r}") from None
        if here != self._shown(addr, fields[0]):
            raise DebuggerLinkError(f"RomWack: {what}: the value prompt is at {here:#x}, not {addr:#x}")
        return
    @staticmethod
    def _shown(addr, field):
        #Six digits are the low 24 bits of the address it acted on: a 1.x image kicked above 16 MB reads and writes the whole address and prints only those.
        return addr & 0xFFFFFF if len(field) == 6 else addr
    def _dumpfields(self, line, addr, what):
        #The dump repeats the address it was given, so this is what tells a reply to the current request apart from one an earlier command left behind. Only even addresses reach here, since peek16 and peek32 split an odd one first.
        #Compared as a value rather than as text: 34.5 prints six digits where 37 and later print eight, and a prefix test would let 00000400 pass for 000004.
        fields = line.split(b' ')
        if not re.fullmatch(rb'[0-9A-F]{6,8}', fields[0]) or int(fields[0], 16) != self._shown(addr, fields[0]):
            raise DebuggerLinkError(f"Unparseable {what}: wanted the dump of {addr:08X}, got {line!r}")
        return fields
    def _matchregs(self, regexp, what, exact=False):
        line = self._readline(f"regs {what}").decode(errors="replace")
        match = regexp.match(line)
        if not match:
            raise DebuggerLinkError(f"Unparseable regs {what} line: {line!r}")
        #.match anchors the start only, so a longer line, two merged by a stale echo, matches and the surplus is silently dropped.
        if exact and line[match.end():].strip(' \r\n'):
            raise DebuggerLinkError(f"Unparseable regs {what} line: wanted nothing after the last register, got {line!r}")
        return match
    def getmachinestate(self):
        machinestate = {}
        #regs is only parseable from a clean prompt, and a resumed session leaves an unread banner
        #and register dump behind it.
        self.sync()
        self.serial.write(b'regs\r')
        self._readline("regs echo")
        match = self._matchregs(self.regsre1, "header")
        #One index per group() call: MicroPython's takes a single index and silently ignores the rest.
        (machinestate["pc"], machinestate["sr"], machinestate["usp"], machinestate["ssp"], machinestate["xcpt"], machinestate["task"]) = [int(match.group(n), 16) for n in (1, 2, 3, 4, 6, 7)]
        machinestate["d"] = [int(x, 16) for x in self._matchregs(self.regsre2, "DR", exact=True).group(1).split(' ')[1:]]
        machinestate["a"] = [int(x, 16) for x in self._matchregs(self.regsre3, "AR", exact=True).group(1).split(' ')[1:]]
        self._readline("regs SF")
        self._ssp = machinestate["ssp"]
        return machinestate
    def _address(self, addr, what):
        text = hex(addr)[2:].encode("ascii")
        if self._live:
            return self._typedwhole(text, what)
        self.serial.write(text + b'\r')
        return self._readline(what)
    def peek16(self, addr):
        if addr & 1:
            #ROM-Wack dumps in whole words from an even address, so an odd one is assembled from the two words it straddles rather than silently reading the aligned word below it.
            return ((self.peek16(addr - 1) & 0xFF) << 8) | (self.peek16(addr + 1) >> 8)
        return self._insist(f"peek16 {hex(addr)}", lambda: self._peek16once(addr))
    def _peek16once(self, addr):
        self._ready()
        self._framesize(2, "peek16 framesize echo")
        self._readline("peek16 framesize dump")
        self._address(addr, "peek16 address echo")
        line = self._readline("peek16 dump", 1)
        value = self._hex(self._dumpfields(line, addr, "peek16 dump")[1:2], line, "peek16 dump", 1)
        return value
    def poke16(self, addr, value):
        if addr & 1:
            #ROM-Wack alters whole words from an even address, so rounding an odd one here would overwrite the word below it instead. poke8 and writemem both take odd addresses.
            raise ValueError(f"poke16 needs an even address, not {hex(addr)}. Use poke8 or writemem to write across an odd one.")
        return self._insist(f"poke16 {hex(addr)}", lambda: self._poke16once(addr, value), fatal=DebuggerLinkError)
    def _poke16once(self, addr, value):
        self._setcurrent(addr)
        self.serial.write(b'=')
        self.serial.flush()
        self._prompt(addr, "poke16 value prompt")
        self._typed(f'{value:0>4x}'.encode("ascii"), "poke16 value echo")
        #Moved off before the next framesize change dumps it: 2.04's INTENA read back that way lost PORTS and EXTER, and the boot died.
        if self.CUSTOM <= addr < self.CUSTOM + 0x200:
            self._setcurrent(0)
        return
    def peek32(self, addr):
        if addr & 1:
            return ((self.peek16(addr - 1) & 0xFF) << 24) | (self.peek16(addr + 1) << 8) | (self.peek16(addr + 3) >> 8)
        return self._insist(f"peek32 {hex(addr)}", lambda: self._peek32once(addr))
    def _peek32once(self, addr):
        self._ready()
        self._framesize(4, "peek32 framesize echo")
        self._readline("peek32 framesize dump")
        self._address(addr, "peek32 address echo")
        line = self._readline("peek32 dump", 2)
        value = self._hex(self._dumpfields(line, addr, "peek32 dump")[1:3], line, "peek32 dump", 2)
        return value
    def poke32(self, addr, value):
        if addr & 1:
            raise ValueError(f"poke32 needs an even address, not {hex(addr)}. Use poke8 or writemem to write across an odd one.")
        return self._insist(f"poke32 {hex(addr)}", lambda: self._poke32once(addr, value), fatal=DebuggerLinkError)
    def _poke32once(self, addr, value):
        self._setcurrent(addr)
        self._typed(b'alter', "poke32 alter echo")
        self._prompt(addr, "poke32 high word prompt")
        self._typed(f'{value >> 16:0>4x}'.encode("ascii"), "poke32 high word echo")
        self._prompt(addr + 2, "poke32 low word prompt")
        self._typed(f'{value & 0xFFFF:0>4x}'.encode("ascii"), "poke32 low word echo")
        self._prompt(addr + 4, "poke32 closing prompt")
        self.serial.write(b'\r')
        self._readline("poke32 alter exit")
        return
    def peek8(self, addr):
        if addr & 1:
            value = self.peek16(addr & 0xFFFFFFFE) & 0xFF
        else:
            value = self.peek16(addr) >> 8
        return value
    def poke8(self, addr, value):
        first = []
        return self._insist(f"poke8 {hex(addr)}", lambda: self._poke8once(addr, value, first), fatal=DebuggerLinkError)
    def poke8at(self, addr, value, at):
        #As poke8, landing as near at, a time.time(), as the link allows: ROM-Wack writes the word when the value line's CR arrives. Answers how late the CR went, in seconds.
        first = []
        return self._insist(f"poke8 {hex(addr)}", lambda: self._poke8once(addr, value, first, at), fatal=DebuggerLinkError)
    def _poke8once(self, addr, value, first, at=None):
        self._ready()
        aligned = addr & 0xFFFFFFFE
        self._framesize(4, "poke8 framesize echo")
        self._readline("poke8 framesize dump")
        self._typed(hex(aligned)[2:].encode("ascii"), "poke8 address echo")
        #The other byte of the word is written back as read, so the dump it comes from is checked for its address and its digits first.
        line = self._readline("poke8 dump")
        old = self._hex(self._dumpfields(line, aligned, "poke8 dump")[1:2], line, "poke8 dump", 1)
        #As the first attempt read it: a value line that lost a digit on the way in has already written a different word, and a retry would keep that word's other byte.
        if not first:
            first.append(old)
        old = first[0]
        new = (old & 0xFF00) | (value & 0xFF) if addr & 1 else ((value & 0xFF) << 8) | (old & 0xFF)
        self.serial.write(b'=')
        self.serial.flush()
        self._prompt(aligned, "poke8 value prompt")
        late = self._typed(f'{new:0>4x}'.encode("ascii"), "poke8 value echo", at)
        self._readline("poke8 dump after")
        return late
    def _readmem(self, addr, size):
        return self._insist(f"readmem {hex(addr)} {hex(size)}", lambda: self._readmemonce(addr, size))
    def _readmemonce(self, addr, size):
        self._ready()
        start = addr & ~1
        end = addr + size
        end += end & 1
        totalwords = (end - start) // 2
        if addr & 1 and not size & 1:
            workaround = 1
        else:
            workaround = 0
        self._setcurrent(addr)
        buf = b''
        self._framesize(size + workaround, "readmem framesize echo")
        #Each dump line repeats its address, 16 bytes past the one before, so a line lost or merged shows as a wrong address; the first is the location as typed or the word below it.
        first = None
        for i in range(0, (totalwords + 7) // 8):
            what = f"readmem dump line {i}"
            line = self._readline(what, 1)
            if first is None:
                shown = line.split(b' ')[:1]
                first = start if self._hex(shown, line, what, 1, width=None) == self._shown(start, shown[0]) else addr
            words = self._dumpfields(line, first + 16 * i, what)[1:]
            for j in range(0, min(8, totalwords - 8 * i)):
                value = self._hex(words[j:j + 1], line, what, 1)
                buf += struct.pack(">H", value)
        self._framesize(0, "readmem framesize reset echo")
        if start != addr:
            buf = buf[1:]
        if len(buf) == (size + 1):
            buf = buf[:-1]
        return buf
    def _readstr(self, addr):
        #As the call proxy reads one, to the next 64-byte boundary at a time: a peek8 per character is a whole exchange each.
        s = b''
        while True:
            chunk = self.readmem(addr, 64 - (addr & 63))
            if b'\0' in chunk:
                return s + chunk.split(b'\0', 1)[0]
            (s, addr) = (s + chunk, addr + len(chunk))
    #The whole exchange retries rather than the read inside it, because a garble leaves ROM-Wack mid-alter and only _synconce's ^X gets it back to a prompt; writing the same bytes twice is harmless.
    #A link error rather than _insist's default call error, since Session.__init__'s first calls write their pads through it and cli/run.py's _attached decides whether a machine is parked at all by catching that and nothing else.
    def _writemem(self, addr, buf):
        return self._insist(f"writemem {hex(addr)} {hex(len(buf))}", lambda: self._writememonce(addr, buf), fatal=DebuggerLinkError)
    def _writememonce(self, addr, buf):
        self._ready()
        size = len(buf)
        endaddr = addr + size
        if self.debug:
            print(f"romwack writemem {addr} {size}", file=sys.stderr)
        if(addr & 1):
            self.poke8(addr, buf[0])
            buf = buf[1:]
            addr += 1
        self._setcurrent(addr)
        self._typed(b'alter', "writemem alter echo")
        for word in [buf[i:i + 2] for i in range(0, len(buf) - 1, 2)]:
            word = struct.unpack(">H", word)[0]
            self._prompt(addr, f"writemem word prompt at {hex(addr)}")
            self._typed(f'{word:0>4x}'.encode("ascii"), f"writemem word echo at {hex(addr)}")
            addr += 2
        self._prompt(addr, "writemem final prompt")
        self.serial.write(b'\r')
        self._readline("writemem alter exit")
        if addr != endaddr:
            if self.debug:
                print(f'romwack writemem even end poke8: {hex(addr)} {hex(endaddr)} {hex(buf[-1])}', file=sys.stderr)
            self.poke8(addr, buf[-1])
        return
    def setregs(self, regs):
        #Only the movem slots asked for, adjacent ones coalesced into one write.
        #The cost here is bytes of hex text on the 9600 command channel, not round trips: measured 2026-08-19, writing the whole 15-register image costs 800ms whether one register was set or fifteen, where three separate slots cost 300ms.
        #A run only ever spans slots being set, so every value written comes from the request itself. Sourcing them from the interrupted context instead, and writing the result back over it, is what used to destroy the context resume() restores from: a call's argument registers are not part of it.
        self.frameregs = None
        pairs = [(reg.lower(), value & 0xFFFFFFFF) for (reg, value) in regs]
        if not pairs:
            return
        movem = {self.REGINDEX[name]: value for (name, value) in pairs if name in self.REGINDEX}
        if movem:
            self._ready()
            runs = []
            for index in sorted(movem):
                if runs and index == runs[-1][-1] + 1:
                    runs[-1].append(index)
                else:
                    runs.append([index])
            base = self._framebase() + self.FRAME_REGS
            for run in runs:
                self._writemem(base + run[0] * 4, struct.pack(f">{len(run)}I", *(movem[index] for index in run)))
        for (name, value) in pairs:
            if name not in self.REGINDEX:
                self.setreg(name, value)
        return
    def getreg(self, reg):
        #Read the frame setreg writes, so both work on 0.7 too.
        self._ready()
        reg = reg.lower()
        if reg in ("pc", "sr"):
            return self.getmachinestate()[reg]
        if reg in ("a7", "sp", "usp"):
            return self.peek32(self._framebase() + self.FRAME_USP)
        if (index := self.REGINDEX.get(reg)) is None:
            raise ValueError(f"Unknown register {reg!r}.")
        return self.peek32(self._framebase() + self.FRAME_REGS + index * 4)
    def setreg(self, reg, value):
        #Write the context frame the exit path restores from, as _writecontext does: the "!<reg>" prompt this used only exists from 34.5 on.
        self.frameregs = None
        self._ready()
        reg = reg.lower()
        #Python ints are signed and callers pass things like AllocSignal's -1, but the frame holds a bit pattern.
        value &= 0xFFFF if reg == "sr" else 0xFFFFFFFF
        if reg == "pc":
            self.poke32(self._framebase() + self.FRAME_PC, value)
            return
        if reg == "sr":
            self.poke16(self._framebase() + self.FRAME_SR, value)
            return
        if reg in ("a7", "sp", "usp"):
            self.poke32(self._framebase() + self.FRAME_USP, value)
            return
        if (index := self.REGINDEX.get(reg)) is None:
            raise ValueError(f"Unknown register {reg!r}.")
        self.poke32(self._framebase() + self.FRAME_REGS + index * 4, value)
        return
    def _intenaslot(self):
        self._framebase()
        off = self.INTENASAVEOFFSETS.get(self.frameptroff)
        return None if off is None else self.WACKBASE + off
    def _captureintena(self):
        #Before any exit: the entry that follows it saves INTENAR again, with RBF and TBE already off, and the original is gone.
        if self._intena is None:
            slot = self._intenaslot()
            self._intena = self.peek16(slot) if slot is not None else 0
        return
    def go(self, addr):
        self._aimcall(addr)
        self._gocall(addr)
        return
    def _aimcall(self, addr):
        #Only an address the line editor echoed back whole is jumped to: one short of a digit is a jump into whatever that names.
        self._ready()
        self._captureintena()
        self._insist(f"aim a call at {hex(addr)}", lambda: self._aimonce(addr), fatal=DebuggerLinkError)
        return
    def _aimonce(self, addr):
        self._setcurrent(addr)
        #'go' too goes in whole, its CR left to _gocall: a lone 'g' answers "unknown symbol", whose 'o' once passed for the echo (#338).
        self._typedwhole(b'go', "go echo", cr=False)
        return
    def _lonecr(self):
        #The CR that ends go, resume or ig draws no echo, so only a round trip shows it has gone: a rate change or close right behind it lands while it is still in the UART and garbles it.
        self.serial.write(b'\r')
        self.serial.flush()
        time.sleep(self.linkrtt)
        return
    def _gocall(self, addr):
        self._intenadirty = True
        self._lonecr()
        #Whatever runs now re-enters printing an unread banner and register dump, and anything sent before that is out gets eaten, so owe a sync.
        self.needsync = True
        self._ssp = None
        self._endstopscan()
        return
    def releaseinterrupts(self):
        #From its poke's CR on the machine's interrupts are back.
        self._live = self._live or self._intenheld
        return super().releaseinterrupts()
    def _resume(self):
        self._ready()
        #ROM-Wack saves INTENAR, whose bit 15 reads 0, and writes it back to INTENA on exit, which CLEARS the RBF and TBE it found on rather than restoring them; with SET added its own exit restores them, each only if it was on.
        self._captureintena()
        if self._intena:
            self.poke16(self._intenaslot(), self._intena | self.INTENA_SET)
        #The machine runs as it was found, so the next entry's saved word is the true one again.
        (self._intena, self._intenadirty) = (None, False)
        self.releaseinterrupts()
        #Typed whole, as go is: a resume short of a letter only answers "unknown symbol", and the machine stays parked.
        self._insist("type resume", lambda: self._typedwhole(b'resume', "resume echo", cr=False), fatal=DebuggerLinkError)
        self._lonecr()
        #A resume that lands back in the debugger, on a nested entry or a breakpoint, leaves the same unread banner behind as a call does.
        self.needsync = True
        self._ssp = None
        self._endstopscan()
        return
    def _resumefixups(self):
        #RawPutChar's DEL break-in calls Debug() and then re-tests a stale D0 still holding $7F without ever reading the port, so a plain resume re-enters forever, a frame deeper each time.
        #Keyed on the entry rather than done unconditionally: at a Debug() entry D0 is scratch by the ABI, while an NMI or a crash reports another cause and its D0 is as live as any other register.
        if self.context["xcpt"] == 0 and self.context["d"][0] == self.DELCHAR:
            print(f"NOTE: RomWack: entry D0 is {hex(self.DELCHAR)}, the DEL break-in's stale character; clearing it so the resume does not re-enter immediately.", file=sys.stderr)
            self.context["d"][0] = 0
        return
    def _findcallstack(self):
        #Absolute is right here: ROM-Wack's entry zeroes VBR on 1.3, 2.04 and 3.1.4, and the NMI tools keep the table at 0 in step with a moved one.
        stub = self.peek32(0x7C)
        if not stub or stub & 1 or self.peek32(stub + NMI_MAGIC) != NMIMAGIC:
            return None
        addr = self.peek32(stub + NMI_STACK)
        size = self.peek32(stub + NMI_STACKSIZE)
        if not addr or not size:
            return None
        self.callstackbase = addr
        self.callstack = addr + size
        return self.callstack
    def _ownedstackrange(self):
        #Also when this session made no call of its own: the stub's stack is where an earlier session's calls ran, and a resume is usually a separate invocation from the work.
        if (owned := super()._ownedstackrange()) is not None:
            return owned
        stub = self.peek32(0x7C)
        if not stub or stub & 1 or self.peek32(stub + NMI_MAGIC) != NMIMAGIC:
            return None
        addr = self.peek32(stub + NMI_STACK)
        size = self.peek32(stub + NMI_STACKSIZE)
        if not addr or not size:
            return None
        return (addr, addr + size)
    def _scratchrange(self):
        #At the very bottom of the system stack, the deepest end, which nothing reaches at an entry: a pad closer to the top is rewritten by ROM-Wack's own pushes between writing it and the go, since its command loop runs on that same stack below the frame it built.
        #An exception always pushes on the system stack, so a frame outside these bounds means the two fields are not where this ROM keeps them, and there is nowhere the pad is known to be safe.
        lower = self.peek32(self.execbase + self.SYSSTKLOWER)
        upper = self.peek32(self.execbase + self.SYSSTKUPPER)
        frame = self._framebase()
        if lower & 1 or not lower + self.SCRATCHSIZE < frame <= upper:
            raise DebuggerCallError(f"RomWack: refusing to bootstrap a call stack: the system stack reads as {hex(lower)}..{hex(upper)}, which does not hold the context frame at {hex(frame)} with {self.SCRATCHSIZE} bytes to spare.")
        return (lower, lower + self.SCRATCHSIZE)
    def _makecallstack(self):
        return self.allocatecallstack()
    def allocatecallstack(self, size=CALLSTACKSIZE):
        #ROM-Wack has no ALLOCATE_MEMORY of its own, so a stack can only come from a call, and that call needs somewhere to stand. Masked at 7 nothing can push into the scratch: an interrupt taken during it would go on the system stack, which is exactly what the scratch is carved out of.
        if self.callstack is not None:
            raise RuntimeError("RomWack: a call stack is already open.")
        #AllocMem guards the free lists with an inline Forbid, taken before the first list dereference and released by Permit after the edit, so TDNestCnt at rest is proof nobody is mid-edit.
        tdnest = self._readnestcounts()[1]
        if tdnest != -1:
            raise DebuggerCallError(f"RomWack: refusing to allocate a call stack with TDNestCnt {tdnest}: the interrupted code holds a Forbid, which may be AllocMem's own, and allocating there would edit a half-updated free list. Re-enter through Debug() or a user-mode entry, where a stack comes free.")
        (self.callstackbase, self.callstack) = self._scratchrange()
        try:
            addr = self.libcall(base=self.execbase, lvo=self.LVOALLOCMEM, d0=size, d1=self.MEMF_PUBLIC, result="d0", ipl=7)
        finally:
            (self.callstackbase, self.callstack) = (None, None)
        if not addr:
            raise RuntimeError(f"RomWack: AllocMem({size}) for a call stack returned null.")
        self._ownstack = (addr, size)
        (self.callstackbase, self.callstack) = (addr, addr + size)
        return self.callstack
    def releasecallstack(self):
        #Only what allocatecallstack() took: the NMI stub's stack is adopted, not ours, and reservecallstack() has since moved callstackbase off the allocation.
        if self._ownstack is None:
            return
        (addr, size) = self._ownstack
        self._ownstack = None
        #On the scratch again rather than on the block being freed, for the same reason the AllocMem was.
        (self.callstackbase, self.callstack) = self._scratchrange()
        try:
            self.libcall(base=self.execbase, lvo=self.LVOFREEMEM, a1=addr, d0=size, ipl=7)
        finally:
            (self.callstackbase, self.callstack) = (None, None)
        return
    def restorecontext(self, registers=True):
        #A session left halted must hand the next one the word as this entry saved it, not the zero a call's re-entry wrote over it.
        if self._intenadirty and self._intena:
            self.poke16(self._intenaslot(), self._intena)
        self._intenadirty = False
        return super().restorecontext(registers)
    def _writecontext(self, ctx):
        base = self._framebase()
        self._writemem(base + self.FRAME_REGS, struct.pack(">15I", *ctx["d"], *ctx["a"]))
        self.poke32(base + self.FRAME_USP, ctx["usp"])
        self.poke32(base + self.FRAME_PC, ctx["pc"])
        self.poke16(base + self.FRAME_SR, ctx["sr"])
        return
    def reboot(self):
        self._ready()
        self._insist("type ig", lambda: self._typedwhole(b'ig', "reboot echo", cr=False), fatal=DebuggerLinkError)
        self._lonecr()
        return
    def coldreboot(self):
        #On Hyperion's exec, 46 and later, through ColdReboot()'s own vector, so that what has hooked it runs first: AmigaOS 3.2's CPU libraries turn the MMU off there and nowhere else, and ig resets from exec's code directly, after which the cold start does not come up with translation left on. Anywhere else ig, which asks nothing of the system it resets.
        if self.peek16(self.execbase + 20) < 46:
            return self.reboot()
        self.setreg("a6", self.execbase)
        self.go(self.execbase - 726)
        return
    def _framebase(self):
        #regs' SSP is the context frame's +$0A, which points at the exception frame's SR word, so the
        #frame starts $56 earlier. The exit path copies frame+$00 and frame+$04 into the RTE slots,
        #which makes them the only writable PC and SR.
        #The frame only moves when the machine re-enters, so reuse the ssp a stop has already read rather than paying a register dump per poke.
        ssp = self._ssp if self._ssp is not None else self.getmachinestate()["ssp"]
        base = ssp - 0x56
        if base & 1:
            raise ValueError(f"Refusing to touch the context frame: base {hex(base)} from ssp {hex(ssp)} is odd.")
        #Keyed on the ssp, so it goes stale when a resume clears it or a fresh dump replaces it, with no invalidation sites to keep in step.
        #A base already checked against this ssp cannot change: the frame does not move while the machine is halted.
        if self._ssp is not None and self._verifiedssp == self._ssp:
            return self._verifiedbase
        #Confirm against RomWack's own frame pointer rather than guessing where RAM is: the old range check assumed a 24-bit space and refused any accelerator with its stacks in fast RAM.
        #Still catches what that check was really for, a garbage ssp from a desynced regs read.
        if self.frameptroff is not None:
            if self.peek32(self.WACKBASE + self.frameptroff) == base:
                return self._verifiedframe(base)
            raise ValueError(f"Refusing to touch the context frame: base {hex(base)} from ssp {hex(ssp)} disagrees with RomWack's own pointer.")
        for off in self.FRAMEPTROFFSETS:
            if self.peek32(self.WACKBASE + off) == base:
                self.frameptroff = off
                return self._verifiedframe(base)
        #An unmapped ROM revision, so fall back to a plain sanity check over the full 32-bit space.
        if not 0x400 <= base < 0x100000000:
            raise ValueError(f"Refusing to touch the context frame: base {hex(base)} from ssp {hex(ssp)} is implausible.")
        return self._verifiedframe(base)
    def _verifiedframe(self, base):
        self._verifiedssp = self._ssp
        self._verifiedbase = base
        return base
    def _setcurrent(self, addr):
        #Everything that writes or jumps goes through here. Typing an address only moves the current location, so its echo is checked before any command acts on it.
        self._ready()
        self._framesize(0, "setcurrent framesize echo")
        self._typed(hex(addr)[2:].encode("ascii"), "setcurrent address echo")
        return
    def _armbreak(self, addr):
        saved = self.peek16(addr)
        #set plants its TRAP at the current location, so a wrong one plants it in some other word.
        self._insist(f"aim a breakpoint at {hex(addr)}", lambda: self._setcurrent(addr), fatal=DebuggerLinkError)
        self.serial.write(b'set\r')
        self.sync()
        #set writes over the target word, so it silently does nothing on ROM. The slot is taken
        #either way, so give it back before complaining.
        if self.peek16(addr) != self.BREAKOPCODE:
            self._disarmbreak(addr, saved)
            raise RuntimeError(f"Breakpoint at {hex(addr)} did not take; not writable RAM?")
        return saved
    def _disarmbreak(self, addr, saved):
        self._insist(f"aim at the breakpoint at {hex(addr)}", lambda: self._setcurrent(addr), fatal=DebuggerLinkError)
        self.serial.write(b'clear\r')
        self.sync()
        if self.peek16(addr) != saved:
            self.poke16(addr, saved)
        return
    def _stepraw(self, timeout=None):
        self._ready()
        self._captureintena()
        self._intenadirty = True
        #A step comes back to talk, as a call does, so interrupts stay held: given back here inside a session's Disable, one is served there and exec switches INTEN off again.
        self.serial.write(self.STEPCHARS.get(self.syncescape, b'\t'))
        self.serial.flush()
        self._ssp = None
        self._waitstop(timeout)
        return
    def _waitcall(self):
        #A call is over once its re-entry banner is. Pinging instead sends escapes into that banner while it prints, which on 2026-09-24 was 85% of call returns.
        #A banner a stalled snippet's recovery already consumed never comes, so after a quiet spell pinging takes over, and _ping stops short of any banner that turns up meanwhile.
        try:
            self._waitstop(max(self.CALLQUIET, self.CALLQUIETRTT * self.linkrtt))
        except TimeoutError:
            self._endstopscan()
            self.sync()
        return
    def _waitstop(self, timeout=None):
        #Waiting for the machine to re-enter, not for a reply, so a timeout of None genuinely means as long as the called code runs.
        #Nothing is put back until the banner is whole: pyserial reconfigures the port on every timeout assignment, and a polled caller toggling it between slices would eventually drop a byte of the banner it is waiting for.
        self._beginstopscan(timeout)
        while not self._stopscan.endswith(b'rom-wack'):
            if not (c := self.serial.read(1)):
                raise TimeoutError("Timed out waiting for RomWack to stop.")
            self._stopscan = (self._stopscan + c)[-8:]
        self._endstopscan()
        #The register dump follows the marker. Read to its end, it leaves the prompt quiet with nothing sent into it; the next command's own sync is then a formality.
        try:
            self._readbanner()
            self.needsync = False
        except DebuggerLinkError:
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
