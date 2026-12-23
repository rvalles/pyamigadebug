import argparse
import os
from serial import SerialException
from ..debugger import DebuggerLinkError
from ..session import Session
class NotAttached(DebuggerLinkError):
    #Still a DebuggerLinkError, as run takes a failed attach for an Amiga that is running.
    pass
#What a failed attach says of the debugger chosen.
OTHERS = {"romwack": " Kickstart 3.0 and 3.1 have SAD in place of RomWack: --debugger sad.", "sad": " Kickstart 1.x, 2.x, 3.1.4 and 3.2 have RomWack in place of SAD: --debugger romwack."}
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
    try:
        return Session(port=args.serial, debugger=args.debugger, debug=args.debug, synctimeout=args.sync_timeout, serper=args.serper, rate=args.rate, proxy=proxy, **kwargs)
    except SerialException as error:
        raise SystemExit(str(error)) from None
    except (DebuggerLinkError, TimeoutError) as error:
        if args.debug:
            raise
        hints = "" if kwargs["wake"] or kwargs.get("rejoin") else " An Amiga that is running is at no debugger's prompt: where setrbf has been run on it, --wake takes it over." + OTHERS.get(args.debugger, "")
        raise NotAttached(f"{error}{hints}") from None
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
