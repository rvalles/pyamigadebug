import sys
import argparse, gzip, os, struct, time
from ..hunkfile import HUNK_BSS, HUNK_HEADER, MEMF_KICK, flatten, memflags, parse
from ..kickfile import findtable, read, readtable, resolve
from ..kickimage import EXTBASE, SUMOFFSET, execentry, imageversion, isaros, placeexec, relocate, relocatepair, storedsum, validate
from ..kickpatch import EXTROMBASE, mmuwrites, rebootpatches, rebootsites, WACKBANNER, applypatches, c0patches, c0sites, extrompatches, extromsites, insized, keymappatches, keymapsites, maskpatches, masksites, ovlpatches, wackmaskpatches, wackmasksites, ovlsites, resetpatches, resetsites, romfixpatches, romfixsites, warmgatepatches, warmgatesites
from ..resources import asmdata, kicktables
from ..romutils import RomUtils, readrom, residents
from ..softkick import ECSDENISEID, ESCAPECHAR, ESCAPEFRAMES, KICKWINDOW, LISAID, MEMTYPES, RAWIOSERPER, RETRIES, RETRYFRAMES, SETPATCHADVICE, Refused, SoftKick, earlyram, kickidentity, overlaid
from ..stublayout import KICKMMU68030, KICKMMU68040, KICKMMU_ENTRY, KICKMMU_HEADERSIZE, KICKMMU_ROOT, KICKMMU_SIZE, CHECKCRC32, CHECKFLETCHER, KICKBLOCK_TAGS, KICKGUARDENTRIES, KICKGUARDPROGRESS, KICKGUARD_CAPTURE, KICKGUARD_ROMTAG, KICKMASK, MEMLIST_ME, COLDKICKPROGRESS, COLDKICKSTEP, COLDKICKTRAIL, KICKBLOCKSIZE, KICKCLAIMASIDEBIT, KICKCLAIMEARLYBIT, KICKCLAIMENTRIES, KICKCLAIMFAILMARK, KICKCLAIMMARK, KICKCLAIMPRI, KICKCLAIMPROGRESS, KICKRESIDENTEARLYPRI, KICKRESIDENTPROGRESS, MEMHEADERSIZE, KICKCLAIMLATEPRI, KICKCLAIMLATEBIT, KICKCLAIM_LATETAG
from ..hdunit import beforereset, shutdisks
from ._common import opensession
from .info import AROSEXEC, mmuregs
#Big enough that the per-chunk CRC is not the cost, small enough that one bad chunk does not redo the whole image.
BLOCKSIZE = 0x10000
DRYRUNHELP = "Go through every check and computation and print what a real run would do, stopping short of anything the next reset reads: nothing is armed, registered or written over the board, there is no reset, and what the run reserved is given back."
def register(subparsers):
    parser = subparsers.add_parser("softkick", help="Boot the Amiga from a kickstart image in RAM instead of from its ROM.")
    sub = parser.add_subparsers(dest="softkickcommand", required=True)
    #What a kick of an image file and a kick of the socket ROM's own image share: where it goes and how the stub is armed.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dest", type=lambda text: int(text, 0), help="Where to put it. Defaults to the top of the memory chosen by --memtype, aligned to the image size, with the kick block below it, and under a 68030's MMU its 4K area between the two.")
    common.add_argument("--memtype", choices=MEMTYPES, help=f"Force which kind of memory the image goes in. Automatic otherwise, preferring {' > '.join(MEMTYPES)}, and passing over memory on a board the kick stub cannot give its address at the reset, since the image would then be nowhere in the address space when the stub looks for it. Forcing a kind that has only such memory is refused.")
    common.add_argument("--frames", type=int, default=ESCAPEFRAMES, help=f"The escape window's length in counts of the beam reaching line 0 or line 256, two a frame. Defaults to {ESCAPEFRAMES}, {ESCAPEFRAMES / 100:.2f}s at 50 Hz.")
    common.add_argument("--escape-char", type=lambda t: int(t, 0), default=ESCAPECHAR, help=f"The character that makes the stub stand aside. Defaults to {ESCAPECHAR:#04x}, chosen above 0x80 because 0x7f and 0xed are poked at boot for other reasons.")
    common.add_argument("--serper", dest="kickserper", type=int, default=RAWIOSERPER, help=f"SERPER the stub sets before its escape window. Defaults to {RAWIOSERPER}, which is what RawIOInit sets and therefore what the debug link is using.")
    common.add_argument("--block", type=lambda t: int(t, 0), help="Put the kick block at this address instead of directly below the image. Chip RAM answers from reset, where autoconfig fast RAM only exists once expansion.library has configured it, so a block there is readable when ColdCapture runs whatever the expansion bus is doing.")
    common.add_argument("--stub-debug", action="store_true", help="Make the stub and the resident name every step of themselves on the serial port, since a boot that goes wrong afterwards leaves no other witness. Stub: K entered, R a check attempt failed, S the retries are spent, X stood aside, E handing back to the ROM, H jumping into the image. Resident: M the KickTag hook ran, A re-armed, N stood aside. Not Debug(): there is no task or stack for it that early, and calling it kills the machine.")
    common.add_argument("--cool-debug", action="store_true", help="Point CoolCapture at a Debug() in the kick block, so the KICKED kickstart drops into the debugger partway through its own startup: with exec up, the serial initialised, and before the resident walk. That is the window a kicked boot dies in, and ColdCapture is too early for Debug() to survive. Registers are preserved and the return taken properly, so resuming carries the boot on. NOTE it also fires on an ordinary ROM boot if the kick is escaped or refused, until softkick unkick.")
    common.add_argument("--retries", type=int, help=f"Check attempts beyond the first, when the image is somewhere that may not answer yet. A failure at ColdCapture usually means the memory is not there rather than that the image is bad. Defaults to {RETRIES} for an image in fast RAM and to 0 for one in chip or slow, which answer immediately.")
    common.add_argument("--retry-frames", type=int, default=RETRYFRAMES, help=f"Counts between check attempts, two a frame. Defaults to {RETRYFRAMES}, {RETRYFRAMES / 100:.2f}s at 50 Hz. The escape character, ESC and the left button are polled throughout, so retrying never makes the machine harder to reach.")
    common.add_argument("--one-shot", action="store_true", help="Boot the image once and then go back to the ROM. By default the kick is PERSISTENT: the resident puts the stub back in ColdCapture on every boot, so the machine keeps coming up on the image until it is unkicked, escaped or powered off. One-shot also clears the Kick triple, which persistence deliberately leaves in place.")
    common.add_argument("--noaddmem", action="store_true", help="Do not have the resident re-add the autoconfig memory. A kick then comes up with chip RAM only, as it did before the resident existed, and softkick restoremem is the way back.")
    common.add_argument("--inheader", action="store_true", help="End the header of a board the kick's resident re-adds at the board's top, with what the kick holds there inside it and out of its free list, as an MMU setup that maps RAM by the memory list needs: taken unasked for a 3.2 image, whose mmu.library does, and for AROS. Otherwise that header ends below what the kick holds, which is then in no header, as a ROM is, and out of the way of an old program that takes the top of a header without allocating.")
    common.add_argument("--nofix", action="store_true", help="Leave out our in-image fixes for ROM faults, which a kick of a kickstart 33 to 40 image otherwise writes (kickfile fix's): for an image burnt by an earlier --save, or to run the ROM's own code.")
    method = common.add_mutually_exclusive_group()
    method.add_argument("--crc32", action="store_true", help="Check the image by CRC-32 at every reset, whatever the CPU. By default a 68000 or 68010 gets Fletcher-64W, about 1s per 512K at 7 MHz against CRC-32's 4s, and anything faster CRC-32.")
    method.add_argument("--fletcher", action="store_true", help="Check the image by Fletcher-64W at every reset, whatever the CPU.")
    common.add_argument("--reset", action="store_true", help="Reboot through the debugger once armed. Without it the machine is left halted in the debugger, which is where softkick loadmodule has to run before that reset. Under DOS each disk filesystem first writes out its buffers, and a volume still validating after 10s leaves the reset to the next one, with exit status 1.")
    common.add_argument("--dry-run", action="store_true", help=DRYRUNHELP)
    kick = sub.add_parser("kick", parents=[common], help="Put a kickstart image in RAM, mapped by a 68030's MMU over the ROM or relocated, and arm ColdCapture so the next reset boots it.")
    kick.add_argument("image", nargs="?", help="Kickstart image: 256K or 512K as it would be burnt into a ROM, or 1 MB as emulators take it, the extended ROM first and the kickstart ROM second, kicked as IMAGE with --ext would be; a byte-swapped or word-swapped file is put back in the Amiga's order first. Or a hunk ROM such as AROS's aros.rom.gz, gzipped or not, which its own relocations place. AROS is kicked only in that form. Left out with --exec, the physical ROM's own modules run on exec 45.20 instead.")
    kick.add_argument("--table", help="Relocation table for exactly this image, an SKick .RTB or an MKick .kick. A ROM image needs one unless --tables or the tables shipped with this tool hold one for it, and a hunk ROM refuses one. Its header names the image checksum it belongs to and a mismatch is refused.")
    kick.add_argument("--ext", metavar="FILE", help="The extended ROM of a 1 MB ROM, built for $E00000, kicked together with IMAGE as its kickstart ROM: one 1 MB image with this one first, each relocated by its own table, entered through this one's header as a 1 MB ROM is.")
    kick.add_argument("--ext-table", metavar="FILE", help="Relocation table for the extended ROM, from --ext or a 1 MB IMAGE, an SKick .RTB or an MKick .kick, needed unless --tables or the tables shipped with this tool hold one for it.")
    kick.add_argument("--tables", metavar="DIR", default=os.environ.get("AMIGADEBUG_TABLES"), help="A directory of relocation tables, SKick .RTB and MKick .kick files, to take the table from for each ROM given no --table or --ext-table: the one whose checksum is that ROM's, as C:softkick finds one in DEVS:Kickstarts. Defaults to $AMIGADEBUG_TABLES. The tables shipped with this tool are asked after it, and alone without it.")
    kick.add_argument("--patch", action="append", default=[], help="A patch set for exactly this image, an SKick .PAT or an MKick .kshd or .kick, applied after relocation and before the checksum is recomputed. Repeatable, and later sets win where they overlap. No kickstart needs one: the patches a kick depends on, 1.2's and 1.3's ExecBase gate among them, are found in the image and applied without a file. A .kshd's patch1 and patch2 are conditional on the HOST kickstart, not the image, so the running one decides.")
    kick.add_argument("--exec", metavar="FILE", help="BoingBag 2's exec 45.20, for a 3.1 IMAGE to run on in place of its own exec 40, every other module still the image's: this machine's build of it alone, or BoingBag 2's DEVS:AmigaOS ROM Update, whose entry holding that build is taken. A machine whose socket ROM tests the A3000/A4000 cold-boot flag takes the A4000 build where AGA's Lisa answers DENISEID, the A3000 build where ECS Denise does, and is refused where neither does; any other machine takes the A600 and A1200 build, which serves 3.1's 40.63, the A500's, A600's and A2000's, and 40.68, the A1200's. An A4000T is given the A4000 build, as BoingBag 2's own update does there. Untested though not refused: another kickstart 40, and an A3000 on a boot ROM without that test, 34.5, 36.16, 36.143 or 36.207, which is given the A600 and A1200 build. Its header's version.revision is set as BoingBag 2's SetPatch sets it, so Version says Kickstart 45.57. It goes in the highest-ranked memory the stub reaches at a reset, as --memtype ranks it, wherever the image goes; its range table names the image where it named the physical ROM and ends there, its alert.hook joins KickTagPtr's list, and at every reset the stub checks it after the image and enters it in the image's stead. The image itself is left as it is, so --save writes the same file with or without it. Without IMAGE it runs the physical ROM's own modules, where the stub checks the ROM's header too and softkick loadmodule adds modules on top. Another build, another machine's, a copy whose CRC-32 is not its build's file's, or an image or physical ROM other than a 512K kickstart 40, is refused before anything on the Amiga changes.")
    kick.add_argument("--force", action="store_true", help="Kick even when the running kick holds this image already, with the same --patch files and --nofix, which otherwise leaves it running and resets nothing.")
    inflash = kick.add_mutually_exclusive_group()
    inflash.add_argument("--save", metavar="FILE", help="Write the image as this kick would place it at --dest, relocated and patched, to FILE and stop, changing nothing on the Amiga: for burning into flash that answers at --dest, then kicking with --inplace. Several patches depend on the host ROM, so save on the host that will run the kick.")
    inflash.add_argument("--inplace", action="store_true", help="The image is already at --dest, burnt there from --save: check on the Amiga that it is exactly the image this kick would place, then build the block and arm without uploading anything. A kick from flash costs no RAM but the block.")
    mmu = kick.add_mutually_exclusive_group()
    mmu.add_argument("--relocate", action="store_true", help="On a 68030 whose MMU translates, relocate the image as on any other CPU, with the MMU write protecting it where it lies, rather than map it over the ROM unrelocated.")
    mmu.add_argument("--no-mmu", dest="nommu", action="store_true", help="Leave the MMU alone: the image relocated and unprotected, as on any other CPU.")
    mmu.add_argument("--mmumap", action="store_true", help="Kick only as an image the MMU maps over the ROM, unrelocated, which takes no table: refused wherever this kick would relocate instead, as on anything but a 68030 whose MMU translates.")
    kick.set_defaults(run=_dryable(runkick), rom=None)
    fast = sub.add_parser("fastrom", parents=[common], help="Kick the socket ROM's own image from RAM, mapped by the MMU over itself, a 1 MB ROM's extended half at $E00000 included, where its code runs several times faster than from the ROM: a 68030 whose MMU translates.")
    fast.set_defaults(run=_dryable(runfastrom))
    maprom = sub.add_parser("maprom", help="Write a kickstart image over the RAM a Blizzard board's MapROM shows in the ROM window, and reset into it: no stub, relocation table or ColdCapture, and the image stays there through every reset until the machine is switched off or another image is written. Needs a 68020 or 68030 with its MMU off, and MapROM on. Under DOS each disk filesystem first writes out its buffers, and a volume still validating after 10s leaves the board's RAM unwritten, with exit status 1.")
    maprom.add_argument("image", help="Kickstart image: 256K or 512K, built for the ROM window, as it would be burnt into a ROM; a byte-swapped or word-swapped file is put back in the Amiga's order first. A 256K image fills the 512K window twice, as its ROM would; of a 1 MB ROM the kickstart half is taken, as the board's own copy takes it.")
    maprom.add_argument("--patch", action="append", default=[], help="A patch set for exactly this image, an SKick .PAT or an MKick .kshd or .kick, applied before the checksum is recomputed. Repeatable, and later sets win where they overlap.")
    maprom.add_argument("--nofix", action="store_true", help="Leave out our in-image fixes for ROM faults, which a kickstart 33 to 40 image otherwise gets, as from softkick kick.")
    maprom.add_argument("--exact", action="store_true", help="Write the image exactly as the file holds it, with no keymap patch, patch set or ROM fix, so the window can be put back byte for byte, as to the board's own copy of the socket ROM; ROM-Wack's command keymap is then left as that ROM has it.")
    maprom.add_argument("--force", action="store_true", help="Write the image and reset even where the ROM window holds exactly this image already, which is otherwise left as it is with no reset.")
    maprom.add_argument("--dry-run", action="store_true", help=DRYRUNHELP)
    maprom.set_defaults(run=_dryable(runmaprom))
    load = sub.add_parser("loadmodule", help="Put an m68k resident module in the kick block and register it, so it runs on every kicked boot. Run it AFTER softkick kick: arming rewrites the block and drops whatever was loaded.")
    load.add_argument("modules", nargs="+", metavar="module", help="An Amiga executable, or a flat position-independent binary. Either way it must contain a Resident structure -- the $4AFC matchword with rt_MatchTag pointing at itself -- and it is placed in the block's free space and relocated to where it lands. Several are registered in order, and each is checked before any is registered.")
    load.add_argument("--pri", type=int, help="Override rt_Pri, for one module. The KickTag list is merged into ResModules and re-sorted by priority, so this decides when the module runs. expansion.library is 110 on every kickstart we have, and our memory resident sits at 109 just under it.")
    load.add_argument("--type", dest="modtype", type=int, help="Override rt_Type, for one module. 0 is NT_UNKNOWN, matching the ROM residents that merely run code.")
    load.add_argument("--resident", action="append", help="Register only the Resident with this rt_Name, for one file that carries more than one, all of which are registered without it. Given again, each named Resident is registered from the one body, which only a kick block takes. The others stay in the body, unregistered.")
    load.add_argument("--downgrade", action="store_true", help="Register a module the running kickstart's own Resident of that name would beat, which is refused without it: exec keeps a newcomer only with a higher rt_Version, or the same and an rt_Pri at least as high, so its rt_Version is raised to the ROM one's and its rt_Pri to at least the ROM one's.")
    load.add_argument("--reset", action="store_true", help="Reset once the modules are registered, but only where one of them does not run yet. A module whose name and IdString the tag array holds already, from an earlier load, is left as it is, so the same command can be given on every boot. Under DOS each disk filesystem first writes out its buffers, and a volume still validating after 10s leaves the reset to the next one, with exit status 1.")
    load.add_argument("--memtype", choices=MEMTYPES, help=f"Put the module's BODY in this kind of memory, on its own and named by nothing the incoming exec AllocAbs's, with its RomTag split off into memory exec can read at cold start. That is the only way to reach FAST, which is in no MemHeader when exec walks KickMemPtr: naming a region there fails one AllocAbs and discards every kick tag, silently. It lifts the block's ceiling for the other kinds too, since the body no longer has to fit the free space. The body is claimed on the next boot by a resident of ours at priority {KICKCLAIMPRI} -- one below the 109 that re-adds the board, two below expansion.library's 110 -- and against the ROM tried again at {KICKCLAIMLATEPRI} when its memory was not listed yet, as a board whose own code lists its RAM at diag init's 105 leaves it. That caps a module placed this way at rt_Pri {KICKCLAIMPRI - 1} in a kick block and {KICKCLAIMLATEPRI - 1} against the ROM, because until then its body may still be free memory. Under a kick whose image carries our RTF_SINGLETASK RomTag it is claimed as soon as that tag has listed the boards, before exec's own init allocates from them. Omit it and the module goes where it always has: the kick block when a kick is armed, a chip chunk of its own against the ROM.")
    load.add_argument("--stub-debug", action="store_true", help=f"Make the claimer say what it did on the serial port, which at RTF_COLDSTART is the only witness there is: {KICKCLAIMMARK:#04x} on entry, and {KICKCLAIMFAILMARK:#04x} if a body was already owned and its module had to be neutered. Against the ROM it also makes the module guard it installs send its marks at ColdCapture: Q on entry, V when every check matched, Z on an escape, D when a body's check did not match.")
    check = load.add_mutually_exclusive_group()
    check.add_argument("--nocheck", action="store_true", help="Against the ROM, leave this module's body out of the guard's check (Fletcher-64W on a 68000 or 68010, CRC-32 on anything faster), for a module that changes its own body, as kickfault and the faulty crashers do. The guard's escape still covers it. Ignored under a kick, which has no guard.")
    check.add_argument("--crc32", action="store_true", help="Against the ROM, check bodies by CRC-32 whatever the CPU. It is the method of a guard this load installs; a guard already there checks every body its own way, and asking it for another is refused. Ignored under a kick, which has no guard.")
    check.add_argument("--fletcher", action="store_true", help="Against the ROM, check bodies by Fletcher-64W whatever the CPU, as --crc32 does for CRC-32.")
    load.add_argument("--dry-run", action="store_true", help=DRYRUNHELP)
    load.set_defaults(run=_dryable(runloadmodule))
    prep = sub.add_parser("prepare", help="Reboot once with ExecBase moved into chip and MaxExtMem zeroed, so the machine comes back with NO external memory and the whole slow bank is free for an image to occupy outright. A 512K bank is exactly a 512K image, and only exec's own structures were ever in the way. It reboots through the debugger as soon as it is armed, since nothing else is meant to happen first. Only a 1.x socket ROM running a 1.x exec keeps the change: under 2.x or later it refuses and does not reboot.")
    prep.add_argument("--chip", action="store_true", help="Cut chip instead, for a 1.x host with chip and nothing else: 1 MB or 2 MB to 512K, so a 512K image fits above, or 512K to 256K for a 256K one. 1.x keeps a MaxLocMem of $80000 or $40000, so the host comes back with its stack at $7E800 or $3E800 instead of on top of the only place the image fits, and the chip above in no MemHeader. The chip it hides is recorded under its old top, and kick puts the image at the top of it, with the block below when it fits there. No stub is armed, and the cut lasts until unkick or a hard reboot. A 2.x or 3.x host sizes chip itself on every boot and would not keep it, so it is refused there; it needs no prepare for this anyway.")
    prep.add_argument("--block", type=lambda t: int(t, 0), help="Put the kick block here instead of at the top of chip. It cannot go in slow: that is the memory being taken away.")
    prep.add_argument("--stub-debug", action="store_true", help="Make the stub name its steps on the serial port. A prepare boot sends K then P.")
    prep.add_argument("--frames", type=int, default=ESCAPEFRAMES, help=f"The escape window's length in counts, two a frame. Defaults to {ESCAPEFRAMES}, {ESCAPEFRAMES / 100:.2f}s at 50 Hz; holding the left button alone, tapping ESC or sending the escape character during it stands the prepare aside.")
    prep.add_argument("--escape-char", type=lambda t: int(t, 0), default=ESCAPECHAR)
    prep.add_argument("--serper", dest="kickserper", type=int, default=RAWIOSERPER)
    prep.add_argument("--dry-run", action="store_true", help=DRYRUNHELP)
    prep.set_defaults(run=_dryable(runprepare))
    unkick = sub.add_parser("unkick", help="Clear ColdCapture so the next reset boots the ROM again.")
    unkick.set_defaults(run=rununkick)
    status = sub.add_parser("status", help="Report where the running kickstart lives and whether a kick is armed.")
    status.set_defaults(run=runstatus)
    restore = sub.add_parser("restoremem", help="Re-add the autoconfig memory a kick loses, from the board table the kick left on the Amiga.")
    restore.set_defaults(run=runrestore)
    return parser
