import sys
from ..berry84 import Berry84
from ..crashstrap import DELCHAR, alreadyparked, armcoolcapture, crashintodebugger, disablestrap, waitforentry
from ._common import left, opensession
def register(subparsers):
    parser = subparsers.add_parser("crashstrap", help="Bootstrap the debugger through a deadend crash (any, e.g. BERR) and an instrumented reboot.")
    parser.add_argument("--sendberr", action="store_true", help="Crash the Amiga with BERR bursts from the 84berry, instead of waiting for a crash.")
    parser.add_argument("--bursts", type=int, default=20, help="With --sendberr: BERR bursts to try before giving up. Defaults to 20.")
    parser.add_argument("--entry-timeout", type=float, default=120.0, help="Seconds to wait for each debugger entry. Defaults to 120.")
    parser.set_defaults(run=run)
    return parser
def _reportentry(what, session):
    (amiga, execlib) = (session.amiga, session.execlib)
    state = amiga.getmachinestate()
    print(f"{what}: {amiga.debugger}, exec v{execlib.version}.{execlib.revision} at {amiga.execbase:#x}")
    #Only what both debuggers report: SAD's frame carries no ssp and no task.
    print(f"  pc {state['pc']:#x} sr {state['sr']:#06x} xcpt {state['xcpt']:#x} usp {state['usp']:#x}")
    return
def run(args):
    if args.debugger == "arossad":
        raise SystemExit("AROS does not stop in its debugger on a crash: it puts up a requester, or prints the alert on the serial port and reboots, and reads no DEL, so a crash leaves nothing to attach to. Nothing was fired.")
    if args.sendberr and not args.berry84_url:
        raise SystemExit("--sendberr needs an 84berry: --berry84-url or $BERRY84_URL.")
    print("If this stops halfway, power cycle the Amiga: a warm reboot doesn't clear CoolCapture.", file=sys.stderr)
    if alreadyparked(args.serial, args.debugger):
        print("The Amiga is already in the debugger, no crash needed.", file=sys.stderr)
    elif args.sendberr:
        print("The Amiga must be running, ideally asking for a disk.", file=sys.stderr)
        berry = Berry84(url=args.berry84_url)
        print(f"Crashing it through the 84berry at {berry.url}, with up to {args.bursts} BERR bursts.", file=sys.stderr)
        burst = crashintodebugger(args.serial, berry, args.bursts, args.debugger)
        if burst is None:
            raise SystemExit(f"{args.bursts} BERR bursts and the Amiga never answered. It is issuing no bus cycles to fault, or it is not reaching the blink.")
        print(f"The Amiga answered after burst {burst}.", file=sys.stderr)
    else:
        print("The Amiga must be running, ideally asking for a disk.", file=sys.stderr)
        print("Crash the Amiga now. Any deadend crash will do, the kind that blinks the power LED and reboots, e.g. by touching BERR to GND for an instant. On 1.x, if a guru waits for a mouse button instead, press the right one and run this again.", file=sys.stderr)
        if not waitforentry(args.serial, args.entry_timeout, args.debugger, poke=True, char=DELCHAR):
            raise SystemExit(f"Nothing from the Amiga in {args.entry_timeout:g} seconds.")
    session = opensession(args, snippets=False, proxy=False)
    execbase = session.amiga.execbase
    try:
        _reportentry("crash entry", session)
        armcoolcapture(session)
        print(f"CoolCapture calls Debug() at {session.amiga.execdebug:#x} now, sysvars checksummed, alert marker at 0 cleared.")
        session.amiga.reboot()
    finally:
        #Not close(): there is nothing to release, and writing a context back into a machine that is already resetting only stalls the link.
        session.serial.close()
    print("Rebooted. CoolCapture runs before the resident walk, so the debugger should come back on its own.", file=sys.stderr)
    if not waitforentry(args.serial, args.entry_timeout, args.debugger):
        raise SystemExit(f"No debugger in {args.entry_timeout:g} seconds after the reboot; the reboot went cold and rebuilt ExecBase, taking CoolCapture with it.")
    session = opensession(args, snippets=False, proxy=False)
    resume = False
    try:
        _reportentry("CoolCapture entry", session)
        (amiga, execlib) = (session.amiga, session.execlib)
        if amiga.execbase != execbase:
            raise SystemExit(f"ExecBase moved from {execbase:#x} to {amiga.execbase:#x}, so the reboot rebuilt exec and this entry is not our capture.")
        if (cool := amiga.peek32(execlib.base + execlib.CoolCapture)) != amiga.execdebug:
            raise SystemExit(f"CoolCapture holds {cool:#x} rather than {amiga.execdebug:#x}, so something else answered.")
        romtag = disablestrap(session)
        print(f"Planted a romtag at {romtag:#x} in strap's slot, so Debug() is called in its place during the walk." if romtag else "Dropped strap off the end of the resident table, so the walk returns into exec's own Debug() loop.")
        resume = True
    finally:
        session.close(resume=resume)
    if not waitforentry(args.serial, args.entry_timeout, args.debugger):
        raise SystemExit(f"No debugger in {args.entry_timeout:g} seconds after the release; strap was not taken out of the walk, so the boot carried on without us.")
    session = opensession(args, snippets=False, proxy=False)
    try:
        _reportentry("clean entry", session)
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
