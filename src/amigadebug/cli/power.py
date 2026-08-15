from ._common import opensession
def register(subparsers):
    resume = subparsers.add_parser("resume", help="Let the Amiga run again, peeling any pending debugger entries first.")
    resume.set_defaults(run=runresume)
    reboot = subparsers.add_parser("reboot", help="Reboot the Amiga.")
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
    amiga.resume()
    session.close()
    print(f"Resumed after peeling {peeled} pending Debug() entr{'y' if peeled == 1 else 'ies'}.")
    return 0
def runreboot(args):
    session = opensession(args, execlib=False, snippets=False)
    session.amiga.reboot()
    session.close()
    print("Reboot command sent.")
    return 0
