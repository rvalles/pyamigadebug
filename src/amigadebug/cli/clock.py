import datetime
from ._common import opensession
from ..battclock import BattClock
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
def register(subparsers):
    parser = subparsers.add_parser("clock", help="Report the Amiga's system time and its battery-backed clock, and optionally set them.")
    parser.add_argument("--set", nargs="?", const="now", metavar="WHEN", help="Set the system time, or with --rtc the battery-backed clock, to the host's time or to a given 'YYYY-MM-DD HH:MM:SS'. Without this, --load or --save the clocks are only reported.")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--rtc", action="store_true", help="Work on the battery-backed clock alone. Every form drives the chip at $DC0000 directly, but this one needs neither timer.device nor the snippets, so it is quicker.")
    which.add_argument("--load", action="store_true", help="Set the system time from the battery-backed clock, as SetClock LOAD, after any --set.")
    which.add_argument("--save", action="store_true", help="Set the battery-backed clock from the system time, as SetClock SAVE, after any --set.")
    parser.add_argument("--utc", action="store_true", help="Work in UTC rather than the host's local time. The Amiga stores wall clock either way.")
    parser.set_defaults(run=run)
    return parser
def _getsystime(session, ioreq, command):
    amiga = session.amiga
    amiga.poke16(ioreq + io_Command, command)
    amiga.poke8(ioreq + io_Flags, IOF_QUICK)
    ioerr = session.execlib.DoIO(ioreq)
    return (ioerr, amiga.peek32(ioreq + io_Actual), amiga.peek32(ioreq + io_Length))
def _findgetsystime(session, ioreq):
    #TR_GETSYSTIME's command number is not the same on every kickstart, so take whichever answers with a plausible time rather than assuming one.
    for candidate in (CMD_NONSTD + 1, CMD_NONSTD):
        (ioerr, secs, micro) = _getsystime(session, ioreq, candidate)
        if not ioerr and 0 <= secs < PLAUSIBLE:
            return (candidate, secs, micro)
    raise SystemExit("No TR_GETSYSTIME command number answered with a plausible time.")
def _setsystime(session, ioreq, getcmd, when):
    delta = when - AMIGA_EPOCH
    session.amiga.poke32(ioreq + io_Actual, int(delta.total_seconds()))
    session.amiga.poke32(ioreq + io_Length, when.microsecond)
    session.amiga.poke16(ioreq + io_Command, getcmd + 1)
    session.amiga.poke8(ioreq + io_Flags, IOF_QUICK)
    if ioerr := session.execlib.DoIO(ioreq):
        raise SystemExit(f"TR_SETSYSTIME failed: {ioerr:#x}")
    (ioerr, secs, micro) = _getsystime(session, ioreq, getcmd)
    return _stamp(secs, micro)
def _stamp(secs, micro):
    return AMIGA_EPOCH + datetime.timedelta(seconds=secs, microseconds=micro)
def _when(args):
    #An explicit WHEN as given; else the host's clock as a function, read at the moment of writing, since a session takes seconds to open and a battery clock write some more.
    if args.set != "now":
        return datetime.datetime.fromisoformat(args.set)
    return lambda: datetime.datetime.utcnow() if args.utc else datetime.datetime.now()
def _rtcstamp(fields):
    when = BattClock.when(fields)
    return str(when) if when else "no valid time, {:04}-{:02}-{:02} {:02}:{:02}:{:02}".format(*fields)
def _rtcreport(clock):
    if clock.find():
        print(f"Battery clock: {_rtcstamp(clock.read())} ({clock.chip})")
    elif clock.mirror:
        print("Battery clock: none, the custom chips are mirrored at $DC0000")
    else:
        print("Battery clock: none keeping time, nothing at $DC0000 or a chip never set up")
def _rtcwrite(clock, when, what):
    if not clock.chip and not clock.mirror:
        clock.setup()
    if not clock.chip:
        raise SystemExit("No battery-backed clock to set.")
    try:
        written = clock.write(when)
    except (ValueError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
    print(f"{what}: {written.replace(microsecond=0)}, reads back as {_rtcstamp(clock.read())}")
def run(args):
    if args.rtc:
        session = opensession(args, snippets=False)
        try:
            clock = BattClock(session.amiga)
            _rtcreport(clock)
            if args.set is not None:
                _rtcwrite(clock, _when(args), "Battery clock set to")
        finally:
            session.close()
        print("Amiga left halted, not resumed.")
        return 0
    session = opensession(args)
    execlib = session.execlib
    devname = session.snip.getaddrstr("timer.device")
    try:
        #Pre-v36 these are hand-built out of AllocMem and AllocSignal, so both can fail, and a request built on a port that is not there is poked through address zero.
        if not (msgport := execlib.createmsgport()):
            raise SystemExit("createmsgport() failed.")
        try:
            if not (ioreq := execlib.createiorequest(msgport)):
                raise SystemExit("createiorequest() failed.")
            try:
                if err := execlib.OpenDevice(devname, UNIT_VBLANK, ioreq, 0):
                    raise SystemExit(f"OpenDevice timer.device failed: {err:#x}")
                try:
                    (getcmd, secs, micro) = _findgetsystime(session, ioreq)
                    print(f"System clock:  {_stamp(secs, micro)} ({'UTC' if args.utc else 'local'} wall clock, TR_GETSYSTIME={getcmd})")
                    clock = BattClock(session.amiga)
                    _rtcreport(clock)
                    if args.set is not None:
                        when = _when(args)
                        when = when() if callable(when) else when
                        print(f"System clock set to: {when}, reads back as {_setsystime(session, ioreq, getcmd, when)}")
                    if args.load:
                        if not clock.chip or not (when := BattClock.when(clock.read())):
                            raise SystemExit("No battery-backed clock keeping time to load from.")
                        print(f"System clock set from the battery clock: {when}, reads back as {_setsystime(session, ioreq, getcmd, when)}")
                    if args.save:
                        (ioerr, secs, micro) = _getsystime(session, ioreq, getcmd)
                        _rtcwrite(clock, _stamp(secs, micro), "Battery clock set from the system clock")
                finally:
                    #Deleting a request the device still holds corrupts its device list.
                    execlib.CloseDevice(ioreq)
            finally:
                execlib.deleteiorequest(ioreq)
        finally:
            execlib.deletemsgport(msgport)
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
