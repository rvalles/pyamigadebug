import sys
import datetime
import os
import re
from ..doslibrary import DosLibrary
from ..dosutils import DosUtils
from ._common import left, opensession, refusetwins
def register(subparsers):
    parser = subparsers.add_parser("file", help="Move files to and from the Amiga's filesystem.")
    sub = parser.add_subparsers(dest="filecommand", required=True)
    get = sub.add_parser("get", help="Download one or more files from the Amiga.")
    get.add_argument("paths", nargs="+", help="One or more Amiga-side paths (e.g. RAM:foo or DH0:s/startup-sequence), followed by the local destination. With several sources the destination must be an existing directory, imitating cp; a file lands in a directory under its Amiga name. A source that will not open is reported and skipped.")
    get.set_defaults(run=runget)
    put = sub.add_parser("put", help="Upload one or more local files to the Amiga.")
    put.add_argument("paths", nargs="+", help="One or more local files, followed by the Amiga-side destination (e.g. RAM: or RAM:blah/foo). With multiple sources the destination must be a volume or directory, ending in ':' or '/', imitating cp.")
    put.set_defaults(run=runput)
    delete = sub.add_parser("delete", help="Delete files or empty directories on the Amiga.")
    delete.add_argument("paths", nargs="+", help="One or more Amiga-side paths, e.g. RAM:foo or DH0:t/scratch. A directory must already be empty, and a file whose d bit is clear is refused, just as the Amiga's own Delete refuses them without its FORCE keyword.")
    delete.set_defaults(run=rundelete)
    ls = sub.add_parser("ls", help="List a directory, or with no path what DOS itself knows about: its devices, volumes and assigns.")
    ls.add_argument("path", nargs="?", help="Amiga-side path, e.g. RAM: or DH0:s. Without it the device list is printed instead, which needs no dos.library call and so answers even when ThisTask is not a Process.")
    ls.set_defaults(run=runls)
    flush = sub.add_parser("flush", help="Make a filesystem write out everything it still has buffered, and wait until it says it has.")
    flush.add_argument("volume", nargs="?", default="SYS:", help="Amiga-side volume or device, e.g. SYS: or DF0:. Defaults to SYS:.")
    flush.set_defaults(run=runflush)
    return parser
def _opendos(session, needprocess=True):
    #dos.library works through the current process: Open() reaches for pr_MsgPort and friends, so calling it with a plain task, or with none at all, takes an address error and gurus the machine. The GUI greys its DOS tool out on the same test.
    #Opening the library is an exec call and reading its lists is peeks, so a caller doing only those can say it needs no Process.
    if needprocess and not session.execlib.is_process():
        raise SystemExit("ThisTask is not a Process, so dos.library cannot be called; break in from running program code in user mode, rather than from exec's idle loop, a device task, or a supervisor entry where a call task stands in ThisTask's place")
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
            print(f"Flushing {args.volume}", file=sys.stderr)
            #Found here and not by flush(), which says a missing handler in the words of one that answered FALSE.
            port = dosutil.deviceproc(args.volume)
            if not port:
                raise SystemExit(f"{args.volume} was not flushed: DOS found no handler for it.")
            result = dosutil.flush(args.volume, port, ask=True)
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    #The answer is said and the exit status left alone: 1.3's, 2.04's and 3.1's file systems answer FALSE and flush all the same.
    print(f"{args.volume} is validating, so nothing waits to be written; no flush was sent, as it would wait out the validation." if result is None else "Done." if result else f"{args.volume}'s handler answered FALSE, which does not say it refused: 1.3's, 2.04's and 3.1's file systems answer so and flush all the same.")
    print(left(session), file=sys.stderr)
    return 0