def runrestore(args):
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        (block, info) = kicker.findstub()
        if block is None:
            raise SystemExit("no kick stub below the running kickstart, so there is no board table to restore from.")
        (added, skipped, present, silent) = kicker.restore(block, info["base"], info["size"], (info["exec"], info["execsize"]))
        for board in present:
            print(f"left {board['base']:#010x}..{board['base'] + board['size']:#010x} alone: it is already in the memory list, and adding it again would hand its memory out twice")
        for (board, top) in added:
            print(f"re-added {board['base']:#010x}..{top:#010x} pri {board['pri']} attributes {board['attributes']:#06x} '{board['name']}'"
                  + (f"   (truncated from {board['base'] + board['size']:#010x} to clear the image)" if top != board['base'] + board['size'] else ""))
        for board in skipped:
            print(f"skipped {board['base']:#010x}: nothing left of it once the image is cleared")
        for board in silent:
            print(f"left {board['base']:#010x}..{board['base'] + board['size']:#010x} out: nothing answers at its base, so no board has that address now, and a header laid there would break the memory list")
        for head in kicker.executil.memheaders():
            print(f"  memory now {head['lower']:#010x}..{head['upper']:#010x} free {head['free']:#x}")
    finally:
        session.close()
    return 1 if silent else 0
def _report(session, kicker):
    #exec's own name string is inside the running kickstart, so its 512K window is where the machine is executing from, and the image's own size says where in it.
    window = kicker.runningkick()
    (base, size) = kicker.runningimage()
    #A relocated image is found by its own size field, so whether the MMU protects it is asked of the stub that names it.
    protected = kicker.area is not None or (not kicker.mapped and 0x01000000 <= base and (info := kicker.findstub()[1]) is not None and kicker.areaof(info["base"]))
    medium = "RAM, mapped by the MMU over the ROM, so a soft kick is live" if kicker.mapped else "RAM, write protected by the MMU, so a soft kick is live" if protected else "the ROM" if 0x00F80000 <= base < 0x01000000 else "flash or extended ROM space, so a soft kick from it is live" if 0xE00000 <= base < 0xE80000 or 0xF00000 <= base < 0xF80000 else "RAM, so a soft kick is live"
    print(f"running kickstart: {base:#x}{f', {size // 1024}K' if size else ''}, {medium}")
    (vector, mine) = kicker.armed()
    if not vector:
        print("ColdCapture: clear, so the next reset boots normally")
    elif (guard := kicker.guardinfo(vector - KICKGUARD_CAPTURE)):
        print(f"ColdCapture: {vector:#x}, the module guard at {guard['base']:#x}, so the next reset opens its escape window and checks {guard['count']} body(s) by {kicker.checkname(guard['method'])}")
    elif not mine:
        print(f"ColdCapture: {vector:#x}, which is NOT one of our stubs.{kicker.setpatchexec()}")
    else:
        print(f"ColdCapture: {vector:#x}, armed for {(mine['span'] if mine['exec'] else mine['size']) // 1024}K at {mine['base']:#x}, escape {mine['escape']:#04x} for {mine['frames']} counts ({mine['frames'] / 100:.2f}s at 50 Hz) at serper {mine['serper']}")
    if kicker.execlib.version < 45 and kicker.romupdate():
        print(f"AmigaOS 3.9's ROM update is installed, and the SetPatch that installed it will install it again on a kicked system, which can leave it rebooting over and over. {SETPATCHADVICE}")
    #A boot that did not kick leaves its reason in the stub, which outlives ColdCapture because the reset clears the vector but not the block below the image.
    (block, info) = kicker.findstub()
    if info:
        print(f"last kick attempt, from the stub at {block:#x}: {COLDKICKPROGRESS.get(info['progress'], info['progress'])} on entry {info['boots']} after {info['attempts']} {kicker.checkname(info['method'])} attempt(s) of {info['retries'] + 1}, ExecBase at handover {info['sysbase']:#x}, its ChkBase {info['chkbase']:#010x} ({'the ROM had it right' if info['chkbase'] == ((~info['sysbase']) & 0xFFFFFFFF) else 'NOT ~ExecBase'})")
        #A board that has not been given an address answers in autoconfig space, which is what a fast-RAM image sitting on an unconfigured board looks like from inside the stub.
        if info["configured"]:
            print(f"  and gave {info['configured']} board(s) the address the kick recorded, before checking the image")
        if info["exec"]:
            print(f"  its exec, placed by kick --exec, at {info['exec']:#x}..{info['exec'] + info['execsize']:#x}, checked after the image and entered in its stead")
        if info["resets"]:
            print(f"  having reset {info['resets']} time(s) since the kick because the socket ROM had configured the boards before ColdCapture")
        if (board := kicker.autoconfig(info["autocfg"])):
            print(f"  $E80000 read {info['autocfg']:#010x} at ColdCapture: er_Type {board['type']:#04x}, a Zorro II"
                  f" {'memory ' if board['memory'] else ''}board asking for {board['size'] // 1024}K and still waiting for an address")
            if info["progress"] == 4:
                print("  which is why the image failed its check: its memory does not exist yet. Retrying cannot reach an unconfigured board.")
        if (resident := kicker.residentinfo(block)):
            print(f"  its resident at {resident['base']:#x}: {KICKRESIDENTPROGRESS.get(resident['progress'], resident['progress'])}, tags {[hex(tag) for tag in kicker.kicktags(block + KICKBLOCK_TAGS)]}")
        #Who put each recorded board in the memory list. Exec sometimes finds the board itself and registers it with MEMF_KICK, and adding it a second time lays a fresh header over memory already in use, which mangles the free list -- so the resident skips a board it finds already there. The attributes say which of the two happened, since the ones we replay are the ones we recorded.
        for board in (kicker.loadboards(block) or []):
            (base, top) = (board["base"], board["base"] + board["size"])
            #The identity is what the stub matches a board by, so an entry carrying none can never be given an address and it is worth saying so rather than leaving two zeroes to be read as a board that just happens to be made by nobody.
            identity = (f"manufacturer {board['manufacturer']:#06x} product {board['product']:#04x}"
                        if board["manufacturer"] or board["product"] else "NO identity, so the stub will never configure it")
            print(f"  board {base:#x}..{top:#x} {identity}")
            covering = [h for h in kicker.executil.memheaders() if h["lower"] - MEMHEADERSIZE < top and base < h["upper"]]
            if not covering:
                print(f"  board {base:#x}..{top:#x} is not in the memory list: the resident adds it on a kicked boot where memory answers at its base, and leaves it out where none does")
            elif covering[0]["lower"] - MEMHEADERSIZE <= info["base"] < covering[0]["upper"]:
                #A header over the image is the exec's own, the host's before the reset, or the resident's where the kick asked for one (--inheader). What matters then is measured, whether anything took the image out.
                free = kicker.imagefree(info["base"], info["span"])
                print(f"  board {base:#x}..{top:#x} is in the memory list as {covering[0]['lower']:#x}..{covering[0]['upper']:#x} with the image inside, and " + (f"{free:#x} bytes of the image are FREE memory in it" if free else "the image is out of its free list"))
            elif covering[0]["attributes"] == board["attributes"]:
                print(f"  board {base:#x}..{top:#x} is in the memory list as {covering[0]['lower']:#x}..{covering[0]['upper']:#x} with the attributes {board['attributes']:#06x} we replay, so the resident added it")
            else:
                print(f"  board {base:#x}..{top:#x} is in the memory list as {covering[0]['lower']:#x}..{covering[0]['upper']:#x} with attributes {covering[0]['attributes']:#06x}, not the {board['attributes']:#06x} we replay, so exec registered it and the resident left it alone")
        #Whichever boot crashed wrote this, not the one answering now: no boot ever clears it, and only loading kickfault afresh does.
        if (record := kicker.findfault(block)) is not None and (fault := kicker.decodefault(record)):
            print(f"  A FAULT WAS CAUGHT: {fault['what']} (vector {fault['vector']}) at PC {fault['pc']:#010x}, SR {fault['sr']:#06x}, SSP {fault['ssp']:#010x}, {fault['count']} in all")
            if (line := _faultaccess(fault)):
                print(line)
            print("    d " + " ".join(f"{v:08x}" for v in fault["d"]))
            print("    a " + " ".join(f"{v:08x}" for v in fault["a"]))
    return window
def _faultaccess(fault):
    #What a group 0 frame says was accessed, as one line, or None where the frame names nothing.
    if "oddfetch" in fault:
        return f"    {fault['frameshape']}: an instruction fetch from the odd address {fault['accessed']:#010x}, which the frame holds with bit 0 cleared"
    if "fslw" in fault:
        fslw = fault["fslw"]
        how = "an instruction fetch from" if fslw & 0x8000 else ("an access to", "a write to", "a read from", "a read-modify-write of")[fslw >> 23 & 3]
        return f"    {fault['frameshape']}, fault status {fslw:#010x}: {how} {fault['accessed']:#010x} in transfer modifier {fslw >> 16 & 7}"
    if fault.get("frameshape") == "68040 format 7":
        ssw = fault["ssw"]
        how = "an instruction fetch from" if ssw & 7 in (2, 6) else "a read from" if ssw & 0x100 else "a write to"
        return f"    {fault['frameshape']}, special status {ssw:#06x}: {how} {fault['accessed']:#010x} in transfer modifier {ssw & 7}, " + ("an ATC fault" if ssw & 0x400 else "a bus error")
    if "stagec" in fault:
        ssw = fault["ssw"]
        return f"    {fault['frameshape']}, special status {ssw:#06x}: " + (f"a data {'read from' if ssw & 0x40 else 'write to'} {fault['accessed']:#010x} in function code {ssw & 7}" if "accessed" in fault else "an instruction fetch") + f", pipe stages C {fault['stagec']:#06x} B {fault['stageb']:#06x}"
    if "accessed" in fault:
        return f"    dereferencing {fault['accessed']:#010x}, special status {fault['ssw']:#06x}, function code {fault['ssw'] & 7}"
    return None
