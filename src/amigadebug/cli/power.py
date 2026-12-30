import sys
import argparse
from ._common import opensession
def longword(text):
    #int(text, 0) takes hex as well as decimal, and the mask is what makes -1 read as $FFFFFFFF.
    value = int(text, 0)
    if not -0x80000000 <= value <= 0xFFFFFFFF:
        raise argparse.ArgumentTypeError(f"{text} does not fit in a longword")
    return value & 0xFFFFFFFF
def register(subparsers):
    resume = subparsers.add_parser("resume", help="Let the Amiga run again.")
    resume.add_argument("--d0", type=longword, help="Value for d0, decimal or hex. It is Debug()'s return value.")
    resume.set_defaults(run=runresume)
    debug = subparsers.add_parser("debug", help="Leave the Amiga halted in its debugger, until resume.")
    debug.set_defaults(run=rundebug)
    reboot = subparsers.add_parser("reboot", help="Reboot the Amiga.")
    reboot.add_argument("--hard", action="store_true", help="Invalidate ExecBase; kills anything reset-resident.")
    reboot.set_defaults(run=runreboot)
    return None
def runresume(args):
    session = opensession(args, execlib=False, snippets=False, proxy=False)
    amiga = session.amiga
    #One resume peels exactly one pending Debug() entry, and a pending one is visible at USP, so this needs no retries and no timeouts. A leftover call frame is self-describing, its return address pointing at the stub four bytes above it; a plain Debug() entry shows a known entry address.
    entries = {amiga.execdebug, amiga.execbase - 114}
    peeled = 0
    while True:
        state = amiga.getmachinestate()
        top = amiga.peek32(state["usp"])
        if state["xcpt"] != 0 or (top not in entries and top != state["usp"] + 4):
            break
        amiga.resume()
        peeled += 1
        print(f"Peeled a pending Debug() entry ({peeled}).", file=sys.stderr)
    #The last entry's registers are what goes back, not those of the first, which the attach read.
    if peeled:
        amiga._snapshot(state)
    if args.d0 is not None:
        #The snapshot rather than a setreg: resume() writes the snapshot back over the frame, so a register set here would only be overwritten.
        amiga.context["d"][0] = args.d0
    #The context has to go back while the debugger still answers, so the release is close()'s to make.
    session.close(resume=True)
    print(f"Resumed{f' with d0 {args.d0:#010x}' if args.d0 is not None else ''} after peeling {peeled} pending Debug() entr{'y' if peeled == 1 else 'ies'}.")
    return 0
def rundebug(args):
    #The debugger itself, so that a proxy the wake finds hands the machine on to it, and what is left is a prompt that answered.
    session = opensession(args, execlib=False, snippets=False, proxy=False)
    name = session.amiga.debugger
    session.close(resume=False)
    print(f"Amiga left halted in its debugger, {name}.")
    if name == "SAD":
        print("NOTE: SAD times out and resumes the Amiga after it sends ten prompts without answer (about a minute).", file=sys.stderr)
    return 0
def runreboot(args):
    session = opensession(args, execlib=args.hard, snippets=False, proxy=False)
    if args.hard:
        session.execlib.invalidatesysvars()
    session.amiga.coldreboot()
    #Not close(): writing a context back into a machine that is already resetting only stalls the link.
    session.serial.close()
    print("ExecBase checksum invalidated and reboot command sent; the kickstart will rebuild ExecBase." if args.hard else "Reboot command sent.")
    return 0
