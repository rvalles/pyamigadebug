from ..floppyutils import FloppyUtils
from ..floppyxferutils import FloppyXferUtils
from ..trackdiskdevice import TrackdiskDevice
from ._common import opensession
TRACKSIZE = 512 * 11
def register(subparsers):
    parser = subparsers.add_parser("floppy", help="Read and write whole floppies as ADF images.")
    sub = parser.add_subparsers(dest="floppycommand", required=True)
    read = sub.add_parser("read", help="Read the floppy in the drive and save it as an ADF.")
    read.add_argument("destination", help="Local path to write the ADF to.")
    read.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    read.add_argument("--nofloppyxfer", action="store_true", help="Read through trackdisk.device one track at a time instead of the resident floppyxfer command loop. Slower, but it is a genuinely different path on the Amiga side.")
    read.set_defaults(run=runread)
    write = sub.add_parser("write", help="Write an ADF to the floppy in the drive.")
    write.add_argument("source", help="Local ADF to write.")
    write.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    write.add_argument("--verify", type=int, choices=(0, 1, 2, 3), default=2, help="0 none, 1 CRC the transfer, 2 CRC the readback, 3 both. Defaults to 2.")
    write.set_defaults(run=runwrite)
    return parser
def _openfloppy(session, unit):
    execlib = session.execlib
    msgport = execlib.createmsgport()
    ioaddr = execlib.createiorequest(msgport)
    devname = session.snip.getaddrstr("trackdisk.device")
    err = execlib.OpenDevice(devname, unit, ioaddr, 0)
    if err:
        execlib.deleteiorequest(ioaddr)
        execlib.deletemsgport(msgport)
        raise SystemExit(f"OpenDevice trackdisk.device unit {unit} failed: {err:#x}")
    return (TrackdiskDevice(debugger=session.amiga, execlib=execlib, ioreqaddr=ioaddr), ioaddr, msgport)
def _closefloppy(session, ioaddr, msgport):
    session.execlib.CloseDevice(ioaddr)
    session.execlib.deleteiorequest(ioaddr)
    session.execlib.deletemsgport(msgport)
    return
def _selectunit(xfer, unit):
    #FloppyXferUtils opens every drive it finds but points floppyxfer at unit 0, so anything else has to be selected after construction.
    if unit >= xfer.drives:
        raise SystemExit(f"unit {unit} not present; {xfer.drives} drive(s) found")
    xfer.fxio.setioreq(xfer.getioreq(unit))
    return
def runread(args):
    session = opensession(args)
    try:
        if args.nofloppyxfer:
            (floppy, ioaddr, msgport) = _openfloppy(session, args.unit)
            try:
                floppyutil = FloppyUtils(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
                diskdump = floppyutil.readfloppy(floppy)
            finally:
                _closefloppy(session, ioaddr, msgport)
        else:
            xfer = FloppyXferUtils(session.snip)
            try:
                _selectunit(xfer, args.unit)
                diskdump = xfer.readfloppy()
            finally:
                xfer.close()
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(diskdump)
    print(f"Wrote {len(diskdump)} bytes to {args.destination}. Amiga left halted, not resumed.")
    return 0
def runwrite(args):
    with open(args.source, "rb") as fh:
        diskdump = fh.read()
    if len(diskdump) != TRACKSIZE * 160:
        raise SystemExit(f"{args.source} is {len(diskdump)} bytes, not a standard DD ADF ({TRACKSIZE * 160}).")
    session = opensession(args)
    try:
        xfer = FloppyXferUtils(session.snip)
        try:
            _selectunit(xfer, args.unit)
            xfer.writefloppy(diskdump, args.verify)
        finally:
            xfer.close()
    finally:
        session.close()
    print(f"Wrote {args.source} to unit {args.unit}. Amiga left halted, not resumed.")
    return 0
