import datetime
from ._common import opensession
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
    parser = subparsers.add_parser("clock", help="Report the Amiga's system time, and optionally set it.")
    parser.add_argument("--set", nargs="?", const="now", metavar="WHEN", help="Set the clock, to the host's time or to a given 'YYYY-MM-DD HH:MM:SS'. Without this the clock is only reported.")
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
def _stamp(secs, micro):
    return AMIGA_EPOCH + datetime.timedelta(seconds=secs, microseconds=micro)
def run(args):
    when = None
    if args.set is not None:
        if args.set == "now":
            when = datetime.datetime.utcnow() if args.utc else datetime.datetime.now()
        else:
            when = datetime.datetime.fromisoformat(args.set)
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
                    print(f"Amiga clock: {_stamp(secs, micro)} ({'UTC' if args.utc else 'local'} wall clock, TR_GETSYSTIME={getcmd})")
                    if when is not None:
                        delta = when - AMIGA_EPOCH
                        session.amiga.poke32(ioreq + io_Actual, int(delta.total_seconds()))
                        session.amiga.poke32(ioreq + io_Length, when.microsecond)
                        session.amiga.poke16(ioreq + io_Command, getcmd + 1)
                        session.amiga.poke8(ioreq + io_Flags, IOF_QUICK)
                        if ioerr := execlib.DoIO(ioreq):
                            raise SystemExit(f"TR_SETSYSTIME failed: {ioerr:#x}")
                        (ioerr, secs, micro) = _getsystime(session, ioreq, getcmd)
                        print(f"Set to:      {when}, reads back as {_stamp(secs, micro)}")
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
