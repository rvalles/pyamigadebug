import os, re, sys, time
from ._common import left, opensession
from ..debugger import DebuggerCallError, DebuggerLinkError
from ..hdunit import NAMED, Disk, disks, readimage, readstate, stalenodes, writeimage, writestate
from ..nbdserver import NBDServer
from ..rdb import ENVEC, GAYLEMAXTRANSFER, LOCATIONLIMIT, dostypename, handlerversion, parsedostype, signed, size
#A partition's place is resize's to change, never a vector value's.
PLACING = ("SizeBlock", "Surfaces", "BlocksPerTrack", "LowCyl", "HighCyl")
def diskoptions(sub):
    sub.add_argument("--device", default="scsi.device", help="Exec device the disk is on. Defaults to scsi.device.")
    sub.add_argument("--unit", type=int, default=0, help="Unit. Defaults to 0.")
    sub.add_argument("--route", choices=("device", "scsi"), default="device", help="device: CMD_READ/CMD_WRITE (TD64/NSD 4GB+). scsi: READ(10)/WRITE(10) via HD_SCSICMD. Defaults to device.")
    sub.add_argument("--mode64", choices=("td64", "nsd", "none"), help="With --route device: skip probe, specify 64-bit commands to use past 4GB.")
    sub.add_argument("--gayle", action="store_true", help="Drive Gayle's IDE port (A600, A1200, TF534) directly. All partitions on the port are inhibited meanwhile.")
    sub.add_argument("--verifyreads", action="store_true", help="Read everything twice and compare. (writes are always read back)")
    sub.add_argument("--noprobe", action="store_true", help="Only ask the driver for the disk's size, in case more would crash it. Other details will be unknown. (--route device only)")
    return sub
