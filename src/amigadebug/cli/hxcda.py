import os
from ..fat32 import ATTRDIR
from ..hxcda import CMD_NOP, CMD_SELECT_IMAGE, CMD_SELECT_NAME, DACYL, DISKLINES, MAXNAME, PROBECYL, RDY, UNITS, currentname, directaccess, mountedpath, pranames, parts, probedrive, probeready, readstatus, selectimage, selectpath, sendcommand, unselectable, volume
from ._common import opensession
def register(subparsers):
    parser = subparsers.add_parser("hxcda", help="Talk to a Gotek through HxC Direct Access, the in-band command channel it exposes on a cylinder past the end of the disk.")
    sub = parser.add_subparsers(dest="hxcdacommand", required=True)
    identify = sub.add_parser("identify", help="Say whether the drive is emulated or real. Nothing here goes near the Direct Access track.")
    identify.set_defaults(run=runidentify)
    status = sub.add_parser("status", help="Report the Direct Access status sector: firmware, mounted image index, write protect and card state.")
    status.set_defaults(run=runstatus)
    nop = sub.add_parser("nop", help="Send the do-nothing command. The device counts it and reports whether it parsed, which is the smallest possible check that writing works at all.")
    nop.set_defaults(run=runnop)
    selectcmd = sub.add_parser("select", help="Mount a different disk image.")
    target = selectcmd.add_mutually_exclusive_group(required=True)
    target.add_argument("--name", help="Image to mount, by name. The firmware prefix-matches this against the folder it is currently showing, and a folder name steps into that folder rather than mounting anything.")
    target.add_argument("--path", help="Image to mount, by slash-separated path from the root, walked a component at a time. Downwards only: HxC Direct Access has no command that leaves a directory.")
    target.add_argument("--index", type=int, help="Image to mount, by slot number. The numbering is the firmware's own filtered and sorted view of that folder, so this is for a number already known; index 0 is the parent folder whenever it is not showing the root.")
    selectcmd.set_defaults(run=runselect)
    lscmd = sub.add_parser("ls", help="List what is on the device's storage, reading its filesystem through the Direct Access window.")
    lscmd.add_argument("path", nargs="?", default="", help="Folder to list, slash separated. Defaults to the root of the volume.")
    lscmd.set_defaults(run=runls)
    pwd = sub.add_parser("pwd", help="Report the image the device has mounted, and the path it recorded for it.")
    pwd.set_defaults(run=runpwd)
    get = sub.add_parser("get", help="Copy files off the device's storage.")
    get.add_argument("paths", nargs="+", help="One or more paths on the device, slash separated, followed by the local destination. With more than one source the destination must be an existing directory, imitating cp. All are read in one visit, since entering costs far more than a file does.")
    get.set_defaults(run=runget)
    put = sub.add_parser("put", help="Copy a local file onto the device's storage, over a file already there.")
    put.add_argument("source", help="Local file to send.")
    put.add_argument("path", help="Path on the device, slash separated. It has to exist already and be the same size: this writes into the clusters the file holds, and never allocates one or edits a directory entry.")
    put.set_defaults(run=runput)
    for leaf in (status, nop, selectcmd, lscmd, pwd, get, put):
        leaf.add_argument("--unit", type=int, default=1, help="trackdisk.device unit. Defaults to 1, where an external Gotek sits; 0 is usually the real internal drive.")
    identify.add_argument("--unit", type=int, default=None, help="trackdisk.device unit to probe. Defaults to every unit: with a drive-swap cable in line, which unit holds which drive is exactly what is not known.")
    for leaf in (identify, status, nop, selectcmd, lscmd, pwd, get, put):
        leaf.add_argument("--force", action="store_true", help=f"Go to cylinder {DACYL} even when the drive looks real. A real drive has nowhere to put its head past about cylinder 80 and grinds against the stop for the rest of the way.")
        leaf.add_argument("--batch", action="store_true", help="Drive the visit from inside the floppyxfer snippet rather than one library call per operation. Worth it for several operations in one visit and not for one, since entering costs a call of its own.")
        leaf.add_argument("--slow-probe", action="store_true", help=f"Decide by stepping instead: {PROBECYL} cylinders in, then count the steps back out to track 0. Moves a real drive's head against its stop and takes a few hundred round trips, but depends on nothing but STEP and TRK0.")
    return parser
