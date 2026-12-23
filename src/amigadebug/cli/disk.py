import os, re, sys, time
from ._common import left, opensession
from ..debugger import DebuggerCallError, DebuggerLinkError
from ..hdunit import NAMED, Disk, disks, readimage, released, stalenodes, writeimage
from ..nbdserver import NBDServer
from ..rdb import ENVEC, GAYLEMAXTRANSFER, LOCATIONLIMIT, dostypename, handlerversion, parsedostype, signed, size
#A partition's place is resize's to change, never a vector value's.
PLACING = ("SizeBlock", "Surfaces", "BlocksPerTrack", "LowCyl", "HighCyl")
def diskoptions(sub):
    sub.add_argument("--device", default="scsi.device", help="The exec device the disk is on, or with --gayle the one DOS's mounts of it go through. Defaults to scsi.device.")
    sub.add_argument("--unit", type=int, default=0, help="Its unit. Defaults to 0.")
    sub.add_argument("--route", choices=("device", "scsi"), default="device", help="device: the driver's own CMD_READ and CMD_WRITE, with TD64 or NSD past 4 GB where it has either; scsi: READ(10) and WRITE(10) through HD_SCSICMD, which reach past 4 GB without them. Defaults to device.")
    sub.add_argument("--mode64", choices=("td64", "nsd", "none"), help="With the device route on a disk past 4 GB: the 64-bit commands to use, instead of asking the driver; none keeps to the first 4 GB.")
    sub.add_argument("--gayle", action="store_true", help="Drive Gayle's IDE port (an A600's, an A1200's, a TF534's) with our own code instead of --device. While dos.library runs, DOS's devices through --device, on either unit, are inhibited first and stay so until the command ends, the boot volume among them.")
    sub.add_argument("--verify-reads", action="store_true", help="Read every chunk a second time and compare the two on the Amiga, which catches a transfer that ends clean with the data wrong; it costs a second disk read and a compare a chunk. Writes are always read back.")
    sub.add_argument("--no-probe", action="store_true", help="Ask the driver for the disk's size alone, for one that might not survive more: no NSD query, TD64 test, MODE SENSE or INQUIRY, and READ CAPACITY only where TD_GETGEOMETRY gives no size, as on Commodore's scsi.device. What they would tell goes unknown: show leaves out the commands, reach and identity; past 4 GB the device route needs --mode64 to name the 64-bit commands; a MaxTransfer too large for Gayle only warns; create needs --heads and --sectors; restore cannot tell the backup's disk from another. The device route only.")
    return sub
