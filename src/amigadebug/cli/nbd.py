from ._common import opensession
from ..diskopen import Disk
from ..nbdserver import NBDServer
from ..rdb import size
def register(subparsers):
    parser = subparsers.add_parser("nbd", help="A disk on the Amiga served over NBD, or its partition table listed. The name and shape are provisional, until the disk commands are designed.")
    commands = parser.add_subparsers(dest="nbdcommand", required=True)
    for (name, run, text) in (("list", runlist, "Print the disk's partition table, read through the driver and route chosen."),
                              ("serve", runserve, "Serve one partition, or the whole disk, over NBD until Ctrl-C, read-only unless --write; DOS's mounts on it stay inhibited meanwhile.")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--device", default="scsi.device", help="The exec device the disk is on, or with --gayle the one DOS's mounts of it go through. Defaults to scsi.device.")
        sub.add_argument("--unit", type=int, default=0, help="Its unit. Defaults to 0.")
        sub.add_argument("--route", choices=("device", "scsi"), default="device", help="device: the driver's own CMD_READ and CMD_WRITE, with TD64 or NSD past 4 GB where it has either; scsi: READ(10) and WRITE(10) through HD_SCSICMD, which reach past 4 GB without them. Defaults to device.")
        sub.add_argument("--mode64", choices=("td64", "nsd", "none"), help="With the device route on a disk past 4 GB: the 64-bit commands to use, instead of asking the driver; none keeps to the first 4 GB.")
        sub.add_argument("--gayle", action="store_true", help="Drive Gayle's IDE port (an A600's, an A1200's, a TF534's) with our own code instead of --device. Refused while dos.library runs with --device in exec's device list, unless --force.")
        sub.add_argument("--verify-reads", action="store_true", help="Read every chunk a second time and compare the two by CRC on the Amiga, which catches a transfer that ends clean with the data wrong; it costs a second disk read and two CRC calls a chunk. Writes are always read back.")
        sub.add_argument("--force", action="store_true", help="With --gayle, drive the port even while dos.library runs with --device in exec's device list, which may be using it; a serve keeps DOS's mounts through --device's --unit inhibited while it serves.")
        if name == "serve":
            which = sub.add_mutually_exclusive_group(required=True)
            which.add_argument("--partition", metavar="NAME", help="The partition to serve, by its name in the RDB, e.g. DH1.")
            which.add_argument("--whole", action="store_true", help="Serve the whole disk, RDB and all.")
            sub.add_argument("--write", action="store_true", help="Let the client write. Without it the export is read-only and a client's writes are refused.")
            sub.add_argument("--bind", default="127.0.0.1", help="The address to listen on. Defaults to 127.0.0.1, this machine alone.")
            sub.add_argument("--port", type=int, default=10809, help="The TCP port. Defaults to 10809, NBD's own.")
        sub.set_defaults(run=run)
    return parser
def opendisk(session, args):
    #Our own driver on Gayle's port beside the OS's: once dos.library runs, the OS's may be in the middle of a command there.
    if args.gayle and not args.force:
        (execlib, snip) = (session.execlib, session.snip)
        if dosbase := execlib.OldOpenLibrary(snip.getaddrstr("dos.library")):
            execlib.CloseLibrary(dosbase)
            if any(execlib.nodeheaderwithname(header)[5] == args.device.encode("latin-1") for (node, header) in execlib.nodeheaders(execlib.base + execlib.DeviceList)):
                raise SystemExit(f"--gayle refused: dos.library is running and {args.device} is in exec's device list, so it may be using Gayle's port. Leave out --gayle to go through {args.device}, use --gayle at a park before dos.library starts, or give --force, and a serve keeps DOS's mounts through {args.device} unit {args.unit} inhibited while it serves.")
    return Disk(session, device=args.device, unit=args.unit, gayle=args.gayle, route=args.route, mode64=args.mode64, verifyreads=args.verify_reads)
def runlist(args):
    session = opensession(args)
    try:
        with opendisk(session, args) as disk:
            print(disk.describe())
            for line in disk.rdb().lines():
                print(line)
    except (IOError, ValueError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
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
    except (IOError, ValueError) as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    return 0
