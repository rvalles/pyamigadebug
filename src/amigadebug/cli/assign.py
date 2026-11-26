import sys
from ._common import left, opensession
from .files import _opendos
def register(subparsers):
    parser = subparsers.add_parser("assign", help="Make and take away DOS's logical names, as the Amiga's own Assign does, without running it. 'file ls' with no path lists them.")
    sub = parser.add_subparsers(dest="assigncommand", required=True)
    add = sub.add_parser("add", help="Assign NAME: to TARGET, replacing an assign of that name.")
    add.add_argument("name", help="The logical name, with or without its colon, e.g. WORK:.")
    add.add_argument("target", help="Amiga-side path it stands for, e.g. DH0:work.")
    kind = add.add_mutually_exclusive_group()
    kind.add_argument("--late", action="store_true", help="Lock TARGET on first use rather than now, as Assign DEFER does. dos 36 and later.")
    kind.add_argument("--path", action="store_true", help="Look TARGET up again on every use, as Assign PATH does. dos 36 and later.")
    kind.add_argument("--add", action="store_true", help="Add TARGET to NAME:'s directories, as Assign ADD does. dos 36 and later.")
    add.set_defaults(run=runadd)
    remove = sub.add_parser("remove", help="Take NAME: away, or with a DIRECTORY only that one out of a multi-directory assign.")
    remove.add_argument("name", help="The logical name, with or without its colon.")
    remove.add_argument("directory", nargs="?", help="One of NAME:'s directories, as Assign REMOVE takes. dos 36 and later.")
    remove.set_defaults(run=runremove)
    return parser
def runadd(args):
    kind = "late" if args.late else "path" if args.path else "add" if args.add else "directory"
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            dosutil.assign(args.name, args.target, kind)
        except (ValueError, IOError, FileNotFoundError) as error:
            raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print(f"{args.name.rstrip(':')}: {'now includes' if args.add else 'assigned to'} {args.target}{'' if kind in ('directory', 'add') else f' ({kind})'}.")
    print(left(session), file=sys.stderr)
    return 0
def runremove(args):
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            dosutil.unassign(args.name, args.directory)
        except (ValueError, IOError, FileNotFoundError) as error:
            raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print(f"{args.name.rstrip(':')}: {f'no longer includes {args.directory}' if args.directory else 'removed'}.")
    print(left(session), file=sys.stderr)
    return 0