def register(subparsers):
    parser = subparsers.add_parser("disk", help="Hard disks on the Amiga: the ones AmigaOS knows, one disk with its partition table, a partition or the whole disk served over NBD.")
    commands = parser.add_subparsers(dest="diskcommand", required=True)
    commands.add_parser("list", help="List the partitions AmigaOS knows of, by exec device and unit, from memory alone: expansion's boot nodes, and DOS's devices and volumes where dos.library runs. No command reaches a drive, so a disk no partition of which is known does not appear.").set_defaults(run=runlist)
    diskoptions(commands.add_parser("show", help="Show one disk: its driver and the commands it answers (TD64, NSD, HD_SCSICMD), how far each way reaches, what the disk says of itself, its RDB with its partitions and handlers, the free space, and AmigaOS's view of it, with partitions whose boot node or DOS device the table no longer matches marked STALE.")).set_defaults(run=runshow)
    sub = diskoptions(commands.add_parser("serve", help="Serve one partition, or the whole disk, over NBD until Ctrl-C, read-only unless --write; DOS's mounts on it stay inhibited meanwhile."))
    which = sub.add_mutually_exclusive_group(required=True)
    which.add_argument("--partition", metavar="NAME", help="The partition to serve, by its name in the RDB, e.g. DH1.")
    which.add_argument("--whole", action="store_true", help="Serve the whole disk, RDB and all.")
    sub.add_argument("--write", action="store_true", help="Let the client write. Without it the export is read-only and a client's writes are refused.")
    sub.add_argument("--bind", default="127.0.0.1", help="The address to listen on. Defaults to 127.0.0.1, this machine alone.")
    sub.add_argument("--port", type=int, default=10809, help="The TCP port. Defaults to 10809, NBD's own.")
    sub.set_defaults(run=runserve)
    sub = editoptions(diskoptions(commands.add_parser("create", help="Make a new RDB, with no partition in it, on a disk without one, or with --replace over the one it has.")))
    sub.add_argument("--heads", type=int, help="Heads of its cylinders. With --sectors, defaults to the drive's own, as IDENTIFY or MODE SENSE give them.")
    sub.add_argument("--sectors", type=int, help="Sectors a track.")
    sub.add_argument("--reserved", type=int, metavar="CYLINDERS", help="Cylinders kept for the table and its handlers. Defaults to the fewest whole ones that reach 2 MiB.")
    sub.add_argument("--replace", action="store_true", help="Make it over the RDB the disk has: its partitions and handlers go from the table, their blocks staying as they lie.")
    sub.set_defaults(run=runcreate)
    sub = partoptions(editoptions(diskoptions(commands.add_parser("add", help="Add a partition, in the first free stretch that holds SIZE, or the largest without it, or exactly at --cylinders. Nothing inside it is written: formatting is disk format's."))))
    sub.add_argument("name", metavar="NAME", help="Its name, as DOS will mount it, e.g. DH1.")
    sub.add_argument("size", metavar="SIZE", nargs="?", help="Bytes, with K, M, G or T in 1024s, rounded down to whole cylinders.")
    sub.add_argument("--cylinders", metavar="LO-HI", help="Its first and last cylinder, of the RDSK's, instead of SIZE.")
    sub.add_argument("--dostype", default="DOS\\3", help="Its DosType: DOS\\3, DOS3, 0x444F5303, or four characters. Defaults to DOS\\3, the fast filesystem with international names.")
    sub.add_argument("--bootable", action="store_true", help="Let it boot.")
    sub.add_argument("--no-mount", action="store_true", help="Set NOMOUNT: no boot node is made for it at boot.")
    sub.set_defaults(run=runadd)
    sub = editoptions(diskoptions(commands.add_parser("resize", help="Change a partition's place in the table, keeping its start with SIZE or exactly with --cylinders. Only the table changes: what is inside it is not moved, resized or cleared.")))
    sub.add_argument("name", metavar="NAME", help="The partition, by its name in the RDB.")
    sub.add_argument("size", metavar="SIZE", nargs="?", help="Its new size, in bytes with K, M, G or T in 1024s, rounded down to whole cylinders of its own.")
    sub.add_argument("--cylinders", metavar="LO-HI", help="Its new first and last cylinder, of its own, instead of SIZE.")
    sub.set_defaults(run=runresize)
    sub = editoptions(diskoptions(commands.add_parser("remove", help="Take a partition out of the table, clearing its PART block once the table no longer leads to it. Its own blocks stay as they lie; nothing inside it is cleared.")))
    sub.add_argument("name", metavar="NAME", help="The partition, by its name in the RDB.")
    sub.set_defaults(run=runremove)
    sub = partoptions(editoptions(diskoptions(commands.add_parser("set", help="Change a partition's name, DosType, flags or vector values; its place is resize's."))))
    sub.add_argument("name", metavar="NAME", help="The partition, by its name in the RDB.")
    sub.add_argument("--name", dest="newname", metavar="NEW", help="Rename it.")
    sub.add_argument("--dostype", help="Its DosType: DOS\\3, DOS3, 0x444F5303, or four characters.")
    sub.add_argument("--bootable", dest="bootable", action="store_true", default=None, help="Let it boot.")
    sub.add_argument("--no-bootable", dest="bootable", action="store_false", help="Stop it booting.")
    sub.add_argument("--mount", dest="mount", action="store_true", default=None, help="Clear NOMOUNT, so a boot node is made for it at boot.")
    sub.add_argument("--no-mount", dest="mount", action="store_false", help="Set NOMOUNT.")
    sub.set_defaults(run=runset)
    sub = diskoptions(commands.add_parser("backup", help="Save the RDB's blocks, 0 to the highest the table uses, into a file with a sidecar beside it naming the disk and the file's SHA-256, as every table write does before it writes."))
    sub.add_argument("destination", metavar="DESTINATION", nargs="?", help="The file. Defaults to rdb-DEVICE-UNIT-TIME.img in the current directory; an existing file is never overwritten.")
    sub.set_defaults(run=runbackup)
    sub = diskoptions(commands.add_parser("restore", help="Write a backup back: the blocks the disk holds differently, previewed unless --yes, after a backup of what it holds now. Refused unless --force when the sidecar is missing, its SHA-256 or its disk is not this one's, or the table in it has problems."))
    sub.add_argument("source", metavar="SOURCE", help="The backup, with its sidecar beside it.")
    sub.add_argument("--yes", action="store_true", help="Write it. Without it, the backup's table and the blocks that would change are shown and nothing is written.")
    sub.add_argument("--force", action="store_true", help="Restore it whatever the checks found, each said aloud.")
    sub.add_argument("--backup", metavar="DESTINATION", help="Where the RDB's blocks as the disk holds them go before the restore. Defaults to rdb-DEVICE-UNIT-TIME.img in the current directory, with its sidecar beside it; an existing file is never overwritten.")
    sub.set_defaults(run=runrestore)
    sub = blockoptions(diskoptions(commands.add_parser("read", help="Read a partition, the whole disk or a block range of either into a file, resumable after GNU ddrescue: DESTINATION.json keeps a map of what has been read and what would not, so the same command again goes on from it. A chunk that fails is passed and split block by block later, a block that still fails retried with --retries, then left zeros and listed. DOS's mounts on the disk stay inhibited meanwhile.")))
    sub.add_argument("destination", metavar="DESTINATION", help="The image file; its sidecar is DESTINATION.json.")
    sub.add_argument("--count", type=int, help="Blocks to read. Defaults to the rest of the partition or disk from --first.")
    sub.set_defaults(run=runread)
    sub = blockoptions(diskoptions(commands.add_parser("write", help="Write a file onto a partition, the whole disk or from a block of either, every chunk read back, previewed unless --yes; resumable, SOURCE.write.json keeping how far it got. A chunk that will not write or read back after --retries stops it there. DOS's mounts on the disk stay inhibited meanwhile. Chunks cross the line packed, as LZ4 or DEFLATE by whichever proves faster; with $AMIGADEBUG_SALVADOR naming salvador's shared library, as ZX0 too.")))
    sub.add_argument("source", metavar="SOURCE", help="The image file, whole blocks of it.")
    sub.add_argument("--yes", action="store_true", help="Write it. Without it, where it would go is shown and nothing is written.")
    sub.add_argument("--force", action="store_true", help="With --whole, write over the RDB's own blocks all the same; restore is the way to put a table back.")
    sub.set_defaults(run=runwrite)
    sub = diskoptions(commands.add_parser("format", help="Make an empty volume on a partition, previewed unless --yes. From 2.0 on its own handler does it, through dos.library's Format(), so it needs DOS's device for it, which a partition new in the table has only after a reboot; on 1.3 the NDOS placeholder FFS 34.85 needs to start is written into its first block, and 1.3's own Format then makes the volume."))
    sub.add_argument("name", metavar="NAME", help="The partition, by its name in the RDB.")
    sub.add_argument("volume", metavar="VOLUME", nargs="?", help="The new volume's name, needed from 2.0 on.")
    sub.add_argument("--dostype", help="The DosType to format it as. Defaults to the partition's.")
    sub.add_argument("--yes", action="store_true", help="Format it. Without it, what would be formatted is shown and nothing is written.")
    sub.add_argument("--force", action="store_true", help="Format a partition even where its handler or driver is not known safe for its size or place, which is refused otherwise: Commodore's FFS over 2 GB or past 4 GB, and past 4 GB an FFS before 45 or a driver with neither TD64 nor NSD, whose writes there land 4 GB lower.")
    sub.set_defaults(run=runformat)
    handlers = commands.add_parser("handler", help="The filesystem handlers in the RDB, which a ROM loads at boot for the partitions of their DosTypes.").add_subparsers(dest="handlercommand", required=True)
    diskoptions(handlers.add_parser("list", help="List the RDB's handlers: DosType, version, name, size, and the FSHD values a ROM starts them with.")).set_defaults(run=runhandlerlist)
    sub = editoptions(diskoptions(handlers.add_parser("add", help="Add a handler to the RDB from a hunk file such as L:FastFileSystem, previewed unless --yes.")))
    sub.add_argument("source", metavar="SOURCE", help="The handler's hunk file.")
    sub.add_argument("--dostype", required=True, help="The DosType it serves: DOS\\3, DOS3, 0x444F5303, or four characters.")
    sub.add_argument("--version", metavar="V.R", help="Its version. Defaults to its $VER: string's.")
    sub.set_defaults(run=runhandleradd)
    sub = editoptions(diskoptions(handlers.add_parser("remove", help="Take a handler out of the RDB, previewed unless --yes, clearing its FSHD block and the LSEG blocks no other list holds once the table no longer leads to them.")))
    sub.add_argument("dostype", metavar="DOSTYPE", help="The DosType it serves.")
    sub.add_argument("--version", metavar="V.R", help="Which, where more than one serves the DosType.")
    sub.set_defaults(run=runhandlerremove)
    sub = diskoptions(handlers.add_parser("get", help="Save a handler from the RDB into a hunk file on the host."))
    sub.add_argument("dostype", metavar="DOSTYPE", help="The DosType it serves.")
    sub.add_argument("destination", metavar="DESTINATION", help="The file; an existing one is never overwritten.")
    sub.add_argument("--version", metavar="V.R", help="Which, where more than one serves the DosType.")
    sub.set_defaults(run=runhandlerget)
    return parser
