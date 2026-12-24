import sys
import os
import struct
from ..a500flash import A500Flash
from ..execlibrary import ExecLibrary
from ..kickimage import refuseemulator
from ..romutils import readrom, refusekeyed
from ._common import left, opensession
BANKSIZE = A500Flash.BANKWORDS * 2
CACR_EI = 0x0001
CACR_ED = 0x0100
READCACR = struct.pack(">IH", 0x4E7A0002, 0x4E73) #movec cacr,d0 / rte, run through Supervisor()
def hexint(text):
    return int(text, 0)
def register(subparsers):
    parser = subparsers.add_parser("a500flash", help="Identify and reprogram an A500Flash board. Needs Mode I, the board booted from its own kickstart ROM.")
    parser.add_argument("--allow-mode2", action="store_true", help="Permit Mode II, where the die is mapped over the kickstart. Only safe when the CPU is not fetching from the die at all, e.g. a soft-kicked machine running its kickstart from RAM. An erase or program stops the whole chip returning array data, both banks at once.")
    parser.add_argument("--chip", action="store_true", help="Put the snippets and the programming buffer in chip RAM, so every instruction fetch and buffer read contends with DMA. write and erase need it on a 68020 or better.")
    parser.add_argument("--delay", type=int, default=0, help="Delay count between flash bus cycles, in custom register reads. Default 0, enough for a 7MHz 68000.")
    sub = parser.add_subparsers(dest="flashcommand", required=True)
    identify = sub.add_parser("identify", help="Report the flash device, board mode and sector map.")
    identify.set_defaults(run=runidentify)
    crc = sub.add_parser("crc", help="Report the CRC-32 of each bank, or of each sector, as the Amiga sees it.")
    crc.add_argument("--bank", type=int, choices=(0, 1), help="Limit to one bank.")
    crc.add_argument("--sectors", action="store_true", help="Report per sector instead of per bank, flagging blank ones.")
    crc.set_defaults(run=runcrc)
    dump = sub.add_parser("dump", help="Read a bank back over serial and save it. Refuses to overwrite.")
    dump.add_argument("destination", help="Local path to write the image to.")
    dump.add_argument("--bank", type=int, choices=(0, 1), required=True, help="Bank to read.")
    dump.set_defaults(run=rundump)
    verify = sub.add_parser("verify", help="Compare the flash against an image without writing.")
    verify.add_argument("image", help="Image to compare against, taken as write takes it.")
    verify.add_argument("--bank", type=int, choices=(0, 1), help="Target bank. Not used with a 1 MB image, which fills both.")
    verify.add_argument("--readback", action="store_true", help="Also pull the flash back over serial and compare byte for byte.")
    verify.set_defaults(run=runverify)
    write = sub.add_parser("write", help="Program an image: 256 KB mirrored to fill a bank, 512 KB for one bank, or 1 MB for both.")
    write.add_argument("image", help="Image to program. A byte-swapped or word-swapped file is put back in the Amiga's order first, and a 1 MB one is taken extended ROM first, as emulators lay it out, the two ROMs exchanged if their RomTags show them the other way round.")
    write.add_argument("--bank", type=int, choices=(0, 1), help="Target bank. Not used with a 1 MB image, which fills both.")
    write.add_argument("--readback", action="store_true", help="After verifying by CRC, also pull the flash back over serial and compare byte for byte.")
    write.add_argument("--block-size", type=hexint, help="Bytes buffered on the Amiga per programming pass. Defaults to half the largest free block, capped at the image size and floored at 32768.")
    write.add_argument("--yes", action="store_true", required=True, help="Required to confirm a write.")
    write.set_defaults(run=runwrite)
    erase = sub.add_parser("erase", help="Erase a bank, one sector, or the whole device.")
    target = erase.add_mutually_exclusive_group(required=True)
    target.add_argument("--bank", type=int, choices=(0, 1), help="Erase this bank, sector by sector.")
    target.add_argument("--sector", type=int, metavar="SA", help="Erase one sector by its SA index, as listed by identify.")
    target.add_argument("--all", action="store_true", help="Erase the whole device, both banks at once.")
    erase.add_argument("--yes", action="store_true", required=True, help="Required to confirm an erase.")
    erase.set_defaults(run=runerase)
    return parser
