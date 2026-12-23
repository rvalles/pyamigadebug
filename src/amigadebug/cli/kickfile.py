import os, struct
from ..kickfile import KickSet, findtable, formatof, merge, read, writekick, writekshd, writepat, writertb
from ..kickimage import execupdate, moduleid, romupdate, storedsum, validate
from ..kickpatch import applypatches, insized, maskpatches, masksites, ourpatches, romfixpatches, romfixsites
from ..resources import kicktables
from ..romutils import RomUtils, readrom
from ..softkick import overlaid
FORMATS = {"kick": "an MKick .kick", "kshd": "an MKick .kshd", "rtb": "an SKick .RTB", "pat": "an SKick .PAT"}
#A .PAT's host-conditional patches fold in for a host exec of this version.
HOSTS = {1: 34, 2: 37}
def number(text):
    return int(text, 0)
def register(subparsers):
    parser = subparsers.add_parser("kickfile", help="Read and convert kickstart relocation tables and patch sets: SKick's .RTB and .PAT, MKick's .kshd and .kick, and the patches a kick finds in an image by decode; and take AmigaOS 3.9's ROM update apart. Needs no Amiga and no serial port.")
    sub = parser.add_subparsers(dest="kickfilecommand", required=True)
    show = sub.add_parser("show", help="Say what each file holds: the image it is for, its relocation table and every patch, beside the bytes each replaces when given the image.")
    show.add_argument("files", nargs="*", help="Files in any of the four formats, told apart by content, an .RTB from a .PAT by its name. With none, --image is shown the table softkick kick takes for it when no --table is given: the one --tables holds, else the one shipped with this tool.")
    show.add_argument("--image", help="The kickstart image the files are for, in any byte order, a 1 MB one as emulators lay it out.")
    show.add_argument("--tables", metavar="DIR", default=os.environ.get("AMIGADEBUG_TABLES"), help="A directory of relocation tables, as softkick kick's --tables, for --image given no files. Defaults to $AMIGADEBUG_TABLES. The tables shipped with this tool are asked after it, and alone without it.")
    show.set_defaults(run=runshow)
    convert = sub.add_parser("convert", help="Write what the files hold, merged, as one file in the format the output's name ends with: .RTB, .PAT, .kshd or .kick. Whatever the format cannot carry is named, not silently lost.")
    convert.add_argument("files", nargs="*", help="Files in any of the four formats, all for one image: for example an .RTB and its .PAT into a .kick, or a .kick into an .RTB and a .kshd.")
    convert.add_argument("-o", "--output", required=True, help="The file to write; written over if it exists.")
    convert.add_argument("--image", help="The kickstart image, in any byte order. MKick's header needs its version, address and length when the sources are SKick's, and a .PAT needs its bytes beside a patch shorter than a longword.")
    convert.add_argument("--host", type=int, choices=sorted(HOSTS), help="Fold MKick's host-conditional patches into a .PAT for a 1.x or a 2.0+ host ROM, since a .PAT cannot carry them as conditions.")
    convert.add_argument("--ours", action="store_true", help="Add the patches softkick kick finds in --image by decode, as plain patches: ROM-Wack's command keymap, and those whose value comes from the host when it is given.")
    convert.add_argument("--dest", type=number, help="With --ours, where the kick would put the image: below 2 MB the /OVL release is NOPped, in slow RAM the memory sizer is stopped.")
    convert.add_argument("--maxlocmem", type=number, help="With --ours, the host's MaxLocMem, which opens 1.x's ExecBase gate.")
    convert.add_argument("--maxextmem", type=number, help="With --ours and a --dest in slow RAM, the host's MaxExtMem, which the stopped sizer answers with.")
    convert.add_argument("--reset", type=number, help="With --ours, the socket ROM's bare reset, which a 1.x image's reboot then jumps to.")
    convert.add_argument("--extrom", action="store_true", help="With --ours, the host has a $1111 ROM at $F00000, as a CDTV's extended ROM, so the image's cold start no longer hands the machine to it.")
    convert.set_defaults(run=runconvert)
    fix = sub.add_parser("fix", help="Write IMAGE with our fixes for faults in its ROM code applied in place, for the address it already answers at and its checksum made good: an image to burn, as with a500flash write. None of the patches a kick needs to run from RAM. Needs no Amiga.")
    fix.add_argument("image", help="A 256K or 512K kickstart image, in any byte order.")
    fix.add_argument("output", help="The file to write; written over if it exists.")
    fix.set_defaults(run=runfix)
    update = sub.add_parser("romupdate", help="List the entries of an AmigaOS ROM Update, 3.9's DEVS:AmigaOS ROM Update, and with --extract write each out as the hunk executable softkick loadmodule takes.")
    update.add_argument("file", help="The ROM update: BoingBag 2's carries exec 45.20 among its entries, 3.9's own no exec.")
    update.add_argument("--extract", metavar="DIR", help="Write each entry into DIR, made if missing, as NN-ID: its index and the id its first Resident gives, such as 03-exec-45.20, written over if it exists. The 16 bytes before it are left out, since nothing here knows what they mean.")
    update.set_defaults(run=runromupdate)
    return parser