def _probe(session, args, unit):
    #The ready test is the default because it is quick and moves nothing: a real drive needs hundreds of milliseconds to spin up before it reports ready, an emulator has no motor and answers at once.
    if not args.slow_probe:
        (emulated, pra) = probeready(session.amiga, unit)
        lines = pranames(pra)
        if emulated:
            print(f"unit {unit}: emulated. Ready the moment it was selected, with no motor to spin up. Asserted: {lines}.")
        elif pra & RDY:
            #A Gotek with nothing mounted answers at once and still reports the change, so say so rather than calling it a real drive outright.
            print(f"unit {unit}: ready at once, but reporting a media change, so this reads as a real drive with a disk just inserted. Asserted: {lines}.")
        elif not pra & DISKLINES:
            #Not conclusive: a real drive with its head away from track 0 asserts nothing either. The drive ID would settle it.
            print(f"unit {unit}: nothing asserted at all, so either no drive on this unit or a real one whose head is away from track 0.")
        else:
            print(f"unit {unit}: looks like a real drive. Not ready straight after select, so something has to spin up. Asserted: {lines}.")
        return emulated
    #A real drive's head stops at its innermost cylinder and loses the remaining steps, so it comes home in fewer than it went out. An emulator counts pulses, has no stop, and the two match exactly.
    (emulated, steps) = probedrive(session.amiga, unit)
    if emulated:
        print(f"unit {unit}: emulated. {PROBECYL} steps in, {steps} back out, so nothing stopped the head.")
    else:
        print(f"unit {unit}: looks like a real drive. {PROBECYL} steps in but only {steps} back out, so the head stopped around cylinder {steps}.")
    return emulated
def _report(status):
    if status is None:
        print(f"No Direct Access sector at cylinder {DACYL}: nothing speaking HxC Direct Access is answering there.")
        return 1
    laststatus = "ok" if status["laststatus"] == 0 else f"error {status['laststatus']}"
    print(f"signature:     {status['signature'].decode('ascii', 'replace')}")
    print(f"firmware:      {status['firmware'].decode('ascii', 'replace')}")
    print(f"image index:   {status['index']}")
    print(f"write locked:  {'yes' if status['writelocked'] else 'no'}")
    #Card detect and write protect come from HxC, whose hardware reads an SD card. A Gotek takes its images off USB and has no such lines, so these read as absent there rather than reporting a fault.
    print(f"sd card:       detect {'yes' if status['sdpresent'] else 'no'}, protect {'yes' if status['sdwriteprotect'] else 'no'}, status {status['sdstatus']:#04x} (unpopulated on a USB Gotek)")
    print(f"last command:  {laststatus}")
    print(f"counters:      {status['commands']} commands, {status['reads']} reads, {status['writes']} writes (this visit; they reset when the head arrives)")
    print(f"lba base:      {status['lbabase']:#x}, {status['sectors']} sectors mapped")
    return 0
def runidentify(args):
    #Every unit by default: naming one would assume the answer this command exists to find.
    #Reads a status line, or with --slow-probe steps no further in than PROBECYL, so this is the safe thing to run against a drive whose nature is unknown.
    if args.slow_probe and args.unit is None:
        raise SystemExit(f"--slow-probe steps {PROBECYL} cylinders and grinds a real head against its stop, so name a --unit rather than doing it to every one.")
    session = opensession(args, snippets=False)
    try:
        found = [unit for unit in (range(UNITS) if args.unit is None else (args.unit,)) if _probe(session, args, unit)]
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0 if found else 1
def _confirm(asked, status):
    #A name that matched nothing is still reported as a success by the firmware, so what it mounted is the only real answer. It reports a name without its extension, and a folder name mounts whatever is inside it, which looks the same from here.
    if asked is None or not status["name"]:
        return
    if status["name"].lower() != asked.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower():
        print(f"WARNING: that is not what was asked for. Either the name matched nothing, which the device reports as success either way, or it named a folder and this is whatever was inside it.")
def _mounted(status):
    #The counters are zeroed every time the head arrives on the track, so they count this visit and not the device's life.
    return f"image index {status['index']}, {status['commands']} commands and {status['reads']} reads this visit"
def runnop(args):
    session = _open(args)
    try:
        with directaccess(session, args.unit, batch=args.batch) as track:
            status = sendcommand(track, CMD_NOP)
        print(f"unit {args.unit}: the device parsed and counted the command. Now at {_mounted(status)}.")
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
#The protocol can only ever name something in the directory the device is already showing.
NOWAYUP = ("..", "\\", "/")
def runselect(args):
    if args.path is not None and args.path.strip() in NOWAYUP:
        raise SystemExit("HxC Direct Access cannot leave a directory: a selection only ever names something in the one the device is already showing. Use the device's buttons, or power it off and on.")
    for value in (args.name, *(parts(args.path) if args.path else ())):
        if value is not None and not 0 < len(value.encode()) <= MAXNAME:
            raise SystemExit(f"A name has to be between 1 and {MAXNAME} bytes.")
    session = _open(args)
    try:
        if args.name is not None:
            (asked, status) = (repr(args.name), selectimage(session, args.unit, CMD_SELECT_NAME, args.name.encode() + b"\x00", batch=args.batch))
        elif args.path is not None:
            (asked, status) = (repr(args.path), selectpath(session, args.unit, args.path, batch=args.batch))
        else:
            (asked, status) = (f"slot {args.index}", selectimage(session, args.unit, CMD_SELECT_IMAGE, args.index.to_bytes(2, "little"), batch=args.batch))
        print(f"unit {args.unit}: asked for {asked}, and the device now reports {status['name']!r} at {_mounted(status)}.")
        _confirm(parts(args.path)[-1] if args.path else args.name, status)
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
def _open(args):
    #Every direct access subcommand is gated the same way: probe first, and refuse a drive that looks real unless told otherwise.
    session = opensession(args)
    if not _probe(session, args, args.unit) and not args.force:
        session.close()
        raise SystemExit(f"Refusing to step it to cylinder {DACYL}. A Gotek told to emulate a motor spin-up answers the same way, so try --slow-probe before --force.")
    return session