def _reboot(session):
    #The reset `amigadebug reboot` makes: an armed ColdCapture is read only by the next reset, so resuming would change nothing.
    if beforereset(session):
        print("Not rebooting: A volume is validating.")
        print("What this run armed or registered takes effect at the next reset.")
        session.close()
        return 1
    shutdisks(session)
    session.amiga.coldreboot()
    #Not close(): writing a context back into a machine that is already resetting only stalls the link.
    session.serial.close()
    print("Reboot command sent.")
    return 0
def _dryable(run):
    #A --dry-run says so before the verb's first line and after its last, as C:softkick's DRYRUN does.
    def dryrun(args):
        if not args.dry_run:
            return run(args)
        print("--dry-run: what follows is what this run would do, worked out in full; it writes nothing the next reset reads, does not reset, and gives back what it reserves.")
        rc = run(args)
        print("--dry-run: nothing was armed, registered or written for the next reset, and there was no reset; what this run reserved is given back.")
        return rc
    return dryrun
def _dryend(session, kicker, reset):
    #Where a real run goes on to reset, what its flush would find first; then what this one reserved, given back.
    try:
        if reset:
            beforereset(session, dry=True)
            print(reset)
        kicker.giveback()
    finally:
        session.close()
    return 0
def checkmethod(args, kicker):
    return CHECKCRC32 if args.crc32 else CHECKFLETCHER if args.fletcher else kicker.checkmethod()
def fromfile(reader, *args, name=None):
    #The image, table, patch and hunk readers say what is wrong with a file by ValueError, as the kickfile verb reads them; anywhere else a ValueError is a fault of ours and keeps its traceback.
    try:
        return reader(*args)
    except ValueError as error:
        raise Refused(f"{name}: {error}" if name else str(error)) from None
def _identify(kicker, execlib, path, image, base, wanted):
    #The Residents to register from the module laid out at base, as [(offset, name, biased)], or None when nothing there names itself.
    if (biased := kicker.blizkicktag(image, base)) is not None:
        found = [biased]
    else:
        found = kicker.romtags(image, base)
    if not found:
        return None
    names = [bytes(image[struct.unpack_from(">I", image, offset + execlib.rt_Name)[0] - base:]).split(b"\0")[0].decode("latin-1") for offset in found]
    if wanted is not None:
        if missing := [name for name in wanted if name not in names]:
            raise Refused(f"{path} carries no Resident named {missing[0]}; it has {', '.join(map(repr, names))}.")
        return [(found[names.index(name)], name, biased is not None) for name in dict.fromkeys(wanted)]
    return [(offset, name, biased is not None) for (offset, name) in zip(found, names)]
def _settle(args, kicker, path, name, version, pri, checkable, rivals, onrom):
    #Exec keeps one Resident per name: a newcomer replaces the one already listed only with a higher rt_Version, or the same and an rt_Pri at least as high, both compared as SIGNED bytes ($FC09D4 in 34.5, $F80E90 in 40.63), so a version above 127 loses to every ROM module.
    #Answers the rt_Version and rt_Pri to register with and the line that says why; refuses a module that would be dropped, unless --downgrade.
    signed = lambda byte: byte - 256 if byte > 127 else byte
    if not checkable:
        note = "  the armed image is not running yet, so whether this replaces one of its Residents is not checked"
    else:
        if name not in rivals:
            try:
                rivals[name] = kicker.executil.resident(kicker.executil.findresident(name)[1])
            except LookupError:
                rivals[name] = None
        rival = rivals[name]
        if rival is None:
            note = f"  the running kickstart has no {name}, so this would add a Resident rather than replace one" if args.dry_run else f"  the running kickstart has no {name}, so this adds a Resident rather than replacing one"
        elif (signed(version), pri) >= (signed(rival["version"]), rival["pri"]):
            note = f"  {'would replace' if args.dry_run else 'replaces'} the running kickstart's {name} at the next reset: version {version} priority {pri} outranks its {rival['version']} and {rival['pri']}"
        elif not args.downgrade:
            raise Refused(f"{path}: the running kickstart's {name} is version {rival['version']} priority {rival['pri']}, which exec keeps over this one's {version} and {pri}, so the next reset would drop it. --downgrade registers it with its version and priority raised to win.")
        else:
            note = f"  --downgrade: {name}'s version {version} priority {pri} {'would be raised' if args.dry_run else 'raised'} to {rival['version']} and {max(pri, rival['pri'])}, so it {'would replace' if args.dry_run else 'replaces'} the running kickstart's at the next reset"
            (version, pri) = (rival["version"], max(pri, rival["pri"]))
    #The whole cost of the split, and it is a hard one: the body is free memory until the claimer has run, against the ROM its second pass, so a module above that priority would execute on memory anything could still be handed.
    limit = KICKCLAIMLATEPRI if onrom else KICKCLAIMPRI
    if args.memtype is not None and pri >= limit:
        raise Refused(f"{path}: this module's rt_Pri is {pri}, and a body outside the block may not be claimed until priority {limit}: it would still be free memory when the module ran. Lower it with --pri, or drop --memtype and let it go where a kick already protects it.")
    return (version, pri, note)
def runloadmodule(args):
    if len(args.modules) > 1 and (given := [option for (option, value) in (("--pri", args.pri), ("--type", args.modtype), ("--resident", args.resident)) if value is not None]):
        raise SystemExit(f"{', '.join(given)} applies to one module; load these {len(args.modules)} files without it, or one at a time.")
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        kicker.dry = args.dry_run
        execlib = session.execlib
        (block, info) = kicker.findstub()
        #Two homes, and which one is decided by whether a kick is armed rather than by an option. Inside a kick block the module is covered by the reservation the kick already makes; against the ROM in the socket there is no block, so the module gets a chip chunk of its own carrying the MemList and tag array that name it.
        #A --memtype is the third: the body goes in that memory on its own, outside everything KickMemPtr names, and the RomTag is split away from it. That is the only way to reach fast RAM, which is in no MemHeader when exec walks KickMemPtr, and it lifts the block's ceiling for the other kinds too.
        onrom = info is None
        if args.dry_run and not onrom:
            kicker.dryblockinit(block)
        split = args.memtype is not None
        #Whether the next reset boots the kickstart running now, whose Residents the newcomer is measured against: the image past the MMU area a mapped or protected kick's stub names.
        checkable = onrom or kicker.imageof((info["base"], info["span"]))[0] & KICKMASK == kicker.runningkick()
        rivals = {}
        held = _held(session, kicker, kicker.triple()[1] if onrom else block + KICKBLOCK_TAGS)
        waiting = 0
        #Every file read, laid out at 0 and measured before anything is placed, so a refusal leaves none of them registered. A flat binary that is not a BlizKick module names itself only at the address it was built for, and is identified once placed.
        modules = []
        for path in args.modules:
            raw = open(path, "rb").read()
            #An Amiga executable needs its hunks laid out and relocated to wherever the block hands out; a flat binary is already position independent and goes down as it is.
            ishunk = raw[:4] == struct.pack(">I", HUNK_HEADER)
            hunks = fromfile(parse, raw, name=path) if ishunk else None
            #A BlizKick module is its first hunk alone, written position independent, so it is placed alone rather than with whatever data hunk follows.
            blizkick = bool(ishunk and hunks[0][1] and struct.unpack_from(">I", hunks[0][1], 0)[0] == kicker.BKMODULE_ID)
            laid = hunks[:1] if blizkick else hunks
            #The size has to be known before the module has an address, since the address is what it is relocated to. Laying it out at zero costs nothing and answers that.
            image = bytearray(fromfile(flatten, laid, 0, name=path)[0] if ishunk else raw)
            if (found := _identify(kicker, execlib, path, image, 0, args.resident)) is not None:
                if all((name, _idstring(execlib, image, at, 0)) in held for (at, name, _) in found):
                    tags = [held[(name, _idstring(execlib, image, at, 0))] for (at, name, _) in found]
                    #It ran at this boot's cold start where exec's ResModules still holds any of its Residents: 3.2.2's own boot later replaces System-Startup's workbench.library and icon.library there.
                    ran = any(_ran(session, tag) for tag in tags)
                    for ((at, name, _), tag) in zip(found, tags):
                        waiting += not ran
                        print(f"{path}: its {name}, with this IdString, is registered already as the Resident at {tag:#010x}" + (" and ran at this boot's cold start, so it is left as it is" if ran else ", which runs from the next reset"))
                    continue
                #A split body gets one RomTag copied out and one claimer entry; against the ROM a chunk's tag array names one Resident, and each further one gets a chunk of its own.
                if len(found) > 1 and (split or args.pri is not None or args.modtype is not None):
                    raise Refused(f"{path}: its {len(found)} Residents are registered together from one body, without --memtype, --pri or --type: --resident takes one alone.")
                for (at, name, _) in found:
                    version = image[at + execlib.rt_Version]
                    pri = args.pri if args.pri is not None else struct.unpack_from(">b", image, at + execlib.rt_Pri)[0]
                    _settle(args, kicker, path, name, version, pri, checkable, rivals, onrom)
            modules.append((path, raw, ishunk, laid, len(image)))
        #The triple lives in ExecBase, and a 1.x cold start keeps ExecBase only while MaxLocMem is at most $80000 ($FC019A in 34.5); the guard steps past that test as SetPatch r's ColdCapture does, but only 1.2's and 1.3's cold start has the place it rejoins.
        if onrom and execlib.version < 33 and (maxloc := session.amiga.peek32(execlib.base + execlib.MaxLocMem)) > 0x80000:
            print(f"WARNING: exec {execlib.version} with MaxLocMem {maxloc:#x} rebuilds ExecBase at every reset, so this registration is lost at the next one: the guard's rejoin past that test knows only 1.2's and 1.3's cold start.", file=sys.stderr)
        #Against the ROM there is no kick stub and so no escape: a guard at ColdCapture gives the boot one, and checks each body before exec reads the triple.
        guard = kicker.findguard() if onrom else None
        method = checkmethod(args, kicker)
        if guard is not None and (args.crc32 or args.fletcher) and guard["method"] != method:
            raise Refused(f"the guard already checks every body by {kicker.checkname(guard['method'])}, one method for all of them; softkick unkick and load again to check by {kicker.checkname(method)}.")
        if onrom and guard is None and (vector := kicker.armed()[0]):
            raise Refused(f"ColdCapture already points at {vector:#x}, which is not our module guard, and a module registered against the ROM needs that vector for its escape. Refusing to overwrite it.{kicker.setpatchexec()}")
        for (path, raw, ishunk, laid, bare) in modules:
            #Read afresh for each module, since registering one against the ROM chains a new tag array in front of the old.
            tags = kicker.triple()[1] if onrom else block + KICKBLOCK_TAGS
            if split:
                where = kicker.allocmodule(bare, args.memtype)
            elif onrom:
                chunk = kicker.allocmodule(kicker.MODULECHUNK_IMAGE + bare)
                where = chunk + kicker.MODULECHUNK_IMAGE
                print(f"no kick is armed, so this {'would register' if args.dry_run else 'registers'} against the ROM at {kicker.runningkick():#x}: {kicker.MODULECHUNK_IMAGE + bare} bytes of chip at {chunk:#010x}")
            else:
                where = kicker.blockalloc(block, bare)
            (image, addresses) = flatten(laid, where) if ishunk else (raw, [where])
            image = bytearray(image)
            found = _identify(kicker, execlib, path, image, where, args.resident)
            if found is None:
                raise Refused(f"{path} carries no Resident that names itself: no {execlib.RTC_MATCHWORD:#06x} whose rt_MatchTag points at its own address once placed at {where:#x}.")
            (offset, name, biased) = found[0]
            if biased:
                print(f"  BlizKick module: its Resident is not relocated in the file, so its fields are biased to {where + kicker.BKMODULE_RESIDENT:#x}")
            romtag = where + offset
            for (option, field, label) in ((args.pri, execlib.rt_Pri, "rt_Pri"), (args.modtype, execlib.rt_Type, "rt_Type")):
                if option is not None:
                    struct.pack_into(">b" if label == "rt_Pri" else ">B", image, offset + field, option)
            settled = []
            for (at, each, _) in found:
                (version, pri, note) = _settle(args, kicker, path, each, image[at + execlib.rt_Version], struct.unpack_from(">b", image, at + execlib.rt_Pri)[0], checkable, rivals, onrom)
                image[at + execlib.rt_Version] = version
                struct.pack_into(">b", image, at + execlib.rt_Pri, pri)
                settled.append((where + at, each, version, pri, image[at + execlib.rt_Type], note))
            (version, pri, kind, note) = (settled[0][2], settled[0][3], settled[0][4], settled[0][5])
            #Built before anything is uploaded, since it is what says whether the module's name can travel with its tag at all, and the answer costs nothing to learn early.
            copy = kicker.tagcopy(0, bytes(image), offset, where) if split else b""
            kicker.upload(bytes(image), where)
            if session.snip.amigakeysum(where, len(image)) != session.snip.keysum(bytes(image)):
                raise Refused(f"the module at {where:#x} does not read back as what was sent; nothing has been registered.")
            #Every refusal before anything the next reset reads is written: the triple's own checks, the claimer's and the guard's room, every chunk.
            if onrom:
                kicker.triplecheck()
            fresh = []
            if split:
                #One claimer serves every body, so a second fast module extends the table in the one already registered rather than installing another.
                claim = kicker.findclaim(tags) if tags else None
                if claim is not None:
                    kicker.claimroom(claim["base"])
                claimholder = kicker.allocmodule(kicker.MODULECHUNK_IMAGE + kicker.CLAIMSIZE) if onrom and claim is None else None
                #Its second pass's RomTag joins the triple in a chunk of its own, as a file's further Residents do.
                lateholder = kicker.allocmodule(kicker.MODULECHUNK_IMAGE) if onrom and claim is None else None
                tagholder = kicker.allocmodule(kicker.MODULECHUNK_IMAGE + len(copy)) if onrom else None
            extras = [kicker.allocmodule(kicker.MODULECHUNK_IMAGE) for _ in settled[1:]] if onrom and not split else []
            guardholder = kicker.allocmodule(kicker.MODULECHUNK_IMAGE + kicker.guardspace(method)) if onrom and guard is None else None
            checked = onrom and not split and not args.nocheck
            if checked and guard is not None:
                kicker.guardroom(guard["base"])
            #Then what the triple will name, set up in full: the claimer and the body's entry in it, the guard and the body's entry in it.
            if split:
                if claim is None:
                    if onrom:
                        claimtag = kicker.installclaim(claimholder + kicker.MODULECHUNK_IMAGE, RAWIOSERPER, stubdebug=args.stub_debug, late=True)
                    else:
                        holder = kicker.blockalloc(block, kicker.CLAIMSIZE)
                        kicker.writemodules(block, kicker.modules(block) + [(holder, kicker.CLAIMSIZE)])
                        claimtag = kicker.installclaim(holder, RAWIOSERPER, stubdebug=args.stub_debug)
                    fresh.append(claimtag)
                    claim = kicker.claiminfo(claimtag)
                    print(f"  claimer {'would be installed' if args.dry_run else 'installed'} at {claim['base']:#010x} at priority {KICKCLAIMPRI}" + (f", and again at {KICKCLAIMLATEPRI} for a body whose memory is listed later, registered as kick tags of their own" if onrom else ", registered as a kick tag of its own"))
                if onrom:
                    tagat = tagholder + kicker.MODULECHUNK_IMAGE
                else:
                    tagat = kicker.blockalloc(block, len(copy))
                    kicker.writemodules(block, kicker.modules(block) + [(tagat, len(copy))])
                session.snip.verifiedwritemem(tagat, kicker.tagcopy(tagat, bytes(image), offset, where))
                check = None if args.nocheck else kicker.check(bytes(image), CHECKFLETCHER)
                held = kicker.claimentry(claim["base"], where, len(image), tagat, check)
            if guardholder is not None:
                guardtag = kicker.installguard(guardholder + kicker.MODULECHUNK_IMAGE, RAWIOSERPER, ESCAPEFRAMES, ESCAPECHAR, method, stubdebug=args.stub_debug)
                guard = kicker.guardinfo(guardholder + kicker.MODULECHUNK_IMAGE)
            if checked:
                check = kicker.check(bytes(image), guard["method"])
                entry = kicker.guardentry(guard["base"], where, len(image), check)
            #Last, what the next reset reads: against the ROM ColdCapture, then the triple; in a kick's block, its tags.
            if onrom:
                if split:
                    if fresh:
                        kicker.attachmodule(claimholder, kicker.MODULECHUNK_IMAGE + kicker.CLAIMSIZE, fresh[0])
                        kicker.attachmodule(lateholder, kicker.MODULECHUNK_IMAGE, claim["base"] + KICKCLAIM_LATETAG)
                    kicker.attachmodule(tagholder, kicker.MODULECHUNK_IMAGE + len(copy), tagat)
                else:
                    kicker.attachmodule(chunk, kicker.MODULECHUNK_IMAGE + len(image), romtag)
                    for (holder, (tag, *_)) in zip(extras, settled[1:]):
                        kicker.attachmodule(holder, kicker.MODULECHUNK_IMAGE, tag)
                if guardholder is not None:
                    kicker.attachmodule(guardholder, kicker.MODULECHUNK_IMAGE + kicker.guardspace(method), guardtag)
                    print(f"  module guard {'would be installed' if args.dry_run else 'installed'} at {guard['base']:#010x}: hold the left mouse button alone, tap ESC, or send {ESCAPECHAR:#04x}, in the first {ESCAPEFRAMES / 100:.2f}s of a boot ({ESCAPEFRAMES} counts at 50 Hz) to drop every module registered against the ROM, as a body failing its check does; either way the guard resets into a cold start, ExecBase rebuilt")
                kicker.armguard(guard["base"])
                (memlist, tagptr, total) = kicker.writetriple()
                print(f"  triple {'would be' if args.dry_run else 'now'} KickMemPtr {memlist:#010x} KickTagPtr {tagptr:#010x} KickCheckSum {total:#010x}")
            else:
                if not split:
                    kicker.writemodules(block, kicker.modules(block) + [(where, len(image))])
                kicker.writekicktags(block, kicker.kicktags(tags) + fresh + [tagat] if split else kicker.kicktags(block + KICKBLOCK_TAGS) + [tag for (tag, *_) in settled])
                kicker.commit()
            if split:
                print(f"  body in {args.memtype} at {where:#010x}..{where + len(image):#010x}, deliberately named by nothing the incoming exec AllocAbs's")
                print(f"  its RomTag copied to {tagat:#010x} with its name, and the body is body {held} of the {KICKCLAIMENTRIES} the claimer can hold")
            for (tag, each, version, pri, kind, note) in settled:
                print(f"{path}: {len(image)} bytes at {where:#010x}, RomTag {tag:#010x}{f' ({each})' if len(settled) > 1 else ''}, version {version} priority {pri} type {kind}")
                print(note)
            if ishunk:
                print(f"  {len(parse(raw))} hunk(s) laid out contiguously at {' '.join(f'{a:#x}' for a in addresses)}")
            if onrom:
                #Only a body inside our own chunk: it starts past the chunk's pad, where exec's AllocAbs writes, and fast RAM is not readable at ColdCapture.
                if args.nocheck:
                    print("  --nocheck: its body is not checked at boot, and only the guard's escape covers it")
                elif split:
                    print(f"  its body is in {args.memtype}, outside the chunks the triple names, so the claimer checks it by {kicker.checkname(CHECKFLETCHER)} {check[0]:#010x} {check[1]:#010x} when it claims it, rather than the guard")
                else:
                    print(f"  its {kicker.checkname(guard['method'])} {check[0]:#010x} {check[1]:#010x} {'would be checked' if args.dry_run else 'is checked'} at every boot before exec reads the triple, entry {entry} of the guard's {KICKGUARDENTRIES}")
        if onrom:
            print(f"  {'would register' if args.dry_run else 'registered'}: {len(kicker.kicktags(kicker.triple()[1]))} kick tag(s) reachable from KickTagPtr")
            print(f"  The ROM processes the triple on its own cold start, so this {'would run' if args.dry_run else 'runs'} on the next reset with nothing else armed.")
            print(("  NOTE after a real run" if args.dry_run else "  NOTE") + " this chip stays taken until a reboot, and softkick unkick clears the triple and with it every module registered this way.", file=sys.stderr)
        else:
            #Asked of the allocator rather than computed from this module, since with a split the body is not in the block at all and only the directory knows where the free mark ended up.
            print(f"  {'would register' if args.dry_run else 'registered'}: {len(kicker.kicktags(block + KICKBLOCK_TAGS))} kick tag(s), and the block's free space {'would reach' if args.dry_run else 'now reaches'} {kicker.blockalloc(block, 0):#x} of {block + KICKBLOCKSIZE:#x}")
            print("  The stub recomputes KickCheckSum at handover, so this would need no further arming; it would run on the next reset." if args.dry_run else "  The stub recomputes KickCheckSum at handover, so this needs no further arming; it runs on the next reset.")
    except BaseException as error:
        if isinstance(error, Refused):
            kicker.giveback()
        session.close()
        raise
    if args.dry_run:
        if args.reset and not (modules or waiting):
            print("Every module named ran at this boot's cold start already, so no reset.")
        return _dryend(session, kicker, "A real run would reset here, so that the modules registered run." if args.reset and (modules or waiting) else None)
    #Only where a module named does not run yet, so the command that registered them finds them all running after the reset it made.
    if args.reset and (modules or waiting):
        return _reboot(session)
    if args.reset:
        print("Every module named ran at this boot's cold start already, so no reset.")
    session.close()
    return 0
