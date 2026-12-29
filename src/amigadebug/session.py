import datetime
import functools
import signal
import socket
import sys
import threading
import serial
from .debugger import DebuggerLinkError
from .battclock import BattClock
from .romwack import RomWack
from .sad import SAD
from .arossad import AROSSAD
from .execlibrary import ExecLibrary
from .snippets import AmigaSnippets, finddirectory
from .callproxy import CRCSNIPPETS, CallProxy, NoProxy, ProxyMismatch, Woken, crcsnippet, fetch, untargetinto
from .serialrate import rateforserper, serperforrate, usablerate
from .systime import ZONEMAX, ZONESTEP, SysTime, hostutc, hostzone, rememberedzone, rememberzone, zonename
#A registry rather than a chain of comparisons: the old form fell back to RomWack for any name it did not know, so a typo attached the wrong protocol to a live machine.
#Each class carries its own synctimeout, so adding a backend needs nothing here but the entry.
DEBUGGERS = {"romwack": RomWack, "sad": SAD, "arossad": AROSSAD}
def heldterm(fn):
    #A second SIGTERM, as timeout sends, would cut the hand-back short and leave the frame half put back, so it waits for the end; SIGKILL still stops one that is stuck.
    #Held in Python, not masked: a mask is per thread, and the serial reader thread would take the signal for the main one.
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if threading.current_thread() is not threading.main_thread():
            return fn(*args, **kwargs)
        held = []
        old = signal.signal(signal.SIGTERM, lambda signum, frame: held.append(signum))
        try:
            return fn(*args, **kwargs)
        finally:
            signal.signal(signal.SIGTERM, old)
            if held:
                signal.raise_signal(signal.SIGTERM)
    return wrapper
class PromptSocket(object):
    #Stands in for a TCP port's socket on Linux. A far end that writes a reply a byte at a time has all but the first held by its Nagle until that one is ACKed, and the kernel delays the ACK 40 ms unless told at every recv to send it now.
    def __init__(self, sock):
        self.sock = sock
    def __getattr__(self, name):
        return getattr(self.sock, name)
    def recv(self, size):
        data = self.sock.recv(size)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_QUICKACK, 1)
        return data
def prompttcp(port):
    #NODELAY for what this end types. The far end's Nagle is met by ACKing at once, on Linux alone: Windows' TCP_QUICKACK is another mechanism and macOS has none. pyserial keeps the socket under this name for socket:// and rfc2217:// alike.
    sock = getattr(port, "_socket", None)
    if sock is None:
        return
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    if sys.platform == "linux":
        port._socket = PromptSocket(sock)
    return
def promptusb(port):
    #An FTDI chip holds a short answer back for up to 16 ms unless its driver is told 1. Only pyserial 3.5 and later can, on Linux, and not every driver there takes it.
    try:
        port.set_low_latency_mode(True)
    except (AttributeError, NotImplementedError, ValueError):
        pass
    return
class _Either(object):
    #A caller's abort or a deadline, whichever comes first, as the one event a debugger's attach looks at.
    def __init__(self, *events):
        self.events = events
    def is_set(self):
        return any(event.is_set() for event in self.events)
