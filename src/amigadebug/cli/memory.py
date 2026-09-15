from ._common import number, opensession
SIZES = (8, 16, 32)
def register(subparsers):
    peek = subparsers.add_parser("peek", help="Read memory and print it, one value per line, as 0x with the width of the read.")
    peek.add_argument("addr", type=number, help="Address to read: 0x1234, $1234, or plain decimal.")
    peek.add_argument("count", type=int, nargs="?", default=1, help="How many consecutive reads. Defaults to 1.")
    peek.add_argument("--size", type=int, choices=SIZES, default=32, metavar="BITS", help="Bits per read: 8, 16 or 32. Defaults to 32.")
    peek.set_defaults(run=runpeek)
    poke = subparsers.add_parser("poke", help="Write memory. Prints nothing, so the exit status is the whole answer.")
    poke.add_argument("addr", type=number, help="Address to write: 0x1234, $1234, or plain decimal.")
    poke.add_argument("values", type=number, nargs="+", metavar="VALUE", help="Values to write consecutively from addr. Negatives are taken as the bit pattern, so -1 is all ones.")
    poke.add_argument("--size", type=int, choices=SIZES, default=32, metavar="BITS", help="Bits per write: 8, 16 or 32. Defaults to 32.")
    poke.set_defaults(run=runpoke)
    return peek
def _access(session, size, write):
    amiga = session.amiga
    if write:
        return {8: amiga.poke8, 16: amiga.poke16, 32: amiga.poke32}[size]
    return {8: amiga.peek8, 16: amiga.peek16, 32: amiga.peek32}[size]
def runpeek(args):
    if args.count < 1:
        raise SystemExit(f"count {args.count} reads nothing.")
    #No snippets, since this is a handful of debugger commands and bootstrapping the transport would allocate memory for nothing. exec is still probed, because the attach Disables interrupts and sets the frame's address width, which #39 turned on.
    session = opensession(args, snippets=False)
    read = _access(session, args.size, False)
    step = args.size // 8
    try:
        values = [read(args.addr + index * step) for index in range(args.count)]
    finally:
        session.close()
    #Printed after the close, not as they arrive, so whatever the attach had to say cannot end up between the values a script is reading.
    for value in values:
        print(f"0x{value:0{args.size // 4}x}")
    return 0
def runpoke(args):
    limit = 1 << args.size
    for value in args.values:
        if not -(limit >> 1) <= value < limit:
            raise SystemExit(f"{value:#x} does not fit in {args.size} bits.")
    session = opensession(args, snippets=False)
    write = _access(session, args.size, True)
    step = args.size // 8
    try:
        for (index, value) in enumerate(args.values):
            write(args.addr + index * step, value & (limit - 1))
    finally:
        session.close()
    return 0
