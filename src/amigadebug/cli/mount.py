import sys
from ._common import left, opensession
from .files import _opendos
from ..dosutils import parsemountlist
def register(subparsers):
    parser = subparsers.add_parser("mount", help="Mount a MountList entry as the Amiga's own Mount does, without running it. 'file ls' with no path lists the result.")
    parser.add_argument("name", help="The entry's name, with or without its colon, e.g. RAD:.")
    parser.add_argument("--from", dest="source", default="DEVS:MountList", help="The MountList to take the entry from, an Amiga-side path as Mount's own FROM takes. Defaults to DEVS:MountList.")
    parser.add_argument("--host", action="store_true", help="Take --from as a file on THIS machine instead, for an entry no Amiga-side MountList carries.")
    parser.set_defaults(run=runmount)
    return parser
def findentry(text, name, source):
    found = [(entryname, fields) for (entryname, fields) in parsemountlist(text.decode("latin-1")) if entryname.lower() == name.lower()]
    if not found:
        raise SystemExit(f"{source} has no {name}: entry.")
    return found[0]
def runmount(args):
    name = args.name.rstrip(":")
    #A host file is read before the session opens, so a wrong path costs nothing on the Amiga.
    entry = findentry(open(args.source, "rb").read(), name, args.source) if args.host else None
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            if entry is None:
                try:
                    entry = findentry(dosutil.readfile(args.source), name, args.source)
                except ValueError:
                    raise SystemExit(f"could not open {args.source} on the Amiga.") from None
            dosutil.mount(*entry)
        except (ValueError, IOError) as error:
            raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print(f"{entry[0]}: mounted from {args.source}{' on this machine' if args.host else ''}.")
    print(left(session), file=sys.stderr)
    return 0