class Session(object):
    #Everything a script needs before it can do anything: the serial port, a synced debugger, exec.library, and the snippet transport.
    #The warning about a fast line is said once, however many times a command connects; amigaXfer clears this at each Connect.
    fastwarned = False
    def __init__(self, port, debugger="romwack", debug=False, synctimeout=None, execlib=True, snippets=True, serper=30, rate=None, readserper=None, writeserper=None, verifyupload=True, paranoid=False, memflags=0, proxy=False, wake=False, rejoin=False, settime=True, syncabort=None, verbose=False):
        #The rate arithmetic these feed runs inside _startsnippets, by which point exec is Disabled and a raise leaves no object to close.
        for (name, value) in (("serper", serper), ("readserper", readserper), ("writeserper", writeserper)):
            if value is not None and not 0 <= value <= 0xFFFF:
                raise ValueError(f"{name} {value} is outside what the SERPER register holds (0 to 65535).")
        if rate is not None and rate <= 0:
            raise ValueError(f"rate {rate} is not a bitrate.")
        self.debuggername = debugger
        self.debug = debug
        self.serper = serper
        #Held unresolved until _startsnippets, since a rate cannot be turned into a serper before the machine's clock is known.
        self.rate = rate
        self.readserper = readserper
        self.writeserper = writeserper
        self.verifyupload = verifyupload
        self.paranoid = paranoid
        #Where the snippets and their buffers land. The flasher needs MEMF_CHIP so the programming loop's own fetches contend with DMA.
        self.memflags = memflags
        #snippets says whether the transport is NEEDED, and so installed where it is missing; proxy says whether the call proxy may be USED. Without snippets a session keeps the proxy a wake finds and installs nothing where there is none.
        self.wantexeclib = execlib or snippets
        #Set-up remarks (the clock, the rate, the transport found) only on asking, so what stderr carries by default is worth reading.
        self.quiet = not verbose and not debug
        self.wantsnippets = snippets
        self.proxy = proxy
        #The caller's own bound on the sync in place of the timer, for a GUI that waits until its user cancels.
        self.syncabort = syncabort
        #Found running and woken by setrbf's magic byte, or rejoined in a proxy so woken, so by default it is left running again.
        self.woke = wake or rejoin
        #Woken from a running machine, whose clock ran until the wake; a debugger found parked may have held it stopped for hours.
        self.fresh = False
        #A call proxy that a host left running was ended on the way to this session.
        self.fetched = False
        #What close() gives the system time back from: the battery clock, or the Amiga's offset from the host's UTC, or the host's local time where the clock was never set or hosttime() chose it.
        (self.port, self.settime, self.battclock, self.zone, self.neverset, self.hostset) = (port, settime, None, None, False, False)
        self.amiga = None
        self.execlib = None
        self.snip = None
        (self.crcname, self.packstep, self.cpu020) = (CRCSNIPPETS[0], 2, False)
        #What getaddrstr() allocated when there is no snippet transport to key it against, so close() can give it back.
        self.strings = []
        #The loop is entered before the snippets are built, so self.snip cannot stand in for it.
        self.indebugloop = False
        self.calltask = None
        self.victimtask = None
        self.victimsigwait = None
        #serial_for_url so a device path and an rfc2217:// or socket:// URL are both accepted; exclusive is ignored by the URL backends rather than rejected.
        self.serial = serial.serial_for_url(port, baudrate=9600, timeout=None, exclusive=True)
        prompttcp(self.serial)
        promptusb(self.serial)
        #A hires screen of 8 or 16 colours can keep a 68000 off the chip bus for longer than a character lasts. Said before the Amiga is spoken to, as a connect it spoils may go no further.
        fastest = min(each for each in (serper if rate is None else serperforrate(rate, True), readserper, writeserper) if each is not None)
        if (snippets or proxy) and fastest < serperforrate(115200, True) and not Session.fastwarned:
            Session.fastwarned = True
            print("WARNING: in some video modes, serial above 115200 might be unreliable.", file=sys.stderr)
        #Nothing below has an owner until __init__ returns: a caller that never receives the object cannot close() it.
        #The sync is INSIDE this, not before it, because a failed attach is the common case rather than the rare one: whoever is probing whether a machine is parked reaches it every time the machine is running.
        #Leaving it outside kept the port locked for the rest of the process. The traceback holds the frame that holds the half-built session that holds the serial object, and that cycle outlives refcounting, so the fd survived until a gc pass. MEASURED 2026-09-19 on a pty: reopening failed straight after the failure and succeeded after gc.collect(). Over rfc2217 the exclusive open protects nothing and none of this showed.
        try:
            self.amiga = self._rejoin(synctimeout) if rejoin else self._wake(synctimeout) if wake else self._sync(synctimeout, first=True)
            if self.fetched:
                self._tellfetched()
            self.attached = hostutc()
            #At a debugger prompt a session that needs no transport starts on the debugger and may move onto one it finds, once it has spent there what the move costs (_move).
            lazy = False
            if not snippets:
                lazy = bool(proxy) and not isinstance(self.amiga, CallProxy) and self.wantexeclib and not paranoid
                self.wantsnippets = self.proxy = proxy = bool(proxy) and isinstance(self.amiga, CallProxy)
                #The proxy is spoken to through exec's library, whatever the verb asked for.
                self.wantexeclib = self.wantexeclib or proxy
            #Wrapped before ExecLibrary and the snippets take hold of it, so they reach the proxy while it runs; the debugger's own code never does.
            if (proxy or lazy) and not isinstance(self.amiga, CallProxy):
                self.amiga = CallProxy(self.amiga)
            woken = proxy and self.amiga.woken
            if self.wantexeclib:
                self.execlib = ExecLibrary(self.amiga)
                if woken:
                    self.amiga.execbase = self.execlib.base
                else:
                    self._promote()
                #Read once: each read is a call through the debugger.
                cpu = self.execlib.cputype()
                #A breakpoint moves code, which only a CPU with a cache has to be told about.
                if cpu not in ("68000", "68010"):
                    self.amiga.cacheclear = self.execlib.ClearCacheU
                #Asked of the CPU rather than assumed, since #39 and #40 were both this assumption made statically: an accelerated machine has RAM well above 24 bits and its frames are honest.
                self.amiga.maxpc = 0xFFFFFF if cpu in ("68000", "68010") else None
                self.crcname = crcsnippet(cpu)
                #lz4pack.o looks at every place by longwords on odd addresses, which these two cannot read: for them the even places only.
                self.packstep = 2 if cpu in ("68000", "68010") else 1
                self.cpu020 = cpu not in ("68000", "68010")
                #The woken proxy runs in setrbf's own Process and Disables itself; a debugger's attach starts here instead.
                if not woken:
                    self._startcalltask()
                    #Disabled from attaching rather than from whenever the transport starts: every backend is unreliable at wire speed with interrupts on, on a 7MHz 000/010, and a peek-only session runs the same wire.
                    self.execlib.sessiondisable()
            if self.wantsnippets:
                self._startsnippets()
            if proxy:
                self.amiga.start(self.snip)
            if self.fresh and self._owestime():
                self._readtime(self.attached)
            if lazy:
                self.amiga.arm(self._move)
        except BaseException:
            self._unwind()
            raise
        return
    def _move(self):
        #Called once, before the access that would pass the price. Only where a task's own Debug() stopped the machine: at an NMI or a crash nothing of ours is run unasked. The look is reads alone; this build's transport is started and the rest of the session goes through its proxy, and anything else leaves the session on the debugger for good.
        if not self.amiga.calledbytask() or (port := finddirectory(self.amiga, self.execlib)) is None:
            return
        (self.wantsnippets, self.proxy) = (True, True)
        try:
            self._startsnippets(port)
        except ProxyMismatch:
            (self.wantsnippets, self.proxy) = (False, False)
            self._unwinddebugloop()
            return
        if self.fresh and self._owestime():
            self._readtime(self.attached)
        return
    def _owestime(self):
        #Only where calls cost milliseconds, and not under AROS, whose timer.device is not Commodore's and is not measured yet.
        return self.settime and self.proxy and self.amiga.live and self.execlib is not None and self.execlib.version < 50
    def _readtime(self, attached):
        #The clock ran until the wake, so its distance from the host's is the Amiga's zone plus what earlier sessions took, which a 15-minute step rounds away.
        try:
            clock = BattClock(self.amiga)
            if clock.find() and BattClock.when(clock.read()):
                self.battclock = clock
                return
            with SysTime(self) as systime:
                zone = round((systime.get() - attached).total_seconds() / ZONESTEP) * ZONESTEP
            if abs(zone) > ZONEMAX:
                self.neverset = True
                return
            self.zone = zone
            rememberzone(self.port, zone)
        except (Exception, SystemExit) as error:
            self.settime = False
            print(f"NOTE: the system time could not be read, so this session leaves it alone: {error}", file=sys.stderr)
        return
    def hosttime(self):
        #The host's local time as the system's from here on, by the caller's choice over the Amiga's own: set now, for what the session stamps, and again by a close that lets the machine run. None where this session sets no time.
        if not self._owestime():
            return None
        with SysTime(self) as systime:
            got = systime.set(datetime.datetime.now)
        rememberzone(self.port, hostzone())
        self.hostset = True
        return got
    def _say(self, text):
        if not self.quiet:
            print(text, file=sys.stderr)
        return
    def _givetime(self):
        #Set from a function read as late as the write allows; what follows holds the clock again only for the rest of the hand-back.
        if not self._owestime():
            return
        try:
            if self.hostset:
                with SysTime(self) as systime:
                    got = systime.set(datetime.datetime.now)
                self._say(f"System time set to the host's local time: {got}")
                return
            clock = self.battclock
            if clock is None and not self.fresh:
                clock = BattClock(self.amiga)
                if not (clock.find() and BattClock.when(clock.read())):
                    clock = None
            if clock is not None:
                with SysTime(self) as systime:
                    got = systime.set(lambda: BattClock.when(clock.read()))
                self._say(f"System time set from the battery clock: {got}")
                return
            if self.neverset:
                with SysTime(self) as systime:
                    got = systime.set(datetime.datetime.now)
                rememberzone(self.port, hostzone())
                self._say(f"System time set to the host's local time, as it had never been set: {got}")
                return
            if (zone := self.zone if self.zone is not None else rememberedzone(self.port)) is None:
                self._say("System time left alone: no battery clock, and no offset from the host known for this port.")
                return
            with SysTime(self) as systime:
                got = systime.set(lambda: hostutc() + datetime.timedelta(seconds=zone))
            self._say(f"System time set to the host's at {zonename(zone)}: {got}")
        except (Exception, SystemExit) as error:
            #Never allowed to stop the close, which has the Enable still to do.
            print(f"NOTE: the system time could not be set: {error}", file=sys.stderr)
        return
    def _givebuffers(self):
        #The transfers' memory, 50 KB of it, back to an Amiga about to run on, where the call proxy makes that a matter of milliseconds.
        if not (self.snip and self.proxy and self.amiga.live):
            return
        try:
            self.snip.freebuffers()
        except (Exception, SystemExit) as error:
            #As _givetime(): never allowed to stop the close.
            print(f"NOTE: the transfers' buffers could not be freed: {error}", file=sys.stderr)
        return
    @heldterm
    def _unwind(self):
        #Each step guarded so one failure hides neither the rest nor the exception on its way out.
        for step in (self._unwindproxy, self._unwinddebugloop, self._unwindcalltask, self._unwindcontext, self._unwindenable, self._unwindinterrupts, self.serial.close):
            try:
                step()
            except Exception as error:
                print(f"NOTE: session setup failed and so did part of undoing it: {error}", file=sys.stderr)
        return
    def _unwindproxy(self):
        if self.proxy and self.amiga is not None:
            self.amiga.stop()
        return
    def _unwinddebugloop(self):
        if self.execlib and self.amiga.debugger == "SAD" and self.indebugloop:
            self.execlib.exitdebugloop(self.quiet)
            self.indebugloop = False
        return
    def _unwindcalltask(self):
        if self.calltask:
            self.execlib.releasecalltask(self.calltask, self.victimtask, self.victimsigwait)
            (self.calltask, self.victimtask, self.victimsigwait) = (None, None, None)
        return
    def _unwindcontext(self):
        #As close() does: the set-up's calls left their registers in the frame, which the next session would snapshot as the machine's own.
        if self.execlib and not (self.proxy and self.amiga.woken):
            self.amiga.writecontext()
        return
    def _unwindenable(self):
        if self.execlib:
            self.execlib.sessionenable()
        return
    def _unwindinterrupts(self):
        if self.amiga:
            self.amiga.releaseinterrupts()
        return
    def _promote(self):
        #A plain Debug() entry under AROS has no frame to call from, and an installed stub can give it one before the first call.
        if self.amiga.debugger == "AROSSAD" and self.amiga.frame is None and self.amiga.stub is not None:
            self.amiga.promote()
        return
    def _wake(self, synctimeout):
        #The magic byte answered by the proxy, once a session has pointed setrbf at it, or by the debugger, until one has.
        cls = DEBUGGERS[self.debuggername]
        woken = CallProxy(Woken(self.serial, cls), attach=self._handedover)
        while True:
            try:
                proxied = woken.wake(timeout=cls.synctimeout if synctimeout is None else synctimeout)
                break
            except DebuggerLinkError as error:
                #Silence may be a call proxy a host that died left, which the F's end; then the byte once more, and what answers that stands.
                if self.fetched:
                    raise DebuggerLinkError(f"{error} Something answered the F's that end such a proxy, and the byte went unanswered again after them: a debugger may have the machine, which a command without --wake attaches to.") from None
                if not fetch(self.serial, cls.baudrate):
                    raise DebuggerLinkError(f"{error} The F's that end such a proxy were not answered either; --rejoin takes over one that still answers at its own rate.") from None
                self.fetched = True
        #Whichever answered the byte, the proxy or setrbf's Debug(), the machine ran until it did, unless such a proxy had held it; silence raises.
        self.fresh = not self.fetched
        if woken.hooked is not None:
            print(f"NOTE: the Amiga was waiting at the exit of a program started by run, which returned {woken.hooked[1]}; this session runs there, in that program's place, and the program finishes once the Amiga is let go.", file=sys.stderr)
        return self._proxied(woken, proxied, synctimeout)
    def _rejoin(self, synctimeout):
        #The proxy a woken session's dead host left mid-conversation, at the snippet rate that host set for this clock or the other; the clock read since may have stood still for any time, so the session is not fresh.
        cls = DEBUGGERS[self.debuggername]
        woken = CallProxy(Woken(self.serial, cls), attach=self._handedover)
        rates = [usablerate(self.serial, rateforserper(self.serper if self.rate is None else serperforrate(self.rate, pal), pal)) for pal in (True, False)]
        try:
            proxied = woken.rejoin(list(dict.fromkeys(rates)))
        except NoProxy as error:
            #A wake's F's reach a proxy that hunts at another rate, and its byte a machine that runs.
            print(f"NOTE: {error} Going on as --wake does.", file=sys.stderr)
            return self._wake(synctimeout)
        if proxied is False:
            self.woke = False
            print("NOTE: the call proxy that answered was launched from a debugger, and what it had interrupted went with its host: it was sent back to that debugger, where the Amiga is left halted, and `amigadebug reboot` starts it afresh.", file=sys.stderr)
        return self._proxied(woken, proxied, synctimeout)
    def _proxied(self, woken, proxied, synctimeout):
        #True for this build's proxy, which a session that may not use it sends to the debugger; None for another build's, already sent there.
        if proxied is None:
            print("NOTE: the call proxy that answered is another build's, not this tool's; it was sent to the debugger, and this session goes on there.", file=sys.stderr)
        elif proxied:
            if self.proxy:
                return woken
            woken.handover(attach=False)
        return self._sync(synctimeout)
    def _tellfetched(self):
        #The debugger's own warning names the pad such a proxy came back through; a session that woke lets nothing run on from it.
        if self.amiga.strandedpad:
            self.woke = False
            print("NOTE: a call proxy that a host left running was ended to reach this debugger, and what it had interrupted went with that host: the Amiga is left halted, and `amigadebug reboot`, or amigaXfer's Reset exit, starts it afresh.", file=sys.stderr)
        elif self.woke:
            print("NOTE: a call proxy that a host left running held the Amiga and was ended, and the machine woken again; whatever that host was doing is left as it stood.", file=sys.stderr)
        return
    def _handedover(self):
        #A woken session that needs the debugger goes on as one that attached to setrbf's Debug(), set up as such an attach would have been.
        self.amiga.bind(self._sync(None))
        self._promote()
        self._startcalltask()
        self.execlib.sessiondisable()
        if self.snip and self.amiga.debugger == "SAD":
            self.execlib.enterdebugloop(self.quiet)
            self.indebugloop = True
        return
    def _sync(self, synctimeout, first=False):
        cls = DEBUGGERS[self.debuggername]
        if synctimeout is None:
            synctimeout = cls.synctimeout
        if self.syncabort is not None:
            #A caller's wait has no end of its own, and one timeout's silence may be a call proxy left by a host that died: the F's go once, and the wait goes on as the caller's.
            if first:
                timed = threading.Event()
                timer = threading.Timer(synctimeout, timed.set)
                timer.start()
                try:
                    return cls(serial=self.serial, Debug=self.debug, syncabort=_Either(self.syncabort, timed))
                except (DebuggerLinkError, TimeoutError):
                    if self.syncabort.is_set() or not timed.is_set():
                        raise
                    self.fetched = bool(fetch(self.serial, cls.baudrate).strip(b"F"))
                finally:
                    timer.cancel()
            return cls(serial=self.serial, Debug=self.debug, syncabort=self.syncabort)
        fetched = False
        while True:
            abort = threading.Event()
            timer = threading.Timer(synctimeout, abort.set)
            timer.start()
            try:
                return cls(serial=self.serial, Debug=self.debug, syncabort=abort)
            except (DebuggerLinkError, TimeoutError) as error:
                if fetched:
                    raise type(error)(f"{error} Something answered the F's sent to end a call proxy that a dead host left, but no {cls.__name__} prompt came after them: a floppyxfer that such a host left running answers that way, and so does a debugger other than the one --debugger names. Run the command again; if it fails the same way, check --debugger or reset the Amiga.") from None
                #first: a session's own attach, where a whole timeout without a debugger may be such a proxy: the F's end one, and the attach is made once more.
                if not first or not abort.is_set() or not (answer := fetch(self.serial, cls.baudrate)):
                    #A machine waiting at a run's exit is in the call proxy, where no debugger answers and the magic byte does.
                    raise type(error)(f"{error} If a program started by run has exited since, the Amiga is waiting at that exit, where --wake reaches it.") from None
                #F alone is no debugger entered anew, and a second attach would only wait as long again.
                if not answer.strip(b"F"):
                    raise type(error)(f"{error} The F's that end a call proxy left by a host that died came back as F alone: either such a proxy was woken and has let the Amiga run on, where --wake reaches it, or a debugger other than the one --debugger names is at its prompt and echoed them.") from None
                self.fetched = fetched = True
            finally:
                timer.cancel()
    def _startcalltask(self):
        #Before any call long enough to be preempted: by the time a capture is visible it has already cost the interrupted task its context.
        #Skipped where calls borrow the interrupted task's own stack, since there a capture is indistinguishable from that task's own context.
        if self.amiga.ownedcallstack() is None:
            return
        #An entry early in boot has no ThisTask at all, so there is no context for exec to capture and nothing to name ourselves in place of. Reading the TCB fields off address zero would answer from the vector table, and writing them back would edit it.
        if not self.amiga.peek32(self.execlib.base + self.execlib.CurTask):
            return
        #None where the debugger reports a stack it has not adopted, which ROM-Wack does from a user-mode entry once an NMI stub exists to read one out of. Calls there run on the interrupted task's stack anyway.
        if (tcb := self.amiga.reservecallstack(self.execlib.CALLTASKSIZE)) is None:
            return
        #Re-read after the reservation, so the TCB describes the stack that is left rather than the one it was carved from.
        (self.calltask, self.victimtask, self.victimsigwait) = self.execlib.createcalltask(tcb, *self.amiga.ownedcallstack())
        return
    def _startsnippets(self, found=None):
        #found is the directory _move came upon, which is adopted only if it is this build's.
        woken = self.proxy and self.amiga.woken
        #AROS has no debug-loop equivalent and must not be sent into one; the rest of the bootstrap is the same for all three.
        if self.amiga.debugger == "SAD" and not woken:
            self.execlib.enterdebugloop(self.quiet)
            self.indebugloop = True
        pal = self.execlib.is_pal(self.quiet)
        serper = self.serper if self.rate is None else serperforrate(self.rate, pal)
        readserper = serper if self.readserper is None else self.readserper
        writeserper = serper if self.writeserper is None else self.writeserper
        #memsend and memrecv can run at different serpers, and a shared one is probed once so its warning is not repeated.
        rates = {}
        for each in (serper, readserper, writeserper):
            if each not in rates:
                rates[each] = usablerate(self.serial, rateforserper(each, pal))
        (baudrate, readbaudrate, writebaudrate) = (rates[serper], rates[readserper], rates[writeserper])
        self._say(f"{'PAL' if pal else 'NTSC'} clock, serper {serper} -> {baudrate} baud")
        if woken:
            self.amiga.rate(serper, baudrate)
        self.snip = AmigaSnippets(
            debugger=self.amiga,
            serial=self.serial,
            execlib=self.execlib,
            allocmem=(lambda size, flags: self.execlib.AllocMem(size, flags | self.memflags)) if self.memflags else self.execlib.AllocMem,
            verifyupload=self.verifyupload,
            verifyuse=self.paranoid,
            debug=self.debug,
            quiet=self.quiet,
            serper=serper,
            baudrate=baudrate,
            readmemserper=readserper,
            readmembaudrate=readbaudrate,
            writememserper=writeserper,
            writemembaudrate=writebaudrate,
            #A paranoid session checks each snippet before it runs, which only the table path does.
            early=self.amiga.startfound if found is not None else self.amiga.startpinned if self.proxy and not self.paranoid else None,
            dirport=found,
            launch=self.amiga.start if self.proxy and not self.paranoid else None,
            crcname=self.crcname,
            packstep=self.packstep,
            cpu020=self.cpu020,
            place=self.amiga.places(crcname=self.crcname) if self.proxy else ())
        return
    def getaddrstr(self, text):
        #All the library-call subcommands want from the snippet transport is a NUL-terminated string in the Amiga's memory, which needs no transport at all.
        if self.snip is not None:
            return self.snip.getaddrstr(text)
        data = text.encode("latin-1") + b"\0"
        addr = self.execlib.AllocMem(len(data), self.execlib.MEMF_PUBLIC)
        self.amiga.writemem(addr, data)
        self.strings.append((addr, len(data)))
        return addr
    @heldterm
    def close(self, resume=None, free=None, keeplink=False):
        #Left as found: running if this session woke it, halted if it found it halted.
        #keeplink leaves the port open for a caller that goes on listening, as run does for its program's exit: what arrives while no port is open is lost.
        if resume is None:
            resume = self.woke
        #Nothing here can hand the machine back, and trying ends in an error of the stand-in's that hides the one which broke the conversation.
        if self.proxy and self.amiga.adrift():
            print("NOTE: this woken session lost its conversation with the call proxy and has no debugger, so it hands nothing back. The Amiga may still be inside the proxy, where a command with --rejoin takes it over, or in its debugger.", file=sys.stderr)
            if not keeplink:
                self.serial.close()
            return
        #Freeing is worth the time only when the machine keeps running afterwards; a session that leaves it halted can reuse the snippets next time, and a woken one keeps them for the next wake.
        if free is None:
            free = resume and not self.woke
        #While the proxy still answers, so its calls cost milliseconds.
        if resume:
            self._givetime()
            if not free:
                self._givebuffers()
        #While the proxy still answers, where this session has one; a session without one may free a block an earlier session's proxy left setrbf aimed at.
        if self.snip and free:
            untargetinto(self.amiga, self.snip.snips.values())
        if self.proxy and self.amiga.woken and self.amiga.live:
            if not free:
                #Nothing of a debugger's to put back: EXIT lets setrbf's Process carry on, DEBUG leaves it in Debug() for the next attach.
                if resume:
                    self.amiga.stop()
                else:
                    self.amiga.handover(attach=False)
                if not keeplink:
                    self.serial.close()
                return
            #freeall takes callproxy.o, which setrbf's Process must be out of, and does it from Debug() as any freeing session does.
            self.amiga.handover()
        #First, so the rest runs on the debugger exactly as without the proxy and freeall does not take callproxy.o from under itself; EXIT puts the context's registers back in the frame.
        if self.proxy:
            self.amiga.stop()
        #While calls still work, and even when the machine stays halted: the next session to resume it knows nothing of the breakpoints this one moved.
        self.amiga.flushcode()
        if self.snip and free:
            self.snip.freeall()
        if self.indebugloop:
            self.execlib.exitdebugloop(self.quiet)
            self.indebugloop = False
        #While calls still work, and whether or not the snippets are being kept: unlike a snippet these carry no key for a later session to find them by.
        for (addr, size) in self.strings:
            self.execlib.FreeMem(addr, size)
        self.strings = []
        #Always, even when the machine is left halted: ThisTask must name the interrupted task again before anything dispatches it.
        if self.calltask:
            self.execlib.releasecalltask(self.calltask, self.victimtask, self.victimsigwait)
            (self.calltask, self.victimtask, self.victimsigwait) = (None, None, None)
        #Releasing the stack forgets the range this compares against.
        self.amiga.checkcapturedtask()
        #After the last call, since a call is what needs it, and before any resume, since the debugger stops answering once the machine runs.
        self.amiga.releasecallstack()
        if self.execlib:
            if resume:
                self.amiga._resumefixups()
            #Calls clobber the interrupted code's scratch registers, which a machine left halted needs back too, or the next session snapshots them as its context; after ROM-Wack's FreeMem of a stack of its own, which is a call too.
            self.amiga.writecontext()
            #Never conditional on the snippets, since execlib tracks the Disable itself and is a no-op when there was none: one left standing stops the machine running even when it is told to, so DOS never finishes and a floppy write leaves the motor spinning.
            #Last, and as writes, so interrupts come back on with only the hand-back left to send.
            self.execlib.sessionenable()
        #Without the registers, which went back above.
        if resume:
            self.amiga.resume(registers=not self.execlib)
        else:
            self.amiga.restorecontext(registers=not self.execlib)
            #Left parked, the next attach has to find INTEN as this one did, or it never switches them back on.
            self.amiga.releaseinterrupts()
        if not keeplink:
            self.serial.close()
        return
    def __enter__(self):
        return self
    def __exit__(self, exctype, excvalue, exctraceback):
        #A session that failed mid-way must still release the Disable, but resuming a machine whose state we no longer trust is worse than leaving it halted.
        self.close(resume=False, free=False)
        return False
