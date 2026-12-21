import sys
import struct
from contextlib import contextmanager
from ..doslibrary import DosLibrary
from ..dosutils import DosUtils
from ..floppyxferio import FloppyXferIO
from ..floppyutils import FloppyUtils, IBMCAPTUREBYTES, IBMIMAGEBYTES, RAWTRACKBYTES, SECTORSPERTRACK, rawlimit, readbackadvice, validatedata
from ..floppyxferutils import FloppyXferUtils
from ..trackdiskdevice import TrackdiskDevice
from ._common import left, opensession
TRACKSIZE = 512 * 11
def register(subparsers):
    parser = subparsers.add_parser("floppy", help="Read and write whole floppies as ADF images.")
    sub = parser.add_subparsers(dest="floppycommand", required=True)
    read = sub.add_parser("read", help="Read the floppy in the drive and save it as an ADF.")
    read.add_argument("destination", help="Local path to write the ADF to.")
    read.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    read.add_argument("--nofloppyxfer", action="store_true", help="Read through trackdisk.device five tracks at a time, by library calls, instead of the resident floppyxfer command loop: a genuinely different path on the Amiga side.")
    read.set_defaults(run=runread)
    write = sub.add_parser("write", help="Write an ADF to the floppy in the drive.")
    write.add_argument("source", help="Local ADF to write.")
    write.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    write.add_argument("--verify", type=int, choices=(0, 1, 2, 3), default=2, help="0 none, every track sent as it lies; 1 CRC each transfer; 2 CRC every track read back once the whole disk is written; 3 both. Defaults to 2.")
    write.add_argument("--nofloppyxfer", action="store_true", help="Write through trackdisk.device one track at a time instead of the resident floppyxfer command loop. Slower, and it does not Inhibit DOS, but it is a genuinely different path on the Amiga side.")
    write.set_defaults(run=runwrite)
    rescue = sub.add_parser("rescue", help="Recover the floppy from raw MFM track by track and save it as an ADF, for disks a normal read cannot get through.")
    rescue.add_argument("destination", help="Local path to write the ADF to.")
    rescue.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    rescue.add_argument("--max-attempts", type=int, default=20, help="Raw reads of a track before giving up on it. Defaults to 20.")
    rescue.add_argument("--nofloppyxfer", action="store_true", help="Read each raw track through trackdisk.device instead of the resident floppyxfer command loop. A genuinely different path on the Amiga side, and about as fast.")
    rescue.set_defaults(run=runrescue)
    pcwrite = sub.add_parser("pcwrite", help="Write a 720K PC disk image to the floppy in the drive, as the IBM MFM tracks a PC would have laid down.")
    pcwrite.add_argument("source", help="Local 737280-byte image to write: 80 cylinders, 2 heads, 9 sectors of 512.")
    pcwrite.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    pcwrite.add_argument("--verify", type=int, choices=(0, 1, 2, 3), default=2, help="0 none, every track sent as it lies; 1 CRC each transfer; 2 read every track back once the whole disk is written and decode it against the image; 3 both. Defaults to 2.")
    pcwrite.set_defaults(run=runpcwrite)
    pcread = sub.add_parser("pcread", help="Read the 720K PC floppy in the drive and save it as a raw image.")
    pcread.add_argument("destination", help="Local path to write the 737280-byte image to.")
    pcread.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    pcread.set_defaults(run=runpcread)
    bootblock = sub.add_parser("bootblock", help="Read or write the floppy's 1024-byte bootblock.")
    bootblocksub = bootblock.add_subparsers(dest="bootblockcommand", required=True)
    bootblockread = bootblocksub.add_parser("read", help="Save the floppy's current bootblock to a file.")
    bootblockread.add_argument("destination", help="Local path to write the bootblock to.")
    bootblockread.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    bootblockread.set_defaults(run=runbootblockread)
    bootblockwrite = bootblocksub.add_parser("write", help="Write a prepared bootblock image, keeping the disk's filesystem flags and root block.")
    bootblockwrite.add_argument("image", help="Prepared bootblock (.dd), at most 1024 bytes.")
    bootblockwrite.add_argument("--unit", type=int, default=0, help="trackdisk.device unit number. Defaults to 0.")
    bootblockwritemode = bootblockwrite.add_mutually_exclusive_group()
    bootblockwritemode.add_argument("--backup", help="Save the floppy's current bootblock here before writing.")
    bootblockwritemode.add_argument("--format", action="store_true", help="Format track 0 first, destroying everything on it, and write the image byte for byte. The only way onto a disk that is not Amiga formatted; there is no current bootblock to read, so none to back up or inherit flags from.")
    bootblockwrite.set_defaults(run=runbootblockwrite)
    return parser
