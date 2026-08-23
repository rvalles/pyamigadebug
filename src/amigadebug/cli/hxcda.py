from ..hxcda import DACYL, PROBECYL, probedrive, readstatus
from ._common import opensession
def register(subparsers):
    parser = subparsers.add_parser("hxcda", help="Talk to a Gotek running FlashFloppy through its Direct Access track, the in-band command channel it inherits from HxC.")
    sub = parser.add_subparsers(dest="hxcdacommand", required=True)
    identify = sub.add_parser("identify", help="Say whether the drive is emulated or real, without going anywhere near the Direct Access track.")
    identify.set_defaults(run=runidentify)
    status = sub.add_parser("status", help="Report the Direct Access status sector: firmware, mounted image index, write protect and card state.")
    status.add_argument("--force", action="store_true", help=f"Read cylinder {DACYL} even when the drive looks real. A real drive has nowhere to put its head past about cylinder 80 and grinds against the stop for the rest of the way.")
    status.set_defaults(run=runstatus)
    for leaf in (identify, status):
        leaf.add_argument("--unit", type=int, default=1, help="trackdisk.device unit. Defaults to 1, where an external Gotek sits; 0 is usually the real internal drive.")
    return parser
def _probe(session, unit):
    #A real drive's head stops at its innermost cylinder and loses the remaining steps, so it comes home in fewer than it went out. An emulator counts pulses, has no stop, and the two match exactly.
    (emulated, steps) = probedrive(session.amiga, unit)
    if emulated:
        print(f"unit {unit}: emulated. {PROBECYL} steps in, {steps} back out, so nothing stopped the head.")
    else:
        print(f"unit {unit}: looks like a real drive. {PROBECYL} steps in but only {steps} back out, so the head stopped around cylinder {steps}.")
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
    print(f"counters:      {status['commands']} commands, {status['reads']} reads, {status['writes']} writes")
    print(f"lba base:      {status['lbabase']:#x}, {status['sectors']} sectors mapped")
    return 0
def runidentify(args):
    #Peeks and step pulses only, and never past PROBECYL, so this is the safe thing to run against a drive whose nature is unknown.
    session = opensession(args, snippets=False)
    try:
        emulated = _probe(session, args.unit)
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0 if emulated else 1
def runstatus(args):
    session = opensession(args)
    try:
        if not _probe(session, args.unit) and not args.force:
            raise SystemExit(f"Refusing to step it to cylinder {DACYL}. Pass --force if you know better.")
        code = _report(readstatus(session, args.unit))
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return code
