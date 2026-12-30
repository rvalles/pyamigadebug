import threading
import time
import serial
from .debugger import DebuggerLinkError
from .executils import ExecUtils
from .session import DEBUGGERS
#RawPutChar polls for this while it prints, and calls Debug() when it sees one, which is the only way into a machine that is blinking rather than talking.
DELCHAR = 0x7F
POKEINTERVAL = 0.3
#Silence a re-entry can take after a cut banner: the wild code ran 0.2 to 1.2s on an A500+ under 1.3, then the dead end blinks 0.92s before it looks.
REENTRYQUIET = 6.0
#One fault alone reaches an alert only a mouse button can answer. A mechanical contact bounces, and the second fault during alert handling is what faults the alert handler itself and takes the blink-then-reboot path.
BURSTPULSES = 2
BURSTGAP = 0.2
BURSTWATCH = 4.0
def openlink(port, debuggername):
    #Opened here and closed again so opensession can open it the ordinary way: nothing else in the CLI attaches to a machine that is not in the debugger yet.
    #The rate comes from the backend rather than a constant: AROS reprograms SERPER for 115200 in DebugInit(), and a 9600 byte poked at that receiver never latches, which is why the bootblock entry looked broken there.
    return serial.serial_for_url(port, baudrate=DEBUGGERS[debuggername].baudrate, timeout=POKEINTERVAL, exclusive=True)
def waitfordebugger(link, timeout, debuggername, poke=False, char=DELCHAR, abort=None):
    #Any byte at all means the ROM is talking, whether that is an entry banner or the echo of the DEL break-in.
    #Poking is for a machine that is RUNNING and nothing else. Measured on both debuggers: a parked ROM-Wack answers a bare DEL with nothing at all, and poking a parked SAD suppresses the idle banner it would otherwise send every few seconds, since that banner only comes when its serial read times out with nothing pending.
    #A timeout of None is no deadline at all, for a program that runs until someone quits it.
    deadline = None if timeout is None else time.monotonic() + timeout
    while deadline is None or time.monotonic() < deadline:
        if abort is not None and abort.is_set():
            return False
        if (seen := link.read(1)):
            return readbanner(link, seen, abort) if poke and debuggername == "romwack" else True
        if poke:
            link.write(bytes([char]))
    return False
def bannerwhole(seen):
    #From the last rom-wack line, as the attach reads one, and whole once the line after AR: has ended.
    lines = seen.split(b'\n')
    marks = [n for (n, line) in enumerate(lines) if b'rom-wack' in line]
    return any(line.strip(b'\r ').startswith(b'AR:') for line in lines[marks[-1] if marks else 0:-2])
def readbanner(link, seen, abort):
    #Nothing goes out until a banner is whole: a DEL that RawPutChar takes while ROM-Wack prints one runs wild code into a second dead end, which enters again on the DEL still in SERDATR only if no byte has come since.
    quiet = time.monotonic() + REENTRYQUIET
    while not bannerwhole(seen) and time.monotonic() < quiet:
        if abort is not None and abort.is_set():
            return False
        if (got := link.read(1)):
            (seen, quiet) = (seen + got, time.monotonic() + REENTRYQUIET)
    return True
def waitforentry(port, timeout, debuggername, poke=False, char=None, abort=None):
    if char is None:
        char = DEBUGGERS[debuggername].WAKECHAR
    link = openlink(port, debuggername)
    try:
        return waitfordebugger(link, timeout, debuggername, poke, char, abort)
    finally:
        link.close()
#Long enough for a debugger that is there to answer, short enough that a running machine is barely delayed.
def alreadyparked(port, debuggername, timeout=None):
    #Neither listening nor poking finds a debugger that is already parked, so the only thing that does is a real attach.
    #Also a safety check rather than a convenience: firing BERR at a parked machine faults the debugger's own polling loop.
    #A parked SAD only re-prompts about every six seconds, and calling it absent is what sends the burst below into it.
    if timeout is None:
        timeout = DEBUGGERS[debuggername].synctimeout
    link = serial.serial_for_url(port, baudrate=DEBUGGERS[debuggername].baudrate, timeout=None, exclusive=True)
    abort = threading.Event()
    timer = threading.Timer(timeout, abort.set)
    timer.start()
    try:
        try:
            probe = DEBUGGERS[debuggername](serial=link, Debug=False, syncabort=abort)
        except (DebuggerLinkError, TimeoutError):
            return False
        #Outside the absent case: a parked machine whose release failed is still parked.
        probe.releaseinterrupts()
        return True
    finally:
        timer.cancel()
        link.close()
def berrburst(berry):
    for pulse in range(BURSTPULSES):
        if pulse:
            time.sleep(BURSTGAP)
        berry.pulse("berr")
    return
def crashintodebugger(port, berry, bursts, debuggername):
    #Bursts, never a loop of single pulses: one pulse can only ever leave a guru behind, and repeating that unattended just collects more of them.
    link = openlink(port, debuggername)
    try:
        for burst in range(1, bursts + 1):
            berrburst(berry)
            #The deadend blink takes DEL alone; the backend's WAKECHAR is for the entries a bootblock makes.
            if waitfordebugger(link, BURSTWATCH, debuggername, poke=True, char=DELCHAR):
                return burst
    finally:
        link.close()
    return None
def armcoolcapture(session):
    #CoolCapture is called unconditionally on every boot, before the resident walk, which is what makes it the one capture vector a crash can plant.
    (amiga, execlib) = (session.amiga, session.execlib)
    amiga.poke32(execlib.base + execlib.CoolCapture, amiga.execdebug)
    #Without this the reboot's own integrity check fails, exec is rebuilt from scratch, and the vector we just planted goes with it.
    execlib.sysvarschksum()
    #exec's alert path marks address 0 with 'HELP' while it runs, and leaving it set makes the next alert read as a recursive one.
    amiga.poke32(0, 0)
    return
def disablestrap(session):
    #strap takes over the boot and never returns, so exec's cold-start tail, and the endless Debug() loop it ends in, is unreachable while it is in the walk.
    (amiga, execlib) = (session.amiga, session.execlib)
    executil = ExecUtils(debugger=amiga, execlib=execlib)
    if execlib.version < 36:
        executil.removeresident("strap")
        return None
    #Chip so the address has bit 31 clear: a set one marks a jump to another table rather than a module.
    romtag = execlib.AllocMem(execlib.rt_sizeof, execlib.MEMF_CLEAR | execlib.MEMF_CHIP)
    amiga.poke16(romtag + execlib.rt_MatchWord, execlib.RTC_MATCHWORD)
    amiga.poke32(romtag + execlib.rt_MatchTag, romtag)
    amiga.poke8(romtag + execlib.rt_Flags, 1)
    amiga.poke8(romtag + execlib.rt_Version, execlib.version)
    amiga.poke32(romtag + execlib.rt_Init, amiga.execdebug)
    executil.replaceresident("strap", romtag)
    return romtag