def _idstring(execlib, image, at, base):
    #The IdString of the Resident at offset at of a module laid out at base, or None.
    pointer = struct.unpack_from(">I", image, at + execlib.rt_IdString)[0]
    return bytes(image[pointer - base:]).split(b"\0")[0].decode("latin-1") if base <= pointer < base + len(image) else None
def _held(session, kicker, tags):
    #The Residents a tag array holds, by name and IdString: an earlier load's, whoever made it.
    (amiga, execlib) = (session.amiga, session.execlib)
    held = {}
    for tag in kicker.kicktags(tags) if tags else []:
        idstring = amiga.peek32(tag + execlib.rt_IdString)
        held[(amiga.readstr(amiga.peek32(tag + execlib.rt_Name)).decode("latin-1"), amiga.readstr(idstring).decode("latin-1") if idstring else None)] = tag
    return held
def _ran(session, tag):
    #Whether exec's ResModules holds the Resident, so it ran at this boot's cold start; read 64 entries a call, a call costing what 256 bytes do.
    (amiga, execlib) = (session.amiga, session.execlib)
    at = amiga.peek32(execlib.base + execlib.ResModules)
    while True:
        for entry in struct.unpack(">64I", amiga.readmem(at, 256)):
            if entry == 0:
                return False
            if entry & 0x80000000:
                at = entry & 0x7FFFFFFF
                break
            if entry == tag:
                return True
        else:
            at += 256
def runstatus(args):
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        _report(session, kicker)
        #A Blizzard's MapROM puts its RAM behind the ROM window, which the line above names as the ROM.
        (ram, tops) = kicker.findmap()
        if ram:
            print(f"MapROM: the board's RAM at {ram:#010x}..{ram + KICKWINDOW:#010x} shows in the ROM window, so the kickstart running there is that RAM's, kept through every reset until the power goes off")
        #3.2's mmu.library maps the RAM above the memory list away from its own address, so where the MMU translates a board's copy reads as something else there.
        elif tops and kicker.mmukind() == KICKMMU68030 and kicker.translates() and (tc := mmuregs(session.amiga, session.execlib)[0]) & 0x80000000:
            print(f"MapROM: not seen, as the MMU translates (TC {tc:#010x}), as under 3.2's mmu.library, which maps the board's RAM away from its own address: softkick status where the MMU is off, such as at a boot block park, says whether the ROM window shows it")
        #Read whether or not the block itself could be found: when the stub is somewhere that was not readable at ColdCapture time, this is the only thing that can say so.
        if (trail := kicker.trailinfo()):
            print(f"chip trail at {COLDKICKTRAIL:#x}: {COLDKICKSTEP.get(trail['step'], trail['step'])} on boot {trail['boots']}, {trail['attempts']} attempt(s), stub at {trail['base']:#010x} reading {trail['head']:#010x}")
        #Read from the live triple rather than from a block, since a module registered against the ROM has no block at all and is only reachable this way.
        (memptr, tagptr, stored) = kicker.triple()
        if tagptr:
            #The running exec's sum, since a kick's stub writes the triple afresh for the image at every handover.
            total = kicker.sumkickdata(tagptr, memptr, aros=session.execlib.version >= AROSEXEC)
            print(f"Kick triple: KickMemPtr {memptr:#010x} KickTagPtr {tagptr:#010x} KickCheckSum {stored:#010x}"
                  + ("" if total == stored else f" -- WHICH DOES NOT MATCH the {total:#010x} it sums to, so the ROM will run none of it"))
            for tag in kicker.kicktags(tagptr):
                name = session.amiga.readstr(session.amiga.peek32(tag + session.execlib.rt_Name))
                print(f"  kick tag {tag:#010x} pri {session.amiga.speek8(tag + session.execlib.rt_Pri)} version {session.amiga.peek8(tag + session.execlib.rt_Version)} {name}")
                if (guard := kicker.guardinfo(tag - KICKGUARD_ROMTAG)):
                    print(f"    the module guard: entered on {guard['boots']} boot(s), last {KICKGUARDPROGRESS.get(guard['progress'], guard['progress'])}, checking {guard['count']} of {KICKGUARDENTRIES}")
                    for (body, size, first, second) in kicker.guarded(guard["base"]):
                        print(f"      body {body:#010x}..{body + size:#010x}, {kicker.checkname(guard['method'])} {first:#010x} {second:#010x}")
                if (claim := kicker.claiminfo(tag)):
                    (code, early, aside, late) = (claim["progress"] & ~(1 << KICKCLAIMEARLYBIT | 1 << KICKCLAIMASIDEBIT | 1 << KICKCLAIMLATEBIT), claim["progress"] >> KICKCLAIMEARLYBIT & 1, claim["progress"] >> KICKCLAIMASIDEBIT & 1, claim["progress"] >> KICKCLAIMLATEBIT & 1)
                    when = " in the RTF_SINGLETASK pass, so its RTF_COLDSTART entry stood aside" if aside else " in the RTF_SINGLETASK pass, and its RTF_COLDSTART entry has not run since" if early else f", after a second try at priority {KICKCLAIMLATEPRI} for a body missing at {KICKCLAIMPRI}" if late else ""
                    print(f"    the body claimer: {KICKCLAIMPROGRESS.get(code, code)}{when}, holding {claim['count']} of {KICKCLAIMENTRIES}")
                    for (n, (body, size, copy, first, second)) in enumerate(kicker.claimed(claim["base"])):
                        #A zero rt_Flags is the claimer saying it could not have the memory, or that what was there did not check out, since InitCode masks that byte before it will run a module.
                        said = (" -- NEUTERED: it did not check out after the reset, so this boot skipped the module rather than run what was there" if claim["bad"] >> n & 1 else " -- NEUTERED: its rt_Flags is zero, so this boot skipped the module rather than run it on memory it does not own") if not session.amiga.peek8(copy + session.execlib.rt_Flags) else ""
                        print(f"      body {body:#010x}..{body + size:#010x}, RomTag copy {copy:#010x}, " + ("not checked, as --nocheck asked" if claim["unchecked"] >> n & 1 else f"{kicker.checkname(CHECKFLETCHER)} {first:#010x} {second:#010x}") + said)
            if (record := kicker.faultmodule(tagptr)) is not None or (record := kicker.findfault()) is not None:
                fault = kicker.decodefault(record)
                print(f"  kickfault record at {record:#010x}: " + (f"{fault['what']} (vector {fault['vector']}) pc {fault['pc']:#010x} sr {fault['sr']:#06x}, {fault['count']} fault(s), SysBase was {fault['sysbase']:#010x}" if fault else "armed, nothing caught"))
                if fault:
                    if (line := _faultaccess(fault)):
                        print(line)
                    print("    d " + " ".join(f"{v:08x}" for v in fault["d"]))
                    print("    a " + " ".join(f"{v:08x}" for v in fault["a"]))
                if (guru := kicker.guruinfo(record)):
                    print(f"    and an alert was still pending when that boot started: LastAlert {guru['lastalert']:#010x} {guru['lastalert2']:#010x},"
                          f" address 0 held {guru['help']:#010x}, AlertData {guru['alertdata']:#010x}, ThisTask {guru['task']:#010x}"
                          + (", and LastAlert was cleared so alert.hook drew no guru" if guru["cleared"] else ", and it was left alone, so a guru was drawn"))
            node = memptr
            while node:
                entry = node + MEMLIST_ME
                print(f"  kick memory {session.amiga.peek32(entry):#010x}..{session.amiga.peek32(entry) + session.amiga.peek32(entry + 4):#010x}")
                node = session.amiga.peek32(node)
        #An escaped boot leaves the record in place with nothing pointing at it, which is exactly when the magic earns its keep.
        if not tagptr and (record := kicker.findfault()) is not None:
            fault = kicker.decodefault(record)
            print(f"kickfault record at {record:#010x}, found by its magic since no triple points at it: "
                  + (f"{fault['what']} (vector {fault['vector']}) pc {fault['pc']:#010x}, {fault['count']} fault(s)" if fault else "armed, nothing caught"))
            if fault and (line := _faultaccess(fault)):
                print(line)
        if (block := kicker.findstub()[0]) is not None:
            for (where, size) in kicker.modules(block):
                print(f"  loaded module {where:#010x}..{where + size:#010x}")
        for head in kicker.executil.memheaders():
            print(f"  memory {head['lower']:#010x}..{head['upper']:#010x} attributes {head['attributes']:#06x} free {head['free']:#x}")
    finally:
        session.close()
    return 0
