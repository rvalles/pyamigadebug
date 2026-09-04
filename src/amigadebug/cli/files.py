import os
from ..doslibrary import DosLibrary
from ..dosutils import DosUtils
from ._common import opensession
def register(subparsers):
    parser = subparsers.add_parser("file", help="Move files to and from the Amiga's filesystem.")
    sub = parser.add_subparsers(dest="filecommand", required=True)
    get = sub.add_parser("get", help="Download a file from the Amiga.")
    get.add_argument("source", help="Amiga-side path, e.g. RAM:foo or DH0:s/startup-sequence.")
    get.add_argument("destination", help="Local path to write to.")
    get.set_defaults(run=runget)
    put = sub.add_parser("put", help="Upload one or more local files to the Amiga.")
    put.add_argument("paths", nargs="+", help="One or more local files, followed by the Amiga-side destination (e.g. RAM: or RAM:blah/foo). With multiple sources the destination must be a volume or directory, ending in ':' or '/', imitating cp.")
    put.set_defaults(run=runput)
    flush = sub.add_parser("flush", help="Make a filesystem write out everything it still has buffered, and wait until it says it has.")
    flush.add_argument("volume", nargs="?", default="SYS:", help="Amiga-side volume or device, e.g. SYS: or DF0:. Defaults to SYS:.")
    flush.set_defaults(run=runflush)
    return parser
def _opendos(session):
    #dos.library works through the current process: Open() reaches for pr_MsgPort and friends, so calling it with a plain task, or with none at all, takes an address error and gurus the machine. The GUI greys its DOS tool out on the same test.
    if not session.execlib.is_process():
        raise SystemExit("the interrupted code is not a Process, so dos.library cannot be called; break in from running program code rather than exec's idle loop")
    dosname = session.snip.getaddrstr("dos.library")
    dosbase = session.execlib.OldOpenLibrary(dosname)
    if not dosbase:
        raise SystemExit("dos.library not available.")
    doslib = DosLibrary(debugger=session.amiga, base=dosbase, execlib=session.execlib)
    return (DosUtils(debugger=session.amiga, execlib=session.execlib, doslib=doslib, snippets=session.snip), dosbase)
def runflush(args):
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            print(f"Flushing {args.volume}")
            result = dosutil.flush(args.volume)
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    #A handler that does not implement the packet answers failure, which is worth saying rather than raising: nothing was harmed and nothing was settled.
    print(f"{'Done' if result else 'The handler refused the flush'}. Amiga left halted, not resumed.")
    return 0
def runget(args):
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            print(f"Downloading {args.source} -> {args.destination}")
            data = dosutil.readfile(args.source)
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(data)
    print(f"Done. {len(data)} bytes written. Amiga left halted, not resumed.")
    return 0
def runput(args):
    if len(args.paths) < 2:
        raise SystemExit("at least one source file and a destination are required")
    sources = args.paths[:-1]
    destination = args.paths[-1]
    if ":" not in destination:
        raise SystemExit(f"destination must be a full Amiga path (e.g. RAM: or RAM:blah/): {destination}")
    destisdir = destination.endswith(":") or destination.endswith("/")
    if len(sources) > 1 and not destisdir:
        raise SystemExit(f"destination must be a volume or directory (ending in ':' or '/') when uploading multiple files: {destination}")
    payloads = []
    for source in sources:
        with open(source, "rb") as fh:
            payloads.append((source, destination + os.path.basename(source) if destisdir else destination, fh.read()))
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            for (source, dest, data) in payloads:
                print(f"Uploading {source} ({len(data)} bytes) -> {dest}")
                dosutil.writefile(dest, data)
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print("Done. Amiga left halted, not resumed.")
    return 0
