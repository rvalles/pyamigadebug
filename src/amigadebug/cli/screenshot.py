import sys
from ..screengrab import grab
from ._common import left, opensession
def register(subparsers):
    parser = subparsers.add_parser("screenshot", help="Save one of Intuition's screens as a PNG, the front one unless --screen names another, made from its bitmap and its ColorMap in memory rather than from the display: sprites, the pointer among them, are not in it, and a screen comes out alone and whole, as if no other were open.")
    parser.add_argument("path", help="The PNG to write, one pixel for each of the screen's: a hires screen that is not interlaced comes out half as tall as a monitor shows it.")
    parser.add_argument("--screen", help="Save this screen instead of the front one: its number in screen list, 0 being the front one, or a piece of its title.")
    parser.set_defaults(run=run)
    return parser
def run(args):
    session = opensession(args)
    try:
        shot = grab(session, args.screen)
    except (LookupError, ValueError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    with open(args.path, "wb") as f:
        f.write(shot.png())
    print(f"{shot.describe()}: {args.path}")
    print(left(session), file=sys.stderr)
    return 0