def runprepare(args):
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        kicker.dry = args.dry_run
        _report(session, kicker)
        maxextmem = session.amiga.peek32(session.execlib.base + session.execlib.MaxExtMem)
        if args.chip:
            maxlocmem = session.amiga.peek32(session.execlib.base + session.execlib.MaxLocMem)
            if session.execlib.version >= 36:
                print(f"exec is v{session.execlib.version}, which sizes chip itself on every boot whatever MaxLocMem it is handed, so --chip would change nothing; a 512K image goes at 0x80000 here without a prepare.")
                session.close()
                return 1
            #$80000 mirrors $0 with only 512K of chip, and is the hidden chip of a 1 MB host already cut.
            cut = 0x40000 if maxlocmem == 0x80000 and session.amiga.readmem(0x80000, 16) == session.amiga.readmem(0, 16) else 0x80000
            if maxlocmem <= cut:
                print(f"MaxLocMem is {maxlocmem:#x}: there is no chip above {cut // 1024}K to cut, so --chip would change nothing.")
                session.close()
                return 1
            #The next boot AllocAbs's every KickMem region, and one in the chip cut away is then in no MemHeader, so what it holds is lost: a kick's block, or a module.
            for (where, size) in (kicker.livekickmem() if session.execlib.version >= 33 else []):
                if where < maxlocmem and where + size > cut:
                    raise Refused(f"the kick memory {where:#x}..{where + size:#x} lies in the chip above {cut:#x} that --chip would hide, so the next boot could not keep it and would lose the kick or module it holds: softkick unkick first.")
            record = kicker.markhiddenchip(maxlocmem)
            #No stub: on a chip-only machine ExecBase is already in chip, and 1.x keeps one whose MaxLocMem is $40000 to $80000 ($FC019A, $FC01A2), building its lists and its 6K stack from it.
            if args.dry_run:
                print(f"MaxLocMem would be cut from {maxlocmem:#x} to {cut:#x} and ExecBase's checksum refitted.")
                print(f"  the host would come back with {cut // 1024}K of chip, its stack at {cut - 0x1800:#x}, and {cut:#x}..{maxlocmem:#x} in no MemHeader")
                print(f"  it would be recorded at {record:#x}, so kick would find that chip and put the image at its top" if record else f"  it would NOT be recorded (no record for a top of {maxlocmem:#x}, or that memory is taken), so kick would need --dest and --block by hand")
            else:
                session.amiga.poke32(session.execlib.base + session.execlib.MaxLocMem, cut)
                session.execlib.sysvarschksum()
                print(f"MaxLocMem cut from {maxlocmem:#x} to {cut:#x} and ExecBase's checksum refitted.")
                print(f"  the host comes back with {cut // 1024}K of chip, its stack at {cut - 0x1800:#x}, and {cut:#x}..{maxlocmem:#x} in no MemHeader")
                print(f"  recorded at {record:#x}, so kick finds that chip and puts the image at its top" if record else f"  NOT recorded (no record for a top of {maxlocmem:#x}, or that memory is taken), so kick needs --dest and --block by hand")
            print("  it lasts as long as this ExecBase does: softkick unkick, a hard reboot or a power-off gives the chip back")
        else:
            #The socket ROM's cold start runs the stub: 2.x and later rebuild ExecBase and size slow again once it returns, and 1.x rejects a 2.x ExecBase.
            socket = kicker.socketversion()
            if socket >= 36 or session.execlib.version >= 36:
                print(f"the socket ROM is v{socket} and exec v{session.execlib.version}: a 2.x or later cold start sizes slow RAM itself once ColdCapture returns, so a prepare boot would change nothing; nothing armed, no reboot.")
                session.close()
                return 1
            if not maxextmem:
                print("MaxExtMem is already zero: this machine has no external memory to take away, so a prepare boot would change nothing.")
                session.close()
                return 1
            #Chip by name. The block has to be readable when ColdCapture runs AND has to survive the very change being made, which rules out the bank being removed.
            block = args.block if args.block is not None else kicker.chooseblock(None, want="chip")
            got = session.execlib.AllocAbs(KICKBLOCKSIZE, block)
            if got != block:
                raise Refused(f"AllocAbs of {KICKBLOCKSIZE:#x} at {block:#x} for the kick block answered {got:#x}: something already owns that memory.")
            kicker.took(block, KICKBLOCKSIZE)
            print(f"  kick block at {block:#010x}, in chip because slow is what is being taken away")
            kicker.arm(block, 0, 0, serper=args.kickserper, frames=args.frames, escape=args.escape_char, stubdebug=args.stub_debug, retries=0, retryframes=1, prepare=True)
            print(f"verified on the Amiga. ColdCapture {'would be armed' if args.dry_run else 'armed'} at {block:#x}, escape {args.escape_char:#x} for {args.frames} counts ({args.frames / 100:.2f}s at 50 Hz) at serper {args.kickserper}.")
            print(f"  the next reset would move ExecBase into chip and zero MaxExtMem, which is {maxextmem:#x} now, and hand the machine straight back to the ROM" if args.dry_run else f"  the next reset moves ExecBase into chip and zeroes MaxExtMem, which is {maxextmem:#x} now, and hands the machine straight back to the ROM")
            print(("  it would come back" if args.dry_run else "  it comes back") + " with external memory neither sized nor added, so the external bank is free, unknown and unwritten, and nothing of exec's is left in it")
            print("  ONE BOOT ONLY: the ROM clears ColdCapture before calling the stub, so the boot after that is an ordinary one and the memory comes back")
    except BaseException as error:
        if isinstance(error, Refused):
            kicker.giveback()
        session.close()
        raise
    if args.dry_run:
        return _dryend(session, kicker, "A real run would reset here.")
    #Always: a prepare does nothing until the reset, and nothing is meant to happen before it.
    return _reboot(session)
def rununkick(args):
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        (vector, cold) = kicker.disarm()
        print(f"ColdCapture was {vector:#x} and is now clear." if vector else "ColdCapture was already clear.")
        print("The Kick triple is cleared too, and ExecBase's checksum is deliberately wrong so the ROM rebuilds it. A kick that has already booted leaves its resident registered even with ColdCapture gone, so clearing the vector alone is not enough.")
        if cold:
            print("The cold-boot flag at $DE0002 is set, so this socket ROM takes the next reset as a cold boot: it drops ExecBase, and an A3000's turns off a 68030's MMU, which a reset out of AROS leaves on.")
        elif cold is not None:
            print("This socket ROM tests the cold-boot flag at $DE0002, but the flag reads back clear after being set. A reset out of AROS on a 68030 leaves its MMU on, and this ROM then does not come up without a power cycle.")
    finally:
        session.close()
    return 0
def _foreign(args, kicker):
    if (guard := kicker.refuseforeign()) is not None:
        print(f"  ColdCapture holds our module guard at {guard['base']:#010x}: the kick {'would take' if args.dry_run else 'takes'} it over, and the kicked image {'would boot' if args.dry_run else 'boots'} with its block's own modules, not the ones LOADMODULE registered against the running ROM")
def _refusearos(path, image):
    #Neither of its ROMs carries relocations, and tables for them can only be guessed, build by build.
    if isaros(image):
        raise SystemExit(f"{path} holds AROS's flat ROM, which is not kicked: use aros.rom.gz from the same build (boot/amiga/aros.rom.gz on its boot floppy), which carries its own relocations.")
def runfastrom(args):
    #The socket ROM's own image, read with no map in the way, then kicked as an image file is: mapped over itself, so its code runs from RAM.
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        base = kicker.socketbase()
        if kicker.readmem(base, 0x400) != kicker.socket()[32:]:
            raise Refused("the socket ROM's addresses show another image, as under a kick the MMU maps: unkick and reset first.")
        print(f"reading the socket ROM, {(0x1000000 - base) // 1024}K at {base:#x}")
        rom = session.snip.packedreadmem(base, 0x1000000 - base)
        if base == 0xF80000 and kicker.extmodules():
            print(f"reading its extended half, 512K at {EXTBASE:#x}, where exec found modules")
            rom = session.snip.packedreadmem(EXTBASE, 0x80000) + rom
    except BaseException:
        session.close()
        raise
    session.close()
    for (name, value) in (("image", "the socket ROM"), ("table", None), ("ext", None), ("ext_table", None), ("tables", None), ("patch", []), ("exec", None), ("save", None), ("inplace", False), ("relocate", False), ("nommu", False), ("mmumap", False), ("rom", rom)):
        setattr(args, name, value)
    return runkick(args)
def _maponly(args, mode, why):
    #fastrom and kick --mmumap map or do nothing: refused once the mode says otherwise, before a table or a place is looked for, which would refuse them for the wrong reason.
    if args.rom is not None and mode != "map":
        raise Refused(f"fastrom maps the socket ROM's own image over itself, which this kick cannot, as {why}.")
    if args.mmumap and mode != "map":
        raise Refused(f"--mmumap: this kick would not map the image over the ROM, as {why}.")
def _mmumode(args, kicker, image, hunks, aros, base):
    #What the MMU does for this kick, "map", "protect" or "plain", and why it does less than map where it does.
    if args.nommu:
        return ("plain", "--no-mmu asks")
    if args.save or args.inplace:
        return ("plain", "--save and --inplace place an image for flash")
    if hunks or aros:
        return ("plain", "AROS sets up the MMU its own way")
    if args.exec:
        return ("plain", "kick --exec enters exec 45.20 past the MMU's routine")
    if kicker.mmukind() != KICKMMU68030:
        return ("plain", f"a {kicker.execlib.cputype()} has no MMU this kick drives")
    if not kicker.translates():
        return ("plain", "this 68030's MMU translates nothing: a page of a map of ours read its own memory, as on a 68EC030 or with the MMU disabled by a jumper")
    try:
        kicker.mmuentry(image, base)
    except Refused as refusal:
        return ("plain", str(refusal)[0].lower() + str(refusal)[1:-1])
    if args.relocate:
        return ("protect", "--relocate asks")
    if (sites := mmuwrites(image)):
        return ("protect", f"the image loads the MMU's registers itself, {len(sites)} time(s), so it is not mapped under its feet")
    return ("map", None)
def looked(args, rom, name, kind):
    #The table for this kickstart or extended ROM, by the checksum every table names: --tables' where it holds one, else the one shipped with this tool.
    (what, option) = (f"{len(rom) // 1024}K {kind} ROM", "--ext-table" if kind == "extended" else "--table")
    for (directory, where) in ((args.tables, args.tables), (kicktables(), "those shipped with this tool")):
        if directory and (found := fromfile(findtable, directory, storedsum(rom))):
            (filename, (checksum, sites, bptrs)) = found
            print(f"{name}: the {what}'s table from {where}: {filename}, {len(sites)} sites" + (f" and {len(bptrs)} BCPL ones" if bptrs else ""))
            return (checksum, sites, bptrs)
    if args.tables:
        raise SystemExit(f"{args.tables} holds no table for {name}'s {what}, checksum {storedsum(rom):#010x}, and none shipped with this tool is for it: give its table with {option}.")
    raise SystemExit(f"{name} needs a relocation table for its {what}, and none shipped with this tool is for checksum {storedsum(rom):#010x}: give {option}, or --tables naming a directory that holds one.")
def _execplace(args, session, kicker, chosen, dest, size, block, extrom, targetversion, walk):
    #Where exec 45.20 goes, laid out there for the kickstart at dest with its cold-start patches, printed; answers its address and bytes. The stub checks it after the kickstart and enters its header instead.
    #The image's own automatic choice, whatever placed the image, since the stub's check of exec refuses memory that does not answer as it refuses an image there.
    (build, exechunks, exectable, entry) = chosen
    (execat, kind) = kicker.chooseexec(build[3], ((dest, dest + size), (block, block + KICKBLOCKSIZE)), targetversion, walk)
    execcode = bytearray(placeexec(exechunks, exectable, execat, dest, size))
    print(f"  exec 45.20 at {execat:#010x}..{execat + len(execcode):#010x} in {kind}, which the stub enters in place of the kickstart's own exec; its range table names {dest:#010x}..{dest + size:#010x} where it named the physical ROM, and ends there instead of going on to $f00000..$f80000")
    print("    its header's version.revision set to {0}.{1}, ${2:08X} as BoingBag 2's SetPatch installs it: SoftVer {1}, so Version says Kickstart {0}.{1}".format(*struct.unpack_from(">HH", execcode, 0xC), *struct.unpack_from(">I", execcode, 0xC)))
    if not args.one_shot and not earlyram(execat):
        if any(dev["base"] <= execat < dev["base"] + dev["size"] for dev in walk[0][:walk[1]]):
            print("    exec 45.20 is on a board, which the stub gives its address at ColdCapture from the recorded table before checking it.")
        else:
            print("    exec 45.20 is in memory the stub gives no address at ColdCapture, so the kick holds only if that memory answers by itself at the reset, as motherboard RAM and a TF534's RAM do; where it does not, its check fails and the ROM boots.")
    #Its cold start makes the kickstart's handoff too, and under --exec it is the one that runs.
    if extrom and (handoffs := extromsites(execcode)):
        for (site, value, _) in extrompatches(handoffs, execcode):
            struct.pack_into(">H", execcode, site, value)
        print(f"  exec 45.20's extended ROM patch: {len(handoffs)} site(s)")
        for site in handoffs:
            print(f"    {site:#06x} in exec 45.20: bne.s made bra.s, so its cold start no longer hands the machine to the $1111 ROM at {EXTROMBASE:#x} (a CDTV's extended ROM and its own exec)")
    #It releases /OVL as the kickstart's own exec does, and it is the one running.
    if overlaid(execat):
        releases = ovlsites(execcode)
        if releases:
            for (site, value, _) in ovlpatches(releases):
                struct.pack_into(">H", execcode, site, value)
            print(f"  exec 45.20's overlay patch: {len(releases)} /OVL release site(s) NOPped")
            for (where, length) in releases:
                print(f"    {where:#06x} in exec 45.20: {length} bytes releasing CIA-A DDRA, which would put the host ROM over exec 45.20 mid-instruction")
        else:
            print("  exec 45.20's overlay patch: none needed, it never floats CIA-A port A")
    #It sizes slow RAM itself, with the probe writes the kickstart's sizer makes, and it is the one that runs.
    if insized(dest) or insized(block) or insized(execat):
        sizers = c0sites(execcode)
        if sizers:
            maxextmem = session.amiga.peek32(session.execlib.base + session.execlib.MaxExtMem)
            for (where, value, width) in c0patches(sizers, maxextmem):
                struct.pack_into(">H" if width == 2 else ">I", execcode, where, value)
            print(f"  exec 45.20's memory sizer patch: {len(sizers)} site(s)")
            for (bound, call, width) in sizers:
                print(f"    {bound:#06x} in exec 45.20: the $dc0000 bound becomes this machine's MaxExtMem {maxextmem:#x}, and the call at {call:#06x} becomes movea.l a1,a4, so it takes that as the answer and never probes over the kick")
        else:
            print("  exec 45.20's memory sizer patch: none needed, it does not size $c00000 for itself")
    return (execat, execcode)
#kick --exec without an IMAGE: the physical ROM's own modules where they are, and the 16 bytes of its header the stub checks there at every reset, its version among them.
(ROMBASE, ROMCHECKED) = (0x00F80000, 16)
def _execbuild(kicker, builds, path):
    #This machine's build of exec 45.20 among those execentry found in the file, printed; refused where the machine cannot be placed or the file holds no build for it, with nothing on the Amiga written.
    #An A3000 or A4000 by its socket ROM's test of their cold-boot flag, then the A4000 by AGA's Lisa and the A3000 by ECS Denise; every other machine takes the A600 and A1200 build, as it did when that was the only one.
    if not kicker.coldbootflag():
        (machine, why) = ("A600 and A1200", "its socket ROM does not test the A3000/A4000 cold-boot flag")
    elif (denise := kicker.denise()) in (LISAID, ECSDENISEID):
        (machine, why) = ("A4000", "its socket ROM tests the A3000/A4000 cold-boot flag, and AGA's Lisa answers DENISEID") if denise == LISAID else ("A3000", "its socket ROM tests the A3000/A4000 cold-boot flag, and ECS Denise answers DENISEID")
    else:
        raise Refused(f"this machine's socket ROM tests the A3000/A4000 cold-boot flag, but DENISEID's low byte reads {'differently at each read' if denise is None else f'{denise:#04x}'}, neither AGA's Lisa, an A4000's, nor ECS Denise, an A3000's, so which of BoingBag 2's exec builds it takes is not known. Nothing on the Amiga was changed.")
    held = [found for found in builds if found[0][0] == machine]
    if not held:
        raise Refused(f"{path} holds exec 45.20's {' and '.join(found[0][0] for found in builds)} build{'s' if len(builds) > 1 else ''}, and this machine takes the {machine} build: {why}. Nothing on the Amiga was changed.")
    (build, hunks, table, entry) = held[0]
    print(f"{path}: BoingBag 2's exec 45.20, the {machine} build{'' if entry is None else f', entry {entry} of this AmigaOS ROM Update'}, its range table at {table:#x}")
    print(f"  this machine takes the {machine} build: {why}")
    return held[0]
