import sys
import argparse
from ..debugentry import OFFLADDER, TRAPMAGIC, TRAP_MAGIC, checkvectors, classify, defaulttable, hooktraps, kickregion, onladder, readvectors, trapgroup, unhooktraps, vectorbase, vectorname
from ._common import left, opensession
def vectorlist(text):
    #So a typo is refused before a session is opened.
    try:
        return checkvectors(int(item, 0) for item in text.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None
def register(subparsers):
    parser = subparsers.add_parser("traps", help="Point the CPU's fault vectors at the debugger, so a crash parks with its own frame instead of reaching Alert.")
    sub = parser.add_subparsers(dest="trapscommand", required=True)
    status = sub.add_parser("status", help="Report what every exception vector points at.")
    status.set_defaults(run=runstatus)
    hook = sub.add_parser("hook", help="Point the fault vectors at the debugger. Defaults to every fault vector exec leaves on its generic ladder.")
    hook.add_argument("--vectors", type=vectorlist, metavar="N,N", help="Comma separated vector numbers instead of the default group.")
    hook.add_argument("--force", action="store_true", help="Hook a vector even when something other than exec's default is using it.")
    hook.set_defaults(run=runhook)
    unhook = sub.add_parser("unhook", help="Put back whatever hook replaced, and free its stubs.")
    unhook.add_argument("--vectors", type=vectorlist, metavar="N,N", help="Comma separated vector numbers instead of every vector of ours.")
    unhook.set_defaults(run=rununhook)
    return parser
def _note(amiga, table, defaults, region, vector):
    if table[vector] != defaults[vector]:
        return f"ours, was {defaults[vector]:#x}"
    #The ladder first, so a wire read is only spent on the vectors that are not plainly untouched defaults.
    if onladder(defaults, vector):
        return "exec default"
    state = classify(amiga, table[vector], TRAPMAGIC, TRAP_MAGIC, region)
    if state != "default":
        return state
    #1.3 points the reserved 17 to 23 at 16's own slot rather than giving each its own.
    if 16 < vector < 24 and table[vector] == defaults[16]:
        return "exec default, shared with 16"
    #OFFLADDER's sit off the ladder by design; anything else off it and still in the kickstart is in use.
    return "exec default" if vector in OFFLADDER else "in use"
def runstatus(args):
    #No snippets: one 256 byte read and a handful of peeks, and vectorbase() starts the transport itself where only 3.2's CPU can say. A woken session stays in the proxy that answers, since the handover enters a debugger that zeroes VBR on 1.3, 2.04 and 3.1.4.
    session = opensession(args, snippets=False)
    try:
        (amiga, execlib) = (session.amiga, session.execlib)
        region = kickregion(amiga, execlib)
        base = vectorbase(session)
        table = readvectors(amiga, base)
        defaults = defaulttable(amiga, execlib, table)
        if base:
            print(f"vector table at {base:#x} (VBR)")
        for vector in range(2, 64):
            print(f"  {vector:2d} {vectorname(vector):23s} {table[vector]:#010x}  {_note(amiga, table, defaults, region, vector)}")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runhook(args):
    session = opensession(args)
    try:
        vectors = args.vectors if args.vectors else trapgroup(session.execlib)
        (kind, hooked, base) = hooktraps(session, vectors, args.force)
        if base:
            print(f"vector table at {base:#x} (VBR)")
        for (vector, target) in hooked:
            print(f"  {vector:2d} {vectorname(vector):23s} -> {target:#x}")
        if kind == "sad":
            print(f"Pointed {len(hooked)} vector(s) at SAD's crash entry; nothing was allocated, so unhook cannot put them back.")
        else:
            print(f"Hooked {len(hooked)} vector(s); {len(vectors) - len(hooked)} already ours.")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def rununhook(args):
    #No snippets, as for status: peeks and one FreeMem per stub, and no ROM scan.
    session = opensession(args, snippets=False)
    try:
        vectors = args.vectors if args.vectors else range(2, 64)
        (freed, base) = unhooktraps(session, vectors)
        if base:
            print(f"vector table at {base:#x} (VBR)")
        print(f"Unhooked {' '.join(str(vector) for vector in freed)}." if freed else "Nothing of ours was hooked.")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
