import argparse
import os
from ..session import Session
def opensession(args, **kwargs):
    #A verb that needs the debugger itself passes proxy=False. Any other uses the proxy unless --noproxy: one without snippets keeps the proxy a wake finds, and installs nothing where there is none.
    proxy = kwargs.pop("proxy", True) and args.proxy
    if getattr(args, "rejoin", False):
        #The first session takes the proxy over and lets it go at its close, so any later one in the same verb finds the machine running, as after a wake.
        (args.rejoin, args.wake) = (False, True)
        kwargs.setdefault("rejoin", True)
    kwargs.setdefault("wake", getattr(args, "wake", False))
    kwargs.setdefault("settime", getattr(args, "settime", True))
    kwargs.setdefault("verbose", getattr(args, "verbose", False))
    return Session(port=args.serial, debugger=args.debugger, debug=args.debug, synctimeout=args.sync_timeout, serper=args.serper, rate=args.rate, proxy=proxy, **kwargs)
def left(session):
    #A session that woke the machine lets it run on, where one that attached leaves it parked.
    return "Amiga left running." if session.woke else "Amiga left halted, not resumed."
def refusetwins(pairs, fold=os.path.normcase):
    #(source, destination) of each file: two that land on one name would leave only the last. fold: what makes two names the same where they land.
    seen = {}
    for (source, dest) in pairs:
        if fold(dest) in seen:
            raise SystemExit(f"{seen[fold(dest)]} and {source} would both become {dest}")
        seen[fold(dest)] = source
    return
def number(text):
    #$ is the Amiga's own notation and 0x everything else's; a bare number stays decimal, as int() has it.
    try:
        return int(text[1:], 16) if text.startswith("$") else int(text, 0)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number: hex as 0x1234 or $1234, decimal plain.") from None