def runkickrom(args):
    #exec 45.20 over the physical ROM's own modules, as AmigaOS 3.9's SetPatch runs it, but placed, checked and entered by our stub, so softkick loadmodule's modules join it and unkick or the escape window boots the plain ROM.
    given = [option for (option, value) in (("--table", args.table), ("--ext", args.ext), ("--ext-table", args.ext_table), ("--patch", args.patch), ("--dest", args.dest), ("--memtype", args.memtype), ("--save", args.save), ("--inplace", args.inplace), ("--nofix", args.nofix)) if value]
    if given:
        raise SystemExit(f"{', '.join(given)} goes with an IMAGE, and --exec without one runs the physical ROM's own modules.")
    builds = fromfile(execentry, open(args.exec, "rb").read(), name=args.exec)
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        kicker.dry = args.dry_run
        _report(session, kicker)
        chosen = _execbuild(kicker, builds, args.exec)
        _foreign(args, kicker)
        #Its header and the size below its top name a kickstart's version and size as an image's do.
        (head, size) = (kicker.socket()[32:32 + 0x18], 0x1000000 - kicker.socketbase())
        if head[:4] != bytes.fromhex("11144EF9") or size != KICKWINDOW or imageversion(head) != 40:
            raise Refused(f"the physical ROM is kickstart {imageversion(head)}, {size // 1024}K, and exec 45.20's {chosen[0][0]} build serves a 512K kickstart 40's modules. Nothing on the Amiga was changed.")
        print("  the physical ROM's own modules, kickstart {}.{}, at {:#x}".format(*struct.unpack_from(">HH", head, 0xC), ROMBASE))
        walk = kicker.stubwalk(40, False)
        block = args.block if args.block is not None else kicker.chooseblock(ROMBASE, 40)
        if args.block is not None and (word := kicker.sized(block, KICKBLOCKSIZE)) is not None:
            raise Refused(f"--block {block:#x} {kicker.sizedtext(word)}. The kick would fall back to the ROM at the reset; nothing on the Amiga was changed.")
        print(f"  kick block at {block:#010x}")
        (execat, execcode) = _execplace(args, session, kicker, chosen, ROMBASE, KICKWINDOW, block, session.amiga.peek16(EXTROMBASE) == 0x1111, 40, walk)
        records = kicker.boardrecords()
        execrange = (execat, len(execcode))
        kicker.reserve(ROMBASE, KICKWINDOW, block, execrange)
        for board in kicker.saveboards(block, records):
            print(f"  recorded board memory {board['lower']:#010x}..{board['upper']:#010x} attributes {board['attributes']:#06x} pri {board['pri']}")
        method = checkmethod(args, kicker)
        check = kicker.check(head[:ROMCHECKED], method)
        execcheck = kicker.check(bytes(execcode), method)
        retries = args.retries if args.retries is not None else (0 if earlyram(execat) else RETRIES)
        regions = kicker.kickregions(block, ROMBASE, KICKWINDOW, 40, execrange)
        memlist = kicker.writememlists(block, regions)
        cool = kicker.installcool(block) if args.cool_debug else 0
        resident = kicker.installresident(block, noaddmem=args.noaddmem, oneshot=args.one_shot, stubdebug=args.stub_debug, inheader=args.inheader)
        kicker.upload(bytes(execcode), execat)
        if session.snip.amigakeysum(execat, len(execcode)) != session.snip.keysum(bytes(execcode)):
            raise Refused(f"exec 45.20 at {execat:#x} does not read back as what was sent; nothing has been armed.")
        kicker.writekicktags(block, kicker.kicktags(block + KICKBLOCK_TAGS) + [execat + chosen[0][6]])
        print(f"  exec 45.20 uploaded to {execat:#010x}, its alert.hook {execat + chosen[0][6]:#010x} a kick tag")
        print(f"  kick block {block:#010x}..{block + KICKBLOCKSIZE:#010x}, resident at {resident:#010x}, tags {[hex(tag) for tag in kicker.kicktags(block + KICKBLOCK_TAGS)]}, KickCheckSum {kicker.sumkickdata(block + KICKBLOCK_TAGS, memlist):#010x}")
        for (base, span) in regions:
            print(f"  KickMemPtr {'would reserve' if args.dry_run else 'reserves'} {base:#010x}..{base + span:#010x}, which the incoming exec AllocAbs's away before any KickTag runs")
        stub = kicker.arm(block, ROMBASE, ROMCHECKED, args.kickserper, args.frames, args.escape_char, stubdebug=args.stub_debug, retries=retries, retryframes=args.retry_frames, memlist=memlist, cool=cool, method=method, check=check, span=KICKWINDOW, execrange=execrange, execcheck=execcheck)
        print(f"verified on the Amiga. ColdCapture {'would be armed' if args.dry_run else 'armed'} at {stub:#x}, escape {args.escape_char:#04x} for {args.frames} counts ({args.frames / 100:.2f}s at 50 Hz) at serper {args.kickserper}.")
        print(f"  every reset checks the physical ROM's header by {kicker.checkname(method)}, which must come to {check[0]:#010x} {check[1]:#010x}, and then exec 45.20, which must come to {execcheck[0]:#010x} {execcheck[1]:#010x} before the stub enters it")
        print(f"  {retries} check retries {args.retry_frames / 100:.2f}s apart ({args.retry_frames} counts at 50 Hz)" + (", since exec 45.20 is in memory that may not have woken up when ColdCapture runs" if retries else ", since what it checks is in memory that answers from reset"))
        print("  --noaddmem: the kick will come up with chip RAM only" if args.noaddmem else "  the memory the board lost to autoconfig comes back by itself, " + ("its header over what the kick holds there (--inheader)" if args.inheader else "its header ending below what the kick holds there"))
        if args.stub_debug:
            print("  --stub-debug: the stub sends 0x4b out of the serial port the moment it is entered")
        if cool:
            print(f"  --cool-debug: CoolCapture points at {cool:#x}, so the kicked system enters the debugger during its own startup, before the resident walk")
        print("  --one-shot: the next reset after that returns to the plain ROM" if args.one_shot else "  PERSISTENT: every reset comes up on exec 45.20 until you unkick, escape or power off")
        print("WARNING: if the kicked system's startup runs AmigaOS 3.9's SetPatch with its ROM update in DEVS:, give that SetPatch NOROMUPDATE before the reset, or it installs its own exec update over this kick, takes ColdCapture and reboots into the physical ROM's modules.")
        if args.dry_run:
            print(f"After a real run the next reset would boot the physical ROM's own modules on exec 45.20 at {execat:#x}; the left mouse button held alone, ESC tapped, or {args.escape_char:#04x} sent, during the window would boot the plain ROM instead.")
        else:
            print(f"The next reset boots the physical ROM's own modules on exec 45.20 at {execat:#x}. Hold the left mouse button alone, tap ESC, or send {args.escape_char:#04x}, during the window to boot the plain ROM instead.")
    except BaseException as error:
        if isinstance(error, Refused):
            kicker.giveback()
        session.close()
        raise
    if args.dry_run:
        return _dryend(session, kicker, "A real run would reset here." if args.reset else None)
    if args.reset:
        return _reboot(session)
    session.close()
    return 0
def _earlygate(args, session, kicker, ext, hunks, aros, targetversion, walk):
    #Why no RomTag goes in the image, or None. A 1.x socket validates ExecBase before any board has an address, so one on a board loses the kick at the next reset: MEASURED under 34.5 (#504).
    socketversion = kicker.socketversion()
    reasons = ((args.save or args.inplace, "--save and --inplace prepare an image for flash, before the block it would name exists"),
               (hunks or aros, "AROS's exec was not examined for it"),
               (ext or args.exec, "a 1 MB image or kick --exec was not tested with it"),
               (args.noaddmem, "--noaddmem leaves the boards out altogether"),
               (targetversion < 36, "a 1.x image has no RTF_SINGLETASK pass"),
               (socketversion < 36, f"the socket ROM is kickstart {socketversion}, which cannot reach an ExecBase on a board at the next reset"),
               (not any(dev["type"] & kicker.ERT_TYPEMASK == kicker.ERT_NEWBOARD for dev in walk[0][:walk[1]]), "the stub places no Zorro II board"))
    return next((text for (cond, text) in reasons if cond), None)
