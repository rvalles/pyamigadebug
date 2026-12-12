import sys
from ..screengrab import frontscreen
from ._common import left, opensession
def register(subparsers):
    parser = subparsers.add_parser("screenshot", help="Save Intuition's front screen as a PNG, made from its bitmap and its ColorMap in memory rather than from the display: sprites, the pointer among them, are not in it, nor whatever shows behind a screen dragged down.")
    parser.add_argument("path", help="The PNG to write, one pixel for each of the screen's: a hires screen that is not interlaced comes out half as tall as a monitor shows it.")
    parser.set_defaults(run=run)
    return parser
def run(args):
    session = opensession(args)
    try:
        shot = frontscreen(session)
    except (LookupError, ValueError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    with open(args.path, "wb") as f:
        f.write(shot.png())
    print(f"{shot.describe()}: {args.path}")
    print(left(session), file=sys.stderr)
    return 0
