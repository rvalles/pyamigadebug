import sys
from ..doslibrary import DosLibrary
from ._common import left, opensession
from .files import _opendos
def register(subparsers):
    parser = subparsers.add_parser("assign", help="List, set and unset DOS logical names, as AmigaDOS CLI Assign command does.")
    sub = parser.add_subparsers(dest="assigncommand", required=True)
    listing = sub.add_parser("list", help="List volumes, assigns with their targets, and devices.")
    listing.set_defaults(run=runlist)
    make = sub.add_parser("set", help="Assign NAME: to TARGET.")
    make.add_argument("name", help="The logical name, e.g. WORK:.")
    make.add_argument("target", help="Amiga-side path it stands for, e.g. DH0:work.")
    kind = make.add_mutually_exclusive_group()
    kind.add_argument("--late", action="store_true", help="Lock TARGET on first use rather than now, like Assign DEFER. (v36+)")
    kind.add_argument("--path", action="store_true", help="Look TARGET up again on every use, like Assign PATH. (v36+)")
    make.set_defaults(run=runset)
    unset = sub.add_parser("unset", help="Unassign NAME:.")
    unset.add_argument("name", help="The logical name.")
    unset.set_defaults(run=rununset)
    add = sub.add_parser("add", help="Add DIRECTORY to NAME:, like Assign ADD. (v36+)")
    add.add_argument("name", help="The logical name.")
    add.add_argument("directory", help="Amiga-side path to add, e.g. DH0:libs.")
    add.set_defaults(run=runadd)
    remove = sub.add_parser("remove", help="Remove DIRECTORY from NAME:, like Assign REMOVE. (v36+)")
    remove.add_argument("name", help="The logical name.")
    remove.add_argument("directory", help="One of NAME:'s directories.")
    remove.set_defaults(run=runremove)
    return parser
def _dos(args, act):
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            answer = act(dosutil)
        except (ValueError, IOError, FileNotFoundError, BufferError) as error:
            raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    return (answer, left(session))
def runlist(args):
    ((entries, looped), after) = _dos(args, lambda dosutil: dosutil.assignlist())
    print("Volumes:")
    for entry in entries:
        if entry["type"] == DosLibrary.DLT_VOLUME:
            print(f"{entry['name']}{' [Mounted]' if entry['task'] else ''}")
    print("Directories:")
    #As the Amiga's own Assign marks them: <late>, [looked up on every use].
    marks = {DosLibrary.DLT_LATE: "<{}>", DosLibrary.DLT_NONBINDING: "[{}]"}
    for entry in entries:
        targets = [marks[entry["type"]].format(entry["detail"])] if entry["type"] in marks else entry.get("targets", [])
        for (n, target) in enumerate(targets):
            print(f"{'+':>14} {target}" if n else f"{entry['name']:<14} {target}")
    print("Devices:")
    devices = [entry["name"] for entry in entries if entry["type"] == DosLibrary.DLT_DEVICE]
    for n in range(0, len(devices), 5):
        print(" ".join(devices[n:n + 5]))
    if looped:
        print("The device list points back into itself, so it is damaged and this is only what was reachable.", file=sys.stderr)
    print(after, file=sys.stderr)
    return 0
def _change(args, act, said):
    (_, after) = _dos(args, act)
    print(f"{args.name.rstrip(':')}: {said}.")
    print(after, file=sys.stderr)
    return 0
def runset(args):
    kind = "late" if args.late else "path" if args.path else "directory"
    return _change(args, lambda dosutil: dosutil.assign(args.name, args.target, kind), f"assigned to {args.target}{'' if kind == 'directory' else f' ({kind})'}")
def rununset(args):
    return _change(args, lambda dosutil: dosutil.unassign(args.name), "unassigned")
def runadd(args):
    return _change(args, lambda dosutil: dosutil.assign(args.name, args.directory, "add"), f"now includes {args.directory}")
def runremove(args):
    return _change(args, lambda dosutil: dosutil.unassign(args.name, args.directory), f"no longer includes {args.directory}")
