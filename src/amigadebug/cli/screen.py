import sys
from ..intuition import Intuition
from ..screengrab import grab
from ._common import left, opensession
SCREEN = "A screen: its number in screen list, 0 being the front one, or a piece of its title."
def register(subparsers):
    parser = subparsers.add_parser("screen", help="List, dump, move or reorder Intuition's screens.")
    sub = parser.add_subparsers(dest="screencommand", required=True)
    sub.add_parser("list", help="List the screens from the front back: number, title, place on the display, size, depth and mode, and which holds the pointer and which the active window.").set_defaults(run=runlist)
    dump = sub.add_parser("dump", help="Save an Intuition screen as a PNG. (without the mouse pointer)")
    dump.add_argument("destination", help="The PNG to write. Pixels are as they are, with no aspect correction.")
    dump.add_argument("--screen", help="Screen to save: a number from 'screen list', or part of its title. Defaults to the front one.")
    dump.set_defaults(run=rundump)
    for (name, run, text) in (("front", runfront, "Bring a screen to the front, as its depth gadget or ScreenToFront() does."), ("back", runback, "Send a screen to the back, behind every other.")):
        verb = sub.add_parser(name, help=text)
        verb.add_argument("screen", help=SCREEN)
        verb.set_defaults(run=run)
    move = sub.add_parser("move", help="Put a screen's top left corner at X, Y on the display, as dragging its title bar does; Intuition may hold it short.")
    move.add_argument("screen", help=SCREEN)
    move.add_argument("x", type=int)
    move.add_argument("y", type=int)
    move.set_defaults(run=runmove)
    return parser
def _screens(args, action):
    #Runs action on Intuition, then lists the screens as they are after it, read back.
    session = opensession(args)
    try:
        intuition = Intuition(session)
        try:
            action(intuition)
            (screens, under, active) = (intuition.screens(), intuition.under(), intuition.active())
        finally:
            intuition.close()
    except LookupError as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    for screen in screens:
        marks = ["pointer"] * (under is not None and screen.address == under.address) + ["active"] * (screen.address == active)
        print(screen.describe() + (f" ({', '.join(marks)})" if marks else ""))
    print(left(session), file=sys.stderr)
    return 0
def runlist(args):
    return _screens(args, lambda intuition: None)
def rundump(args):
    session = opensession(args)
    try:
        shot = grab(session, args.screen)
    except (LookupError, ValueError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    with open(args.destination, "wb") as f:
        f.write(shot.png())
    print(f"{shot.describe()}: {args.destination}")
    print(left(session), file=sys.stderr)
    return 0
def runfront(args):
    return _screens(args, lambda intuition: intuition.tofront(intuition.find(args.screen)))
def runback(args):
    return _screens(args, lambda intuition: intuition.toback(intuition.find(args.screen)))
def runmove(args):
    def action(intuition):
        screen = intuition.find(args.screen)
        intuition.move(screen, args.x - screen.left, args.y - screen.top)
    return _screens(args, action)
