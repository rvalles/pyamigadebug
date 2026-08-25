from ..hxcda import CMD_NOP, CMD_SELECT_IMAGE, CMD_SELECT_NAME, DACYL, MAXNAME, PROBECYL, RDY, directaccess, pranames, probedrive, probeready, readstatus, selectimage, sendcommand
from ._common import opensession
def register(subparsers):
    parser = subparsers.add_parser("hxcda", help="Talk to a Gotek running FlashFloppy through its Direct Access track, the in-band command channel it inherits from HxC.")
    sub = parser.add_subparsers(dest="hxcdacommand", required=True)
    identify = sub.add_parser("identify", help="Say whether the drive is emulated or real. Nothing here goes near the Direct Access track.")
    identify.set_defaults(run=runidentify)
    status = sub.add_parser("status", help="Report the Direct Access status sector: firmware, mounted image index, write protect and card state.")
    status.set_defaults(run=runstatus)
    nop = sub.add_parser("nop", help="Send the do-nothing command. The device counts it and reports whether it parsed, which is the smallest possible check that writing works at all.")
    nop.set_defaults(run=runnop)
    selectcmd = sub.add_parser("select", help="Mount a different disk image.")
    target = selectcmd.add_mutually_exclusive_group(required=True)
    target.add_argument("--name", help="Image to mount, by name. FlashFloppy prefix-matches this against the folder it is currently showing, and a folder name steps into that folder rather than mounting anything.")
    target.add_argument("--index", type=int, help="Image to mount, by slot number. The numbering is FlashFloppy's own filtered and sorted view of that folder, so this is for a number already known; index 0 is the parent folder whenever it is not showing the root.")
    selectcmd.set_defaults(run=runselect)
    for leaf in (identify, status, nop, selectcmd):
        leaf.add_argument("--unit", type=int, default=1, help="trackdisk.device unit. Defaults to 1, where an external Gotek sits; 0 is usually the real internal drive.")
        leaf.add_argument("--force", action="store_true", help=f"Go to cylinder {DACYL} even when the drive looks real. A real drive has nowhere to put its head past about cylinder 80 and grinds against the stop for the rest of the way.")
        leaf.add_argument("--batch", action="store_true", help="Drive the visit from inside the floppyxfer snippet rather than one library call per operation. Worth it for several operations in one visit and not for one, since entering costs a call of its own.")
        leaf.add_argument("--slow-probe", action="store_true", help=f"Decide by stepping instead: {PROBECYL} cylinders in, then count the steps back out to track 0. Moves a real drive's head against its stop and takes a few hundred round trips, but depends on nothing but STEP and TRK0.")
    return parser
def _probe(session, args):
    #The ready test is the default because it is quick and moves nothing: a real drive needs hundreds of milliseconds to spin up before it reports ready, an emulator has no motor and answers at once.
    if not args.slow_probe:
        (emulated, pra) = probeready(session.amiga, args.unit)
        lines = pranames(pra)
        if emulated:
            print(f"unit {args.unit}: emulated. Ready the moment it was selected, with no motor to spin up. Asserted: {lines}.")
        elif pra & RDY:
            #A Gotek with nothing mounted answers at once and still reports the change, so say so rather than calling it a real drive outright.
            print(f"unit {args.unit}: ready at once, but reporting a media change, so this reads as a real drive with a disk just inserted. Asserted: {lines}.")
        else:
            print(f"unit {args.unit}: looks like a real drive. Not ready straight after select, so something has to spin up. Asserted: {lines}.")
        return emulated
    #A real drive's head stops at its innermost cylinder and loses the remaining steps, so it comes home in fewer than it went out. An emulator counts pulses, has no stop, and the two match exactly.
    (emulated, steps) = probedrive(session.amiga, args.unit)
    if emulated:
        print(f"unit {args.unit}: emulated. {PROBECYL} steps in, {steps} back out, so nothing stopped the head.")
    else:
        print(f"unit {args.unit}: looks like a real drive. {PROBECYL} steps in but only {steps} back out, so the head stopped around cylinder {steps}.")
    return emulated
def _report(status):
    if status is None:
        print(f"No Direct Access sector at cylinder {DACYL}: nothing with FlashFloppy or HxC firmware is answering there.")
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
    #Reads a status line, or with --slow-probe steps no further in than PROBECYL, so this is the safe thing to run against a drive whose nature is unknown.
    session = opensession(args, snippets=False)
    try:
        emulated = _probe(session, args)
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0 if emulated else 1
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
def runselect(args):
    for value in (args.name,):
        if value is not None and not 0 < len(value.encode()) <= MAXNAME:
            raise SystemExit(f"A name has to be between 1 and {MAXNAME} bytes.")
    session = _open(args)
    try:
        if args.name is not None:
            (asked, status) = (repr(args.name), selectimage(session, args.unit, CMD_SELECT_NAME, args.name.encode() + b"\x00", batch=args.batch))
        else:
            (asked, status) = (f"slot {args.index}", selectimage(session, args.unit, CMD_SELECT_IMAGE, args.index.to_bytes(2, "little"), batch=args.batch))
        print(f"unit {args.unit}: asked for {asked}, and the device now reports {status['name']!r} at {_mounted(status)}.")
        _confirm(args.name, status)
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
def _open(args):
    #Every direct access subcommand is gated the same way: probe first, and refuse a drive that looks real unless told otherwise.
    session = opensession(args)
    if not _probe(session, args) and not args.force:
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