def _openfloppy(session, unit):
    execlib = session.execlib
    msgport = execlib.createmsgport()
    ioaddr = execlib.createiorequest(msgport)
    devname = session.getaddrstr("trackdisk.device")
    err = execlib.OpenDevice(devname, unit, ioaddr, 0)
    if err:
        execlib.deleteiorequest(ioaddr)
        execlib.deletemsgport(msgport)
        raise SystemExit(f"OpenDevice trackdisk.device unit {unit} failed: {err:#x}")
    return (TrackdiskDevice(debugger=session.amiga, execlib=execlib, ioreqaddr=ioaddr), ioaddr, msgport)
def _closefloppy(session, ioaddr, msgport):
    session.execlib.CloseDevice(ioaddr)
    session.execlib.deleteiorequest(ioaddr)
    session.execlib.deletemsgport(msgport)
    return
@contextmanager
def _dosheld(session, unit):
    #trackdisk's reads go round DOS, whose handler would go on with the disk meanwhile, validating it among them: it is flushed and inhibited for the while, as floppyxfer's route does, wherever a Process runs the calls and dos.library opens.
    (amiga, execlib, snip) = (session.amiga, session.execlib, session.snip)
    if not execlib.is_process():
        print("DOSInhibit skipped, as ThisTask is not a Process.", file=sys.stderr)
        yield
        return
    dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
    if not dosbase:
        print("DOSInhibit skipped, as dos.library could not be opened.", file=sys.stderr)
        yield
        return
    try:
        dosutil = DosUtils(debugger=amiga, execlib=execlib, doslib=DosLibrary(debugger=amiga, base=dosbase, execlib=execlib), snippets=snip)
        #By the handler's own port, as inhibitport() wants it; a unit whose handler is not running has nothing using its disk.
        ports = [entry["task"] for entry in dosutil.devicelist()[0] if entry["type"] == dosutil.doslib.DLT_DEVICE and entry["name"].upper() == f"DF{unit}" and entry["task"]]
        if not ports:
            print(f"DOSInhibit skipped, as DF{unit}: has no handler running.", file=sys.stderr)
            yield
            return
        (success, error) = dosutil.inhibitport(ports[0], dosutil.doslib.DOSTRUE)
        if not success:
            raise SystemExit(f"DF{unit}:'s filesystem would not be inhibited (error {error}), so it may still be using the disk: nothing was read")
        try:
            yield
        finally:
            dosutil.inhibitport(ports[0], dosutil.doslib.DOSFALSE)
    finally:
        execlib.CloseLibrary(dosbase)
def _readbootblock(session, floppy):
    execlib = session.execlib
    bufaddr = execlib.AllocMem(1024, execlib.MEMF_CHIP)
    try:
        if ioerr := floppy.read(bufaddr, 1024, 0):
            #A failed read leaves the drive spinning, and nothing else stops it.
            floppy.motoroff()
            raise SystemExit(f"Could not read the current bootblock: ioerr {ioerr:#x}. Is a formatted disk in the drive?")
        return session.amiga.readmem(bufaddr, 1024)
    finally:
        execlib.FreeMem(bufaddr, 1024)
def runbootblockread(args):
    #Reading a bootblock is library calls the whole way down, so the transport is only in the way for a backend that has none.
    session = opensession(args, snippets=args.debugger != "arossad", proxy=args.debugger != "arossad")
    try:
        (floppy, ioaddr, msgport) = _openfloppy(session, args.unit)
        try:
            current = _readbootblock(session, floppy)
            floppy.motoroff()
        finally:
            _closefloppy(session, ioaddr, msgport)
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(current)
    print(f"Wrote {len(current)} bytes to {args.destination} (first 12 bytes {current[:12].hex()}).")
    print(left(session), file=sys.stderr)
    return 0