def register(subparsers):
    parser = subparsers.add_parser("disk", help="Hard disks: list, inspect, partition, back up, read, write, or serve over NBD.")
    commands = parser.add_subparsers(dest="diskcommand", required=True)
    commands.add_parser("list", help="List the partitions AmigaOS knows of. Never touches the drives.").set_defaults(run=runlist)
    diskoptions(commands.add_parser("show", help="Show a disk's driver, RDB, free space, and what AmigaOS knows of it.")).set_defaults(run=runshow)
    sub = diskoptions(commands.add_parser("serve", help="Serve a partition or the whole disk over NBD, until Ctrl-C. Its volumes are inhibited meanwhile."))
    which = sub.add_mutually_exclusive_group(required=True)
    which.add_argument("--partition", metavar="NAME", help="Partition to serve, by its RDB name, like DH1.")
    which.add_argument("--whole", action="store_true", help="Serve the whole disk.")
    sub.add_argument("--write", action="store_true", help="Let the client write. Read-only without it.")
    sub.add_argument("--bind", default="127.0.0.1", help="Address to listen on. Defaults to 127.0.0.1.")
    sub.add_argument("--port", type=int, default=10809, help="TCP port. Defaults to 10809.")
    sub.set_defaults(run=runserve)
    sub = editoptions(diskoptions(commands.add_parser("create", help="Create a blank RDB.")))
    sub.add_argument("--heads", type=int, help="Heads per cylinder. Together with --sectors, defaults to the drive's own.")
    sub.add_argument("--sectors", type=int, help="Sectors per track.")
    sub.add_argument("--reserved", type=int, metavar="CYLINDERS", help="Cylinders reserved for the RDB. Defaults to about 2MB.")
    sub.add_argument("--replace", action="store_true", help="Replace (discard) an existing RDB.")
    sub.set_defaults(run=runcreate)
    sub = partoptions(editoptions(diskoptions(commands.add_parser("add", help="Add a partition, where it fits or at --cylinders."))))
    sub.add_argument("name", metavar="NAME", help="DOS name, e.g. DH1.")
    sub.add_argument("size", metavar="SIZE", nargs="?", help="Size in bytes, or with K, M, G or T. Rounded down to whole cylinders.")
    sub.add_argument("--cylinders", metavar="LO-HI", help="First-last cylinder, instead of SIZE.")
    sub.add_argument("--dostype", default="DOS\\3", help="DosType: DOS\\3, DOS3, 0x444F5303 or four characters. Defaults to DOS\\3 (international FFS).")
    sub.add_argument("--bootable", action="store_true", help="Make it bootable.")
    sub.add_argument("--nomount", action="store_true", help="Don't mount it at boot. (NOMOUNT)")
    sub.set_defaults(run=runadd)
    sub = editoptions(diskoptions(commands.add_parser("resize", help="Change a partition's size or place in the table. Its contents are not moved.")))
    sub.add_argument("name", metavar="NAME", help="Partition, by its RDB name.")
    sub.add_argument("size", metavar="SIZE", nargs="?", help="New size in bytes, or with K, M, G or T. Rounded down to whole cylinders.")
    sub.add_argument("--cylinders", metavar="LO-HI", help="New first and last cylinder, instead of SIZE.")
    sub.set_defaults(run=runresize)
    sub = editoptions(diskoptions(commands.add_parser("remove", help="Remove a partition from the table.")))
    sub.add_argument("name", metavar="NAME", help="Partition, by its RDB name.")
    sub.set_defaults(run=runremove)
    sub = partoptions(editoptions(diskoptions(commands.add_parser("set", help="Change a partition's name, DosType, flags or environment."))))
    sub.add_argument("name", metavar="NAME", help="Partition, by its RDB name.")
    sub.add_argument("--name", dest="newname", metavar="NEW", help="Rename it.")
    sub.add_argument("--dostype", help="DosType: DOS\\3, DOS3, 0x444F5303 or four characters.")
    sub.add_argument("--bootable", dest="bootable", action="store_true", default=None, help="Make it bootable.")
    sub.add_argument("--nobootable", dest="bootable", action="store_false", help="Make it not bootable.")
    sub.add_argument("--mount", dest="mount", action="store_true", default=None, help="Mount it at boot. (clears NOMOUNT)")
    sub.add_argument("--nomount", dest="mount", action="store_false", help="Don't mount it at boot. (NOMOUNT)")
    sub.set_defaults(run=runset)
    sub = diskoptions(commands.add_parser("backup", help="Save the RDB to a local file. (every change to the table does so first)"))
    sub.add_argument("destination", metavar="DESTINATION", nargs="?", help="Local file. Defaults to rdb-DEVICE-UNIT-TIME.img. Never overwritten.")
    sub.set_defaults(run=runbackup)
    sub = diskoptions(commands.add_parser("restore", help="Write an RDB backup back."))
    sub.add_argument("source", metavar="SOURCE", help="The backup, with .json beside it.")
    sub.add_argument("--yes", action="store_true", help="Write it. Without this, only show what would change.")
    sub.add_argument("--force", action="store_true", help="Restore it even if checks fail.")
    sub.add_argument("--backup", metavar="DESTINATION", help="Where to back up the current RDB first. Defaults to rdb-DEVICE-UNIT-TIME.img.")
    sub.set_defaults(run=runrestore)
    sub = blockoptions(diskoptions(commands.add_parser("read", help="Read a partition, the whole disk or a range of blocks to a file. Resumable, and handles bad blocks.")))
    sub.add_argument("destination", metavar="DESTINATION", help="Image file. Progress is kept in DESTINATION.json.")
    sub.add_argument("--count", type=int, help="Blocks to read. Defaults to all from --first.")
    sub.set_defaults(run=runread)
    sub = blockoptions(diskoptions(commands.add_parser("write", help="Write a file to a partition, the whole disk or a range of blocks. Resumable, and writes are verified.")))
    sub.add_argument("source", metavar="SOURCE", help="Image file, in whole blocks.")
    sub.add_argument("--yes", action="store_true", help="Write it. Without this, only show where it would go.")
    sub.add_argument("--force", action="store_true", help="With --whole, allow overwriting the RDB. (restore is the proper way)")
    sub.set_defaults(run=runwrite)
    sub = diskoptions(commands.add_parser("format", help="Format a partition. On 2.0+ a new one needs a reboot first. On 1.3 this only prepares it for 1.3's own Format."))
    sub.add_argument("name", metavar="NAME", help="Partition, by its RDB name.")
    sub.add_argument("volume", metavar="VOLUME", nargs="?", help="Volume name. (required on 2.0+)")
    sub.add_argument("--dostype", help="DosType to format as. Overrides partition's.")
    sub.add_argument("--yes", action="store_true", help="Format it. Without this, only show what would be formatted.")
    sub.add_argument("--force", action="store_true", help="Format even if the handler or driver isn't known to be safe for the partition's size or place.")
    sub.set_defaults(run=runformat)
    handlers = commands.add_parser("handler", help="Filesystem handlers in the RDB.").add_subparsers(dest="handlercommand", required=True)
    diskoptions(handlers.add_parser("list", help="List them.")).set_defaults(run=runhandlerlist)
    sub = editoptions(diskoptions(handlers.add_parser("add", help="Add a handler to the RDB.")))
    sub.add_argument("source", metavar="SOURCE", help="The handler's executable, on the host.")
    sub.add_argument("--dostype", required=True, help="DosType it serves: DOS\\3, DOS3, 0x444F5303 or four characters.")
    sub.add_argument("--version", metavar="V.R", help="Its version. Defaults to the one in its $VER: string.")
    sub.set_defaults(run=runhandleradd)
    sub = editoptions(diskoptions(handlers.add_parser("remove", help="Remove a handler from the RDB.")))
    sub.add_argument("dostype", metavar="DOSTYPE", help="DosType it serves.")
    sub.add_argument("--version", metavar="V.R", help="Which one, if several serve the DosType.")
    sub.set_defaults(run=runhandlerremove)
    sub = diskoptions(handlers.add_parser("get", help="Save a handler from the RDB to a local file."))
    sub.add_argument("dostype", metavar="DOSTYPE", help="DosType it serves.")
    sub.add_argument("destination", metavar="DESTINATION", help="Local file. Existing files are never overwritten.")
    sub.add_argument("--version", metavar="V.R", help="Which one, if several serve the DosType.")
    sub.set_defaults(run=runhandlerget)
    return parser