def runromupdate(args):
    try:
        entries = romupdate(open(args.file, "rb").read())
        print(f"{args.file}: an AmigaOS ROM Update of {len(entries)} entries, each its index, the four longwords before it, its size in bytes and its first Resident's id")
        if args.extract:
            os.makedirs(args.extract, exist_ok=True)
        for (index, (head, hunk)) in enumerate(entries):
            ident = moduleid(hunk)
            line = f"  {index:2d}  {' '.join(f'{word:08x}' for word in head)}  {len(hunk):6d}  {ident or 'no Resident'}"
            try:
                line += f", the {execupdate(hunk)[0][0]} build of exec 45.20 softkick kick --exec takes"
            except ValueError:
                pass
            if args.extract:
                #The id less its date, "exec 45.20 (6.1.2002)" as exec-45.20, and any character a file name could trip on made an underscore.
                name = "-".join("".join(c if c.isalnum() or c in "._+" else "_" for c in word) for word in (ident or "entry").split(" (")[0].split())
                path = os.path.join(args.extract, f"{index:02d}-{name}")
                open(path, "wb").write(hunk)
                line += f" -> {path}"
            print(line)
    except ValueError as error:
        raise SystemExit(f"{args.file}: {error}")
    return 0
def loadimage(path, checksum=None):
    #The half of a 1 MB file the files are for, or with nothing to say which, its base kickstart.
    (image, found) = readrom(open(path, "rb").read())
    print(f"{path}: {found}")
    halves = [image[:RomUtils.EXTROMSIZE], image[RomUtils.EXTROMSIZE:]] if len(image) == 2 * RomUtils.EXTROMSIZE else [image]
    matching = [half for half in halves if checksum is None or storedsum(half) == checksum]
    if not matching:
        raise SystemExit(f"{path} is not the image these files are for: it stores checksum {', '.join(f'{storedsum(half):#010x}' for half in halves)}, they name {checksum:#010x}.")
    return matching[-1]
def describe(kickset, image=None):
    lines = []
    if kickset.version is not None:
        lines.append(f"  version {kickset.version[0]}.{kickset.version[1]} for {kickset.address:#x}, {kickset.length // 1024}K")
    if kickset.sites:
        lines.append(f"  relocation table: {len(kickset.sites)} sites, {kickset.sites[0]:#x} to {kickset.sites[-1]:#x}" + (f", and {len(kickset.bptrs)} BCPL pointer sites" if kickset.bptrs else ""))
    elif kickset.bptrs:
        lines.append(f"  {len(kickset.bptrs)} BCPL pointer sites")
    for (kind, where, data) in kickset.patches:
        line = f"  {kind} {where:#07x}: {data.hex()}"
        if image is not None and kind != "relpatch":
            was = image[where:where + len(data)]
            line += " (a no-op: the image already holds it)" if was == data else f", was {was.hex()}"
        lines.append(line)
    lines += [f"  c0end {where:#07x}" for where in kickset.c0end]
    if kickset.autosum:
        lines.append("  autosum: re-summed on every reset")
    if kickset.pattail.strip(b"\0"):
        lines.append(f"  after the .PAT's terminator, {len(kickset.pattail)} bytes no source documents: {kickset.pattail.hex()}")
    return lines
def showlooked(path, directory):
    #Past the same validate() as softkick kick and by the same lookup, so it names the table a kick would take: a 256K ROM doubled into a 512K file ends on its checksum too.
    (image, found) = readrom(open(path, "rb").read())
    print(f"{path}: {found}")
    for rom in ([image[:RomUtils.EXTROMSIZE], image[RomUtils.EXTROMSIZE:]] if len(image) == 2 * RomUtils.EXTROMSIZE else [image]):
        validate(rom)
        for (where, said) in ((directory, f"in {directory}"), (kicktables(), f"shipped with this tool in {kicktables()}")):
            if where and (table := findtable(where, storedsum(rom))):
                data = open(os.path.join(where, table[0]), "rb").read()
                print(f"{table[0]}, {said}: {FORMATS[formatof(data, table[0])]}, for the {len(rom) // 1024}K ROM with checksum {storedsum(rom):#010x}")
                print("\n".join(describe(read(data, table[0]), rom)))
                break
        else:
            print(f"{directory} holds no table for the {len(rom) // 1024}K ROM with checksum {storedsum(rom):#010x}, and none shipped with this tool is for it." if directory else f"No table shipped with this tool is for the {len(rom) // 1024}K ROM with checksum {storedsum(rom):#010x}.")
    return