def _loadimage(path):
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        refusekeyed(data)
        if not len(data) in (BANKSIZE // 2, BANKSIZE, BANKSIZE * 2):
            raise SystemExit(f"{path} is {len(data)} bytes; expected {BANKSIZE//2048} KB, {BANKSIZE//1024} KB or {BANKSIZE*2//1024} KB.")
        #The flash is programmed a word at a time by the CPU, so whatever order the file came in, the Amiga's is the one written.
        (data, found) = readrom(data)
        for bank in range(0, len(data), BANKSIZE):
            refuseemulator(data[bank:bank + BANKSIZE])
    except ValueError as error:
        raise SystemExit(f"{path}: {error}") from None
    print(f"{path}: {found}")
    return data
def _targets(args, data):
    if len(data) == (BANKSIZE * 2):
        if args.bank is not None:
            raise SystemExit("a 1 MB image fills both banks; do not pass --bank")
        #A 1 MB image holds the extended ROM first, so the base kickstart goes to bank0, which is what appears at $F80000 in Mode II.
        return list(enumerate([data[BANKSIZE:], data[:BANKSIZE]]))
    if args.bank is None:
        raise SystemExit("an image smaller than 1 MB needs --bank")
    return [(args.bank, data)]
def _describe(data):
    (sig, entry) = struct.unpack(">II", data[:8])
    (ver, rev) = struct.unpack(">HH", data[12:16])
    return f"sig {sig:08x} entry {entry:08x} version {ver}.{rev}"
def _checkcaches(session, args, programs):
    #CACR is restored on every debugger entry, so it cannot be changed from here: all this can do is refuse a state the flash routine cannot survive.
    #programs: the command writes or erases.
    execlib = session.execlib
    amiga = session.amiga
    attnflags = amiga.peek16(execlib.base + execlib.AttnFlags)
    #A 68000 or 68010 has no cache and no CACR to read.
    if execlib.cputype() in ("68000", "68010"):
        return False
    cacr = amiga.callargs(addr=execlib.base - 30, a5=session.snip.getaddr(READCACR), a6=execlib.base, result="d0")
    print(f"AttnFlags {attnflags:#x}, CACR {cacr:08x}: instruction cache {'on' if cacr & CACR_EI else 'off'}, data cache {'ON' if cacr & CACR_ED else 'off'}", file=sys.stderr)
    if cacr & CACR_ED:
        #Status polling would read stale data and the loop either hangs or falsely reports success.
        raise SystemExit(f"CACR {cacr:08x}: the data cache is enabled and the flash window is not marked cache-inhibited. Status polling would read stale data. Refusing.")
    if programs and not args.chip:
        #Measured on a 68030 accelerator: from fast RAM a write dies within a word or two at any --delay and an erase misses most sectors, from chip RAM both complete at --delay 0. Reads work from either.
        raise SystemExit("On a 68020 or better, write and erase need --chip: run from fast RAM, they outrun the device. Refusing.")
    return True
def _openflash(args, programs=False):
    memflags = ExecLibrary.MEMF_CHIP if args.chip else 0
    session = opensession(args, memflags=memflags)
    try:
        cached = _checkcaches(session, args, programs)
        if args.chip:
            print(f"snippets and buffer in chip RAM (MEMF_CHIP), chip free {hex(session.execlib.AvailMem(ExecLibrary.MEMF_CHIP))}", file=sys.stderr)
        flash = A500Flash(debugger=session.amiga, snippets=session.snip, execlib=session.execlib, debug=args.debug, allowmode2=args.allow_mode2, memflags=memflags)
        try:
            flash.detect()
        except ValueError as error:
            raise SystemExit(str(error)) from None
        print(f"Board in Mode {'II' if flash.mode == 2 else 'I'}")
        print(f"Device: {flash.name} ({flash.id:08x}), {sum(flash.sectormap)*2//1024} KB, {len(flash.sectormap)} sectors")
    except BaseException:
        session.close()
        raise
    return (session, flash, cached)
def _closeflash(session, cached):
    #Clear the instruction cache so nothing runs a stale line from a window that was just reprogrammed.
    if cached:
        session.execlib.ClearCacheU()
    session.close()
    print(left(session), file=sys.stderr)
    return
def _blank(session):
    return session.snip.keysum(b"\xff" * BANKSIZE)
def _verifyblank(session, flash, targets):
    #An unerased word whose top bit is set reads DQ7 exactly like a finished erase, so polling cannot tell that from a command the device never saw. The readback can.
    for (chipoffset, words, what) in targets:
        if flash.crc(chipoffset, words) != session.snip.keysum(b"\xff" * (words * 2)):
            raise SystemExit(f"{what} still reads back non-blank: the erase did not take, though the device reported it finished.")
    return
def _bankcrcs(session, flash):
    blank = _blank(session)
    for bank in range(len(A500Flash.BANKS)):
        crc = flash.bankcrc(bank)
        print(f"bank{bank} crc32 {crc:08x}{' (blank)' if crc == blank else ''}")
    return
def runidentify(args):
    (session, flash, cached) = _openflash(args)
    try:
        if flash.mode == 2:
            print("Mode II: flash bank0 at $F80000 over the kickstart, bank1 at $E00000, $F00000 unmapped")
        else:
            print("Mode I: kickstart ROM at $F80000, flash bank0 at $E00000, bank1 at $F00000")
        for bank in range(len(A500Flash.BANKS)):
            sectors = flash.sectors(bank)
            last = sectors[-1][0] + sectors[-1][1] - 1
            print(f"bank{bank} @ {hex(flash.window(bank))}: chip words {sectors[0][0]:05x}-{last:05x}, {len(sectors)} sectors {[hex(s) for (o, s) in sectors]}")
    finally:
        _closeflash(session, cached)
    return 0
def runcrc(args):
    (session, flash, cached) = _openflash(args)
    try:
        if not args.sectors:
            _bankcrcs(session, flash)
        else:
            for (index, (offset, size)) in enumerate(flash.sectors()):
                if args.bank is not None and not (args.bank * A500Flash.BANKWORDS) <= offset < ((args.bank + 1) * A500Flash.BANKWORDS):
                    continue
                crc = flash.crc(offset, size)
                print(f"SA{index:<2} {offset:05x}-{offset+size-1:05x} {size*2//1024:>3} KB crc32 {crc:08x}{' (blank)' if crc == session.snip.keysum(bytes([0xFF]) * (size * 2)) else ''}")
    finally:
        _closeflash(session, cached)
    return 0
def rundump(args):
    if os.path.exists(args.destination):
        raise SystemExit(f"{args.destination} already exists; refusing to overwrite a dump")
    (session, flash, cached) = _openflash(args)
    try:
        print(f"Reading bank{args.bank} back over serial...", file=sys.stderr)
        dumped = flash.readback(args.bank * A500Flash.BANKWORDS, A500Flash.BANKWORDS)
        #bankcrc() is computed on the Amiga off the die, so comparing it here checks the serial transfer as well as the read.
        crc = flash.bankcrc(args.bank)
        with open(args.destination, "wb") as fh:
            fh.write(dumped)
        print(f"wrote {len(dumped)} bytes to {args.destination}")
        matched = session.snip.keysum(dumped) == crc
        print(f"bank{args.bank} crc32 {crc:08x} on the Amiga, {session.snip.keysum(dumped):08x} for the file: {'MATCH' if matched else 'MISMATCH, do not trust this dump'}")
    finally:
        _closeflash(session, cached)
    return 0 if matched else 1
def _report(session, flash, args, image):
    matched = True
    for (bank, data) in _targets(args, image):
        expected = flash.bankdata(data)
        crc = flash.bankcrc(bank)
        matched = matched and crc == session.snip.keysum(expected)
        print(f"bank{bank} crc32 {crc:08x}, image {session.snip.keysum(expected):08x}: {'MATCH' if crc == session.snip.keysum(expected) else 'MISMATCH'}")
        if args.readback:
            actual = flash.readback(bank * A500Flash.BANKWORDS, A500Flash.BANKWORDS)
            matched = matched and actual == expected
            print(f"bank{bank} readback: {'MATCH' if actual == expected else 'MISMATCH'}")
    return matched
def runverify(args):
    image = _loadimage(args.image)
    _targets(args, image) #reject a bad size or bank now, before anything reaches the bus
    (session, flash, cached) = _openflash(args)
    try:
        matched = _report(session, flash, args, image)
    finally:
        _closeflash(session, cached)
    return 0 if matched else 1
def runwrite(args):
    image = _loadimage(args.image)
    _targets(args, image)
    if args.block_size is not None and (args.block_size < 2 or args.block_size % 2):
        raise SystemExit(f"--block-size must be a whole number of words; {args.block_size:#x} programs nothing and never advances")
    (session, flash, cached) = _openflash(args, programs=True)
    try:
        note = flash.headernote(image if len(image) != (BANKSIZE * 2) else image[:BANKSIZE])
        if note:
            print(f"Note: {note}", file=sys.stderr)
        blank = _blank(session)
        targets = _targets(args, image)
        #Every target is checked before any is written: a two-bank image must not modify bank0 and then discover bank1 is not blank.
        for (bank, data) in targets:
            if flash.bankcrc(bank) != blank:
                raise SystemExit(f"bank{bank} is not blank. Erase it first: a500flash erase --bank {bank} --yes")
        for (bank, data) in targets:
            print(f"Writing {len(data)//1024} KB to bank{bank}: {_describe(data)}", file=sys.stderr)
            flash.program(bank * A500Flash.BANKWORDS, flash.bankdata(data), delay=args.delay, blocksize=args.block_size)
        matched = _report(session, flash, args, image)
    except (ValueError, IOError) as error:
        raise SystemExit(str(error)) from None
    finally:
        _closeflash(session, cached)
    return 0 if matched else 1
def runerase(args):
    (session, flash, cached) = _openflash(args, programs=True)
    try:
        if args.all:
            print("Erasing the whole device...", file=sys.stderr)
            flash.erasechip(delay=args.delay)
            print("Chip erased.")
            verify = [(bank * A500Flash.BANKWORDS, A500Flash.BANKWORDS, f"bank{bank}") for bank in range(len(A500Flash.BANKS))]
        elif args.sector is not None:
            allsectors = flash.sectors()
            if not 0 <= args.sector < len(allsectors):
                raise SystemExit(f"sector index must be 0..{len(allsectors)-1}")
            (offset, size) = allsectors[args.sector]
            print(f"Erasing SA{args.sector}: chip words {offset:05x}-{offset+size-1:05x} ({size*2//1024} KB)...", file=sys.stderr)
            flash.erasesector(offset, delay=args.delay)
            verify = [(offset, size, f"SA{args.sector}")]
        else:
            print(f"Erasing bank{args.bank}...", file=sys.stderr)
            flash.erasebank(args.bank, delay=args.delay)
            verify = [(args.bank * A500Flash.BANKWORDS, A500Flash.BANKWORDS, f"bank{args.bank}")]
        _bankcrcs(session, flash)
        _verifyblank(session, flash, verify)
    except (ValueError, IOError) as error:
        raise SystemExit(str(error)) from None
    finally:
        _closeflash(session, cached)
    return 0