def blockoptions(sub):
    which = sub.add_mutually_exclusive_group(required=True)
    which.add_argument("--partition", metavar="NAME", help="The partition, by its name in the RDB.")
    which.add_argument("--whole", action="store_true", help="The whole disk, RDB and all.")
    sub.add_argument("--first", type=int, default=0, help="The block to start at, counted within the partition, or the disk with --whole. Defaults to 0.")
    sub.add_argument("--retries", type=int, default=0, help="Times to try a block again that would not move. Defaults to 0, as GNU ddrescue's.")
    sub.add_argument("--checkpoint", type=int, default=30, metavar="SECONDS", help="How often the state is written beside the file. Defaults to 30.")
    return sub
def editoptions(sub):
    sub.add_argument("--yes", action="store_true", help="Write it. Without it the change is only previewed: the table as it would stand, and the blocks that would be written.")
    sub.add_argument("--force", action="store_true", help="Write a table with problems in it all the same, each said aloud. It never writes over a partition DOS has mounted.")
    sub.add_argument("--backup", metavar="DESTINATION", help="Where the RDB's blocks go before the write. Defaults to rdb-DEVICE-UNIT-TIME.img in the current directory, with its sidecar beside it; an existing file is never overwritten.")
    return sub
def partoptions(sub):
    sub.add_argument("--bootpri", type=int, help="Its boot priority.")
    sub.add_argument("--buffers", type=int, help="Its NumBuffers.")
    sub.add_argument("--maxtransfer", type=lambda text: int(text, 0), help=f"Its MaxTransfer, the most bytes its filesystem asks for at once. New partitions take {GAYLEMAXTRANSFER:#x}, which Gayle's IDE needs.")
    sub.add_argument("--mask", type=lambda text: int(text, 0), help="Its Mask, the memory its buffers may lie in. New partitions take the table's first partition's, else 0x7FFFFFFE.")
    sub.add_argument("--bufmemtype", type=lambda text: int(text, 0), help="Its BufMemType. New partitions take the table's first partition's, else 1.")
    sub.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="Any other environment vector value by its NDK name, e.g. Interleave=0; repeatable. Its place is resize's.")
    return sub
