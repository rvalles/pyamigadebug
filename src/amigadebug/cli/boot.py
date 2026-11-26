import sys
from ..bootshell import BootCLI, BootShell, dosstarted
from ._common import left, number, opensession
#AROS's dos is its own, which neither route was read from.
AROS = 50
def register(subparsers):
    parser = subparsers.add_parser("boot", help="Change how the machine boots, from a Debug() entry made before dos.library has started: a bootblock's, or one in place of the strap.")
    sub = parser.add_subparsers(dest="bootcommand", required=True)
    status = sub.add_parser("status", help="Report the kickstart, whether dos.library has started yet, and on 2.0 and up the module that names the boot shell.")
    status.set_defaults(run=runstatus)
    shell = sub.add_parser("shell", help="Make a shell build on the host the boot shell, the one that runs the startup-sequence. On 2.0 and up the machine stays where it is; on 1.2 and 1.3 the boot CLI's seglist can only be swapped as dos creates it, so this resumes the boot and swaps it on the way, and should be the last boot change made.")
    what = shell.add_mutually_exclusive_group(required=True)
    what.add_argument("file", nargs="?", help="The shell's executable on the host. On 2.0 and up it must start as both a C and a BCPL entry, as dshell does; on 1.2 and 1.3 it replaces the ROM CLI's segment, so it must take the boot CLI's packetless start on its 1600-byte stack, as dshell does and Workbench 1.3's L:Shell-Seg does not.")
    what.add_argument("--restore", type=number, metavar="ADDR", help="2.0 and up: put back the RomTag a boot shell install replaced, which it printed.")
    shell.add_argument("--timeout", type=float, default=120, metavar="SECONDS", help="1.2 and 1.3: how long the boot may take to reach dos's boot CLI. Defaults to 120.")
    shell.set_defaults(run=runshell)
    return parser
def _before(session):
    if session.execlib.version >= AROS:
        raise SystemExit(f"exec {session.execlib.version} is AROS, whose dos chooses its boot shell another way.")
    if dosstarted(session.amiga, session.execlib):
        raise SystemExit("dos.library has started already, so the boot shell is chosen: use a Debug() entry from before it, such as a bootblock's.")
    return
def runstatus(args):
    session = opensession(args, snippets=False)
    try:
        (execlib, amiga) = (session.execlib, session.amiga)
        started = dosstarted(amiga, execlib)
        print(f"exec {execlib.version}.{execlib.revision}; dos.library {'has started, so the boot shell is chosen already' if started else 'has not started yet'}.")
        if execlib.version >= AROS:
            print("AROS: boot shell does not apply.")
        elif execlib.version < 36:
            print("1.2 and 1.3: dos builds the boot CLI from its own seglist array, which boot shell swaps as dos adds the process.")
        else:
            rom = BootShell(debugger=amiga, execlib=execlib, snippets=None).romshell()
            (bcpl, c) = (amiga.peek32(rom["init"]), amiga.peek32(rom["init"] + 4))
            idstring = rom["idstring"].decode("latin-1").strip() if rom["idstring"] else ""
            print(f"exec's shell module: RomTag {rom['addr']:#x} in slot {rom['slot']:#x}, version {rom['version']}, {idstring!r}; segments {bcpl:#x} (CLI) and {c:#x} (shell).")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runshell(args):
    data = None if args.file is None else open(args.file, "rb").read()
    session = opensession(args)
    try:
        _before(session)
        if session.execlib.version < 36:
            if data is None:
                raise SystemExit("1.2 and 1.3 keep nothing to restore: the swap is made in the boot CLI itself, and a reset gives back the ROM's.")
            prepared = BootCLI(debugger=session.amiga, execlib=session.execlib, snippets=session.snip).prepare(data)
        elif data is None:
            was = BootShell(debugger=session.amiga, execlib=session.execlib, snippets=session.snip).restore(args.restore)
            print(f"exec's shell slot names {args.restore:#x} again, in place of {was:#x}.")
        else:
            done = BootShell(debugger=session.amiga, execlib=session.execlib, snippets=session.snip).install(data)
            print(f"{args.file} relocated to {done['segment']:#x}; its RomTag {done['romtag']:#x} is in exec's shell slot {done['slot']:#x}, which named {done['old']:#x}.")
            print(f"dos takes it as it starts; `boot shell --restore {done['old']:#x}` puts the ROM's back until then.", file=sys.stderr)
    finally:
        session.close()
    if session.execlib.version >= 36:
        print(left(session), file=sys.stderr)
        return 0
    return _ride(args, prepared)
def _ride(args, prepared):
    #No calls from here, so no Disable to keep the boot from running.
    session = opensession(args, snippets=False, execlib=False, proxy=False)
    cli = BootCLI(debugger=session.amiga)
    try:
        done = cli.ride(prepared, args.timeout)
    except TimeoutError:
        session.serial.close()
        raise SystemExit(f"No boot CLI in {args.timeout:g}s, and the machine runs on with a breakpoint on AddTask, which stops it in the debugger at the next task it adds; reset it.") from None
    if "stop" in done:
        stop = done["stop"]
        session.close()
        raise SystemExit(f"The machine stopped at {stop['pc']:#x} ({stop['reason']}) before dos added its boot CLI, so nothing was swapped; a bootblock that parks again, as debugstrap does unless address 0 is armed, has to be told to boot on first. The shell stays loaded at {prepared['segment']:#x} until a reset.")
    #Not close(): the machine runs, and a context written back now would land on a moving CPU.
    session.serial.close()
    if not done["written"]:
        raise SystemExit(f"The copy of the boot CLI's seglist at {prepared['array']:#x} read back wrong, so the boot goes on with the ROM's CLI.")
    print(f"{args.file} relocated to {prepared['segment']:#x}; dos's boot CLI (process {done['task']:#x}) runs it from a copy of its seglist array at {prepared['array']:#x}, entry 4 in place of the ROM's {done['romshell']:#x}.")
    print("Amiga left running.", file=sys.stderr)
    return 0
