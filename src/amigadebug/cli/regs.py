import argparse
from ._common import number, opensession
#Every backend takes the same names, and a7, sp and usp all mean the stack pointer the interrupted code will resume with.
REGNAMES = tuple(f"d{index}" for index in range(8)) + tuple(f"a{index}" for index in range(8)) + ("sp", "usp", "pc", "sr")
def regname(text):
    #So a typo is refused before a session is opened.
    if text.lower() not in REGNAMES:
        raise argparse.ArgumentTypeError(f"{text!r} is not a register: one of {', '.join(REGNAMES)}.")
    return text.lower()
def register(subparsers):
    parser = subparsers.add_parser("reg", help="Read or write one register of the halted machine. 'info' prints them all at once.")
    parser.add_argument("name", type=regname, metavar="NAME", help=f"Register to read or write: {', '.join(REGNAMES)}.")
    parser.add_argument("value", type=number, nargs="?", help="Value to write: 0x1234, $1234, or plain decimal. Without it the register is only read.")
    parser.set_defaults(run=run)
    return parser
def run(args):
    #No snippets, for the reasons peek gives; exec matters more here, since the frame these reach through is the one #39 was about.
    #And no proxy: the frame is the debugger's.
    session = opensession(args, snippets=False, proxy=False)
    try:
        if args.value is None:
            value = session.amiga.getreg(args.name)
        else:
            session.amiga.setcontextreg(args.name, args.value)
            value = None
    finally:
        session.close()
    #After the close, as peek does, so a script reading the value gets it as the last line whatever the attach printed.
    if value is not None:
        print(f"0x{value:0{4 if args.name == 'sr' else 8}x}")
    return 0
