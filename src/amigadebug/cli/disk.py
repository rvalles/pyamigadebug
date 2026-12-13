import sys
from ._common import left, opensession
from ..debugger import DebuggerCallError
from ..hdunit import NAMED, Disk, disks, stalenodes
from ..nbdserver import NBDServer
from ..rdb import dostypename, size
def diskoptions(sub):
    sub.add_argument("--device", default="scsi.device", help="The exec device the disk is on, or with --gayle the one DOS's mounts of it go through. Defaults to scsi.device.")
    sub.add_argument("--unit", type=int, default=0, help="Its unit. Defaults to 0.")
    sub.add_argument("--route", choices=("device", "scsi"), default="device", help="device: the driver's own CMD_READ and CMD_WRITE, with TD64 or NSD past 4 GB where it has either; scsi: READ(10) and WRITE(10) through HD_SCSICMD, which reach past 4 GB without them. Defaults to device.")
    sub.add_argument("--mode64", choices=("td64", "nsd", "none"), help="With the device route on a disk past 4 GB: the 64-bit commands to use, instead of asking the driver; none keeps to the first 4 GB.")
    sub.add_argument("--gayle", action="store_true", help="Drive Gayle's IDE port (an A600's, an A1200's, a TF534's) with our own code instead of --device. While dos.library runs, DOS's devices through --device, on either unit, are inhibited first and stay so until the command ends, the boot volume among them.")
    sub.add_argument("--verify-reads", action="store_true", help="Read every chunk a second time and compare the two on the Amiga, which catches a transfer that ends clean with the data wrong; it costs a second disk read and a compare a chunk. Writes are always read back.")
    return sub
def register(subparsers):
    parser = subparsers.add_parser("disk", help="Hard disks on the Amiga: the ones AmigaOS knows, one disk with its partition table, a partition or the whole disk served over NBD.")
    commands = parser.add_subparsers(dest="diskcommand", required=True)
    commands.add_parser("list", help="List the partitions AmigaOS knows of, by exec device and unit, from memory alone: expansion's boot nodes, and DOS's devices and volumes where dos.library runs. No command reaches a drive, so a disk no partition of which is known does not appear.").set_defaults(run=runlist)
    sub = diskoptions(commands.add_parser("show", help="Show one disk: its driver and the commands it answers (TD64, NSD, HD_SCSICMD), how far each way reaches, what the disk says of itself, its RDB with its partitions and handlers, the free space, and AmigaOS's view of it, with partitions whose boot node or DOS device the table no longer matches marked STALE."))
    sub.add_argument("--no-probe", action="store_true", help="Ask the driver for the disk's size alone, for one that might not survive more: no NSD query, TD64 test, MODE SENSE or INQUIRY, and READ CAPACITY only where TD_GETGEOMETRY gives no size, as on Commodore's scsi.device. The commands, the reach and the disk's identity go unreported. The device route only.")
    sub.set_defaults(run=runshow)
    sub = diskoptions(commands.add_parser("serve", help="Serve one partition, or the whole disk, over NBD until Ctrl-C, read-only unless --write; DOS's mounts on it stay inhibited meanwhile."))
    which = sub.add_mutually_exclusive_group(required=True)
    which.add_argument("--partition", metavar="NAME", help="The partition to serve, by its name in the RDB, e.g. DH1.")
    which.add_argument("--whole", action="store_true", help="Serve the whole disk, RDB and all.")
    sub.add_argument("--write", action="store_true", help="Let the client write. Without it the export is read-only and a client's writes are refused.")
    sub.add_argument("--bind", default="127.0.0.1", help="The address to listen on. Defaults to 127.0.0.1, this machine alone.")
    sub.add_argument("--port", type=int, default=10809, help="The TCP port. Defaults to 10809, NBD's own.")
    sub.set_defaults(run=runserve)
    return parser
def opendisk(session, args):
    return Disk(session, device=args.device, unit=args.unit, gayle=args.gayle, route=args.route, mode64=args.mode64, verifyreads=args.verify_reads, probe=not getattr(args, "no_probe", False))
def describepart(part, blocksize):
    words = [dostypename(part["dostype"]) if part["dostype"] is not None else "no DosType", size((part["end"] - part["first"]) // blocksize, blocksize), f"bytes {part['first']:#x} to {part['end']:#x}"]
    if part["boot"]:
        words.append("boot node" + (f" priority {part['bootpri'] - (1 << 32) if part['bootpri'] >= 1 << 31 else part['bootpri']}" if part["bootpri"] is not None else ""))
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
    if args.no_probe and args.route == "scsi":
        raise SystemExit("--no-probe keeps HD_SCSICMD from the driver, and the scsi route reads by it")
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
            for line in table.lines():
                print(line)
            if table.rdsk:
                gaps = table.free()
                cylinder = table.rdsk.cylblocks
                print("free: " + (", ".join(f"cylinders {low} to {high} ({size((high - low + 1) * cylinder, table.blocksize)})" for (low, high) in gaps) if gaps else "none"))
            nodes = disk.nodes()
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
