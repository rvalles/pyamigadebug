import sys
import struct
import time
from . import blockpack
from .crc import Crc
from .debugger import AmigaDebugger, DebuggerCallError, DebuggerLinkError
from .resources import asmdata
from .stublayout import RBFMAGIC, RBF_BLOCK, RBF_ENTRY, RBF_ENTRYDATA, RBF_IVECT, RBF_MAGIC, RBF_SIZE
#Mirrors callproxy.S, as floppyxferio.py mirrors floppyxfer.S.
(SYNCREQ, SYNCREP) = (0xA5, 0x5A)
(PING, CALL, READ8, READ16, READ32, WRITE8, WRITE16, WRITE32, EXIT, DEBUG, RATE, PUT) = range(12)
(OK, ACCEPTED, NAK, BADCMD, WAKE, HOOK) = range(6)
#Nothing but this tree speaks it and no release carries it, so it is version 0 whatever has changed since.
PROTOCOL = 0
#What a call entry fills in before anything else, which a run's exit needs of a workspace no call has used.
(WSERPER, WLIMIT) = (0, 4)
#From here to the frame buffer is what the entries keep between them: who is in, whether the line is taken, which greeting, whose record.
WWOKEN = 72
#Where a CALL keeps its result, and what EXIT loads before its return through the pad.
WREGS = 12
#The build's key, which the launch passes and greetings and PING answers carry, so a host can tell its own proxy from another build's.
WKEY = 80
#The first of the CRC routine's tables, which the launch passes and a READ8's answer takes its CRC through.
WTABLE = 84
#The workspace up to its frame buffer, plus that buffer's header and CRC around the payload.
WFRAME = 88
WSHEAD = WFRAME + 8
#setrbf's way in and a run's exit's, past the call entry's bra.s.
(WAKEOFF, HOOKOFF) = (2, 6)
#What a CALL carries rides in its own frame past the target and registers, which the proxy leaves alone until the call returns.
CARRYOFF = WFRAME + 4 + 64
#The greeting's payload: PROTOCOL, the limit, the workspace and the key; a run's exit adds its record and the return code in it.
GREETING = 14
HOOKGREETING = 22
#Another build's greeting may be of another length; past this a header is noise.
MAXGREETING = 64
#PING's answer: the greeting's four fields and whether the proxy was woken, which a host that comes upon it mid-conversation needs.
PINGANSWER = 16
#The magic byte setrbf answers.
MAGIC = 0xED
REGS = ("d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "a0", "a1", "a2", "a3", "a4", "a5", "a6")
#What a read of the port waits before the deadlines kept here look again; set once for the proxy's life, since a reconfigure while bytes are in flight loses them.
PORTTIMEOUT = 0.1
#The proxy drops a frame after a second without a byte; a retry waits that out so it starts on a proxy that is hunting again.
FRAMEDEADLINE = 1.2
REPLYWAIT = 1.0
#A damaged byte costs its whole PUT again, so a longer write goes as several PUTs; a crunched write's chunk is never longer, and goes as one.
PUTMOST = 32768
#After the first F alone: it may only send a hunting proxy to listen at the debugger's rate, for 300 flips of the line counter, which a 31 kHz screen gets through in 1.07s. An F's answer comes within milliseconds.
EFFWAIT = 0.4
#The F's for a line nothing answers on; then how long a silence ends what answered them, and how long that may go on.
(FETCHES, FETCHQUIET, FETCHMOST) = (3, 0.5, 5.0)
#Stray bytes past one damaged reply's worth that mean the debugger is talking: a crash took the machine there, and ROM-Wack's banner at our rate is hundreds of them.
NOISE = 16
#What each debugger says on entering, which a socket port carries intact: SAD's banner and AROS's prompt both start SAD.
MARKS = (b"SAD", b"rom-wack")
#The CRC routines a session checks and frames by: crc32_020.o needs a 68020's scaled index, which a 68000 or 68010 ignores, and gives the same values faster.
CRCSNIPPETS = ("crc32.o", "crc32_020.o")
def crcsnippet(cputype):
    return CRCSNIPPETS[0] if cputype in ("68000", "68010") else CRCSNIPPETS[1]
def crctable(crcname=CRCSNIPPETS[0]):
    #How far into a CRC routine the first of its four tables lies: they are its last 4 KB, their entries byte-reversed. memsend.o and a READ8's answer take a CRC through that one a byte at a time, as they send.
    blob = asmdata(crcname)
    if blob[-4096:-4088] != bytes.fromhex("0000000096300777"):
        raise ValueError(f"{crcname} does not end with CRC-32's four tables")
    return len(blob) - 4096
#A READ8 is answered from the memory itself, whatever the limit, so how much one asks for is the host's to choose up to a word's 65535: a 32 KB chunk and its stream's header in one answer, and no more than that to send again when one is damaged.
READMOST = 0x9000
def buildkey(crcname=CRCSNIPPETS[0]):
    #callproxy.o's bytes and those of the CRC routine it frames with.
    return Crc(model="CRC-32/ISO-HDLC", reciprocal=True).crc(asmdata("callproxy.o") + asmdata(crcname))
def buildkeys():
    #A woken proxy greets before its host has read the CPU, so either CRC routine's key is this build's.
    return [buildkey(name) for name in CRCSNIPPETS]
def findsetrbf(mem):
    #setrbf's data area as one read, or None where none is resident or its block ends before the entry fields, as one installed before them does.
    data = mem.peek32(mem.peek32(4) + RBF_IVECT)
    if not data or data & 1:
        return None
    area = mem.readmem(data, RBF_ENTRYDATA + 4)
    (magic, block, size) = (struct.unpack_from(">I", area, at)[0] for at in (RBF_MAGIC, RBF_BLOCK, RBF_SIZE))
    if magic != RBFMAGIC or data + RBF_ENTRYDATA + 4 > block + size:
        return None
    return (data, area)
def hookplace(snip, limit=4096):
    #A run's exit's way into the proxy, and the workspace it greets from: the session's own where it has a proxy, placed and filled in here where it has none.
    fresh = str(snip.bufferkey("callproxy", WSHEAD + limit)) not in snip.snips
    (proxy, crc, work) = (snip.getaddrasm("callproxy.o"), snip.getaddrasm(snip.crcname), snip.getbuffer("callproxy", WSHEAD + limit))
    #A workspace no entry has run from yet holds whatever the memory held, and an exit that read its line as taken would wait for good.
    if fresh:
        snip.amiga.writemem(work + WWOKEN, bytes(WFRAME - WWOKEN))
    #The values a call entry would write, so a proxy running from this workspace is not disturbed; the rate it hunts at is left alone.
    snip.amiga.poke16(work + WSERPER, snip.amiga.serper)
    snip.amiga.writemem(work + WLIMIT, struct.pack(">II", limit, crc))
    snip.amiga.writemem(work + WKEY, struct.pack(">II", buildkey(snip.crcname), crc + crctable(snip.crcname)))
    return (proxy + HOOKOFF, work)
def untargetinto(mem, blocks):
    #Whichever session aimed setrbf into one of these (address, size) blocks, the next magic byte must reach Debug() once they are freed.
    if (found := findsetrbf(mem)) is None:
        return
    (data, area) = found
    if any(addr <= at < addr + size for at in struct.unpack_from(">II", area, RBF_ENTRY) if at for (addr, size) in blocks):
        mem.writemem(data + RBF_ENTRY, bytes(8))
    return
def effs(serial, tries):
    #F at the rate the port is at, again while nothing comes back; whether anything did, left unread.
    for attempt in range(tries):
        serial.write(b"F")
        serial.flush()
        until = time.monotonic() + (REPLYWAIT if attempt else EFFWAIT)
        while not serial.in_waiting and time.monotonic() < until:
            time.sleep(0.01)
        if serial.in_waiting:
            return True
    return False
def fetch(serial, baudrate):
    #For a line nothing answers on: a host that died may have left the Amiga in a call proxy, which F at the debugger's rate ends. What answered, read to its end; empty for nothing.
    #F alone tells nothing apart: a woken proxy answers it as it lets the Amiga run on, and a debugger's prompt echoes one typed at it. More than that is a debugger entered anew.
    serial.baudrate = baudrate
    #At 9600 a space is low for six bit times, a whole character of zeros with no stop bit to a proxy hunting at 19200, where an F's three are not.
    #Only behind F's nothing answered: a floppyxfer a dead host left at 115200 answers F's, but a space ends it, and the F after it reaches 1.3's ROM-Wack misframed, as a DEL that crashes it.
    if not effs(serial, FETCHES):
        serial.write(b" ")
        if not effs(serial, FETCHES):
            return b""
    answer = bytearray()
    (quiet, most) = (time.monotonic() + FETCHQUIET, time.monotonic() + FETCHMOST)
    while time.monotonic() < min(quiet, most):
        if serial.in_waiting:
            answer += serial.read(serial.in_waiting)
            quiet = time.monotonic() + FETCHQUIET
        else:
            time.sleep(0.01)
    return bytes(answer)
class _Talking(Exception):
    pass
class NoProxy(DebuggerLinkError):
    #No proxy answered a rejoin's PING; the F's and the magic byte are still to try.
    pass
class ProxyMismatch(DebuggerCallError):
    #A proxy answered that this session must not use. Nothing went wrong on the wire, so the CLI gives the message alone.
    pass
class Woken(AmigaDebugger):
    #In the debugger's place while a session woken into the proxy has none: the port and the rates of the debugger that DEBUG hands over to.
    def __init__(self, serial, cls):
        super().__init__()
        self.serial = serial
        (self.debugger, self.baudrate, self.serper) = (cls.__name__, cls.baudrate, cls.serper)
        self.execbase = None
        return
class CallProxy(object):
    #Session's debugger while --proxy is on: memory access and synchronous calls go to callproxy.o while it runs, anything else exits it first and goes to the debugger, whose own internals never see the proxy.
    OWN = frozenset(("_debugger", "live", "snip", "serial", "limit", "seq", "regs", "resting", "crc", "retries", "retried", "exits", "noise", "heard", "noisecap", "proxy", "work", "woken", "attach", "hooked", "price", "spent", "move", "unanswered", "vouched"))
    #What a session sets on its debugger, carried to the one a woken session is handed over to.
    CARRIED = ("readmem", "writemem", "execdebug", "maxpc", "cacheclear")
    def __init__(self, debugger, attach=None):
        object.__setattr__(self, "_debugger", debugger)
        self.live = False
        self.crc = Crc(model="CRC-32/ISO-HDLC", reciprocal=True)
        (self.seq, self.retried, self.exits) = (0, 0, [])
        #The command a break cut off, whose answer the next one must not meet: its number, code, reply size and whether ACCEPTED had come.
        self.unanswered = None
        #The address and size of the last read that came through here whole, for a verified read: every frame's CRC is the Amiga's own of the memory as it sent it.
        self.vouched = None
        #Woken by setrbf rather than launched from a debugger; attach is the session's, which binds the debugger DEBUG hands over to.
        (self.proxy, self.work, self.woken, self.attach) = (None, None, False, attach)
        #The record and return code of the run whose exit greeted, where the greeting came from one and not from setrbf.
        self.hooked = None
        #What arm() sets for a session that may move onto a transport it finds: the exchanges that buy the move, those spent so far, and the session's move.
        (self.price, self.spent, self.move) = (None, 0, None)
        return
    def arm(self, move):
        #A debugger with no price never moves.
        (self.price, self.spent, self.move) = (self._debugger.MOVEAFTER, 0, move)
        return
    def _ondebugger(self, cost=1):
        #Whether this access is the debugger's. An armed session counts what it sends that way and moves before the access that would pass the price: until then nobody knows whether the session is long enough to earn it back.
        if not self.live and self.price is not None:
            self.spent += cost
            if self.spent > self.price:
                (self.price, move) = (None, self.move)
                move()
        return not self.live
    def _sized(self, size):
        return 1 + size // self._debugger.EXCHANGEBYTES
    def __getattr__(self, name):
        if name == "_debugger":
            raise AttributeError(name)
        #A woken session's stand-in has none of a debugger's own, so anything it lacks is asked of the debugger DEBUG hands over to.
        if self.live and self.woken and not hasattr(self._debugger, name):
            self._leave(name)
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
        placed = (snip.getaddrasm("callproxy.o"), snip.getaddrasm(snip.crcname), snip.getbuffer("callproxy", WSHEAD + limit))
        self._launch(snip, limit, *placed)
        #Through the proxy, now it runs; a rebuilt callproxy.o replaces what a stale one pinned.
        snip.pin([(key, addr, size) for ((key, size), addr) in zip(self._needs(snip, limit), placed)])
        return
    def startpinned(self, snip, limit=4096):
        #From the directory's head, before its table is read, so the table comes through the proxy (#339).
        if self.live or [(key, size) for (key, addr, size) in snip.pinned] != self._needs(snip, limit):
            return
        self._launch(snip, limit, *(addr for (key, addr, size) in snip.pinned))
        return
    def startfound(self, snip, limit=4096):
        #For a session that needs no transport and came upon a directory: another build's is left as it is, where startpinned's caller goes on to place its own.
        if [(key, size) for (key, addr, size) in snip.pinned] != self._needs(snip, limit):
            raise ProxyMismatch("callproxy: the directory found on the Amiga pins another build's call proxy.")
        self._launch(snip, limit, *(addr for (key, addr, size) in snip.pinned))
        return
    def places(self, limit=4096, crcname=CRCSNIPPETS[0]):
        #What start() asks the snippets for, in its order, so a boot's first session can place them in one block with its own.
        return [asmdata("callproxy.o"), asmdata(crcname), ("callproxy", WSHEAD + limit)]
    def _needs(self, snip, limit):
        return [(snip.keysum(piece), len(piece)) if isinstance(piece, bytes) else (snip.bufferkey(*piece), piece[1]) for piece in self.places(limit, snip.crcname)]
    def _launch(self, snip, limit, proxy, crc, work):
        (self.snip, self.serial, self.limit, self.retries) = (snip, snip.serial, limit, snip.retries)
        debugger = self._debugger
        #At the mask a synchronous call gets, so the calls the proxy makes run as they would through the debugger.
        debugger.callargs(addr=proxy, d0=snip.serper | (debugger.serper << 16), d1=limit, d2=buildkey(snip.crcname), a0=crc, a1=work, a2=crc + crctable(snip.crcname), wait=False, ipl=debugger.SYNCIPL)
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
        #Launched from a debugger, even in a woken session that has handed over to one; before the check below, whose stop() goes back through this workspace.
        (self.proxy, self.work, self.woken) = (proxy, work, False)
        (protocol, answered) = struct.unpack(">HI", self._transact(PING, b"", PINGANSWER)[:6])
        if protocol != PROTOCOL or answered != limit:
            self.stop()
            raise ProxyMismatch(f"callproxy: protocol {protocol} with limit {answered}, where {PROTOCOL} with {limit} was asked for; callproxy.o is stale, so run make.")
        self.regs = list(debugger.context["d"][:8]) + list(debugger.context["a"][:7])
        #Through the proxy just started, so setrbf's next magic byte comes here instead of to Debug(), and only a boot's first session pays the debugger's way in.
        self.retarget(proxy + WAKEOFF, work)
        return
    def _listen(self, retries):
        (serial, debugger) = (self._debugger.serial, self._debugger)
        (self.serial, self.retries, self.resting) = (serial, retries, serial.timeout)
        serial.baudrate = debugger.baudrate
        debugger._settimeout(PORTTIMEOUT)
        return
    def _greeting(self):
        #What follows a SYNC that could open a greeting: (WAKE or HOOK, its payload), or (None, the bytes it took) for anything that does not check, which may be a debugger's text.
        wait = lambda n: time.monotonic() + REPLYWAIT + 30 * (n + 4) / self.serial.baudrate
        head = self._get(4, wait(0))
        if head is None:
            return (None, b"")
        (number, code, length) = struct.unpack(">BBH", head)
        if number or code not in (WAKE, HOOK) or length > MAXGREETING:
            return (None, head)
        rest = self._get(length + 4, wait(length))
        if rest is None or self.crc.crc(head + rest[:length]) != struct.unpack(">I", rest[length:])[0]:
            return (None, head + (rest or b""))
        return (code, rest[:length])
    def _greeted(self, code, payload):
        #Whether this build's proxy greeted. Another build's, keyed otherwise or of another length, may mean other things by the same frames, and is let go by EXIT or DEBUG, which every build means alike.
        (protocol, self.limit, self.work) = struct.unpack(">HII", payload[:10])
        (self.live, self.woken, self.regs) = (True, True, [0] * len(REGS))
        self.hooked = struct.unpack(">Ii", payload[-8:]) if code == HOOK else None
        return protocol == PROTOCOL and len(payload) == (HOOKGREETING if code == HOOK else GREETING) and struct.unpack(">I", payload[10:14])[0] in buildkeys()
    def wake(self, retries=5, timeout=60.0):
        #The magic byte at the debugger's rate, then what answers it: a proxy's checked greeting, setrbf's or that of a run's exit the machine was waiting at, or anything else, a debugger's banner, which its attach drains.
        #True where this build's proxy greeted; False where a debugger answered, or None where another build's proxy did and has been sent to the debugger.
        self._listen(retries)
        self.serial.write(bytes([MAGIC]))
        self.serial.flush()
        first = self._get(1, time.monotonic() + timeout)
        (code, payload) = self._greeting() if first == bytes([SYNCREP]) else (None, b"")
        if code is None:
            self._debugger._settimeout(self.resting)
            if first is None:
                raise DebuggerLinkError(f"callproxy: nothing answered the magic byte {MAGIC:#x} in {timeout}s; setrbf is not resident, the machine is not running, or a host died mid-call and left it in the call proxy.")
            return False
        if not self._greeted(code, payload):
            self.handover(attach=False)
            return None
        return True
    def rejoin(self, rates, retries=5):
        #A woken proxy whose host has gone hunts at the snippets' rate mid-conversation, where the magic byte is noise; a PING finds it at the rate for PAL's clock or NTSC's. Never at the debugger's, which a debugger parked there would take as typing.
        #True where this build's woken proxy answered, None where another build's did and has been sent to the debugger. False for one launched from a debugger: its interrupted context went with its host, and EXIT returns it through its pad to that debugger.
        debugger = self._debugger
        (self.serial, self.retries, self.resting) = (debugger.serial, 2, debugger.serial.timeout)
        for baudrate in rates:
            #Woken until the answer says otherwise, so a debugger's text ends the try without a word sent to that debugger.
            (self.live, self.woken) = (True, True)
            debugger._settimeout(PORTTIMEOUT)
            self.serial.baudrate = baudrate
            try:
                (protocol, self.limit, self.work, key, woken) = struct.unpack(">HIIIBx", self._transact(PING, b"", PINGANSWER))
                break
            except DebuggerLinkError:
                pass
        else:
            self.live = False
            debugger._settimeout(self.resting)
            raise NoProxy(f"callproxy: no call proxy of this build's answered a PING at {' or '.join(map(str, rates))} baud, the snippet rate the dead host would have set.")
        (self.regs, self.retries) = ([0] * len(REGS), retries)
        if not woken:
            #As a woken one's EXIT, with no context to write first and no call of this host's to end.
            self.stop()
            return False
        if protocol != PROTOCOL or key not in buildkeys():
            self.handover(attach=False)
            return None
        return True
    def hear(self, record, timeout):
        #A run's exit greets by itself, so nothing is sent first. True once the run whose record this is has greeted; False where a debugger spoke instead; None at the timeout.
        self._listen(5)
        end = None if timeout is None else time.monotonic() + timeout
        (heard, quiet, asked) = (b"", None, False)
        while True:
            now = time.monotonic()
            if end is not None and now > end:
                self._debugger._settimeout(self.resting)
                return None
            #Bytes that made no greeting, then a line gone quiet: a damaged one is asked for again with the byte its sender answers, once in a wait, since the byte also stops a machine that is running.
            if quiet is not None and now > quiet and not asked:
                asked = True
                self.serial.write(bytes([MAGIC]))
                self.serial.flush()
            byte = self._get(1, now + 1.0 if end is None else min(end, now + 1.0))
            if byte is None:
                continue
            (code, payload) = self._greeting() if byte == bytes([SYNCREP]) else (None, b"")
            if code is None:
                #A debugger's entry text, for a program that crashed into one or called Debug(): its marks are looked for over everything read, a failed greeting's bytes too.
                seen = heard + byte + payload
                heard = seen[-max(map(len, MARKS)):]
                if any(mark in seen for mark in MARKS):
                    self._debugger._settimeout(self.resting)
                    return False
                quiet = time.monotonic() + REPLYWAIT
                continue
            if self._greeted(code, payload) and self.hooked is not None and self.hooked[0] == record:
                return True
            #setrbf's proxy answering the byte above means the machine is running; another run's exit is a program an earlier run stopped waiting for. Either is let go, and the wait goes on.
            if self.hooked is not None:
                print(f"NOTE: a program an earlier run started reached its exit meanwhile, with return code {self.hooked[1]}, and was let go on.", file=sys.stderr)
            self.stop()
            self._listen(5)
            (heard, quiet) = (b"", None)
    def rate(self, serper, baudrate):
        #A woken proxy greets at the debugger's rate, and is moved to the snippets' once the host knows the clock that rate depends on.
        try:
            self._transact(RATE, struct.pack(">H", serper), 0)
        except DebuggerLinkError:
            #The answer can be what was lost, the proxy having moved; the PING below settles it either way.
            pass
        self.serial.baudrate = baudrate
        self._transact(PING, b"", PINGANSWER)
        return
    def _setrbf(self):
        return findsetrbf(self)
    def retarget(self, entry, work):
        if (found := self._setrbf()) is None:
            return
        (data, area) = found
        if area[RBF_ENTRY:RBF_ENTRY + 8] != struct.pack(">II", entry, work):
            self.writemem(data + RBF_ENTRY, struct.pack(">II", entry, work))
        return
    def adrift(self):
        #A woken session's conversation has ended with no debugger handed the machine: only the stand-in is here, which can do nothing a close asks of a debugger.
        return self.woken and not self.live and isinstance(self._debugger, Woken)
    def stop(self):
        #A woken proxy's EXIT goes back to setrbf, and the machine runs on.
        if not self.live:
            return
        #Launched from a debugger, EXIT leaves these in the frame its pad returns to, so writecontext() finds nothing to write (#339).
        if not self.woken:
            context = self._debugger.context
            try:
                self._store(self.work + WREGS, struct.pack(">15I", *context["d"], *context["a"]))
            except DebuggerLinkError:
                #Unanswered, the write is only a saving lost: what hands the machine back is still to come, and writecontext() writes what the frame then lacks.
                pass
        self.live = False
        try:
            self._transact(EXIT, b"", 0)
        except _Talking:
            #EXIT ran and its answer was lost, so a retry was the byte that ended it.
            self._todebugger(byte=False)
            return
        except DebuggerLinkError:
            #EXIT's answer may be what was lost, and the proxy then waits at the debugger's rate for the F that nothing else gives it. One still hunting at its own rate, no frame having reached it, reads the first F below as a host gone back to the debugger's and takes the next as that F.
            pass
        self._todebugger()
        #The woken proxy's own F, which no debugger is there to take: left unread it is the first thing a caller that keeps the port hears.
        if self.woken:
            self.serial.read(1)
        return
    def handover(self, attach=True):
        #Woken only: DEBUG takes setrbf to Debug(), as the magic byte did before the retarget; attach=False leaves the machine there for whoever attaches next.
        self.live = False
        try:
            self._transact(DEBUG, b"", 0)
        except _Talking:
            self._todebugger(byte=False, attach=attach)
            return
        except DebuggerLinkError:
            pass
        self._todebugger(attach=attach)
        return
    def _todebugger(self, byte=True, attach=False):
        #EXIT's answer proves it arrived, so the rate changes at once; then an F at the debugger's rate takes the proxy to its pad, unless the debugger has the line already.
        self.live = False
        debugger = self._debugger
        debugger._settimeout(self.resting)
        self.serial.baudrate = debugger.baudrate
        #Again while nothing comes back, since every debugger speaks on entering through the pad and a lost F would leave the machine in the proxy for good; what it says is left for endcall().
        #A woken EXIT has no debugger to speak, so the proxy answers the F itself.
        answered = effs(self.serial, self.retries if byte else 0)
        if self.woken:
            if byte and not answered:
                raise DebuggerLinkError(f"callproxy: nothing answered the F that ends the proxy in {self.retries} tries, so it may still hold the machine.")
            if attach:
                self.attach()
            return
        try:
            debugger.endcall()
        except DebuggerLinkError:
            debugger.strandedsnippet = True
            raise
        return
    def bind(self, debugger):
        #What the session set on the stand-in goes with it, but not the stand-in's own fallbacks, which would read through the wrong object.
        stand = self._debugger
        for name in self.CARRIED:
            value = stand.__dict__.get(name)
            if value is not None and getattr(value, "__self__", None) is not stand:
                setattr(debugger, name, value)
        object.__setattr__(self, "_debugger", debugger)
        return
    def _leave(self, why):
        if self.live:
            self.exits.append(why)
            if self.woken:
                self.handover()
            else:
                self.stop()
        return
    def _get(self, n, until):
        buf = b""
        while len(buf) < n:
            if time.monotonic() > until:
                return None
            buf += self.serial.read(n - len(buf))
        return buf
    def _answer(self, seq, replysize, until, escape=None):
        #The next frame answering seq, (NAK, b"") for a NAK or a frame that does not check, or None for silence. Only a header that could answer this request starts a frame; any other byte is noise.
        #escape: the payload comes in the escape form, as a READ8 asked for it; its length and its CRC are still the memory's own.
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
            if escape is not None and status == OK:
                return self._escaped(buf[1:], length, escape)
            #The proxy sends a frame back to back, so one cut short has lost a byte rather than being slow.
            rest = self._get(length + 4, time.monotonic() + REPLYWAIT + 30 * (length + 4) / self.serial.baudrate)
            if rest is None or self.crc.crc(buf[1:] + rest[:length]) != struct.unpack(">I", rest[length:])[0]:
                return (NAK, b"")
            return (status, rest[:length])
    def _escaped(self, header, length, escape):
        #The rest of an answer in the escape form, read as it comes since its own length is not known until it ends: two bytes of stream a byte of memory at the most.
        (unpacker, behind, until) = (blockpack.Unescaper(length, escape), b"", time.monotonic() + REPLYWAIT + 30 * (2 * length + 4) / self.serial.baudrate)
        try:
            while unpacker.left:
                #What has arrived is taken whole, the stream's last bytes and the CRC's first in one read as it may be.
                if (more := self._get(max(1, unpacker.left // unpacker.MOST, min(self.serial.in_waiting, 65536)), until)) is None:
                    return (NAK, b"")
                behind = more[unpacker.feed(more):]
        except ValueError:
            return (NAK, b"")
        if len(behind) > 4 or (rest := self._get(4 - len(behind), until)) is None or self.crc.crc(header + bytes(unpacker.out)) != struct.unpack(">I", behind + rest)[0]:
            return (NAK, b"")
        return (OK, bytes(unpacker.out))
    def _noise(self, byte):
        self.noise += 1
        self.heard = (self.heard + byte)[-max(map(len, MARKS)):]
        if self.noise > self.noisecap or any(mark in self.heard for mark in MARKS):
            raise _Talking()
        return
    def _late(self, replysize, escape=None):
        #Out past the proxy's in-frame deadline, so a retry starts on a proxy hunting again; an answer that turns up meanwhile still counts.
        until = time.monotonic() + FRAMEDEADLINE
        while (answer := self._answer(self.seq, replysize, until, escape)) is not None:
            if answer[0] != NAK:
                return answer
        return None
    def _settle(self):
        #What a command broken off was owed is read and dropped: it is over once the line has been quiet for as long as the proxy takes to drop a frame cut short, unless it is a call, which may still be running.
        (seq, code, replysize) = self.unanswered
        quiet = code != CALL
        if code == CALL:
            (self.noise, self.heard, self.noisecap) = (0, b"", NOISE + replysize + 18)
            until = time.monotonic() + self._debugger.syncdeadline
            try:
                while (answer := self._answer(seq, replysize, time.monotonic() + FRAMEDEADLINE + REPLYWAIT)) is not None and answer[0] == ACCEPTED:
                    pass
                if answer is None or answer[0] == NAK:
                    #Quiet is a call still running, or one whose result was read before the break, which no wait brings again; an answer in pieces is what the break left of either. Only a proxy back at its requests answers a PING.
                    while True:
                        self.seq = self.seq % 255 + 1
                        body = struct.pack(">BBH", self.seq, PING, 0)
                        frame = bytes([SYNCREQ]) + body + struct.pack(">I", self.crc.crc(body))
                        #A running call gets these bytes in the proxy's place: setrbf's handler wakes on its magic byte, and what is left in Paula is the first thing the proxy reads when it is back.
                        if MAGIC not in frame and SYNCREQ not in frame[1:]:
                            break
                    self._debugger._writeall(frame)
                    answer = self._answer(self.seq, PINGANSWER, time.monotonic() + REPLYWAIT + 30 * (len(frame) + PINGANSWER + 9) / self.serial.baudrate)
                    if answer is None:
                        #Running, so its result is waited for as _transact would.
                        self._answer(seq, replysize, until)
                    else:
                        #Anything but the PING's own answer is the result crossing it, with that answer perhaps still behind.
                        quiet = answer[0] != OK
            except _Talking:
                #The debugger has the machine, which the next command finds for itself.
                pass
        if quiet:
            until = time.monotonic() + FRAMEDEADLINE
            while time.monotonic() < until:
                if self.serial.read(256):
                    until = time.monotonic() + FRAMEDEADLINE
        #Only now, so a second break in here leaves the next command to settle again.
        self.unanswered = None
        return
    def _transact(self, code, payload, replysize, escape=None, raw=None):
        if self.unanswered is not None:
            self._settle()
        while True:
            self.seq = self.seq % 255 + 1
            body = struct.pack(">BBH", self.seq, code, len(payload)) + payload
            frame = bytes([SYNCREQ]) + body + struct.pack(">I", self.crc.crc(body))
            #An F ends EXIT's and DEBUG's wait at the debugger's rate, so one retried after its answer was lost must carry none.
            #Nor a RATE: its retries reach a proxy that has moved, which they send to listen at the debugger's rate, where it hears the rest of them. No number mends a payload that holds the byte itself, as SERPER 70's does.
            if code not in (EXIT, DEBUG, RATE) or b"F" not in frame or b"F" in payload:
                break
        #An answer in the escape form is twice its memory at the longest, and what is left of a damaged one is noise.
        most = replysize * (1 if escape is None else 2)
        wire = (len(frame) + most + 9) * 10 / self.serial.baudrate
        #Counted over every try, since SAD's banner comes back only every few seconds; a call answers twice, ACCEPTED and its result.
        (self.noise, self.heard, self.noisecap) = (0, b"", NOISE + most + 18)
        try:
            for attempt in range(self.retries):
                self._debugger._writeall(frame)
                answer = self._answer(self.seq, replysize, time.monotonic() + REPLYWAIT + 3 * wire, escape)
                if answer is None or answer[0] == NAK:
                    self.retried += 1
                    answer = self._late(replysize, escape)
                if answer is not None and answer[0] == ACCEPTED and raw is not None:
                    #A PUT's bytes go only once its header has checked, so a header the proxy refused never leaves them in its hunt as noise; a stalled one costs the whole PUT again.
                    self._debugger._writeall(raw)
                    answer = self._answer(self.seq, 0, time.monotonic() + REPLYWAIT + 30 * (len(raw) + 9) / self.serial.baudrate)
                    if answer is None or answer[0] == NAK:
                        self.retried += 1
                        answer = self._late(0)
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
            if code in (EXIT, DEBUG):
                raise
            #A crash in a call, or a bus error in a read, took the machine into the debugger; endcall() reports it as a call that did not come back through its pad.
            self._todebugger(byte=False)
            raise DebuggerCallError("callproxy: the debugger answered where the proxy should have.")
        except KeyboardInterrupt:
            #Its answer is still owed. Left unread it is noise to the next command, and a frame's worth of noise reads as a debugger talking, which ended the conversation with the proxy still holding the machine (#386).
            self.unanswered = (self.seq, code, replysize)
            raise
        raise DebuggerLinkError(f"callproxy: no answer to command {code} in {self.retries} tries.")
    #Not _read: that is the debugger's own serial read, which memsend and the rest reach through this wrapper once the proxy has gone.
    def _fetch(self, addr, size, escape=None):
        #escape: that byte the escape of the form the memory is asked for in, which leaves runs of four and more alike off the line.
        data = b""
        while len(data) < size:
            n = min(size - len(data), READMOST)
            data += self._transact(READ8, struct.pack(">IHBB", addr + len(data), n, escape is not None, escape or 0), n, escape)
        return data
    def _store(self, addr, data):
        #More than a frame goes as PUTs, each's CRC taken where its bytes landed, with no copy and no round trip a frame; a frame's worth as WRITE8, whose one round trip is half PUT's.
        for at in range(0, len(data), PUTMOST):
            piece = data[at:at + PUTMOST]
            if len(piece) > self.limit - 4:
                self._transact(PUT, struct.pack(">III", addr + at, len(piece), self.crc.crc(piece)), 0, raw=piece)
            else:
                self._transact(WRITE8, struct.pack(">I", addr + at) + piece, 0)
        return
    def peek8(self, addr):
        if self._ondebugger():
            return self._debugger.peek8(addr)
        return self._fetch(addr, 1)[0]
    def peek16(self, addr):
        if self._ondebugger():
            return self._debugger.peek16(addr)
        #A 68000 or 68010 takes an address error on an odd word (#337), so those go as bytes, as ROM-Wack's peek16 splits them.
        return struct.unpack(">H", self._fetch(addr, 2) if addr & 1 else self._transact(READ16, struct.pack(">I", addr), 2))[0]
    def peek32(self, addr):
        if self._ondebugger():
            return self._debugger.peek32(addr)
        return struct.unpack(">I", self._fetch(addr, 4) if addr & 1 else self._transact(READ32, struct.pack(">I", addr), 4))[0]
    def poke8(self, addr, value):
        if self._ondebugger():
            return self._debugger.poke8(addr, value)
        self._store(addr, bytes([value & 0xFF]))
        return
    def poke16(self, addr, value):
        if self._ondebugger():
            return self._debugger.poke16(addr, value)
        if addr & 1:
            self._store(addr, struct.pack(">H", value & 0xFFFF))
        else:
            self._transact(WRITE16, struct.pack(">IH", addr, value & 0xFFFF), 0)
        return
    def poke32(self, addr, value):
        if self._ondebugger():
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
    def readmem(self, addr, size, escape=None):
        if self._ondebugger(self._sized(size)):
            #A debugger's own read knows no form; the snippets' in its place does.
            return self._debugger.readmem(addr, size) if escape is None else self._debugger.readmem(addr, size, escape)
        data = self._fetch(addr, size, escape)
        self.vouched = (addr, size)
        return data
    def writemem(self, addr, data):
        if self._ondebugger(self._sized(len(data))):
            return self._debugger.writemem(addr, data)
        self._store(addr, bytes(data))
        #True where the bytes were checked: WRITE8's in its frame, PUT's where they landed; a debugger's own write by neither.
        return True
    def _readmem(self, addr, size):
        if self._ondebugger(self._sized(size)):
            return self._debugger._readmem(addr, size)
        return self._fetch(addr, size)
    def _writemem(self, addr, data):
        if self._ondebugger(self._sized(len(data))):
            return self._debugger._writemem(addr, data)
        self._store(addr, bytes(data))
        return
    def readstr(self, addr):
        if not self.live:
            #The debugger's own way with a string, run on this object: each read it makes is counted, and those after a move go through the proxy.
            return self._debugger.readstr.__func__(self, addr)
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
        carry = kwargs.get("carry") or {}
        carried = b"".join(data + bytes(len(data) & 1) for data in carry.values())
        if self.live and (kwargs.get("wait") is False or kwargs.get("ipl") is not None or 64 + len(carried) > self.limit or self._debugger.codedirty or not set(regs) <= set(REGS)):
            self._leave("callargs")
        if self._ondebugger(self._debugger.CALLEXCHANGES):
            return self._debugger.callargs(**kwargs)
        at = self.work + CARRYOFF
        for (reg, data) in carry.items():
            (regs[reg.lower()], at) = (at, at + ((len(data) + 1) & ~1))
        #A register the caller does not name keeps the previous call's result, as the frame does today.
        image = [regs.get(reg, self.regs[n]) & 0xFFFFFFFF for (n, reg) in enumerate(REGS)]
        began = time.monotonic()
        self.regs = list(struct.unpack(">15I", self._transact(CALL, struct.pack(">16I", kwargs["addr"], *image) + carried, 60)))
        if kwargs.get("time"):
            print(f'Call took {time.monotonic() - began}s', file=sys.stderr)
        if kwargs.get("result"):
            return self.regs[REGS.index(kwargs["result"].lower())]
        return
