import sys
from ..romutils import RomUtils
from ._common import left, opensession
#What the GUI's RomFrame reads per verified block.
STEPSIZE = 0x8000
def register(subparsers):
    parser = subparsers.add_parser("rom", help="Read the kickstart ROM out of the Amiga.")
    sub = parser.add_subparsers(dest="romcommand", required=True)
    dump = sub.add_parser("dump", help="Dump the kickstart ROM, and the extended ROM too if there is one.")
    dump.add_argument("destination", help="Local path to write the image to.")
    dump.add_argument("--extrom", choices=["yes", "no"], help="Override the extended ROM detection.")
    dump.set_defaults(run=rundump)
    info = sub.add_parser("info", help="Report the ROM's address, size, version and layout.")
    info.add_argument("--extrom", choices=["yes", "no"], help="Override the extended ROM detection.")
    info.set_defaults(run=runinfo)
    return parser
def _romutils(session, args):
    if args.extrom is None:
        return RomUtils(debugger=session.amiga, execlib=session.execlib)
    return RomUtils(debugger=session.amiga, execlib=session.execlib, extrom=args.extrom == "yes")
def runinfo(args):
    #Peeks only, so the snippet transport would be bootstrapped for nothing.
    session = opensession(args, snippets=False)
    try:
        romutil = _romutils(session, args)
        print(f"rom:     {romutil.getaddr():#x} size {romutil.getsize():#x} kickstart {romutil.ver}.{romutil.rev}")
        print(f"extrom:  {'present' if romutil.hasextrom() else 'absent'}")
        for (addr, size) in romutil.getranges():
            print(f"  range: {addr:#x}..{addr + size:#x} ({size:#x})")
        print(f"total:   {romutil.total:#x} bytes")
    finally:
        session.close()
    return 0
def rundump(args):
    session = opensession(args)
    try:
        romutil = _romutils(session, args)
        image = bytearray()
        #A 1 MB ROM is two windows, extended first, so walk the ranges rather than one span.
        for (romaddr, length) in romutil.getranges():
            for addr in range(romaddr, romaddr + length, STEPSIZE):
                print(f"Reading {addr:#x}", end="\r", flush=True, file=sys.stderr)
                image += session.snip.verifiedreadmem(addr, STEPSIZE)
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(image)
    print(file=sys.stderr)
    print(f"Wrote {len(image)} bytes to {args.destination}.")
    print(left(session), file=sys.stderr)
    return 0
