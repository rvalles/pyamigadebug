import sys
from ..intuition import Intuition
from ._common import left, opensession
SCREEN = "A screen: its number in screen list, 0 being the front one, or a piece of its title."
def register(subparsers):
    parser = subparsers.add_parser("screen", help="Intuition's screens: list them front to back, bring one to the front or send it to the back, move one.")
    sub = parser.add_subparsers(dest="screencommand", required=True)
    sub.add_parser("list", help="List the screens from the front back: number, title, place on the display, size, depth and mode, and which holds the pointer and which the active window.").set_defaults(run=runlist)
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
def runfront(args):
    return _screens(args, lambda intuition: intuition.tofront(intuition.find(args.screen)))
def runback(args):
    return _screens(args, lambda intuition: intuition.toback(intuition.find(args.screen)))
def runmove(args):
    def action(intuition):
        screen = intuition.find(args.screen)
        intuition.move(screen, args.x - screen.left, args.y - screen.top)
    return _screens(args, action)
