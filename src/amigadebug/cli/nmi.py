import sys
from ..debugentry import AROS_BOUNCE, AROS_COUNT, AROS_GONE, AROS_ORIGNMI, AROS_STACK, AROS_STACKSIZE, CALLSTACKSIZE, LEVEL3VECTOR, NMIVECTOR, NMI_COUNT, NMI_GONE, NMI_HELD, NMI_ORIG, NMI_RESTORE, NMI_STACK, NMI_STACKSIZE, installnmi, nmichain, nmistate, removenmi, vectorbase
from ..execlibrary import ExecLibrary
from ._common import left, opensession
DESCRIPTIONS = {"unset": "unset", "ours": "our own stub", "sadnmi": "SAD's own NMI entry in ROM",
                "sadcrash": "SAD's crash entry in ROM", "default": "this kickstart's default handler",
                "rte": "a bare RTE in this kickstart, so NMI does nothing (3.x's default, or SetPatch's NMI patch on 2.0x)",
                "foreign": "something we do not recognise"}
def register(subparsers):
    parser = subparsers.add_parser("nmi", help="Install the level-7 entry an NMI reaches the debugger through.")
    sub = parser.add_subparsers(dest="nmicommand", required=True)
    status = sub.add_parser("status", help="Report what the level-7 vector points at.")
    status.set_defaults(run=runstatus)
    install = sub.add_parser("install", help="Point the level-7 vector at this kickstart's debugger, allocating a stub and a call stack where one is needed.")
    install.set_defaults(run=runinstall)
    remove = sub.add_parser("remove", help="Put the level-7 vector back as it was and free whatever install allocated.")
    remove.set_defaults(run=runremove)
    return parser
def runstatus(args):
    #No snippets: a handful of peeks, and vectorbase() starts the transport itself where only 3.2's CPU can say. A woken session stays in the proxy that answers, since the handover enters a debugger that zeroes VBR on 1.3, 2.04 and 3.1.4. Attaching disables interrupts either way, which the wire needs.
    #No exec on AROS either: every AROS stub helper is peeks, pokes and SAD's own AM and FM, and a plain Debug() entry, which has no frame, refuses calls.
    session = opensession(args, execlib=args.debugger != "arossad", snippets=False, proxy=args.debugger != "arossad")
    try:
        (amiga, execlib) = (session.amiga, session.execlib)
        base = vectorbase(session)
        (state, target) = nmistate(amiga, execlib, base)
        if base:
            print(f"vector table at {base:#x} (VBR)")
        print(f"level-7 vector: {target:#x}, {DESCRIPTIONS[state]}")
        if state == "ours" and amiga.debugger == "AROSSAD":
            #Nothing is patched into the AROS stub at install, so there is no entry target to report; the counts and the saved vector are all it keeps.
            print(f"  saved original:    {amiga.peek32(target + AROS_ORIGNMI):#x}")
            print(f"  entries taken:     {amiga.peek32(target + AROS_COUNT)}")
            print(f"  bounces swallowed: {amiga.peek32(target + AROS_BOUNCE)}")
            if amiga.peek16(amiga.execbase + ExecLibrary.AttnFlags) & ExecLibrary.AFF_68020:
                #Its probe runs on a 68020 or later only: level-7 interrupts that nothing was holding when it looked.
                print(f"  edges dropped:     {amiga.peek32(target + AROS_GONE)}")
            (stack, size) = (amiga.peek32(target + AROS_STACK), amiga.peek32(target + AROS_STACKSIZE))
            print(f"  call stack:        {stack:#x} size {size:#x}" if stack and size else "  call stack:        none, so the host will refuse to call")
        elif state == "ours":
            (probe, arm, entry) = nmichain(amiga, target)
            print(f"  entry target:      {entry:#x}")
            if arm and amiga.peek32(LEVEL3VECTOR) == target + NMI_RESTORE:
                print(f"  VBR restorer:      armed, VBR {amiga.peek32(target + NMI_HELD):#x} goes back at the next level-3 interrupt")
            elif arm:
                print("  VBR restorer:      ready, for a stay entered with VBR moved")
            print(f"  saved original:    {amiga.peek32(target + NMI_ORIG):#x}")
            #The only way to tell that the debounce fired from a press that happened to be clean.
            print(f"  bounces swallowed: {amiga.peek32(target + NMI_COUNT)}")
            if probe:
                #Level-7 interrupts that nothing was holding when the probe looked.
                print(f"  edges dropped:     {amiga.peek32(target + NMI_GONE)}")
            if amiga.debugger == "RomWack":
                #SAD allocates a call stack of its own, so its stub carries none.
                (stack, size) = (amiga.peek32(target + NMI_STACK), amiga.peek32(target + NMI_STACKSIZE))
                print(f"  call stack:        {stack:#x} size {size:#x}" if stack and size else "  call stack:        none, so the host will refuse to call")
        if base and amiga.peek32(NMIVECTOR) != target:
            print(f"  the table at 0 holds {amiga.peek32(NMIVECTOR):#x}")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runinstall(args):
    #AROS needs no snippets here: its stub is written verbatim and AM allocates inside the debugger's own handler, so there is no ROM scan and nothing to call.
    session = opensession(args, execlib=args.debugger != "arossad", snippets=args.debugger != "arossad", proxy=args.debugger != "arossad")
    try:
        (state, addr, changed, base) = installnmi(session)
        if base:
            print(f"vector table at {base:#x} (VBR)")
        if not changed:
            print(f"Already set up: the level-7 vector holds {addr:#x}, {DESCRIPTIONS[state]}.")
        elif state == "ours":
            print(f"Installed a stub at {addr:#x}; the level-7 vector now points at it.")
        else:
            print(f"Pointed the level-7 vector at {DESCRIPTIONS[state]} at {addr:#x}; nothing was allocated.")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runremove(args):
    #No snippets, as for status: peeks, two FreeMem calls and no ROM scan.
    session = opensession(args, execlib=args.debugger != "arossad", snippets=False, proxy=args.debugger != "arossad")
    try:
        (state, leaked, base) = removenmi(session)
        if base:
            print(f"vector table at {base:#x} (VBR)")
        print("Freed our stub and restored the level-7 vector." if state == "ours" else "Pointed the level-7 vector back at the RTE in front of SAD's entry.")
        if leaked:
            print(f"Left the {CALLSTACKSIZE} byte call stack at {leaked:#x} allocated: this session's calls are running on it. Remove from a Debug() entry to free it too.", file=sys.stderr)
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
