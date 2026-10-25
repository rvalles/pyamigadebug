import datetime
import json
import os
#IOStdReq fields, with io_Actual and io_Length overlaying a timerequest's tv_secs and tv_micro.
io_Command = 0x1C
io_Flags = 0x1E
io_Actual = 0x20
io_Length = 0x24
IOF_QUICK = 1 << 0
UNIT_VBLANK = 1
CMD_NONSTD = 9
AMIGA_EPOCH = datetime.datetime(1978, 1, 1)
#A century of seconds: anything past it means the command number was wrong rather than the clock.
PLAUSIBLE = 60 * 60 * 24 * 365 * 100
#Every zone in use is a multiple of 15 minutes from UTC, +5:45 and +12:45 included, and none is further out than 14 hours.
ZONESTEP = 15 * 60
ZONEMAX = 14 * 60 * 60
#Per serial port, since a machine without a battery clock tells its zone only when it is woken running.
ZONES = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "amigadebug", "zones.json")
def stamp(secs, micro):
    return AMIGA_EPOCH + datetime.timedelta(seconds=secs, microseconds=micro)
def hostutc():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
def hostzone():
    return int(datetime.datetime.now().astimezone().utcoffset().total_seconds())
def zonename(zone):
    return f"UTC{'-' if zone < 0 else '+'}{abs(zone) // 3600:02}:{abs(zone) % 3600 // 60:02}"
def rememberedzone(port):
    try:
        return json.load(open(ZONES)).get(port)
    except (OSError, ValueError):
        return None
def rememberzone(port, zone):
    try:
        zones = json.load(open(ZONES))
    except (OSError, ValueError):
        zones = {}
    zones[port] = zone
    os.makedirs(os.path.dirname(ZONES), exist_ok=True)
    with open(ZONES, "w") as out:
        json.dump(zones, out)
    return
class SysTime(object):
    #timer.device's system time as SetClock and SetDate reach it, through an IORequest of our own on UNIT_VBLANK.
    def __init__(self, session):
        self.session = session
        (self.msgport, self.ioreq, self.opened, self.getcmd) = (0, 0, False, None)
        return
    def __enter__(self):
        try:
            self.open()
        except BaseException:
            self.close()
            raise
        return self
    def __exit__(self, exctype, excvalue, exctraceback):
        self.close()
        return False
    def open(self):
        execlib = self.session.execlib
        devname = self.session.getaddrstr("timer.device")
        #Pre-v36 these are hand-built out of AllocMem and AllocSignal, so both can fail, and a request built on a port that is not there is poked through address zero.
        if not (msgport := execlib.createmsgport()):
            raise SystemExit("createmsgport() failed.")
        self.msgport = msgport
        if not (ioreq := execlib.createiorequest(msgport)):
            raise SystemExit("createiorequest() failed.")
        self.ioreq = ioreq
        if err := execlib.OpenDevice(devname, UNIT_VBLANK, ioreq, 0):
            raise SystemExit(f"OpenDevice timer.device failed: {err:#x}")
        self.opened = True
        #TR_GETSYSTIME's command number is not the same on every kickstart, so take whichever answers with a plausible time rather than assuming one.
        for candidate in (CMD_NONSTD + 1, CMD_NONSTD):
            (ioerr, secs, micro) = self._do(candidate)
            if not ioerr and 0 <= secs < PLAUSIBLE:
                self.getcmd = candidate
                return
        raise SystemExit("No TR_GETSYSTIME command number answered with a plausible time.")
    def close(self):
        execlib = self.session.execlib
        #Deleting a request the device still holds corrupts its device list.
        if self.opened:
            execlib.CloseDevice(self.ioreq)
            self.opened = False
        if self.ioreq:
            execlib.deleteiorequest(self.ioreq)
            self.ioreq = 0
        if self.msgport:
            execlib.deletemsgport(self.msgport)
            self.msgport = 0
        return
    def _do(self, command):
        amiga = self.session.amiga
        amiga.poke16(self.ioreq + io_Command, command)
        amiga.poke8(self.ioreq + io_Flags, IOF_QUICK)
        ioerr = self.session.execlib.DoIO(self.ioreq)
        return (ioerr, amiga.peek32(self.ioreq + io_Actual), amiga.peek32(self.ioreq + io_Length))
    def get(self):
        (ioerr, secs, micro) = self._do(self.getcmd)
        return stamp(secs, micro)
    def set(self, when):
        #when is a datetime, or a function read as late as the write allows; answers the time read back.
        amiga = self.session.amiga
        when = when() if callable(when) else when
        amiga.poke32(self.ioreq + io_Actual, int((when - AMIGA_EPOCH).total_seconds()))
        amiga.poke32(self.ioreq + io_Length, when.microsecond)
        amiga.poke16(self.ioreq + io_Command, self.getcmd + 1)
        amiga.poke8(self.ioreq + io_Flags, IOF_QUICK)
        if ioerr := self.session.execlib.DoIO(self.ioreq):
            raise SystemExit(f"TR_SETSYSTIME failed: {ioerr:#x}")
        return self.get()
