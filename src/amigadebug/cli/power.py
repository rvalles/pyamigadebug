from ._common import opensession
def register(subparsers):
    resume = subparsers.add_parser("resume", help="Let the Amiga run again, peeling any pending debugger entries first.")
    resume.set_defaults(run=runresume)
    reboot = subparsers.add_parser("reboot", help="Reboot the Amiga.")
    reboot.add_argument("--hard", action="store_true", help="Invalidate ExecBase's checksum first, so the kickstart rebuilds it from scratch instead of reusing it. That is what clears CoolCapture, and with it whatever crashstrap left behind, since no ordinary reboot does.")
    reboot.set_defaults(run=runreboot)
    return None
def runresume(args):
    session = opensession(args, execlib=False, snippets=False)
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
        print(f"Peeled a pending Debug() entry ({peeled}).")
    #The context has to go back while the debugger still answers, so the release is close()'s to make.
    session.close(resume=True)
    print(f"Resumed after peeling {peeled} pending Debug() entr{'y' if peeled == 1 else 'ies'}.")
    return 0
def runreboot(args):
    session = opensession(args, execlib=args.hard, snippets=False)
    if args.hard:
        session.execlib.invalidatesysvars()
    session.amiga.reboot()
    #Not close(): writing a context back into a machine that is already resetting only stalls the link.
    session.serial.close()
    print("ExecBase checksum invalidated and reboot command sent; the kickstart will rebuild ExecBase." if args.hard else "Reboot command sent.")
    return 0