def blockoptions(sub):
    which = sub.add_mutually_exclusive_group(required=True)
    which.add_argument("--partition", metavar="NAME", help="Partition, by its RDB name.")
    which.add_argument("--whole", action="store_true", help="The whole disk, RDB included.")
    sub.add_argument("--first", type=int, default=0, help="First block, from the start of the partition or disk. Defaults to 0.")
    sub.add_argument("--retries", type=int, default=0, help="Retries for a block that fails. Defaults to 0.")
    sub.add_argument("--checkpoint", type=int, default=30, metavar="SECONDS", help="Seconds between saves of the progress. Defaults to 30.")
    return sub
def editoptions(sub):
    sub.add_argument("--yes", action="store_true", help="Write it. Without this, only show the resulting table and the blocks to write.")
    sub.add_argument("--force", action="store_true", help="Write the table even if it has problems. (never over a mounted partition)")
    sub.add_argument("--backup", metavar="DESTINATION", help="Where to back up the RDB first. Defaults to rdb-DEVICE-UNIT-TIME.img.")
    return sub
def partoptions(sub):
    sub.add_argument("--bootpri", type=int, help="Boot priority.")
    sub.add_argument("--buffers", type=int, help="Number of buffers.")
    sub.add_argument("--maxtransfer", type=lambda text: int(text, 0), help=f"MaxTransfer, the most bytes per request. New partitions get {GAYLEMAXTRANSFER:#x}, which is safe on Gayle's IDE.")
    sub.add_argument("--mask", type=lambda text: int(text, 0), help="Mask, the memory it can transfer to. New partitions copy the first one's, else 0x7FFFFFFE.")
    sub.add_argument("--bufmemtype", type=lambda text: int(text, 0), help="BufMemType. New partitions copy the first one's, else 1.")
    sub.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="Any other environment value, by its NDK name, e.g. Interleave=0. Repeatable.")
    return sub
def opendisk(session, args, statefile=None):
    if args.noprobe and args.route == "scsi":
        raise ValueError("--noprobe keeps HD_SCSICMD from the driver, and the scsi route reads by it")
    return Disk(session, device=args.device, unit=args.unit, gayle=args.gayle, route=args.route, mode64=args.mode64, verifyreads=args.verifyreads, probe=not args.noprobe, statefile=statefile)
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
        print("AmigaOS knows no partitions on any disk.")
    print("A disk with no partition known is not listed; disk show --device NAME --unit N asks it; --gayle for Gayle IDE port direct access.")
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
            if args.noprobe and not disk.gayle:
                print("commands, reach and identity: skipped (--noprobe)")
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
            print("blocks to write:" + ("" if plan else " none, the disk already holds the table as it would stand"))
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
                for line in disk.rebootnote(table, nodes):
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
            lines.append("WARNING: the disk's size here is only what the driver reaches (Commodore's IDE scsi.device gives the CHS size), so the table may stop short of the disk's end: --gayle reads the drive's own size, preferring LBA48, then LBA28, then CHS.")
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
        part.nomount = args.nomount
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
        return [f"partition {part.name} out of the table, blocks {part.first} to {part.first + part.count - 1}", "NOTE: its PART block is cleared after the table is written; its own blocks stay as they are (not wiped)"]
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
                for line in disk.rebootnote(old, nodes):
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
            state = readstate(disk, args.destination, name, start, args.first, count, " ".join(sys.argv))
            export = disk.export(partition=args.partition, whole=args.whole, end=(args.first + count) * disk.bd.blocksize)
            began = time.time()
            def progress(blocks):
                counts = blocks.counts()
                print(f"read: {counts['+']} of {nblocks(count)} done, {counts['*'] + counts['/']} to try again, {counts['-']} bad, {time.time() - began:.0f}s", file=sys.stderr)
            try:
                print(f"reading {name}'s blocks {args.first} to {args.first + count - 1} ({size(count, disk.bd.blocksize)}) into {args.destination}" + (f"; DOS's {', '.join(n + ':' for n in export.inhibited)} inhibited until it ends" if export.inhibited else ""))
                blocks = readimage(export, args.destination, state, retries=args.retries, checkpoint=args.checkpoint, progress=progress)
            finally:
                export.close()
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
            state = writestate(disk, args.source, name, start, args.first, count, " ".join(sys.argv))
            export = disk.export(partition=args.partition, whole=args.whole, end=(args.first + count) * bs)
            began = time.time()
            try:
                done = writeimage(export, args.source, state, retries=args.retries, checkpoint=args.checkpoint, progress=lambda done, count: print(f"written: {done} of {nblocks(count)}, {time.time() - began:.0f}s", file=sys.stderr))
            finally:
                export.close()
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