def runkick(args):
    if args.image is None:
        if not args.exec:
            raise SystemExit("softkick kick needs an IMAGE, or --exec without one to run the physical ROM's own modules on exec 45.20.")
        return runkickrom(args)
    image = args.rom if args.rom is not None else open(args.image, "rb").read()
    if image[:2] == b"\x1f\x8b":
        image = gzip.decompress(image)
    hunks = fromfile(parse, image) if image[:4] == struct.pack(">I", HUNK_HEADER) else None
    memtypes = memflags(image) if hunks else None
    if (args.save or args.inplace) and args.dest is None:
        raise SystemExit("--save and --inplace need --dest, the address the flash answers at.")
    ext = None
    if hunks:
        if args.table or args.ext or args.ext_table or args.patch:
            raise SystemExit(f"{args.image} is a hunk ROM, which carries its own relocations, so it takes no --table, --ext, --ext-table or --patch.")
        image = fromfile(flatten, hunks, 0)[0]
        if image[0:2] not in (b"\x11\x11", b"\x11\x14") or image[2:4] != b"\x4e\xf9":
            raise SystemExit(f"{args.image}'s first hunk does not start with a kickstart header, $1111 or $1114 and a jmp, so the stub has nothing to enter it by.")
        #A power of two from 512K, since the image is placed aligned to its size, with the end clear for the checksum the ROM patches rewrite there.
        size = 1 << max(19, (len(image) + SUMOFFSET - 1).bit_length())
        print(f"{args.image}: a hunk ROM of {len(hunks)} hunks, {len(image)} bytes and {sum(len(offsets) for hunk in hunks for offsets in hunk[3].values())} relocations, kicked in a {size // 1024}K slot")
        image = image.ljust(size, b"\0")
    else:
        (image, found) = fromfile(readrom, image, name=args.image)
        print(f"{args.image}: {found}")
        if len(image) == 2 * RomUtils.EXTROMSIZE:
            if args.ext:
                raise SystemExit(f"{args.image} is a whole 1 MB ROM, extended ROM included, so it takes no --ext.")
            (ext, image) = (image[:RomUtils.EXTROMSIZE], image[RomUtils.EXTROMSIZE:])
            print("  kicked as its two ROMs, as IMAGE with --ext would be: --table is the kickstart ROM's, --ext-table the extended ROM's")
        elif args.ext:
            (ext, found) = fromfile(readrom, open(args.ext, "rb").read(), name=args.ext)
            print(f"{args.ext}: {found}")
        if args.ext_table and not ext:
            raise SystemExit("--ext-table goes with an extended ROM, from --ext or a 1 MB IMAGE.")
        _refusearos(args.image, image)
        if ext:
            _refusearos(args.ext or args.image, ext)
        (base, size, entry) = fromfile(validate, image)
        table = fromfile(readtable, open(args.table, "rb").read()) if args.table else None
        print(f"{args.image}: {size // 1024}K for {base:#x}, entry {entry:#010x}, checksum {storedsum(image):#010x}")
    original = image
    if ext:
        fromfile(validate, ext)
        exttable = fromfile(readtable, open(args.ext_table, "rb").read()) if args.ext_table else None
        print(f"{args.ext or args.image}: the extended ROM, {len(ext) // 1024}K for {EXTBASE:#x}, entry {struct.unpack('>I', ext[4:8])[0]:#010x}, checksum {storedsum(ext):#010x}; kicked as one {(size + len(ext)) // 1024}K image, this ROM first")
        (original, size) = (ext + image, size + len(ext))
    #From the image as read, before anything patches it: what the stub records, and what a running kick is compared by.
    identity = 0 if hunks or args.exec or args.save or args.rom is not None else kickidentity(ext, image, [open(path, "rb").read() for path in args.patch], args.nofix)
    #Before the machine is touched: kicked unpatched, ROM-Wack's line editor jumps on control characters, the host's own ^X included.
    keymap = keymapsites(image) if WACKBANNER in image else []
    #An image read back from a window we patched, or saved from one, carries the patch already, and is kicked as it is.
    ended = keymapsites(image, ended=True) if WACKBANNER in image and not keymap else []
    if WACKBANNER in image and len(keymap) != 1 and len(ended) != 1:
        raise Refused(f"{args.image} carries ROM-Wack, but the end of its command keymap was found {len(keymap)} times rather than once, so it cannot be patched and would jump on control characters once kicked.")
    if args.exec:
        if hunks or ext:
            raise SystemExit(f"--exec takes a 512K kickstart ROM image alone, and {args.image} is {'a hunk ROM' if hunks else 'kicked with an extended ROM'}.")
        if imageversion(image) != 40:
            raise SystemExit(f"--exec runs a 3.1 image on BoingBag 2's exec 45.20, and {args.image} is kickstart {imageversion(image)}.")
        builds = fromfile(execentry, open(args.exec, "rb").read(), name=args.exec)
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        kicker.dry = args.dry_run
        _report(session, kicker)
        #The running kick's image, patch files and fixes would only reset into what runs, and a Startup-Sequence running the line at every boot would never get past it.
        if identity and not args.force and (running := kicker.findstub(running=True)[1]) and running["identity"] == identity:
            print("The running kick holds this image already, with the same --patch files and --nofix, so nothing was armed and there is no reset: --force kicks it again.")
            session.close()
            return 0
        chosen = _execbuild(kicker, builds, args.exec) if args.exec else None
        #Asked again at arm(), but a refusal there comes after the reservation and the upload, minutes at 9600 baud; --save arms nothing.
        if not args.save:
            _foreign(args, kicker)
        #The TARGET's version, not the host's: below v36 it is what carves its stack off the top of chip or slow over our placements.
        targetversion = imageversion(image)
        #AROS calls itself 46 there, and differs from Commodore's ROMs in its stack and in how it sums the triple.
        aros = isaros(image)
        zorro3 = kicker.zorro3(targetversion, aros)
        walk = kicker.stubwalk(targetversion, aros)
        (mode, why) = _mmumode(args, kicker, image, hunks, aros, None if hunks else base)
        _maponly(args, mode, why)
        below = KICKMMU_SIZE if mode != "plain" else 0
        if args.dest is not None and (stop := kicker.stopped(args.dest - below, below + size, walk)):
            raise Refused(f"--dest {args.dest:#x} {kicker.stoptext(stop, walk)}. The kick would fall back to the ROM at the reset; nothing on the Amiga was changed.")
        #Not for --save, which arms nothing: where its image will lie, and under which ExecBase, is not this machine's to say.
        if args.dest is not None and not args.save and (word := kicker.sized(args.dest - below, below + size)) is not None:
            raise Refused(f"--dest {args.dest:#x} {kicker.sizedtext(word)}. The kick would fall back to the ROM at the reset; nothing on the Amiga was changed.")
        if mode != "plain" and args.dest is not None and args.dest & 0x3FFFF:
            raise Refused(f"--dest {args.dest:#x}: the MMU maps and protects whole 256K stretches, so the image has to start on one; --no-mmu kicks it there unprotected.")
        (dest, kind, passed) = (args.dest, None, []) if args.dest is not None else kicker.choosedest(size, args.memtype, targetversion, aros, args.block, walk, below=below)
        #The MMU's area has to answer after a RESET a program makes with translation still on, as on a 68030 that keeps it: chip goes under /OVL and a Zorro II board loses its address there.
        if mode != "plain" and dest - below < 0x01000000:
            if args.relocate:
                raise Refused(f"--relocate: the image would go at {dest:#x}, below 16 MB, where a RESET hides chip and unplaces Zorro II boards, so the MMU's tables cannot live there; --no-mmu kicks it there unprotected.")
            (mode, why, below) = ("plain", "the image goes below 16 MB, where a RESET hides chip and unplaces Zorro II boards, so the MMU's tables cannot live there", 0)
            if args.dest is None:
                (dest, kind, passed) = kicker.choosedest(size, args.memtype, targetversion, aros, args.block, walk)
        _maponly(args, mode, why)
        print(f"  MMU: " + {"map": "the image mapped over the ROM, unrelocated", "protect": f"the image relocated, write protected where it lies ({why})", "plain": f"not used, as {why}"}[mode])
        if not hunks and mode != "map":
            table = table or looked(args, image, args.image, "kickstart")
            if ext:
                exttable = exttable or looked(args, ext, args.ext or args.image, "extended")
        for what in passed:
            print(f"  passed over {what}")
        if hunks:
            ((flat, addresses), beyond) = (fromfile(flatten, hunks, dest), [])
            relocated = flat.ljust(size, b"\0")
            #AROS scans only its .rom segment for residents, and AROSBootstrap hands it those of the MEMF_KICK one; KickTagPtr hands them over at the same point, RTF_COLDSTART.
            kicktagged = [tag for (n, flags) in enumerate(memtypes) if flags & MEMF_KICK for tag in residents(flat[addresses[n] - dest:addresses[n] - dest + hunks[n][2]], addresses[n])]
        else:
            (relocated, beyond) = ((ext + image if ext else image), []) if mode == "map" else (fromfile(relocatepair, ext, exttable, image, table, dest), []) if ext else fromfile(relocate, image, table, dest)
        #BSS is working memory every boot writes, so the check stops before it: MEASURED, AROS's .ss stack was the only hunk boot 1 changed.
        checked = max(addresses[n] - dest + len(hunk[1]) for (n, hunk) in enumerate(hunks) if hunk[0] != HUNK_BSS) if hunks else size
        print(f"relocated to {dest:#x}: {sum(1 for (a, b) in zip(original, relocated) if a != b)} bytes differ" + ("" if hunks else f", new checksum {storedsum(relocated):#010x}"))
        #Every patch is the kickstart ROM's, and each ROM sums alone: MEASURED, one 1 MB-wide pass put 3.2.2's keymap patch in workbench.library and exec ColdRebooted.
        (head, relocated, at) = (relocated[:len(ext)], relocated[len(ext):], dest + len(ext)) if ext else (b"", relocated, dest)
        #Mapped, the image runs at its own address, so what names an address in it names that.
        runsat = base if mode == "map" else at
        socketreset = kicker.socketreset()
        if mode != "plain":
            if socketreset is None:
                raise Refused("the socket ROM has no reset just before the entry its header names, so the image's reboots would have nowhere to go once translation is off; --no-mmu kicks it without the MMU.")
            area = dest - KICKMMU_SIZE
            routine = area + KICKMMU_ENTRY
            (off, goes, stack) = kicker.mmuentry(relocated, runsat)
            relocated = applypatches(relocated, image, storedsum(image), kicker.mmuentrypatches(off, routine))
            #Each half sums alone: a 1 MB image's reboots are looked for in its extended ROM too.
            reboots = rebootsites(relocated)
            if reboots:
                relocated = applypatches(relocated, image, storedsum(image), rebootpatches(reboots, routine))
            extreboots = rebootsites(head) if ext else []
            if extreboots:
                head = applypatches(head, ext, storedsum(ext), rebootpatches(extreboots, routine))
            windows = [] if mode == "protect" else [(base, at, len(relocated))] + ([(base - len(relocated), at, len(relocated))] if len(relocated) == 0x40000 else []) + ([(EXTBASE, dest, len(ext))] if ext else [])
            if windows:
                print(f"  mapped: not relocated; the MMU puts {', '.join(f'{logical:#x}..{logical + length:#x} on {physical:#x}' for (logical, physical, length) in windows)}, write protected there and where it lies")
            print(f"    the header's jmp now enters the routine at {routine:#x}; the reset before the entry at {runsat + off:#x} is a nop and the entry a bra.w to that jmp; the handover goes on at {goes:#x}" + (f" with sp {stack:#x}" if stack else ""))
            print(f"    {len(reboots) + len(extreboots)} reboot run(s) made a jmp to the routine, so none resets with translation on: {', '.join(f'{site:#x}' for site in reboots + extreboots)}")
        for path in args.patch:
            patchset = fromfile(read, open(path, "rb").read(), path)
            (patches, skipped) = resolve(patchset, kicker.runningkick() and session.execlib.version, runsat)
            relocated = fromfile(applypatches, relocated, image, patchset.checksum, patches)
            print(f"  patched from {path}: {len(patches)} write(s), checksum now {storedsum(relocated):#010x}")
            for (where, value, width) in patches:
                print(f"    {where:#08x} <- {value:#0{width * 2 + 2}x}")
            for what in skipped:
                print(f"    not applied: {what}, which is for another host or for a kick to $C00000, whose sizer c0sites finds itself")
        if (resets := resetsites(relocated)):
            target = routine if mode != "plain" else socketreset
            if socketreset is not None:
                relocated = applypatches(relocated, image, storedsum(image), resetpatches(resets, target))
                print(f"  reboot patch: {len(resets)} site(s), checksum now {storedsum(relocated):#010x}")
                for site in resets:
                    print(f"    {site:#08x}: the reset becomes jmp {target:#x}, so a reboot resets from the socket ROM rather than from this image, which a board loses at that reset")
        #After relocation, since the zeroed longword is itself a relocation site, and at every destination, since even the ROM's own layout claims NUL.
        if keymap:
            relocated = applypatches(relocated, image, storedsum(image), keymappatches(keymap))
            print(f"  keymap patch: ROM-Wack's command keymap now ends at its node at {keymap[0]:#08x}, so a control character it does not know falls through instead of jumping, checksum now {storedsum(relocated):#010x}")
        elif ended:
            print(f"  keymap patch: in the image already, ROM-Wack's command keymap ending at its node at {ended[0]:#08x}")
        #A pre-v36 target throws the handed-over ExecBase away, and the Kick triple with it, unless its own gate accepts both the version and the chip size -- MEASURED, fast RAM stayed out of the free list and the resident never ran until this was patched.
        if (gates := warmgatesites(relocated)):
            maxlocmem = session.amiga.peek32(session.execlib.base + session.execlib.MaxLocMem)
            relocated = applypatches(relocated, image, storedsum(image), warmgatepatches(gates, maxlocmem))
            print(f"  ExecBase gate patch: {len(gates)} site(s), checksum now {storedsum(relocated):#010x}")
            for (where, bound) in gates:
                print(f"    {where + 4:#08x}: the version check NOPped, and the MaxLocMem bound at {where + 12:#08x} widened from {bound:#x} to this machine's {maxlocmem:#x}")
        if (masks := masksites(relocated)):
            relocated = applypatches(relocated, image, storedsum(image), maskpatches(masks))
            print(f"  alert mask patch: {len(masks)} site(s), checksum now {storedsum(relocated):#010x}")
            for site in masks:
                print(f"    {site:#08x}: andi.l #$00ff0001 becomes #$ff000001, so an alert takes the ExecBase coldkick moves into slow RAM rather than reboot for want of one")
        if mode != "map" and (wackmasks := wackmasksites(relocated)):
            relocated = applypatches(relocated, image, storedsum(image), wackmaskpatches(wackmasks))
            print(f"  ROM-Wack mask patch: {len(wackmasks)} site(s), checksum now {storedsum(relocated):#010x}")
            for site in wackmasks:
                print(f"    {site:#08x}: andi.l #$00ffffff becomes #$ffffffff, so ROM-Wack's keymap walk follows its own pointers above 16 MB")
        (fixes, odd) = ([], []) if args.nofix else romfixsites(relocated)
        if fixes:
            relocated = applypatches(relocated, image, storedsum(image), romfixpatches(fixes))
            print(f"  ROM fix patch: {len(fixes)} fix(es), checksum now {storedsum(relocated):#010x}")
            for (name, sites, old, new) in fixes:
                print(f"    {', '.join(f'{site:#08x}' for site in sites)}: {name}")
        for (name, count, wanted) in odd:
            print(f"  ROM fix patch: {name} left alone, its faulty run being found {count} time(s) rather than {wanted}")
        #Only under a $1111 ROM at $F00000 that is not this image, the one place the jump is taken; every cold start reads that word, so reading it here is safe on any machine.
        extrom = session.amiga.peek16(EXTROMBASE) == 0x1111 and not dest <= EXTROMBASE < dest + size
        if extrom and (handoffs := extromsites(relocated)):
            relocated = applypatches(relocated, image, storedsum(image), extrompatches(handoffs, relocated))
            print(f"  extended ROM patch: {len(handoffs)} site(s), checksum now {storedsum(relocated):#010x}")
            for site in handoffs:
                print(f"    {site:#08x}: bne.s made bra.s, so the cold start no longer hands the machine to the $1111 ROM at {EXTROMBASE:#x} (a CDTV's extended ROM and its own exec)")
        if overlaid(at):
            sites = ovlsites(relocated)
            if sites:
                relocated = applypatches(relocated, image, storedsum(image), ovlpatches(sites))
                print(f"  overlay patch: {len(sites)} /OVL release site(s) NOPped, checksum now {storedsum(relocated):#010x}")
                for (where, length) in sites:
                    print(f"    {where:#08x}: {length} bytes releasing CIA-A DDRA, which would put the host ROM over this image mid-instruction")
            else:
                print("  overlay patch: none needed, this image never floats CIA-A port A")
        for (site, old, new) in beyond:
            print(f"  past the ROM top, rewritten whole: {site:#x} {old:#010x} -> {new:#010x}")
        #Only the image itself, never the 512K a ROM window spans: a 256K kickstart mirrors into the lower half on real hardware, but nothing reads the mirror. Its own range table covers $FC0000..$1000000 alone, and no relocation site in it names the lower half, so filling one costs 256K of fast RAM and buys nothing.
        block = args.block if args.block is not None else kicker.chooseblock(dest - below, targetversion, aros=aros)
        if args.block is not None and not args.save and (word := kicker.sized(block, KICKBLOCKSIZE)) is not None:
            raise Refused(f"--block {block:#x} {kicker.sizedtext(word)}. The kick would fall back to the ROM at the reset; nothing on the Amiga was changed.")
        print(f"  image in {kind} at {dest:#010x}, kick block at {block:#010x}" if kind else f"  image at {dest:#010x} as asked, kick block at {block:#010x}")
        if not args.one_shot and not earlyram(dest) and not args.inplace and not args.save:
            #What the walk reaches is a board the stub places; everything else out here has to answer by itself.
            if any(dev["base"] <= dest < dev["base"] + dev["size"] for dev in walk[0][:walk[1]]):
                print("  the image is on a board, which the stub gives its address at ColdCapture from the recorded table before summing.")
            else:
                print("  the image is in memory the stub gives no address at ColdCapture, so the kick holds only if that memory answers by itself at the reset, as motherboard RAM and a TF534's RAM do; where it does not, the stub finds no image and the ROM boots.")
        #Placed after the block is chosen because the sizer's probe writes reach both: they walk $C00000 to $DC0000 every 256K whatever is living there, so an image or a block in slow is written over by the kicked image's own cold start, AFTER the stub has checksummed it and handed over. The boot that does it survives; the next one finds the image changed and refuses it.
        if insized(dest) or insized(block):
            sites = c0sites(relocated)
            if sites:
                maxextmem = session.amiga.peek32(session.execlib.base + session.execlib.MaxExtMem)
                relocated = applypatches(relocated, image, storedsum(image), c0patches(sites, maxextmem))
                print(f"  memory sizer patch: {len(sites)} site(s), checksum now {storedsum(relocated):#010x}")
                for (bound, call, width) in sites:
                    print(f"    {bound:#08x}: the $dc0000 bound becomes this machine's MaxExtMem {maxextmem:#x}, and the call at {call:#08x} becomes movea.l a1,a4, so the image takes that as the answer and never probes over itself")
            else:
                print("  memory sizer patch: none needed, this image does not size $c00000 for itself")
        #Lists the boards the stub places before exec moves ExecBase into the best memory listed, so it lands on one as under the socket ROM: an RTF_SINGLETASK RomTag in the image itself, the only place that pass looks.
        why = _earlygate(args, session, kicker, ext, hunks, aros, targetversion, walk)
        if why is None:
            (site, why) = kicker.earlysite(relocated, runsat)
        accept = why is None
        if accept:
            relocated = applypatches(relocated, image, storedsum(image), kicker.earlypatches(site, runsat, block))
            print(f"  early memory: RTF_SINGLETASK RomTag at {runsat + site:#010x}, priority {KICKRESIDENTEARLYPRI}, so the recorded boards are listed before exec moves ExecBase; checksum now {storedsum(relocated):#010x}")
        else:
            print(f"  early memory: no RomTag written, as {why}; ExecBase stays where this image's own exec puts it without the boards")
        relocated = head + relocated
        if mode != "plain":
            relocated = kicker.mmuarea(relocated[:KICKMMU_HEADERSIZE], area, block, socketreset, goes, stack, windows, [(dest, size)]) + relocated
            (dest, size, checked) = (area, size + KICKMMU_SIZE, checked + KICKMMU_SIZE)
            print(f"  MMU area at {area:#010x}: the routine, then mmu.library's own layout of tables (TC $82A08680), walked here before arming; the stub checks and enters it with the image")
        if args.save and args.dry_run:
            print(f"  a real run would save it to {args.save} for {dest:#010x}, checksum {storedsum(relocated):#010x}; nothing on the Amiga would be changed")
            return _dryend(session, kicker, None)
        if args.save:
            open(args.save, "wb").write(relocated)
            print(f"  saved to {args.save} for {dest:#010x}, checksum {storedsum(relocated):#010x}; nothing on the Amiga was changed")
            session.close()
            return 0
        #Checked on the Amiga rather than pulled back over serial, the same way a500flash verifies a bank; before anything is reserved, so a refusal changes nothing.
        if args.inplace:
            if session.snip.amigakeysum(dest, len(relocated)) != session.snip.keysum(relocated):
                raise Refused(f"the image at {dest:#x} is not the one this kick would place there; burn the --save output there first. Nothing on the Amiga was changed.")
            print(f"  not uploaded: {dest:#010x} already holds exactly this image")
        if args.exec:
            (execat, execcode) = _execplace(args, session, kicker, chosen, dest, size, block, extrom, targetversion, walk)
        #Gathered before anything is reserved, so a machine with more board memory than the table holds is refused with nothing changed.
        records = kicker.boardrecords()
        execrange = (execat, len(execcode)) if args.exec else None
        kicker.reserve(dest, size, block, execrange)
        #Recorded now because the incoming exec will not see the boards at all: autoconfig answers once per power-on, so a board already configured stays silent through the second scan.
        for head in kicker.saveboards(block, records):
            print(f"  recorded board memory {head['lower']:#010x}..{head['upper']:#010x} attributes {head['attributes']:#06x} pri {head['pri']}")
        if zorro3:
            print("  the stub places a Zorro III board too: this image's expansion.library knows none, and would leave it and every board behind it without an address")
        zorro3block = kicker.zorro3block(walk)
        if zorro3block:
            print(f"  it looks for {zorro3block} such board(s) at $FF000000 too, where an A3000's or A4000's ask")
        if not args.inplace:
            #In an MMU kick the tables go up as zeros, so that what stands there once the Amiga's builder has run is its own work.
            sent = relocated[:KICKMMU_ROOT] + bytes(KICKMMU_SIZE - KICKMMU_ROOT) + relocated[KICKMMU_SIZE:] if mode != "plain" else relocated
            for offset in range(0, len(sent), BLOCKSIZE):
                kicker.upload(sent[offset:offset + BLOCKSIZE], dest + offset)
            print(f"  uploaded {size // 1024}K to {dest:#010x}")
            if session.snip.amigakeysum(dest, len(sent)) != session.snip.keysum(sent):
                raise Refused(f"the image at {dest:#x} does not read back as what was sent; nothing has been armed.")
            if mode != "plain":
                kicker.buildtables(dest)
                if session.snip.amigakeysum(dest, len(relocated)) != session.snip.keysum(relocated):
                    raise Refused("the tables the Amiga built are not the ones the host's model built; nothing has been armed.")
                print("  the Amiga built the tables from the area's map, byte for byte the host's model")
        #What the stub checks the image against at every reset, computed from the very bytes just verified.
        method = checkmethod(args, kicker)
        check = kicker.check(bytes(relocated[:checked]), method)
        execcheck = kicker.check(bytes(execcode), method) if args.exec else (0, 0)
        #Flash answers from reset as chip does; kick --exec's exec is checked under the same retries, so it counts too.
        retries = args.retries if args.retries is not None else (0 if (earlyram(dest) or args.inplace) and (not args.exec or earlyram(execat)) else RETRIES)
        #Anything in chip or slow needs taking out of the incoming exec's free memory, since exec sizes those by probing and would otherwise hand the image straight back out. An expansion board is left out deliberately: one failed AllocAbs and no KickTag runs at all.
        regions = kicker.kickregions(block, dest, size, targetversion, execrange)
        memlist = kicker.writememlists(block, regions)
        cool = kicker.installcool(block) if args.cool_debug else 0
        #A 1.x exec turns a 68020's or 68030's instruction cache on and never clears it, so the resident clears it after every FreeMem there.
        #AROS's MMU and 3.2's mmu.library map RAM by the memory list, so their images get what the kick holds on a board inside its header unasked.
        inheader = "--inheader" if args.inheader else "AROS maps RAM by the memory list" if aros else "3.2's mmu.library maps RAM by the memory list" if targetversion == 47 else None
        resident = kicker.installresident(block, noaddmem=args.noaddmem, oneshot=args.one_shot, stubdebug=args.stub_debug, keepserper=aros, flushcache=targetversion < 36 and kicker.execlib.cputype() in ("68020", "68030"), accept=accept, inheader=inheader is not None, beforeexpansion=targetversion < 36)
        if kicker.coldbootflag():
            gary = kicker.installgary(block)
            print(f"  this socket ROM takes a reset that finds the A3000/A4000 cold-boot flag set as a cold boot, so softkick.gary at {gary:#010x} sets it once this one-shot kick has booted: an A3000's then turns off a 68030's MMU, which a reset out of AROS leaves on" if args.one_shot else f"  this socket ROM drops ExecBase at a reset that finds the A3000/A4000 cold-boot flag set, which an A600 image's Gayle probe sets, so softkick.gary at {gary:#010x} clears it after the last probe")
        if hunks and kicktagged:
            kicker.writekicktags(block, kicker.kicktags(block + KICKBLOCK_TAGS) + kicktagged)
            print(f"  {len(kicktagged)} RomTags of its MEMF_KICK hunks given to KickTagPtr, which is how the image gets them without AROSBootstrap")
        if args.exec:
            kicker.upload(bytes(execcode), execat)
            if session.snip.amigakeysum(execat, len(execcode)) != session.snip.keysum(bytes(execcode)):
                raise Refused(f"exec 45.20 at {execat:#x} does not read back as what was sent; nothing has been armed.")
            #Its alert.hook lies past the table's own range, where only KickTagPtr hands it over.
            kicker.writekicktags(block, kicker.kicktags(block + KICKBLOCK_TAGS) + [execat + chosen[0][6]])
            print(f"  exec 45.20 uploaded to {execat:#010x}, its alert.hook {execat + chosen[0][6]:#010x} a kick tag")
        print(f"  kick block {block:#010x}..{block + KICKBLOCKSIZE:#010x}, resident at {resident:#010x}, tags {[hex(tag) for tag in kicker.kicktags(block + KICKBLOCK_TAGS)]}, KickCheckSum {kicker.sumkickdata(block + KICKBLOCK_TAGS, memlist, aros):#010x}")
        for (base, span) in regions:
            print(f"  KickMemPtr {'would reserve' if args.dry_run else 'reserves'} {base:#010x}..{base + span:#010x}, which the incoming exec AllocAbs's away before any KickTag runs")
        #The vector last, so a fault part way through cannot leave a reset pointing at a half-built stub.
        stub = kicker.arm(block, dest, checked, args.kickserper, args.frames, args.escape_char, stubdebug=args.stub_debug, retries=retries, retryframes=args.retry_frames, memlist=memlist, cool=cool, method=method, check=check, aros=aros, span=size, zorro3=zorro3, zorro3block=zorro3block, execrange=execrange or (0, 0), execcheck=execcheck, identity=identity)
        print(f"verified on the Amiga. ColdCapture {'would be armed' if args.dry_run else 'armed'} at {stub:#x}, escape {args.escape_char:#04x} for {args.frames} counts ({args.frames / 100:.2f}s at 50 Hz) at serper {args.kickserper}.")
        #SetPatch 1.x writes $F80000 on every run unless a SetPatch-01 port is up: romfix plants one and stands in for it on a 1.x image, and kickmark plants a marked one where nothing else has.
        if mode != "plain":
            for name in (["romfixmodule.o"] if targetversion < 36 else []) + ["kickmark.o"]:
                print(f"  {name} in the block, its RomTag at {kicker.blockmodule(block, asmdata(name)):#010x}")
        print(f"  every reset checks the image by {kicker.checkname(method)}, which must come to {check[0]:#010x} {check[1]:#010x}" + (f", up to {dest + checked:#x}, where its BSS begins" if checked != size else ""))
        if args.exec:
            print(f"  and then exec 45.20, which must come to {execcheck[0]:#010x} {execcheck[1]:#010x} before the stub enters it")
        print(f"  {retries} check retries {args.retry_frames / 100:.2f}s apart ({args.retry_frames} counts at 50 Hz)" + (", since what it checks is in memory that may not have woken up when ColdCapture runs" if retries else ", since what it checks is in memory that answers from reset"))
        print("  --noaddmem: the kick will come up with chip RAM only" if args.noaddmem else "  the memory the board lost to autoconfig comes back by itself, " + (f"its header over what the kick holds there ({inheader})" if inheader else "its header ending below what the kick holds there"))
        if args.stub_debug:
            print("  --stub-debug: the stub sends 0x4b out of the serial port the moment it is entered")
        if cool:
            print(f"  --cool-debug: CoolCapture points at {cool:#x}, so the kicked image enters the debugger during its own startup, before the resident walk")
        print("  --one-shot: the next reset after that returns to the ROM" if args.one_shot else "  PERSISTENT: every reset comes up on the image until you unkick, escape or power off")
        if args.exec:
            print("WARNING: if the kicked system's startup runs AmigaOS 3.9's SetPatch with its ROM update in DEVS:, give that SetPatch NOROMUPDATE before the reset, or it installs its own exec update over this kick, takes ColdCapture and reboots into the physical ROM's modules.")
        elif kicker.romupdate():
            print(f"WARNING: AmigaOS 3.9's ROM update is installed, and the SetPatch that installed it will install it again on the kicked system, which can leave it rebooting over and over. {SETPATCHADVICE}")
        if args.dry_run:
            print(f"After a real run the next reset would boot {args.image} from {dest:#x}; the left mouse button held alone, ESC tapped, or {args.escape_char:#04x} sent, during the window would boot the ROM instead.")
        else:
            print(f"The next reset boots {args.image} from {dest:#x}. Hold the left mouse button alone, tap ESC, or send {args.escape_char:#04x}, during the window to boot the ROM instead.")
    except BaseException as error:
        if isinstance(error, Refused):
            kicker.giveback()
        session.close()
        raise
    if args.dry_run:
        return _dryend(session, kicker, "A real run would reset here." if args.reset else None)
    if args.reset:
        return _reboot(session)
    session.close()
    return 0
