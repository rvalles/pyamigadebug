import threading
import time
import serial
from .debugger import DebuggerLinkError
from .romwack import RomWack
from .sad import SAD
from .session import SYNCTIMEOUTS
#RawPutChar polls for this while it prints, and calls Debug() when it sees one, which is the only way into a machine that is blinking rather than talking.
DELCHAR = 0x7F
#What to poke at a machine that will enter through a bootblock instead. optdebug tests SERDATR's RBF, which any byte sets, and only RawPutChar cares that the byte is DEL: one left pending when the bootblock calls Debug() is taken by RawPutChar as a fresh request, and since it re-tests a stale D0 without ever reading the port, the entries nest a frame deeper each time until the supervisor stack is gone. Measured 2026-08-24: DEL gave pc 0xb200000, NUL gave a clean entry off the same disk.
#Not NUL either: one reaching a parked line editor faults ROM-Wack at a wild address, and the alert that follows reboots the machine. XON is the byte RawPutChar's flow control already expects to mean nothing, and a parked ROM-Wack answers it with silence.
WAKECHAR = 0x11
POKEINTERVAL = 0.3
#One fault alone reaches an alert only a mouse button can answer. A mechanical contact bounces, and the second fault during alert handling is what faults the alert handler itself and takes the blink-then-reboot path.
BURSTPULSES = 2
BURSTGAP = 0.2
BURSTWATCH = 4.0
def openlink(port):
    #Opened here and closed again so opensession can open it the ordinary way: nothing else in the CLI attaches to a machine that is not in the debugger yet.
    return serial.serial_for_url(port, baudrate=9600, timeout=POKEINTERVAL, exclusive=True)
def waitfordebugger(link, timeout, poke=False, char=DELCHAR):
    #Any byte at all means the ROM is talking, whether that is an entry banner or the echo of the DEL break-in.
    #Poking is for a machine that is RUNNING and nothing else. Measured on both debuggers: a parked ROM-Wack answers a bare DEL with nothing at all, and poking a parked SAD suppresses the idle banner it would otherwise send every few seconds, since that banner only comes when its serial read times out with nothing pending.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if link.read(1):
            return True
        if poke:
            link.write(bytes([char]))
    return False
def waitforentry(port, timeout, poke=False, char=DELCHAR):
    link = openlink(port)
    try:
        return waitfordebugger(link, timeout, poke, char)
    finally:
        link.close()
#Long enough for a debugger that is there to answer, short enough that a running machine is barely delayed.
def alreadyparked(port, debuggername, timeout=None):
    #Neither listening nor poking finds a debugger that is already parked, so the only thing that does is a real attach.
    #Also a safety check rather than a convenience: firing BERR at a parked machine faults the debugger's own polling loop.
    #A parked SAD only re-prompts about every six seconds, and calling it absent is what sends the burst below into it.
    if timeout is None:
        timeout = SYNCTIMEOUTS[debuggername]
    link = serial.serial_for_url(port, baudrate=9600, timeout=None, exclusive=True)
    abort = threading.Event()
    timer = threading.Timer(timeout, abort.set)
    timer.start()
    try:
        (SAD if debuggername == "sad" else RomWack)(serial=link, Debug=False, syncabort=abort)
        return True
    except (DebuggerLinkError, TimeoutError):
        return False
    finally:
        timer.cancel()
        link.close()
def berrburst(berry):
    for pulse in range(BURSTPULSES):
        if pulse:
            time.sleep(BURSTGAP)
        berry.pulse("berr")
    return
def crashintodebugger(port, berry, bursts):
    #Bursts, never a loop of single pulses: one pulse can only ever leave a guru behind, and repeating that unattended just collects more of them.
    link = openlink(port)
    try:
        for burst in range(1, bursts + 1):
            berrburst(berry)
            if waitfordebugger(link, BURSTWATCH, poke=True):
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
    if execlib.version < 36:
        #strap is last in the table on these, so dropping the final entry is all it takes.
        execlib.removeresidentstrap()
        return None
    #Chip so the address has bit 31 clear: a set one marks a jump to another table rather than a module.
    romtag = execlib.AllocMem(execlib.rt_sizeof, execlib.MEMF_CLEAR | execlib.MEMF_CHIP)
    amiga.poke16(romtag + execlib.rt_MatchWord, execlib.RTC_MATCHWORD)
    amiga.poke32(romtag + execlib.rt_MatchTag, romtag)
    amiga.poke8(romtag + execlib.rt_Flags, 1)
    amiga.poke8(romtag + execlib.rt_Version, execlib.version)
    amiga.poke32(romtag + execlib.rt_Init, amiga.execdebug)
    execlib.replaceresidentbyname("strap", romtag)
    return romtag
