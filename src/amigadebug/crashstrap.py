import time
import serial
#RawPutChar polls for this while it prints, and calls Debug() when it sees one, which is the only way into a machine that is blinking rather than talking.
DELCHAR = 0x7F
POKEINTERVAL = 0.3
#One fault alone reaches an alert only a mouse button can answer. A mechanical contact bounces, and the second fault during alert handling is what faults the alert handler itself and takes the blink-then-reboot path.
BURSTPULSES = 2
BURSTGAP = 0.2
BURSTWATCH = 4.0
def openlink(port):
    #Opened here and closed again so opensession can open it the ordinary way: nothing else in the CLI attaches to a machine that is not in the debugger yet.
    return serial.serial_for_url(port, baudrate=9600, timeout=POKEINTERVAL, exclusive=True)
def waitfordebugger(link, timeout, poke=False):
    #Any byte at all means the ROM is talking, whether that is an entry banner or the echo of the DEL break-in.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if link.read(1):
            return True
        if poke:
            link.write(bytes([DELCHAR]))
    return False
def waitforentry(port, timeout, poke=False):
    link = openlink(port)
    try:
        return waitfordebugger(link, timeout, poke)
    finally:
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
