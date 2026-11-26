import sys
import datetime
from ._common import left, opensession
from ..battclock import BattClock
from ..systime import SysTime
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
        print(left(session), file=sys.stderr)
        return 0
    #Its own setting is the point here, so the session's own giving back of the time would undo it.
    session = opensession(args, settime=args.settime and args.set is None and not args.load)
    try:
        with SysTime(session) as systime:
            print(f"System clock:  {systime.get()} ({'UTC' if args.utc else 'local'} wall clock, TR_GETSYSTIME={systime.getcmd})")
            clock = BattClock(session.amiga)
            _rtcreport(clock)
            if args.set is not None:
                when = _when(args)
                when = when() if callable(when) else when
                print(f"System clock set to: {when}, reads back as {systime.set(when)}")
            if args.load:
                if not clock.chip or not (when := BattClock.when(clock.read())):
                    raise SystemExit("No battery-backed clock keeping time to load from.")
                print(f"System clock set from the battery clock: {when}, reads back as {systime.set(when)}")
            if args.save:
                _rtcwrite(clock, systime.get(), "Battery clock set from the system clock")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