#How long the routine takes to be back in the debugger where the window did not show its copy, with room to spare: a boot into the image says nothing for longer.
MAPROMBACK = 1.5
def _answers(serial, seconds):
    #Whether the Amiga sends anything within the time, polled without reading or sending: a byte sent would land in a machine that may be booting.
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if serial.in_waiting:
            return True
        time.sleep(0.02)
    return False
def runmaprom(args):
    #The window is the kick: the image goes over the RAM MapROM shows there, and the machine resets into it with nothing of ours armed or left running.
    image = open(args.image, "rb").read()
    if image[:2] == b"\x1f\x8b":
        image = gzip.decompress(image)
    if image[:4] == struct.pack(">I", HUNK_HEADER):
        raise SystemExit(f"{args.image} is a hunk ROM, which its own relocations place: softkick kick takes it, where maprom takes an image built for the ROM window.")
    (image, found) = fromfile(readrom, image, name=args.image)
    print(f"{args.image}: {found}")
    if len(image) == 2 * RomUtils.EXTROMSIZE:
        image = image[RomUtils.EXTROMSIZE:]
        print(f"{args.image}: a 1 MB ROM, of which the kickstart half is taken, as the board's own copy at power-on takes it; the extended half is left out, since MapROM shows memory exec hands out at $E00000, so the modules it holds are in no boot unless loaded from disk")
    if args.exact and args.patch:
        raise SystemExit("--exact writes the image as the file holds it, so it takes no --patch.")
    _refusearos(args.image, image)
    (base, size, entry) = fromfile(validate, image)
    if base + size != 0x1000000:
        raise SystemExit(f"{args.image} is built for {base:#x}, and MapROM shows its RAM at {ROMBASE:#x}..$1000000: softkick kick takes it.")
    print(f"{args.image}: {size // 1024}K for {base:#x}, entry {entry:#010x}, checksum {storedsum(image):#010x}")
    keymap = keymapsites(image) if WACKBANNER in image and not args.exact else []
    ended = keymapsites(image, ended=True) if WACKBANNER in image and not keymap and not args.exact else []
    if WACKBANNER in image and not args.exact and len(keymap) != 1 and len(ended) != 1:
        raise Refused(f"{args.image} carries ROM-Wack, but the end of its command keymap was found {len(keymap)} times rather than once, so it cannot be patched and would jump on control characters.")
    session = opensession(args)
    try:
        kicker = SoftKick(debugger=session.amiga, execlib=session.execlib, snippets=session.snip)
        kicker.dry = args.dry_run
        _report(session, kicker)
        (cpu, mmu) = (session.execlib.cputype(), kicker.mmukind())
        if cpu in ("68000", "68010") or mmu == KICKMMU68040:
            raise Refused(f"the CPU is a {'68040 or 68060' if mmu == KICKMMU68040 else cpu}, and maprom's routine clears and stops the caches as a 68020's or 68030's are. Nothing on the Amiga was changed.")
        if mmu == KICKMMU68030 and kicker.translates() and (tc := mmuregs(session.amiga, session.execlib)[0]) & 0x80000000:
            raise Refused(f"the MMU translates (TC {tc:#010x}), as under 3.2's mmu.library, which maps the board's RAM away from where MapROM shows it: run maprom where the MMU is off, such as at a boot block park. Nothing on the Amiga was changed.")
        ram = kicker.maprom()
        print(f"  MapROM: the board's RAM at {ram:#010x}..{ram + KICKWINDOW:#010x} shows at {ROMBASE:#x}..$1000000, out of the memory list")
        patched = image
        if keymap:
            patched = applypatches(patched, image, storedsum(image), keymappatches(keymap))
            print(f"  keymap patch: ROM-Wack's command keymap now ends at its node at {keymap[0]:#08x}, so a control character it does not know falls through instead of jumping, checksum now {storedsum(patched):#010x}")
        elif ended:
            print(f"  keymap patch: in the image already, ROM-Wack's command keymap ending at its node at {ended[0]:#08x}")
        for path in args.patch:
            patchset = fromfile(read, open(path, "rb").read(), path)
            (patches, skipped) = resolve(patchset, kicker.runningkick() and session.execlib.version, base)
            patched = fromfile(applypatches, patched, image, patchset.checksum, patches)
            print(f"  patched from {path}: {len(patches)} write(s), checksum now {storedsum(patched):#010x}")
            for (where, value, width) in patches:
                print(f"    {where:#08x} <- {value:#0{width * 2 + 2}x}")
            for what in skipped:
                print(f"    not applied: {what}, which is for another host or for a kick to $C00000")
        (fixes, odd) = ([], []) if args.nofix or args.exact else romfixsites(patched)
        if args.exact:
            print("  --exact: written as the file holds it, with no keymap patch, patch set or ROM fix")
        if fixes:
            patched = applypatches(patched, image, storedsum(image), romfixpatches(fixes))
            print(f"  ROM fix patch: {len(fixes)} fix(es), checksum now {storedsum(patched):#010x}")
            for (name, sites, old, new) in fixes:
                print(f"    {', '.join(f'{site:#08x}' for site in sites)}: {name}")
        for (name, count, wanted) in odd:
            print(f"  ROM fix patch: {name} left alone, its faulty run being found {count} time(s) rather than {wanted}")
        window = bytes(patched) * (KICKWINDOW // len(patched))
        #A window that holds this image already gains nothing from a reset, and a line run at every boot would never get past it.
        if not args.force and session.snip.amigakeysum(ROMBASE, KICKWINDOW) == session.snip.keysum(window):
            print("The ROM window holds exactly this image already, so nothing was written and there is no reset: --force writes it again.")
            session.close()
            return 0
        if beforereset(session, dry=args.dry_run):
            print("Not rebooting: A volume is validating.")
            print("Nothing was written to the board's RAM.")
            session.close()
            return 1
        stage = session.execlib.AllocMem(KICKWINDOW, session.execlib.MEMF_FAST | session.execlib.MEMF_PUBLIC)
        if not stage:
            raise Refused("no 512K of fast memory is free to stage the image in. Nothing on the Amiga was changed.")
        for offset in range(0, KICKWINDOW, BLOCKSIZE):
            kicker.upload(window[offset:offset + BLOCKSIZE], stage + offset)
        if session.snip.amigakeysum(stage, KICKWINDOW) != session.snip.keysum(window):
            session.execlib.FreeMem(stage, KICKWINDOW)
            raise Refused(f"the image staged at {stage:#x} does not read back as what was sent. Nothing on the Amiga was changed.")
        routine = session.snip.getaddrasm("maprom.o")
        if args.dry_run:
            print(f"  a real run would stage it at {stage:#010x}, and the routine at {routine:#010x} would write it over {ram:#010x}, read it back through the window and reset into {entry:#010x}")
            print("A real run would reset here.")
            session.execlib.FreeMem(stage, KICKWINDOW)
            return _dryend(session, kicker, None)
        print(f"  staged at {stage:#010x}; the routine at {routine:#010x} writes it over {ram:#010x}, reads it back through the window and resets into {entry:#010x}")
        shut = shutdisks(session)
        session.amiga.callargs(addr=routine, a0=stage, a1=ram, a2=ROMBASE, a3=entry, d0=KICKWINDOW, wait=False)
        if not _answers(session.serial, MAPROMBACK):
            #Not close(): writing a context back into a machine that is already resetting only stalls the link.
            session.serial.close()
            print(f"The machine is resetting into {args.image}, which stays in the window through every reset until the Amiga is switched off or another image is written over it.")
            return 0
        session.amiga.endcall()
        differs = session.amiga.frameregs[0]
        shutdisks(session, release=shut)
        session.execlib.FreeMem(stage, KICKWINDOW)
        raise Refused(f"the window read back unlike what was written, first at {differs:#x}, so the board does not show {ram:#x} there after all; nothing was kicked, and the ROM is as it was.")
    except BaseException:
        session.close()
        raise