def runget(args):
    if len(args.paths) < 2:
        raise SystemExit("at least one source file and a destination are required")
    sources = args.paths[:-1]
    destination = args.paths[-1]
    destisdir = os.path.isdir(destination)
    if len(sources) > 1 and not destisdir:
        raise SystemExit(f"destination must be an existing directory when downloading multiple files: {destination}")
    #An Amiga name is what follows the path's last ':' or '/'.
    targets = [(source, os.path.join(destination, re.split("[:/]", source)[-1]) if destisdir else destination) for source in sources]
    refusetwins(targets)
    missed = []
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            for (source, dest) in targets:
                print(f"Downloading {source} -> {dest}", file=sys.stderr)
                try:
                    data = dosutil.readfile(source)
                except (ValueError, IOError) as error:
                    print(f"{str(error)[:-1]}: skipped.", file=sys.stderr)
                    missed.append(source)
                    continue
                #As each arrives, so a batch cut short keeps what it already fetched.
                with open(dest, "wb") as fh:
                    fh.write(data)
                print(f"{len(data)} bytes written.")
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    if missed:
        print(f"{len(missed)} of {len(sources)} not fetched: {' '.join(missed)}.")
        print(left(session), file=sys.stderr)
        return 1
    print("Done.")
    print(left(session), file=sys.stderr)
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
    refusetwins([(source, dest) for (source, dest, data) in payloads], str.lower)
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            for (source, dest, data) in payloads:
                print(f"Uploading {source} ({len(data)} bytes) -> {dest}", file=sys.stderr)
                try:
                    dosutil.writefile(dest, data)
                except (ValueError, IOError) as error:
                    raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print("Done.")
    print(left(session), file=sys.stderr)
    return 0
def rundelete(args):
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            for path in args.paths:
                print(f"Deleting {path}", file=sys.stderr)
                try:
                    dosutil.deletefile(path)
                except IOError as error:
                    raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print(f"Done. {len(args.paths)} deleted.")
    print(left(session), file=sys.stderr)
    return 0
AMIGA_EPOCH = datetime.datetime(1978, 1, 1)
def _protection(bits):
    #The familiar hsparwed. The low four are active low, so a clear bit is a permission granted, while the high four are plain flags.
    return "".join(letter if bits & (1 << (7 - index)) else "-" for (index, letter) in enumerate("hspa")) + "".join("-" if bits & (1 << (3 - index)) else letter for (index, letter) in enumerate("rwed"))
def _stamp(days, minute, tick):
    #A DateStamp counts days from 1978, then minutes into the day, then fiftieths of a second into the minute.
    #A day count before the epoch is not a date at all, so say so rather than render it. MEASURED 2026-09-16: Workbench 2.1's own List prints "<invalid> <invalid>" for c:lha, whose ds_Days is $FFFFA51C, and 1.3 refuses it too, so this is what the Amiga's own tools do and not a preference of ours. Only the day count is tested, which is the only field either of them was seen to reject.
    if days < 0:
        return "<invalid>"
    try:
        return (AMIGA_EPOCH + datetime.timedelta(days=days, minutes=minute, seconds=tick / 50)).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, ValueError):
        #Real disks carry dates no calendar will hold, and the counts as stored are more use than a stack trace.
        return f"{days}d {minute}m {tick}t"
def _printentries(entries):
    print(f"{'protection':<10}  {'size':>9}  {'date':<19}  name")
    for entry in entries:
        size = "<dir>" if entry["type"] > 0 else str(entry["size"])
        comment = f"  ;{entry['comment']}" if entry["comment"] else ""
        print(f"{_protection(entry['protection']):<10}  {size:>9}  {_stamp(entry['days'], entry['minute'], entry['tick']):<19}  {entry['name']}{comment}")
    return
def _printdevices(entries):
    #One column for the union at offset 16, since what it holds depends on the type beside it.
    print(f"{'name':<12}  {'type':<10}  {'node':>8}  {'dol_Task':>8}  {'process':<10}  handler, assign target or volume date")
    for entry in entries:
        kind = DosLibrary.DEVICETYPES.get(entry["type"], str(entry["type"]))
        detail = entry["detail"] if entry["date"] is None else _stamp(*entry["date"])
        print(f"{entry['name']:<12}  {kind:<10}  {entry['node']:8x}  {entry['task']:8x}  {entry['process']:<10}  {detail}")
    return
def runls(args):
    session = opensession(args)
    try:
        #A path is a dos.library call and needs a Process; the device list is peeks, and answers without one.
        (dosutil, dosbase) = _opendos(session, needprocess=args.path is not None)
        try:
            try:
                listing = dosutil.devicelist() if args.path is None else dosutil.listdir(args.path)
            except (BufferError, FileNotFoundError, IOError) as error:
                raise SystemExit(error) from None
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    if args.path is None:
        (entries, looped) = listing
        _printdevices(entries)
        if looped:
            print("The device list points back into itself, so it is damaged and this is only what was reachable.", file=sys.stderr)
    else:
        (itself, entries) = listing
        #A lock on a plain file has nothing under it, so the file itself is the listing.
        entries = entries if itself["type"] > 0 else [itself]
        _printentries(entries)
    print(f"{len(entries)} entries.")
    print(left(session), file=sys.stderr)
    return 0