def runstatus(args):
    session = _open(args)
    try:
        code = _report(readstatus(session, args.unit, batch=args.batch))
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return code
def runls(args):
    session = _open(args)
    try:
        with directaccess(session, args.unit, batch=args.batch) as track:
            fs = volume(track)
            entry = fs.find(args.path)
            if args.path and entry is None:
                raise SystemExit(f"No {args.path!r} on the volume.")
            if entry is not None and not entry[1] & ATTRDIR:
                raise SystemExit(f"{args.path!r} is a file, not a folder.")
            print(f"{fs.kind}, {fs.clusters} clusters of {fs.sectorspercluster * 512} bytes")
            print(f"volume: LBA {fs.base}-{fs.end}, {fs.end - fs.base} sectors, {'superfloppy' if not fs.base else 'partitioned'}")
            entries = list(fs.readdir(entry[2] if entry else None))
            depth = len([part for part in args.path.split("/") if part])
            offered = 0
            for (name, attrs, cluster, size) in entries:
                reason = unselectable(name, attrs, size, depth)
                offered += reason is None
                mark = "" if reason is None else f"  SKIPPED: {reason}"
                print(f"  {'DIR ' if attrs & ATTRDIR else '    '}  {name:<40} {'' if attrs & ATTRDIR else size:>9}{mark}".rstrip())
            print(f"{offered} of {len(entries)} entries are offered by the device's own selector.")
            if any(attrs & ATTRDIR for (name, attrs, cluster, size) in entries):
                print("Folders count as offered only on a Gotek with an LCD or OLED: a display-less one navigates none.")
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
def runpwd(args):
    session = _open(args)
    try:
        with directaccess(session, args.unit, batch=args.batch) as track:
            #Two different answers: what is mounted now, and what the device would mount at power-on.
            path = mountedpath(volume(track))
            name = currentname(track)
        print(f"mounted:  {name or 'nothing the device would name'}")
        print(f"recorded: {path or 'no IMAGE_A.CFG on the volume'}")
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
def runget(args):
    if len(args.paths) < 2:
        raise SystemExit("at least one source and a destination are required")
    (sources, destination) = (args.paths[:-1], args.paths[-1])
    intodir = os.path.isdir(destination)
    if len(sources) > 1 and not intodir:
        raise SystemExit(f"destination must be an existing directory when fetching several files: {destination}")
    targets = []
    for source in sources:
        dest = os.path.join(destination, source.replace("\\", "/").rstrip("/").split("/")[-1]) if intodir else destination
        if os.path.exists(dest):
            raise SystemExit(f"{dest} already exists; refusing to overwrite it")
        targets.append((source, dest))
    session = _open(args)
    (files, total) = (0, 0)
    try:
        #One visit for all of them: the window cache and the FAT walk are shared, and entering costs far more than a file does.
        with directaccess(session, args.unit, batch=args.batch) as track:
            fs = volume(track)
            for (source, dest) in targets:
                if (entry := fs.find(source)) is None:
                    raise SystemExit(f"No {source!r} on the volume.")
                if entry[1] & ATTRDIR:
                    raise SystemExit(f"{source!r} is a folder, not a file.")
                print(f"Reading {source} ({entry[3]} bytes)...")
                data = fs.readfile(entry[2], entry[3])
                #Written as it lands, because a later source failing must not discard the minutes of reading already done.
                with open(dest, "wb") as fh:
                    fh.write(data)
                (files, total) = (files + 1, total + len(data))
    finally:
        session.close()
    print(f"Done. {files} file(s), {total} bytes. Amiga left halted, not resumed.")
    return 0
def runput(args):
    if not os.path.isfile(args.source):
        raise SystemExit(f"No such file: {args.source}")
    with open(args.source, "rb") as fh:
        data = fh.read()
    session = _open(args)
    try:
        with directaccess(session, args.unit, batch=args.batch) as track:
            fs = volume(track, writable=True)
            if (entry := fs.find(args.path)) is None:
                raise SystemExit(f"No {args.path!r} on the volume. put writes over a file that is already there, and cannot create one.")
            if entry[1] & ATTRDIR:
                raise SystemExit(f"{args.path!r} is a folder, not a file.")
            if len(data) != entry[3]:
                raise SystemExit(f"{args.source} is {len(data)} bytes and {args.path!r} is {entry[3]}: an in-place write cannot change a file's length.")
            print(f"Writing {len(data)} bytes over {args.path}...")
            fs.writefile(entry[2], entry[3], data)
    finally:
        session.close()
    print(f"Done. {len(data)} bytes. Amiga left halted, not resumed.")
    return 0
