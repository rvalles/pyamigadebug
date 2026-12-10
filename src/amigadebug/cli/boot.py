import sys
from ..bootshell import BootCLI, BootList, BootShell, dosstarted
from ..rdb import ENVEC, dostypename, size
from ._common import left, number, opensession
#AROS's dos is its own, which neither route was read from.
AROS = 50
def register(subparsers):
    parser = subparsers.add_parser("boot", help="Change how the machine boots, from a Debug() entry made before dos.library has started: a bootblock's, or one in place of the strap.")
    sub = parser.add_subparsers(dest="bootcommand", required=True)
    status = sub.add_parser("status", help="Report the kickstart, whether dos.library has started yet, on 2.0 and up the module that names the boot shell, and expansion.library's boot list, with the volume the strap is booting marked at a bootblock's Debug().")
    status.set_defaults(run=runstatus)
    shell = sub.add_parser("shell", help="Make a shell build on the host the boot shell, the one that runs the startup-sequence. On 2.0 and up the machine stays where it is; on 1.2 and 1.3 the boot CLI's seglist can only be swapped as dos creates it, so this resumes the boot and swaps it on the way, and should be the last boot change made.")
    what = shell.add_mutually_exclusive_group(required=True)
    what.add_argument("file", nargs="?", help="The shell's executable on the host. On 2.0 and up it must start as both a C and a BCPL entry, as dshell does; on 1.2 and 1.3 it replaces the ROM CLI's segment, so it must take the boot CLI's packetless start on its 1600-byte stack, as dshell does and Workbench 1.3's L:Shell-Seg does not.")
    what.add_argument("--restore", type=number, metavar="ADDR", help="2.0 and up: put back the RomTag a boot shell install replaced, which it printed.")
    shell.add_argument("--timeout", type=float, default=120, metavar="SECONDS", help="1.2 and 1.3: how long the boot may take to reach dos's boot CLI. Defaults to 120.")
    shell.set_defaults(run=runshell)
    volume = sub.add_parser("volume", help="2.0 and up, from the bootblock the strap is booting: make another volume of expansion.library's boot list the one dos.library boots from, in place of the strap's or the boot menu's choice, by pointing the strap's own record of the drive it is booting at that volume's node. The initial shell's window is set to wait for its first output, as a 2.0+ boot block sets it. For this boot only: a reset gives the ROM's choice back.")
    volume.add_argument("name", help="The node's DOS device name as boot status lists it, such as DH0; a colon after it is ignored.")
    volume.set_defaults(run=runvolume)
    return parser
def _before(session, what):
    if session.execlib.version >= AROS:
        raise SystemExit(f"exec {session.execlib.version} is AROS, whose dos chooses its boot {what} another way.")
    if dosstarted(session.amiga, session.execlib):
        raise SystemExit(f"dos.library has started already, so the boot {what} is chosen: use a Debug() entry from before it, such as a bootblock's.")
    return
def _described(node):
    env = dict(zip(ENVEC, node["env"]))
    words = [f"priority {node['pri']}"] + ([f"{node['device']} unit {node['unit']}"] if node["device"] is not None else []) + ([dostypename(env["DosType"])] if "DosType" in env else [])
    if "HighCyl" in env:
        #An empty card slot's vector is a placeholder of one block, which reads better as that than as 0.0 MiB.
        (blocks, bytesper) = ((env["HighCyl"] - env["LowCyl"] + 1) * env["Surfaces"] * env["BlocksPerTrack"], env["SizeBlock"] * 4)
        words.append(size(blocks, bytesper) if blocks * bytesper >= 1 << 19 else f"{blocks} blocks")
    return f"{node['name']}: {', '.join(words)}"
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
        if execlib.version < AROS:
            boot = BootList(debugger=amiga, execlib=execlib)
            nodes = boot.nodes()
            choice = boot.strapchoice() if not started and execlib.version >= 36 else None
            print("expansion's boot list" + (":" if nodes else ": empty."))
            for node in nodes:
                print(f"  {_described(node)}" + (", which the strap is booting" if choice is not None and choice[1] == node["node"] else ""))
            if choice is None and not started and execlib.version >= 36:
                print("No boot block's call from the strap is on the stack here, so the strap has chosen no volume yet.")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runshell(args):
    data = None if args.file is None else open(args.file, "rb").read()
    session = opensession(args)
    try:
        _before(session, "shell")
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
def runvolume(args):
    session = opensession(args, snippets=False)
    try:
        _before(session, "volume")
        if session.execlib.version < 36:
            raise SystemExit("1.2 and 1.3 boot a floppy without a node of this list, so there is no order to change here.")
        boot = BootList(debugger=session.amiga, execlib=session.execlib)
        nodes = boot.nodes()
        mine = [node for node in nodes if node["name"].upper() == args.name.rstrip(":").upper()]
        if len(mine) != 1:
            raise SystemExit(f"{len(mine)} nodes named {args.name.rstrip(':')} in expansion's boot list, which has {', '.join(node['name'] for node in nodes) or 'nothing'}.")
        choice = boot.strapchoice()
        if choice is None:
            raise SystemExit("No boot block's call from the strap is on the stack here, so the strap holds no choice to change: enter the debugger from the boot block of the disk it is booting.")
        (record, chosen) = choice
        if chosen == mine[0]["node"]:
            print(f"The strap is booting {mine[0]['name']} already.")
        else:
            boot.choose(record, mine[0]["node"])
            if session.amiga.peek32(record + boot.STRAPBOOTNODE) != mine[0]["node"]:
                raise SystemExit(f"The strap's record at {record:#x} did not read back as written: reset the machine rather than boot it on.")
            was = boot.silentstart()
            print(f"The strap now boots {mine[0]['name']} in place of {next(node['name'] for node in nodes if node['node'] == chosen)}: as the boot block returns it puts that node at the head of expansion's boot list, which dos.library boots. A reset gives the ROM's choice back.")
            print("The initial shell's window waits for its first output, as a 2.0+ boot block asks." if not was else "The initial shell's window was set to wait for its first output already.")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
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