def runbootblockwrite(args):
    with open(args.image, "rb") as fh:
        image = fh.read()
    if len(image) > 1024:
        raise SystemExit(f"{args.image} is {len(image)} bytes; a bootblock is at most 1024.")
    session = opensession(args)
    try:
        (floppy, ioaddr, msgport) = _openfloppy(session, args.unit)
        try:
            floppyutil = FloppyUtils(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
            expected = bytearray(image) + bytes(1024 - len(image))
            if args.format:
                #Nothing is read from the disk, so the image lands as it is and is what the read-back has to match.
                floppyutil.writebootblockformat(floppy, image)
            else:
                current = _readbootblock(session, floppy)
                if args.backup:
                    with open(args.backup, "wb") as fh:
                        fh.write(current)
                    print(f"Saved the current bootblock to {args.backup} (first 12 bytes {current[:12].hex()}).")
                #Takes the disk's own fs flags and root block and recomputes the checksum, so only the code changes.
                floppyutil.writebootblock(floppy, image)
                #writebootblock pads the image and rewrites its flags, root block and checksum, so rebuild that here rather than comparing against the file.
                expected[3] = current[3]
                expected[4:8] = bytes(4)
                expected[8:12] = current[8:12]
                expected[4:8] = struct.pack(">I", floppyutil.bootblocksum(expected))
            #Without it the read-back can come from trackdisk's buffer of what was just written.
            if ioerr := floppy.clear():
                raise SystemExit(f"The bootblock was written, but not checked: CMD_CLEAR before the read-back failed with ioerr {ioerr:#x}.")
            written = _readbootblock(session, floppy)
        finally:
            #On every way out, the last word to the drive: a read leaves it spinning, and nothing else stops it.
            floppy.motoroff()
            _closefloppy(session, ioaddr, msgport)
    finally:
        session.close()
    matches = written == bytes(expected)
    print(f"{'Formatted track 0 and wrote' if args.format else 'Wrote'} {args.image} to unit {args.unit}. Read-back {'matches' if matches else 'DIFFERS FROM'} what was written.")
    print(left(session), file=sys.stderr)
    return 0 if matches else 1
def _rescuetracks(floppyutil, floppy, maxattempts, bufaddr, fxio=None):
    diskdump = bytearray()
    badtracks = []
    #Every sector that did not reach two matching reads, so a later pass knows where to look.
    unconfirmed = []
    if fxio is not None:
        fxio.setusr(floppyutil.snip.amigacrc)
    for track in range(160):
        (sectors, confirmed, attempts, anomalies) = floppyutil.recovertrack(floppy, track, maxattempts=maxattempts, bufaddr=bufaddr, fxio=fxio)
        #validatedata() is the on-disk checksum alone, which a single marginal read can pass with wrong bytes.
        print(f"track {track:3d}: {len(confirmed)}/{SECTORSPERTRACK} confirmed, {attempts} attempt(s)")
        if len(confirmed) < SECTORSPERTRACK:
            print(f"  INCOMPLETE, unconfirmed or missing: {sorted(set(range(SECTORSPERTRACK)) - confirmed)}")
            badtracks.append(track)
        for anomaly in anomalies:
            print(f"  {anomaly}")
        for number in range(SECTORSPERTRACK):
            if number in confirmed:
                diskdump += sectors[number]["data"]
            elif number in sectors:
                #A marginal sector's only surviving copy is worth keeping, named in the manifest.
                unconfirmed.append((track, number, "single-read" if validatedata(sectors[number]) else "bad-data-fallback"))
                diskdump += sectors[number]["data"]
            else:
                #A sector that never decoded at all is zero filled, so the image keeps the layout every other block's position depends on.
                unconfirmed.append((track, number, "missing, zero filled"))
                diskdump += bytes(512)
    return (bytes(diskdump), badtracks, unconfirmed)
def runrescue(args):
    session = opensession(args)
    try:
        floppyutil = FloppyUtils(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        with rawlimit(session.amiga, session.execlib):
            #One buffer for the whole disk: allocating per read costs two library calls, each about as dear as the transfer.
            if args.nofloppyxfer:
                (floppy, ioaddr, msgport) = _openfloppy(session, args.unit)
                try:
                    bufaddr = floppyutil.rawbuffer()
                    try:
                        #A rescue cut short must not leave the drive spinning: nothing else stops it.
                        try:
                            (diskdump, badtracks, unconfirmed) = _rescuetracks(floppyutil, floppy, args.max_attempts, bufaddr)
                        finally:
                            floppy.motoroff()
                    finally:
                        session.execlib.FreeMem(bufaddr, RAWTRACKBYTES)
                finally:
                    _closefloppy(session, ioaddr, msgport)
            else:
                #The snippet owns the wire while it runs, so it is entered and left around the whole disk rather than per track.
                fxio = FloppyXferIO(session.snip)
                try:
                    fxio.setunit(args.unit)
                    if (err := fxio.opendev()):
                        raise SystemExit(fxio.openerror(err, args.unit))
                    try:
                        if not (bufaddr := fxio.allocbuf(RAWTRACKBYTES, session.execlib.MEMF_CHIP|session.execlib.MEMF_PUBLIC|session.execlib.MEMF_CLEAR)):
                            raise SystemExit(f"no {RAWTRACKBYTES} bytes of chip memory for the raw track buffer")
                        try:
                            try:
                                (diskdump, badtracks, unconfirmed) = _rescuetracks(floppyutil, None, args.max_attempts, bufaddr, fxio=fxio)
                            finally:
                                fxio.motoroff()
                        finally:
                            fxio.freebuf(RAWTRACKBYTES)
                    finally:
                        fxio.closedev()
                finally:
                    fxio.exit()
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(diskdump)
    print(f"Wrote {len(diskdump)} bytes to {args.destination}.")
    if unconfirmed:
        manifest = args.destination + ".unconfirmed"
        with open(manifest, "w") as fh:
            for (track, number, why) in unconfirmed:
                fh.write(f"track {track} sector {number}  {why}\n")
        print(f"Wrote {len(unconfirmed)} unconfirmed sector(s) to {manifest}.")
    if badtracks:
        print(f"{len(badtracks)} track(s) INCOMPLETE: {badtracks}")
    else:
        print("All 160 tracks fully recovered.")
    print(left(session), file=sys.stderr)
    #Nonzero so a script cannot mistake a partial rescue for a clean one.
    return 1 if badtracks else 0
def runread(args):
    session = opensession(args)
    try:
        if args.nofloppyxfer:
            (floppy, ioaddr, msgport) = _openfloppy(session, args.unit)
            try:
                floppyutil = FloppyUtils(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
                with _dosheld(session, args.unit):
                    diskdump = floppyutil.readfloppy(floppy)
            finally:
                _closefloppy(session, ioaddr, msgport)
        else:
            xfer = openxfer(session, args.unit)
            try:
                diskdump = xfer.readfloppy()
            finally:
                xfer.close()
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(diskdump)
    print(f"Wrote {len(diskdump)} bytes to {args.destination}.")
    print(left(session), file=sys.stderr)
    return 0
def openxfer(session, unit, **kwargs):
    #The transfer's refusals, a unit trackdisk will not open or a filesystem that will not be inhibited, as messages rather than tracebacks.
    try:
        return FloppyXferUtils(session.snip, unit, **kwargs)
    except OSError as error:
        raise SystemExit(str(error)) from None
def runwrite(args):
    with open(args.source, "rb") as fh:
        diskdump = fh.read()
    if len(diskdump) != TRACKSIZE * 160:
        raise SystemExit(f"{args.source} is {len(diskdump)} bytes, not a standard DD ADF ({TRACKSIZE * 160}).")
    session = opensession(args)
    try:
        if args.nofloppyxfer:
            (floppy, ioaddr, msgport) = _openfloppy(session, args.unit)
            try:
                floppyutil = FloppyUtils(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
                floppyutil.writefloppy(floppy, diskdump, args.verify)
            finally:
                _closefloppy(session, ioaddr, msgport)
        else:
            xfer = openxfer(session, args.unit)
            try:
                xfer.writefloppy(diskdump, args.verify)
            finally:
                xfer.close()
    finally:
        session.close()
    print(f"Wrote {args.source} to unit {args.unit}.")
    print(left(session), file=sys.stderr)
    return 0
def runpcwrite(args):
    with open(args.source, "rb") as fh:
        image = fh.read()
    if len(image) != IBMIMAGEBYTES:
        raise SystemExit(f"{args.source} is {len(image)} bytes, not a 720K PC disk image ({IBMIMAGEBYTES}).")
    session = opensession(args)
    try:
        xfer = openxfer(session, args.unit, buffersize=IBMCAPTUREBYTES, raw=True)
        try:
            bad = xfer.writepc(image, args.verify)
        finally:
            xfer.close()
    finally:
        session.close()
    print(f"Wrote {args.source} to unit {args.unit}.")
    print(left(session), file=sys.stderr)
    if bad:
        print(f"{len(bad)} track(s) did NOT read back as written, even after a second write: {bad}. {readbackadvice(args.verify & 1)}")
    #Nonzero so a script cannot mistake a disk with bad tracks for a good one.
    return 1 if bad else 0
def runpcread(args):
    session = opensession(args)
    try:
        xfer = openxfer(session, args.unit, buffersize=IBMCAPTUREBYTES, raw=True)
        try:
            (image, missing) = xfer.readpc()
        finally:
            xfer.close()
    finally:
        session.close()
    with open(args.destination, "wb") as fh:
        fh.write(image)
    print(f"Wrote {len(image)} bytes to {args.destination}.")
    print(left(session), file=sys.stderr)
    if missing:
        print(f"{len(missing)} sector(s) never decoded and are zero filled: " + ", ".join(f"track {track} sector {sector}" for (track, sector) in missing))
    return 1 if missing else 0