def opendisk(session, args, statefile=None):
    if args.no_probe and args.route == "scsi":
        raise ValueError("--no-probe keeps HD_SCSICMD from the driver, and the scsi route reads by it")
    return Disk(session, device=args.device, unit=args.unit, gayle=args.gayle, route=args.route, mode64=args.mode64, verifyreads=args.verify_reads, probe=not args.no_probe, statefile=statefile)
def describepart(part, blocksize):
    words = [dostypename(part["dostype"]) if part["dostype"] is not None else "no DosType", size((part["end"] - part["first"]) // blocksize, blocksize), f"bytes {part['first']:#x} to {part['end']:#x}"]
    if part["boot"]:
        words.append(f"boot node priority {part['bootpri']}")
    if part["dos"]:
        words.append(f"in DOS's list as {part['name']}:" + ("" if part["port"] else ", its handler not started"))
    if part["volume"]:
        words.append(f"volume {part['volume']}")
    if part.get("held"):
        words.append("inhibited by this command")
    elif part["inhibited"]:
        words.append("INHIBITED: its handler answers BUSY, an Inhibit nobody lifted")
    return f"{part['name']}: " + ", ".join(words)
def runlist(args):
    session = opensession(args)
    try:
        found = disks(session)
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    #Floppies are the floppy verb's.
    found = {key: disk for (key, disk) in found.items() if key[0] != "trackdisk.device"}
    for ((device, unit), disk) in sorted(found.items(), key=lambda item: (item[0][0].lower(), item[0][1])):
        print(f"{device}{' ' + disk['version'] if disk['version'] else ''} unit {unit}:")
        for part in disk["partitions"]:
            print("  " + describepart(part, 512))
    if not found:
        print("AmigaOS knows of no partition on any disk.")
    print("A disk with no partition known is not listed; disk show --device NAME --unit N asks it, and --gayle reaches Gayle's IDE port directly.")
    print(left(session), file=sys.stderr)
    return 0
def commandlines(disk, commands):
    if disk.gayle:
        ways = ["CHS"] + ["LBA28"] * bool(commands["lba28"]) + ["LBA48"] * bool(commands["lba48"])
        return [f"commands: our own IDE code, by {', '.join(ways)}, as IDENTIFY says the drive takes them"]
    nsd = commands["nsd"]
    if nsd is None:
        nsdtext = "NSD: no"
    else:
        named = [NAMED[command] for command in nsd if command in NAMED]
        nsdtext = f"NSD: yes, listing {', '.join(named) or 'none of the 64-bit or SCSI commands'}" + (f" and {len(nsd) - len(named)} others" if len(nsd) > len(named) else "")
    td64 = {True: "TD64: yes", False: "TD64: no", None: f"TD64: not asked, --mode64 {disk.mode64} given"}[commands["td64"]]
    scsi = [what for (what, answer) in (("INQUIRY", commands["inquiry"]), ("READ CAPACITY", commands["capacity"])) if answer]
    scsitext = f"HD_SCSICMD: answers {' and '.join(scsi)}" + (f", READ CAPACITY {commands['capacity'][1]} blocks of {commands['capacity'][0]} bytes" if commands["capacity"] else "") if scsi else "HD_SCSICMD: no answer to INQUIRY or READ CAPACITY"
    return [f"commands: {nsdtext}; {td64}; {scsitext}"]
def reachlines(disk, commands):
    (bd, reach) = (disk.bd, disk.reach(commands))
    whole = bd.blocks * bd.blocksize
    head = f"reach, of the disk's {size(bd.blocks, bd.blocksize)}" + ("" if bd.backend.fullsize else " as far as the driver says it reaches")
    way = "gayle" if disk.gayle else disk.route
    out = []
    for (name, end) in reach.items():
        label = {"gayle": "our Gayle code", "device": "device route", "scsi": "scsi route"}[name] + (", this one" if name == way else "")
        out.append(f"{label}: {'all of it' if end >= whole else f'the first {size(end // bd.blocksize, bd.blocksize)}'}")
    further = [name for (name, end) in reach.items() if name != way and end > reach[way]]
    return [f"{head}: {'; '.join(out)}" + (f"; --route {further[0]} reaches further" if further else "")]
def identitylines(disk, commands):
    found = disk.identity(commands)
    if disk.gayle:
        sizes = [f"LBA28 {found['lba28']} blocks" if found["lba28"] is not None else None, f"LBA48 {found['lba48']} blocks" if found["lba48"] is not None else None]
        return [f"identity: {found['model']!r}, serial {found['serial']!r}, firmware {found['firmware']!r}, CHS {' x '.join(str(n) for n in found['chs'])}" + "".join(f", {text}" for text in sizes if text)]
    words = [{"ide": "IDE", "scsi": "SCSI"}.get(found["interface"], "IDE or SCSI not told")]
    if found["chs"]:
        words.append(f"CHS {' x '.join(str(n) for n in found['chs'])} by MODE SENSE")
    if found["inquiry"]:
        words.append(f"INQUIRY {found['inquiry'][0]!r} {found['inquiry'][1]!r} revision {found['inquiry'][2]!r}")
    return [f"identity: {', '.join(words)}"]
def runshow(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            if args.no_probe and not disk.gayle:
                print("commands, reach and identity: not asked, --no-probe given")
            else:
                commands = disk.commands()
                for line in commandlines(disk, commands) + reachlines(disk, commands) + identitylines(disk, commands):
                    print(line)
            table = disk.rdb()
            nodes = disk.nodes()
            for line in table.lines():
                print(line)
            for (key, line) in disk.dangers(table, nodes) if table.rdsk else []:
                print(f"DANGER: partition {line}")
            if table.rdsk:
                gaps = table.free()
                cylinder = table.rdsk.cylblocks
                print("free: " + (", ".join(f"cylinders {low} to {high} ({size((high - low + 1) * cylinder, table.blocksize)})" for (low, high) in gaps) if gaps else "none"))
            print("AmigaOS:" + ("" if nodes else f" no boot node or DOS device names {args.device} unit {args.unit}"))
            for part in nodes:
                print("  " + describepart(part, disk.bd.blocksize))
            for line in stalenodes(nodes, table, disk.bd.blocksize) if table.rdsk else []:
                print(f"STALE: {line}")
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def nblocks(count):
    return f"{count} block" if count == 1 else f"{count} blocks"
def parsesize(text):
    found = re.fullmatch(r"(\d+(?:\.\d+)?)([KMGT]?)i?B?", text.strip(), re.I)
    if not found:
        raise ValueError(f"{text!r} is no size: give bytes, or a number with K, M, G or T")
    return int(float(found.group(1)) * (1 << 10 * " KMGT".index(found.group(2).upper() or " ")))
def parsecylinders(text):
    found = re.fullmatch(r"(\d+)-(\d+)", text.strip())
    if not found or int(found.group(1)) > int(found.group(2)):
        raise ValueError(f"{text!r} is no LO-HI cylinder range")
    return (int(found.group(1)), int(found.group(2)))
def envvalues(args):
    #The vector values the options give, by their NDK names.
    values = {key: value for (key, value) in (("BootPri", args.bootpri), ("NumBuffers", args.buffers), ("MaxTransfer", args.maxtransfer), ("Mask", args.mask), ("BufMemType", args.bufmemtype)) if value is not None}
    for pair in args.env:
        (key, _, value) = pair.partition("=")
        if key not in ENVEC or key in ("TableSize",) + PLACING:
            raise ValueError(f"--env {pair}: {key!r} is not a vector value set this way" + ("; a partition's place is resize's" if key in PLACING else ""))
        values[key] = int(value, 0)
    return values
def findpart(table, name):
    found = [part for part in table.partitions if part.name.lower() == name.lower()]
    if not found:
        raise ValueError(f"the RDB has no partition {name}: it has {', '.join(part.name for part in table.partitions) or 'none'}")
    return found[0]
def fixes(problems):
    #What would put a refusal right, where there is a way the tool itself has.
    out = []
    for problem in problems:
        if (found := re.match(r"partition (\S+): MaxTransfer", problem)):
            out.append(f"fix it with: amigadebug disk set {found.group(1)} --maxtransfer {GAYLEMAXTRANSFER:#x} --yes")
    return out
def runedit(args, edit):
    #One edit of the table: made on the model and shown with the blocks it would write; written with --yes after a backup, refused for a problem unless --force; then what AmigaOS still holds of the old table.
    session = opensession(args)
    status = 0
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            table = disk.rdb()
            nodes = disk.nodes()
            before = {key for (key, line) in disk.dangers(table, nodes)}
            for line in edit(disk, table):
                print(line)
            plan = table.planned()
            print("blocks to write:" + ("" if plan else " none, the disk holds the table as it would stand"))
            for line in plan:
                print(f"  {line}")
            dangers = disk.dangers(table, nodes)
            print("the table as it would stand:")
            for line in table.lines() + [f"DANGER{'' if key in before else ', made by this edit'}: partition {line}" for (key, line) in dangers]:
                print(f"  {line}")
            made = [f"a DANGER this edit makes: partition {line}" for (key, line) in dangers if key not in before]
            problems = table.faults + table.check()[0] + made
            if not args.yes:
                print("nothing written: --yes writes it" + (", and its problems refuse it unless --force" if problems else ""))
                for line in fixes(problems):
                    print(line)
                status = 1 if problems and not args.force else 0
            elif plan:
                if problems and not args.force:
                    raise ValueError("not written, as the table would have problems: " + "; ".join(problems) + "".join(f"; {line}" for line in fixes(problems)) + "; --force writes it all the same")
                for problem in made:
                    print(f"WARNING: forced, the table is written with this in it: {problem}.", file=sys.stderr)
                (backup, written) = disk.commit(table, force=args.force, backup=args.backup, command=" ".join(sys.argv))
                print(f"backup: {backup}, and its sidecar {backup}.json")
                print(f"written: blocks {', '.join(str(block) for block in written)}")
                for line in disk.rebootnote(table):
                    print(line)
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return status
def runcreate(args):
    def edit(disk, table):
        r = table.create(heads=args.heads, sectors=args.sectors, reserved=args.reserved, replace=args.replace)
        lines = [f"a new RDB: {r.cylinders} cylinders of {r.heads} x {r.sectors} blocks, cylinders 0 to {r.locylinder - 1} kept for the table, {r.locylinder} to {r.hicylinder} for partitions"]
        if not disk.bd.backend.fullsize:
            lines.append("WARNING: the disk's size here is only what the driver reaches (Commodore's IDE scsi.device gives the CHS size), so the table may stop short of the disk's end: --gayle reads the drive's own size, LBA48 over LBA28 over CHS")
        return lines
    return runedit(args, edit)
def runadd(args):
    def edit(disk, table):
        if not table.rdsk:
            raise ValueError("the disk has no RDB: disk create makes one")
        if args.size and args.cylinders:
            raise ValueError("SIZE or --cylinders, not both")
        (first, count) = table.allot(parsesize(args.size) if args.size else None, parsecylinders(args.cylinders) if args.cylinders else None)
        dostype = parsedostype(args.dostype)
        source = table.partitions[0] if table.partitions else None
        env = {key: source.env[key] for key in ("Mask", "BufMemType") if source and key in source.env}
        env.update(envvalues(args))
        part = table.addpartition(args.name, first, count, dostype, bootable=args.bootable, **env)
        part.nomount = args.no_mount
        cylinder = table.rdsk.cylblocks
        lines = [f"partition {part.name}: cylinders {first // cylinder} to {(first + count) // cylinder - 1}, blocks {first} to {first + count - 1} ({size(count, table.blocksize)}), {dostypename(dostype)}" + (f", Mask and BufMemType as {source.name}'s" if source else "")]
        if disk.execlib.version < 36:
            if dostype != 0x444f5300 and not any(fs.dostype == dostype for fs in table.filesystems):
                lines.append(f"WARNING: no handler in the table serves {dostypename(dostype)}, and Kickstart {disk.execlib.version} has none but the old filesystem's of its own")
            lines.append(f"NOTE: run disk format {part.name} before rebooting: FFS 34.85 aborts on a partition whose first long is 0, and leaves its port freed in exec's list")
        return lines
    return runedit(args, edit)
def runresize(args):
    def edit(disk, table):
        part = findpart(table, args.name)
        if bool(args.size) == bool(args.cylinders):
            raise ValueError("SIZE or --cylinders, one of them")
        env = part.env
        cylinder = env["Surfaces"] * env["BlocksPerTrack"] * env["SizeBlock"] * 4 // table.blocksize
        was = (part.first, part.count)
        if args.cylinders:
            (low, high) = parsecylinders(args.cylinders)
            (first, count) = (low * cylinder, (high - low + 1) * cylinder)
        else:
            (first, count) = (part.first, parsesize(args.size) // (cylinder * table.blocksize) * cylinder)
        table.movepartition(part, first, count)
        return [f"partition {part.name}: from blocks {was[0]} to {was[0] + was[1] - 1} ({size(was[1], table.blocksize)}) to blocks {first} to {first + count - 1} ({size(count, table.blocksize)})", "NOTE: only the table changes: what is inside the partition is not moved, resized or cleared"]
    return runedit(args, edit)
def runremove(args):
    def edit(disk, table):
        part = findpart(table, args.name)
        table.removepartition(part)
        return [f"partition {part.name} out of the table, blocks {part.first} to {part.first + part.count - 1}", "NOTE: its PART block is cleared after the table is written; its own blocks stay as they lie, nothing inside it cleared"]
    return runedit(args, edit)
def runset(args):
    def edit(disk, table):
        part = findpart(table, args.name)
        said = []
        if args.newname:
            if any(other.name.lower() == args.newname.lower() for other in table.partitions if other is not part) or ":" in args.newname or "/" in args.newname:
                raise ValueError(f"the name {args.newname!r} is taken, or holds a : or a /")
            (said, part.name) = (said + [f"renamed {part.name} to {args.newname}"], args.newname)
        if args.dostype:
            part.setenv("DosType", parsedostype(args.dostype))
            said.append(f"DosType {dostypename(part.env['DosType'])}")
        if args.bootable is not None:
            (part.bootable, said) = (args.bootable, said + ["bootable" if args.bootable else "not bootable"])
        if args.mount is not None:
            (part.nomount, said) = (not args.mount, said + ["mounted at boot" if args.mount else "NOMOUNT"])
        for (key, value) in envvalues(args).items():
            part.setenv(key, value)
            said.append(f"{key} {value:#x}" if key in ("MaxTransfer", "Mask") else f"{key} {value}")
        if not said:
            raise ValueError("nothing to set: give --name, --dostype, a flag or a vector value")
        return [f"partition {part.name}: {', '.join(said)}"]
    return runedit(args, edit)
def runbackup(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            path = disk.backup(args.destination, command=" ".join(sys.argv))
            print(f"backup: {path}, and its sidecar {path}.json")
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runrestore(args):
    session = opensession(args)
    status = 0
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            nodes = disk.nodes()
            before = {key for (key, line) in disk.dangers(disk.rdb(), nodes)}
            (old, plan, refusals) = disk.restoreplan(args.source)
            dangers = disk.dangers(old, nodes)
            made = [f"a DANGER this restore makes: partition {line}" for (key, line) in dangers if key not in before]
            print(f"the table in {args.source}:")
            for line in old.lines() + [f"DANGER{'' if key in before else ', made by this restore'}: partition {line}" for (key, line) in dangers]:
                print(f"  {line}")
            (writes, clears) = ([block for (block, data) in plan if any(data)], [block for (block, data) in plan if not any(data)])
            print(f"blocks the disk holds otherwise: {', '.join(map(str, writes)) or 'none'}" + (f"; then cleared, nothing leading to them: {', '.join(map(str, clears))}" if clears else ""))
            for refusal in refusals + made:
                print(f"REFUSES IT: {refusal}")
            if not args.yes:
                print("nothing written: --yes writes it" + (", and what refuses it unless --force" if refusals or made else ""))
                status = 1 if (refusals or made) and not args.force else 0
            elif plan:
                if made and not args.force:
                    raise ValueError("not restored: " + "; ".join(made) + "; --force restores it all the same")
                for problem in made:
                    print(f"WARNING: forced, restored all the same: {problem}.", file=sys.stderr)
                (saved, written) = disk.restore(args.source, force=args.force, backup=args.backup, command=" ".join(sys.argv))
                print(f"backup of what the disk held: {saved}, and its sidecar {saved}.json")
                print(f"written: blocks {', '.join(str(block) for block in written)}")
                for line in disk.rebootnote(old):
                    print(line)
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return status
def runread(args):
    session = opensession(args)
    status = 0
    sidecar = args.destination + ".json"
    try:
        with opendisk(session, args, sidecar) as disk:
            print(disk.describe())
            (name, start, total) = disk.span(args.partition, args.whole)
            count = total - args.first if args.count is None else args.count
            if args.first < 0 or count <= 0 or args.first + count > total:
                raise ValueError(f"blocks {args.first} to {args.first + count - 1} are not within {name}'s {total}")
            export = disk.export(partition=args.partition, whole=args.whole, end=(args.first + count) * disk.bd.blocksize)
            began = time.time()
            def progress(blocks):
                counts = blocks.counts()
                print(f"read: {counts['+']} of {nblocks(count)} done, {counts['*'] + counts['/']} to try again, {counts['-']} bad, {time.time() - began:.0f}s", file=sys.stderr)
            try:
                print(f"reading {name}'s blocks {args.first} to {args.first + count - 1} ({size(count, disk.bd.blocksize)}) into {args.destination}" + (f"; DOS's {', '.join(n + ':' for n in export.inhibited)} inhibited until it ends" if export.inhibited else ""))
                blocks = readimage(disk, export, args.destination, args.first, count, disk.about(" ".join(sys.argv)), retries=args.retries, checkpoint=args.checkpoint, progress=progress)
            finally:
                export.close()
                if os.path.exists(sidecar):
                    released(sidecar, disk.stuck)
            counts = blocks.counts()
            print(f"read: {counts['+']} of {nblocks(count)}" + (f", {counts['-']} bad, left zeros in the image: " + ", ".join(f"{first + args.first}" + (f" to {first + args.first + length - 1}" if length > 1 else "") for (first, length) in blocks.of("-")) if counts["-"] else ""))
            status = 1 if counts["-"] else 0
    except KeyboardInterrupt:
        print(f"interrupted: {sidecar} holds where it stopped, and the same command goes on from there")
        status = 130
    except DebuggerLinkError:
        print(f"the link died mid-read: {sidecar} holds where it stopped and names the Inhibits it held; the same command goes on and lifts them, with --rejoin in place of --wake where a woken session held the Amiga", file=sys.stderr)
        raise
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return status
def runwrite(args):
    session = opensession(args)
    statefile = args.source + ".write.json"
    try:
        with opendisk(session, args, statefile) as disk:
            print(disk.describe())
            (name, start, total) = disk.span(args.partition, args.whole)
            bs = disk.bd.blocksize
            length = os.path.getsize(args.source)
            if length % bs or not length:
                raise ValueError(f"{args.source} is {length} bytes, not whole blocks of {bs}")
            count = length // bs
            if args.first < 0 or args.first + count > total:
                raise ValueError(f"{count} blocks from {args.first} run past {name}'s {total}")
            table = disk.rdb()
            ours = table.rdsk.rdbblockshi if table.rdsk else LOCATIONLIMIT - 1
            if args.whole and args.first <= ours and not args.force:
                raise ValueError(f"blocks {args.first} to {args.first + count - 1} would go over the RDB's own, 0 to {ours}: restore is the way to put a table back, --force writes them all the same")
            if not args.yes:
                (low, high) = (start * bs, (start + total) * bs)
                mounted = [part["name"] + ":" for part in disk.nodes() if part["dos"] and (args.whole or args.gayle or (part["first"] < high and low < part["end"]))]
                print(f"would write {nblocks(count)} ({size(count, bs)}) of {args.source} onto {name}'s blocks {args.first} to {args.first + count - 1}, every chunk read back" + (f"; DOS's {', '.join(mounted)} inhibited meanwhile" if mounted else ""))
                if os.path.exists(statefile):
                    print(f"{statefile} is there: if it is of this write, it goes on after what it says was written")
                print("nothing written: --yes writes it")
                return 0
            export = disk.export(partition=args.partition, whole=args.whole, end=(args.first + count) * bs)
            began = time.time()
            try:
                done = writeimage(disk, export, args.source, args.first, disk.about(" ".join(sys.argv)), retries=args.retries, checkpoint=args.checkpoint, progress=lambda done, count: print(f"written: {done} of {nblocks(count)}, {time.time() - began:.0f}s", file=sys.stderr))
            finally:
                export.close()
                if os.path.exists(statefile):
                    released(statefile, disk.stuck)
            print(f"written: {nblocks(done)} onto {name} from block {args.first}, every chunk read back")
    except KeyboardInterrupt:
        print(f"interrupted: {statefile} holds how far it got, and the same command goes on from there")
        return 130
    except DebuggerLinkError:
        print(f"the link died mid-write: {statefile} holds how far it got and names the Inhibits it held; the same command goes on and lifts them, with --rejoin in place of --wake where a woken session held the Amiga", file=sys.stderr)
        raise
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def parseversion(text):
    found = re.fullmatch(r"(\d+)\.(\d+)", text.strip())
    if not found:
        raise ValueError(f"{text!r} is no version: give it as 47.4")
    return int(found.group(1)) << 16 | int(found.group(2))
def findhandler(table, text, version):
    dostype = parsedostype(text)
    found = [fs for fs in table.filesystems if fs.dostype == dostype and (version is None or fs.version == parseversion(version))]
    if len(found) != 1:
        raise ValueError(f"{'no' if not found else len(found)} handlers in the RDB serve {dostypename(dostype)}" + (f" as {version}" if version else "") + ("; --version picks one" if found else "") + ": it has " + (", ".join(f"{dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff}" for fs in table.filesystems) or "none"))
    return found[0]
def describehandler(fs):
    name = fs.filesysname.rstrip(b"\0").decode("latin-1")
    return f"{dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff}" + (f" {name!r}" if name else "") + f": {fs.segbytes} bytes in {fs.segblocks} LSEG blocks, FSHD at block {fs.block}; PatchFlags {fs.patchflags:#x}, StackSize {fs.stacksize}, Priority {signed(fs.priority)}, GlobalVec {signed(fs.globalvec)}"
def runhandlerlist(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            table = disk.rdb()
            if not table.rdsk:
                raise ValueError(f"the disk has no RDB: {'; '.join(table.faults)}")
            for fs in table.filesystems:
                print(describehandler(fs))
            if not table.filesystems:
                print("no handler in the RDB")
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runhandleradd(args):
    def edit(disk, table):
        if not table.rdsk:
            raise ValueError("the disk has no RDB: disk create makes one")
        data = open(args.source, "rb").read()
        (version, name) = handlerversion(data)
        if args.version:
            version = parseversion(args.version)
        if version is None:
            raise ValueError(f"{args.source} has no $VER: string to take its version from: --version gives it")
        fs = table.addfilesystem(parsedostype(args.dostype), version, data, filesysname=name)
        return [f"handler {describehandler(fs)}, from {args.source}"]
    return runedit(args, edit)
def runhandlerremove(args):
    def edit(disk, table):
        fs = findhandler(table, args.dostype, args.version)
        table.removefilesystem(fs)
        users = [part.name for part in table.partitions if part.env.get("DosType") == fs.dostype]
        return [f"handler {dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff} out of the RDB, FSHD at block {fs.block}", "NOTE: its FSHD block and the LSEG blocks no other list holds are cleared after the table is written"] + ([f"WARNING: {', '.join(users)} of DosType {dostypename(fs.dostype)} would be left to a handler from elsewhere, the ROM's or a mount's"] if users else [])
    return runedit(args, edit)
def runhandlerget(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            fs = findhandler(disk.rdb(), args.dostype, args.version)
            code = fs.code()
            with open(args.destination, "xb") as out:
                out.write(code)
            print(f"handler {describehandler(fs)}: saved as {args.destination}")
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runformat(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            part = findpart(disk.rdb(), args.name)
            dostype = parsedostype(args.dostype) if args.dostype else None
            (way, node, problem) = disk.formatplan(part, args.volume)
            if way == "ndos":
                print(f"would write NDOS into {part.name}'s first block, block {part.first} of the disk: everything the partition held becomes unreadable to DOS, and 1.3's own Format then makes the volume")
            else:
                print(f"would have {node['name']}:'s handler format it as {dostypename(dostype if dostype is not None else part.env.get('DosType', node['dostype']))}, volume {args.volume}" + (f", over the volume {node['volume']} there now" if node["volume"] else "") + ": everything on it is lost")
            if problem:
                print(f"{'WARNING: forced' if args.force else 'REFUSED unless --force'}: {problem}")
            elif way == "handler" and node["dostype"] & -8 != 0x444f5300 and (part.first + part.count) * disk.bd.blocksize > 1 << 32:
                print(f"NOTE: {part.name} ends past 4 GB, where its handler for {dostypename(node['dostype'])} must reach by TD64, NSD or HD_SCSICMD itself: nothing here tells whether it does")
            if not args.yes:
                print("nothing written: --yes formats it")
                return 1 if problem and not args.force else 0
            for line in disk.format(part, args.volume, dostype, args.force):
                print(line)
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runserve(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            export = disk.export(partition=args.partition, whole=args.whole)
            try:
                print(f"serving {export.name}: {export.size} bytes ({size(export.bd.blocks, export.bd.blocksize)}), {'writable' if args.write else 'read-only'}" + (f"; DOS's {', '.join(name + ':' for name in export.inhibited)} inhibited until it ends" if export.inhibited else ""))
                print(f"listening on {args.bind}:{args.port}, as nbd://{args.bind}:{args.port}/{export.name} for qemu-img and qemu-io; Ctrl-C ends it")
                NBDServer(read=export.read, write=export.write, flush=export.flush, disksize=export.size, name=export.name, readonly=not args.write, blocksize=export.bd.blocksize).server(args.bind, args.port)
            except KeyboardInterrupt:
                print("stopped")
            finally:
                export.close()
    except (IOError, ValueError, DebuggerCallError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