def runshow(args):
    if not args.files and not args.image:
        raise SystemExit("nothing to show: give files, or --image for the table softkick kick would take for it.")
    try:
        if not args.files:
            showlooked(args.image, args.tables)
        for path in args.files:
            data = open(path, "rb").read()
            kickset = read(data, path)
            print(f"{path}: {FORMATS[formatof(data, path)]}, for the image with checksum {kickset.checksum:#010x}")
            image = loadimage(args.image, kickset.checksum) if args.image else None
            print("\n".join(describe(kickset, image)))
    except ValueError as error:
        raise SystemExit(str(error))
    return 0
def runconvert(args):
    try:
        kicksets = [read(open(path, "rb").read(), path) for path in args.files]
        if not kicksets and not args.ours:
            raise SystemExit("nothing to convert: give files, or --ours with --image.")
        image = loadimage(args.image, kicksets[0].checksum if kicksets else None) if args.image else None
        kickset = merge(kicksets) if kicksets else None
        if args.ours:
            if image is None:
                raise SystemExit("--ours finds its patches in the image; give --image.")
            kickset = kickset or KickSet(storedsum(image))
            (made, missing) = ourpatches(image, args.maxlocmem, args.maxextmem, args.reset, overlay=args.dest is not None and overlaid(args.dest), sizer=args.dest is not None and insized(args.dest), extrom=args.extrom)
            for (name, writes) in made:
                kickset.patches += [("patch", where, value.to_bytes(width, "big")) for (where, value, width) in writes]
                print(f"  ours: {name}, {len(writes)} write(s)")
            for what in missing:
                print(f"  ours, left out: {what}")
        dropped = []
        kind = os.path.splitext(args.output)[1].lower()
        if kind == ".rtb":
            data = writertb(kickset)
            dropped += [f"{len(kickset.patches)} patch(es): an .RTB carries the relocation table alone"] if kickset.patches else []
        elif kind == ".pat":
            (data, dropped) = writepat(kickset, image, HOSTS.get(args.host))
        elif kind == ".kshd":
            data = writekshd(kickset, image).encode("latin-1")
            dropped += ["the relocation table: a .kshd names patches, and MakeKick takes the table from the .RTB"] if kickset.sites else []
        elif kind == ".kick":
            data = writekick(kickset, image)
        else:
            raise SystemExit(f"{args.output} does not end in .RTB, .PAT, .kshd or .kick, which is how the format is chosen.")
        open(args.output, "wb").write(data)
        print(f"{args.output}: {len(data)} bytes, for the image with checksum {kickset.checksum:#010x}")
        print("\n".join(describe(kickset)))
        for what in dropped:
            print(f"  not carried: {what}")
    except ValueError as error:
        raise SystemExit(str(error))
    return 0
def runfix(args):
    #Only the two readers: they say what is wrong with the file by ValueError, and a ValueError past them is a fault of ours, which keeps its traceback.
    try:
        (image, found) = readrom(open(args.image, "rb").read())
        print(f"{args.image}: {found}")
        (base, size, entry) = validate(image)
    except ValueError as error:
        raise SystemExit(f"{args.image}: {error}") from None
    patches = []
    for site in masksites(image):
        print(f"  {base + site:#08x}: 1.x's alert path taking an ExecBase above 64K")
    patches += maskpatches(masksites(image))
    (fixes, odd) = romfixsites(image)
    for (name, sites, old, new) in fixes:
        print(f"  {', '.join(f'{base + site:#08x}' for site in sites)}: {name}")
    patches += romfixpatches(fixes)
    for (name, count, wanted) in odd:
        print(f"  left alone: {name}, its faulty run being found {count} time(s) rather than {wanted}")
    if not patches:
        print(f"nothing to fix in {args.image}, so {args.output} was not written")
        return 1
    fixed = applypatches(image, image, storedsum(image), patches)
    open(args.output, "wb").write(fixed)
    print(f"wrote {args.output}: {size // 1024}K for {base:#x}, {len(patches)} byte(s) changed, checksum {storedsum(fixed):#010x} (was {storedsum(image):#010x})")
    return 0
