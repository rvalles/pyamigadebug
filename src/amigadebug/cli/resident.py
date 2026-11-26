import sys
from ..doslibrary import DosLibrary
from ._common import left, opensession
from .files import _opendos
def register(subparsers):
    parser = subparsers.add_parser("resident", help="The commands DOS finds before it looks at the path: the shell's ROM built-ins, the handlers, and whatever has been made resident since boot.")
    sub = parser.add_subparsers(dest="residentcommand", required=True)
    listing = sub.add_parser("list", help="List them. Peeks only, so it answers even when ThisTask is not a Process.")
    listing.set_defaults(run=runlist)
    add = sub.add_parser("add", help="Load a command and make it resident, as the shell's own 'resident' does.")
    add.add_argument("path", help="Amiga-side path of the command, e.g. C:list.")
    add.add_argument("--name", help="Name to make it resident under. Defaults to the file's own.")
    add.add_argument("--force", action="store_true", help="Skip the pure check and add it regardless. A command that is not re-entrant misbehaves on its second use, which is what the pure bit exists to say.")
    add.set_defaults(run=runadd)
    return parser
def _printresidents(entries):
    print(f"{'name':<16}  {'use':<9}  {'node':>8}  seg")
    for entry in entries:
        #A use count for an ordinary entry, and one of the two ROM markers for the rest.
        use = DosLibrary.SEGTYPES.get(entry["uc"], str(entry["uc"]))
        print(f"{entry['name']:<16}  {use:<9}  {entry['node']:8x}  {entry['seg'] << 2:#010x}")
    return
def runlist(args):
    session = opensession(args)
    try:
        #Walking the list is peeks, so no Process is needed; only opening the library is a call.
        (dosutil, dosbase) = _opendos(session, needprocess=False)
        try:
            (entries, looped) = dosutil.residentlist()
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    _printresidents(entries)
    if looped:
        print("The list points back into itself, so it is damaged and this is only what was reachable.", file=sys.stderr)
    print(f"{len(entries)} entries.")
    print(left(session), file=sys.stderr)
    return 0
def runadd(args):
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            (name, seglist, pure) = dosutil.addresident(args.path, args.name, args.force)
        except (ValueError, IOError, FileNotFoundError) as error:
            raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    #Unchecked is not the same as checked and found pure, so a forced add says which it was.
    print(f"{args.path} is resident as {name!r}, seglist at {seglist << 2:#x}"
          + (" (pure check skipped)." if pure is None else "."))
    print(left(session), file=sys.stderr)
    return 0
