import re, struct, zlib
from .checksum import Checksum
from .crc import Crc
from .executils import SLOWRAM, ExecUtils
from .expansionlibrary import ExpansionLibrary
from .kickimage import EXTBASE, SIZEOFFSET, SUMOFFSET
from .mmu030 import walk
from .resources import asmdata
from .stublayout import MMUTEST_SIZE, SOCKETSNAP_SIZE, KICKMMU_AREATABLE, KICKMMU_BUILD, KICKMMU_COPYTABLE, KICKMMU_MAP, KICKMMU_MAPS, KICKMMU_ENTRY, KICKMMU_HEADERSIZE, KICKMMU_LOWTABLE, KICKMMU_OFF_BLOCK, KICKMMU_OFF_CONTINUE, KICKMMU_OFF_CRP, KICKMMU_OFF_RESET, KICKMMU_OFF_SP, KICKMMU_OFF_TC, KICKMMU_PAGETABLE, KICKMMU_ROOT, KICKMMU_SIZE, KICKMMU_TC, COLDKICK_ACCEPT, COLDKICK_ACCEPTS, COLDKICK_IDENTITY, KICKIDENTITYSTRETCH, KICKRESIDENTACCEPT, KICKRESIDENTINHEADER, KICKRESIDENTEARLYPRI, KICKRESIDENTPRI1X, KICKRESIDENTPRI, KICKRESIDENT_EARLY, CHECKCRC32, CHECKFLETCHER, COLDKICKMAGIC, COLDKICKPROGRESS, COLDKICKSTUBSIZE, COLDKICK_BASE, COLDKICK_EXEC, COLDKICK_EXECCHECK, COLDKICK_EXECSIZE, COLDKICK_CACR, COLDKICK_CHECK, COLDKICK_METHOD, COLDKICK_TABLES, KICKBLOCK_TABLES, KICKGUARD_METHOD, KICKGUARD_TABLES, COLDKICK_ESCAPE, COLDKICK_FRAMES, COLDKICK_MAGIC, COLDKICK_PROGRESS, COLDKICKTRAIL, COLDKICKTRAILMAGIC, COLDKICKTRAILSIZE, COLDKICKTRAIL_ATTEMPTS, COLDKICKTRAIL_BASE, COLDKICKTRAIL_BOOTS, COLDKICKTRAIL_HEAD, COLDKICKTRAIL_STEP, COLDKICK_ATTEMPTS, COLDKICK_BOOTS, COLDKICK_CHKBASE, COLDKICK_DEBUG, COLDKICK_ADKCON, COLDKICK_AUTOCFG, COLDKICK_CONFIGURED, COLDKICK_RESETS, COLDKICK_MEMLIST, COLDKICK_PREPARE, COLDKICK_AROSSUM, COLDKICK_RETRIES, COLDKICK_RETRYFRAMES, COLDKICK_SERPER, COLDKICK_SIZE, COLDKICK_SPAN, COLDKICK_MMU, COLDKICK_ZORRO3, KICKMMU68030, KICKMMU68040, COLDKICK_SYSBASE, COOLCAPTURESTUBSIZE, KICKBLOCKSIZE, KICKBLOCK_BOARDS, KICKBLOCK_COOL, KICKBLOCK_COPPER, KICKBLOCK_FREE, KICKBLOCK_MEMLIST, KICKBLOCK_MODULES, KICKMODULEENTRY, KICKBLOCK_RESIDENT, KICKBLOCK_STRINGS, KICKBLOCK_TAGS, KICKBLOCK_GARY, KICKGARYSTUBSIZE, KICKGARY_ENDSKIP, KICKGARY_ENTRY, KICKGARY_IDSTRING, KICKGARY_INIT, KICKGARY_MATCHTAG, KICKGARY_NAME, KICKGARY_ROMTAG, KICKBOARDENTRY, KICKBOARDMAGIC, KICKBOARDROOM, KICKBOARD_NAME, KICKBOARD_MANUFACTURER, KICKBOARD_PRODUCT, KICKMASK, KICKFAULTMAGIC, KICKFAULTSIZE, KICKFAULTVECTORS, KICKFAULT_COUNT, KICKFAULT_FRAME, KICKFAULT_FRAMESIZE, KICKFAULT_MAGIC, KICKFAULT_ORIG, KICKFAULT_REGS, KICKFAULT_SSP, KICKFAULT_SYSBASE, KICKFAULT_VECTOR, KICKFAULT_FLAGS, KICKFAULT_HELP, KICKFAULT_ALERTDATA, KICKFAULT_GURUTASK, KICKFAULT_LASTALERT, KICKFAULT_TASK, KICKFAULT_TASKTYPE, KICKFAULT_TASKPRI, KICKFAULT_TASKNAME, KICKFAULT_SPLOWER, KICKFAULT_SPUPPER, KICKFAULT_SYSSTKLOWER, KICKFAULT_SYSSTKUPPER, KICKFAULTHELP, KICKFAULTVECTORS_HOOKED, KICKFAULT_FLAGBIT_CLEAR, KICKFAULT_FLAGBIT_TOOK, KICKRESIDENTMAGIC, KICKRESIDENTDEBUG, KICKRESIDENTFREEMEMFLUSH, KICKRESIDENTKEEPSERPER, KICKRESIDENTNOADDMEM, KICKRESIDENTONESHOT, KICKRESIDENTSTUBSIZE, KICKRESIDENT_ENDSKIP, KICKRESIDENT_ENTRY, KICKRESIDENT_FLAGS, KICKRESIDENT_IDSTRING, KICKRESIDENT_INIT, KICKRESIDENT_MAGIC, KICKRESIDENT_MATCHTAG, KICKRESIDENT_NAME, KICKRESIDENT_PROGRESS, COPPERSTOP, KICKRESIDENT_ROMTAG, KICKCLAIMMAGIC, KICKCLAIMSTUBSIZE, KICKCLAIMPRI, KICKCLAIMENTRIES, KICKCLAIMENTRY, KICKCLAIMDEBUG, KICKCLAIM_MAGIC, KICKCLAIM_FLAGS, KICKCLAIM_PROGRESS, KICKCLAIM_COUNT, KICKCLAIM_SERPER, KICKCLAIM_TABLE, KICKCLAIM_ROMTAG, KICKCLAIM_MATCHTAG, KICKCLAIM_ENDSKIP, KICKCLAIM_NAME, KICKCLAIM_IDSTRING, KICKCLAIM_INIT, KICKCLAIM_ENTRY, KICKGUARDMAGIC, KICKGUARDSTUBSIZE, KICKGUARDENTRIES, KICKGUARDENTRY, KICKGUARDDEBUG, KICKGUARD_MAGIC, KICKGUARD_FLAGS, KICKGUARD_PROGRESS, KICKGUARD_COUNT, KICKGUARD_SERPER, KICKGUARD_BOOTS, KICKGUARD_FAILED, KICKGUARD_FOUND, KICKGUARD_TABLE, KICKGUARD_ROMTAG, KICKGUARD_MATCHTAG, KICKGUARD_ENDSKIP, KICKGUARD_NAME, KICKGUARD_IDSTRING, KICKGUARD_INIT, KICKGUARD_ENTRY, KICKGUARD_CAPTURE, MEMHEADERSIZE, MEMLISTENTRY, MEMLIST_ME, MEMLIST_NUMENTRIES, NT_MEMORY, KICKCLAIMLATEFLAG, KICKCLAIM_LATETAG, KICKCLAIM_LATE, KICKCLAIM_UNCHECKED, KICKCLAIM_BAD
#The window counts the beam reaching line 0 or line 256, twice a frame: 25 are 12.5 frames, 0.25s at 50 Hz, which every boot waits; a host sending the escape character must send it more often than that.
ESCAPEFRAMES = 25
#What RawIOInit() sets, and what ROM-Wack, SAD and AROS therefore all talk at, so it is the rate the host will be poking at during the boot. Deriving one from a nominal 9600 gives 368 and is wrong by four.
RAWIOSERPER = 372
#Deliberately above $80: 0x7f is poked at boot to catch optdebug and 0xed to wake setrbf, and neither may abort a kick by being mistaken for the escape.
ESCAPECHAR = 0xE7
#SetPatch 44's own switch; SKIPROMUPDATES exec.library leaves the update's other modules installed, and a kicked 3.2.2 rebooted over and over behind it.
SETPATCHADVICE = "Give SetPatch NOROMUPDATE in S:Startup-Sequence, switch the Amiga off and on, and kick then."
#An autoconfig board is not necessarily answering when ColdCapture runs, so a checksum failure there means "not there yet" more often than "bad image". Five attempts a quarter second apart, counted as the window is, are enough for a board that is merely slow; one that has no address at all is a different fault, which stubinfo's autocfg field names.
(RETRIES, RETRYFRAMES) = (5, 25)
class Refused(Exception):
    #What this machine, this image or these options rule out, said in a sentence: the CLI prints it alone, where a fault of ours keeps its traceback.
    pass
#The names the resident is given. They live in the block rather than in the artifact, so editing the code cannot move them, and a RomTag's name pointer has to stay valid for as long as the module does.
(RESIDENTNAME, RESIDENTID) = (b"softkick.resident\0", b"softkick.resident 1.0\r\n\0")
(GARYNAME, GARYID) = (b"softkick.gary\0", b"softkick.gary 1.0\r\n\0")
#The RomTag a kick writes into the image, named apart from the resident it enters: exec keeps one Resident per name when it merges KickTagPtr into ResModules.
(EARLYNAME, EARLYID) = (b"softkick.early\0", b"softkick.early 1.0\r\n\0")
#btst #7,$DE0002: an A3000 or A4000 socket ROM testing the cold-boot flag early in its cold start, before it looks at $4.
GARYTEST = bytes.fromhex("0839000700DE0002")
GARYCOLDBOOT = 0xDE0002
#DENISEID's low byte: AGA's Lisa answers $F8 and ECS Denise $FC, where OCS Denise has no such register. MEASURED 2026-12-06 in fs-uae: an A4000 reads $FCF8, an A3000 $FFFC.
(DENISEID, LISAID, ECSDENISEID) = (0xDFF07C, 0xF8, 0xFC)
#The address window a kickstart ROM answers in, which is 512K whatever the image size. Only the granularity KICKMASK works at, and what findstub has to probe both halves of: a 256K image is NOT mirrored into the lower half, since nothing ever reads it, and a kicked one may share its window with other RAM.
KICKWINDOW = 0x80000
#The ResModules slots execblock reads: only modules ranked above a kick block's resident precede it, expansion.library at 110 and kickfault at 118 among them.
RESIDENTHEAD = 32
#prepare --chip's record of the chip it hides from a 1.x host. It sits under the old top, which the cut host never touches, and is only ever read back: with less chip the higher tops mirror live memory, which the recorded top tells apart.
HIDDENCHIPMAGIC = 0x48434850
#Old top to the MaxLocMem the cut leaves: 1 MB and 2 MB come back as 512K, with a 512K image's room above; 512K as 256K, with a 256K image's, which 1.x's gates still keep ($FC01A2 in 34.5).
HIDDENCHIPCUTS = {0x200000: 0x80000, 0x100000: 0x80000, 0x80000: 0x40000}
#The inline node name, which is whatever is left of an entry past the four fixed fields.
BOARDNAME = KICKBOARDENTRY - KICKBOARD_NAME
#The kinds of memory a kick cares about, in the order an automatic choice prefers them: widest bus first, and the two the motherboard decodes last, since those are the scarce ones.
MEMTYPES = ("fast32", "fast", "slow", "chip")
def earlyram(addr):
    #Memory that answers the moment the CPU runs, because the motherboard decodes it: chip below 2 MB, and the slow RAM at $C00000. Everything else is an autoconfig board, which on the boot after a kick has not been given an address yet -- MEASURED, $E80000 reads $E02A002A there.
    return addr < 0x200000 or SLOWRAM[0] <= addr < SLOWRAM[1]
def overlaid(addr):
    #The region the ROM overlay covers. While /OVL is high NO chip RAM answers the CPU anywhere in the low 2 MB -- MEASURED at eight points, $000000 and $180000 both reading the host ROM's version longword and the rest reading the reading instruction's own opcode off a floating bus.
    return addr < 0x200000
#What a kick records for the next one to compare: CRC-32 over each stretch's Fletcher-64W a and b, the extended ROM's first, then each patch file and a longword holding 1 for --nofix. Fletcher costs a 68000 a third of a CRC-32, and stretches let C:softkick stream the image before it reserves a slot.
def kickidentity(ext, image, patches, nofix):
    crc = 0
    for rom in ([ext] if ext else []) + [image]:
        for at in range(0, len(rom), KICKIDENTITYSTRETCH):
            crc = zlib.crc32(struct.pack(">II", *Checksum().fletcher64w(rom[at:at + KICKIDENTITYSTRETCH])), crc)
    for data in patches:
        crc = zlib.crc32(data, crc)
    return zlib.crc32(struct.pack(">I", 1 if nofix else 0), crc)
class SoftKick(object):
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        self.snip = kwargs["snippets"]
        self.executil = ExecUtils(debugger=self.amiga, execlib=self.execlib)
        (self.hiddenread, self.hidden) = (False, None)
        #What runningimage found, the kick block of a running kick --exec or mapped kick, the ROM address a mapped one answers at, and the MMU area of one the MMU maps or protects.
        (self.running, self.execat, self.mapped, self.area) = (None, None, None, None)
        #The socket ROM's top 32 bytes and first $400, read once by socket().
        self.socketrom = None
        #What this run took and has not handed over, to give back on a refusal; the triple it builds, which a real run writes once a module is set up; the guard or claimer a dry run laid out, the entries it numbered in one already in place, and its copy of a kick block's directory, tags and free space.
        (self.dry, self.taken, self.pending, self.laid, self.skips) = (False, [], None, set(), {})
        (self.dryblock, self.drymodules, self.drytags, self.savedfrom, self.savedfree) = (None, None, None, None, None)
        return
    def readmem(self, addr, size):
        #The record and the recorded tables must be readable with NO snippet transport, because that transport is the thing under test whenever a kicked boot is being diagnosed: bringing it up to read the evidence can be killed by the very crash it exists to measure, and was. MEASURED 2026-09-16.
        return self.snip.verifiedreadmem(addr, size) if self.snip else self.amiga.readmem(addr, size)
    def runningkick(self):
        return self.runningimage()[0] & KICKMASK
    def runningimage(self):
        #Base and size, for a 256K image sharing its window with RAM that is not part of it: exec's own name string lives inside the running kickstart, wherever that was mapped, and a kickstart carries its own size just below its top.
        #Under kick --exec the name is in the exec the kick placed, wherever that lies, and its block's stub names the image. Found once, since a verb asks it several times of a machine that does not run meanwhile.
        if self.running is None:
            name = self.amiga.peek32(self.execlib.base + self.execlib.ln_Name)
            #A name in ROM space is a ROM's own exec, unless the MMU maps one of our kicks there.
            inrom = 0xE00000 <= name < 0xE80000 or 0xF00000 <= name < 0x1000000
            found = self.mappedkick() if inrom else self.execblock(name)
            if found is not None:
                (self.execat, self.running) = found
                self.mapped = name & KICKMASK if inrom else None
            else:
                self.running = (name & KICKMASK, None)
                for size in (KICKWINDOW, KICKWINDOW // 2):
                    base = name & ~(size - 1)
                    if self.amiga.peek32(base + size - SIZEOFFSET) == size:
                        self.running = (base, size)
                        break
        return self.running
    def mappedkick(self):
        #A kick the MMU maps over the ROM: its block's stub names our area, whose header names the routine the visible header at $F80004 names too, which no socket ROM's and no relocated image's does.
        #Answers (the block, (the image, its size)) as execblock does, or None.
        tags = self.amiga.peek32(self.execlib.base + self.execlib.KickTagPtr)
        blocks = [tags - KICKBLOCK_TAGS] if tags else []
        for (romtag,) in struct.iter_unpack(">I", self.amiga.readmem(self.executil.resmodules(), 4 * RESIDENTHEAD)):
            if not romtag or romtag & 0x80000000:
                break
            blocks.append(romtag - KICKBLOCK_RESIDENT - KICKRESIDENT_ROMTAG)
        for block in blocks:
            if (stub := self.stubhead(block)) is not None and stub[1] > KICKMMU_SIZE and self.areaof(stub[0]) and self.amiga.peek32(0xF80004) == stub[0] + KICKMMU_ENTRY:
                return (block, self.imageof(stub))
        return None
    def imageof(self, stub):
        #The image base and slot a stub names, past the MMU area a kick put below the image.
        (base, slot) = stub[:2]
        if slot > KICKMMU_SIZE and self.areaof(base):
            self.area = base
            return (base + KICKMMU_SIZE, slot - KICKMMU_SIZE)
        return (base, slot)
    def areaof(self, base):
        #Whether a stub's base is our MMU area: the area's header names its own routine, which no image's does.
        return self.amiga.peek32(base + 4) == base + KICKMMU_ENTRY
    def execblock(self, name):
        #The kick block whose stub names the exec holding the running exec's name, the test kickresident.S makes, with the image's base and slot; or None.
        #A persistent kick's block holds KickTagPtr's array and decides alone. Any kicked boot has the block's own resident among the first ResModules, where its KICKRESIDENTPRI ranks it.
        tags = self.amiga.peek32(self.execlib.base + self.execlib.KickTagPtr)
        if tags and (stub := self.stubhead(tags - KICKBLOCK_TAGS)) is not None:
            return (tags - KICKBLOCK_TAGS, self.imageof(stub)) if stub[2] <= name < stub[2] + stub[3] else None
        for (romtag,) in struct.iter_unpack(">I", self.amiga.readmem(self.executil.resmodules(), 4 * RESIDENTHEAD)):
            if not romtag or romtag & 0x80000000:
                break
            block = romtag - KICKBLOCK_RESIDENT - KICKRESIDENT_ROMTAG
            if (stub := self.stubhead(block)) is not None and stub[2] <= name < stub[2] + stub[3]:
                return (block, self.imageof(stub))
        return None
    def stubhead(self, block):
        #The image base and slot and the exec base and size a stub at block names, in one read; None where no stub is. Only memory the motherboard decodes is read, where every block lies.
        if block & 1 or not earlyram(block):
            return None
        head = self.amiga.readmem(block, COLDKICK_EXECCHECK)
        if struct.unpack_from(">I", head, COLDKICK_MAGIC)[0] != COLDKICKMAGIC:
            return None
        return struct.unpack_from(">I", head, COLDKICK_BASE) + struct.unpack_from(">I", head, COLDKICK_SPAN) + struct.unpack_from(">II", head, COLDKICK_EXEC)
    def choosedest(self, size, want=None, targetversion=None, aros=False, block=None, walk=None, below=0):
        #The image and the block together, since when both land in the same region they sit at its top as one run: the image aligned to its own size because a kickstart's address arithmetic assumes it, and the block immediately below.
        heads = self.executil.memheaders()
        #Hidden chip only has to hold the image, since chooseblock puts the block back in host chip when it does not fit above it.
        if (hidden := self.hiddenchip()):
            heads.append({"type": "chip", "lower": hidden[0], "upper": hidden[1], "hidden": True})
        wide = [head for head in heads if head["upper"] - head["lower"] >= below + size + (0 if head.get("hidden") else KICKBLOCKSIZE)]
        if want is not None:
            wide = [head for head in wide if head["type"] == want]
            if not wide:
                raise Refused(f"no {want} region is {(size + KICKBLOCKSIZE) // 1024}K wide, so --memtype {want} cannot be honoured.")
        if not wide:
            raise Refused(f"no memory region is {(size + KICKBLOCKSIZE) // 1024}K wide, so there is nowhere to put the image and its block.")
        #Every candidate in preference order rather than the best one alone: wide enough is not the same as holding an aligned placement once the margin is taken, and refusing on the preferred region while a workable one sits lower is a refusal the machine did not earn -- MEASURED on 512K of slow, where a 256K image misses by the 32 bytes AddMemList keeps at the base for the MemHeader.
        walk = walk or self.stubwalk(targetversion, aros)
        (tried, passed) = ([], [])
        for head in sorted(wide, key=lambda head: (MEMTYPES.index(head["type"]), -head["upper"])):
            #The same supervisor-stack margin chooseblock keeps, because kickregions names the IMAGE too when it lands in memory the motherboard decodes -- so an image at the very top of chip fails its AllocAbs for exactly the reason a block there did, and takes every KickTag with it. The image still lands as high as its alignment allows underneath that.
            #No margin in hidden chip: no host stack is up there, and a 1.x target keeps the cut MaxLocMem and puts its own below.
            top = head["upper"] - (0 if head.get("hidden") else self.stackmargin(targetversion, aros) if earlyram(head["lower"]) else self.STACKMARGIN if aros and self.unplaced(head) else 0)
            #Aligning down from the limit is not the same as fitting under it: a 256K image under a top of $1fe000 aligns to $1c0000 and then ENDS at $200000, back over the very supervisor stack the margin was subtracted to avoid. Step a whole image down when that happens.
            dest = top & ~(size - 1)
            if dest + size > top:
                dest -= size
            (first, lost) = (dest, None)
            #Down a slot at a time rather than refused at the top: the running system can hold the top of a region, as a CD32's 40.60 holds its last 256K of chip, while a slot below is free.
            #below: what a kick under the MMU puts directly beneath the image, held to every test the slot is.
            while dest - below >= head["lower"]:
                #A slot on a board the stub's walk does not reach is nowhere in the address space when the stub looks for the image, and the kick falls back to the ROM: MEASURED on a TF534, an 8 MB Zorro II board behind its Zorro III RAM.
                stop = self.stopped(dest - below, below + size, walk)
                if stop and not lost:
                    lost = self.stoptext(stop, walk)
                    passed.append(f"{head['type']} {head['lower']:#x}..{head['upper']:#x}, which {lost}")
                #A slot that holds a word the socket ROM writes before the stub runs fails the stub's check the same way.
                if (word := self.sized(dest - below, below + size)) is not None and not lost:
                    lost = self.sizedtext(word)
                    passed.append(f"{head['type']} {head['lower']:#x}..{head['upper']:#x}, which {lost}")
                if not stop and word is None and self.takeable(dest - below, below + size) and (block is not None or self.blockfree(dest - below, targetversion, aros)):
                    return (dest, head["type"], passed)
                dest -= size
            tried.append(f"{head['type']} {head['lower']:#x}..{head['upper']:#x} " + (lost or f"would start at {first:#x}" + (", and no slot below it is free" if first >= head["lower"] else "")))
        raise Refused(f"nowhere to put a {size // 1024}K image aligned to itself, clear of the top and readable at the reset: {'; '.join(tried)}.")
    #The top of chip and of slow is the next exec's supervisor stack. 1.3 carves 6K there by arithmetic, out of its own free list and over whatever is reserved, so a KickMem region in it fails its AllocAbs and every KickTag goes with it, silently.
    #2.04 and 3.1 allocate theirs after KickMemPtr's regions are taken (3.1 without fast RAM from the top of what is left: $76800..$78000 under a block at $78000, measured), so the image and the block, which KickMemPtr names, need the margin only under a pre-v36 target.
    #AROS takes $2000 for its own off the top of the highest-priority memory, slow before chip, ahead of the KickMem AllocAbs at RTF_COLDSTART, so its version 46 is charged too.
    #On an A3000 or A4000 that memory is the motherboard RAM its expansion.library has found by then (MEASURED 2026-11-10: supervisor stack $07FFE000..$08000000), and on a TF534 the board's own Zorro III RAM, which AROS configures itself (MEASURED 2026-11-28: $403FE000..$40400000).
    #So an AROS image keeps the margin in any memory the kick stub does not place; the resident's AllocAbs of the image needs the whole slot free.
    #allocmodule charges it always, since a --memtype body is free memory until the claimer runs. $2000 clears the $1800 both take, and an unknown target is charged too.
    STACKMARGIN = 0x2000
    STACKMARGINBELOW = 36
    def stackmargin(self, targetversion, aros=False):
        return self.STACKMARGIN if aros or targetversion is None or targetversion < self.STACKMARGINBELOW else 0
    def unplaced(self, head):
        #Memory the stub gives no address at ColdCapture, so the next exec finds it by itself: no board's, as motherboard RAM on an A3000 or A4000, or a board's that is not Zorro II, the only kind configboards takes for an image of 2.0 or later.
        base = head["lower"] - MEMHEADERSIZE
        return not any(dev["type"] & self.ERT_TYPEMASK == self.ERT_NEWBOARD and (base <= dev["base"] < head["upper"] or dev["base"] <= base < dev["base"] + dev["size"]) for dev in self.configdevs())
    def zorro3(self, targetversion, aros):
        #A 1.x expansion.library stops at a Zorro III board and places nothing behind it, so for such an image the stub places it; 2.0 and later place it themselves and list its memory as they do.
        return not aros and targetversion is not None and targetversion < 36 and any(dev["type"] & self.ERT_TYPEMASK == self.ERT_ZORROIII for dev in self.configdevs())
    def stubwalk(self, targetversion, aros):
        #configboards' walk as it will go at the reset: the boards in the order they ask, how many of them it gives an address, and why it stops at the next.
        #It knows a board by a recorded MemHeader: a Zorro II one by a header at its base, and for a 1.x image a Zorro III one by any memory of its own. Any other board is left for the next exec's expansion.library, which would never see one the stub had placed.
        #The ConfigDev list cannot tell where a Zorro III board asks: at $E80000, as a TF534's does, or at $FF000000, as on an A3000 or A4000, where the stub looks too (zorro3block). One that asks at $FF000000 on any other machine ends the real walk.
        heads = [head for head in self.executil.memheaders() if not earlyram(head["lower"])]
        zorro3 = self.zorro3(targetversion, aros)
        boards = self.configdevs()
        for (reach, dev) in enumerate(boards):
            kind = dev["type"] & self.ERT_TYPEMASK
            starts = any(head["lower"] - MEMHEADERSIZE <= dev["base"] < head["upper"] for head in heads)
            holds = any(dev["base"] <= head["lower"] - MEMHEADERSIZE < dev["base"] + dev["size"] for head in heads)
            if kind == self.ERT_ZORROIII and not zorro3:
                return (boards, reach, "a Zorro III board, which is left for this image's own expansion.library to place")
            if not (kind == self.ERT_NEWBOARD and starts or kind == self.ERT_ZORROIII and (starts or holds)):
                return (boards, reach, "a board with no memory recorded for the stub to know it by, which is left for expansion.library to place")
        return (boards, len(boards), None)
    def zorro3block(self, walk):
        #How many boards the stub looks for at $FF000000, where an A3000's and an A4000's Zorro III boards ask: the ones its walk places, on a socket ROM built for those machines, known by its test of their cold-boot flag. Counted because the stub reads there only while one is still to come: an address nothing answers there may be a bus error.
        (boards, reach, why) = walk
        return sum(1 for dev in boards[:reach] if dev["type"] & self.ERT_TYPEMASK == self.ERT_ZORROIII) if self.coldbootflag() else 0
    def stopped(self, dest, size, walk):
        #The Zorro II board under this slot that the walk stops short of, or None. Other memory the stub does not place is not judged here: it holds an image only where it answers unconfigured, as a TF534's Zorro III RAM does.
        (boards, reach, why) = walk
        return next((dev for dev in boards[reach:] if dev["type"] & self.ERT_TYPEMASK == self.ERT_NEWBOARD and dev["base"] < dest + size and dest < dev["base"] + dev["size"]), None)
    def stoptext(self, dev, walk):
        (boards, reach, why) = walk
        stop = boards[reach]
        there = f"is on board {dev['manufacturer']:#06x}/{dev['product']:#04x} at {dev['base']:#x}, a board with no address when the kick stub looks for the image: "
        return there + ("the stub knows a Zorro II board by a memory header at its base, and this one's memory starts further in" if stop is dev else f"its walk ends before it at board {stop['manufacturer']:#06x}/{stop['product']:#04x} at {stop['base']:#x}, {why}")
    def markhiddenchip(self, top):
        #Before the cut, while the host still owns this memory; the AllocAbs keeps everything else off it until the reset.
        where = top - self.STACKMARGIN
        if top not in HIDDENCHIPCUTS or self.execlib.AllocAbs(16, where) != where:
            return None
        #A dry run takes the record's room only to see that it is free: a record left in memory it gives back would mislead a later kick.
        if self.dry:
            self.took(where, 16)
            return where
        self.snip.verifiedwritemem(where, struct.pack(">IIII", HIDDENCHIPMAGIC, top, ~top & 0xFFFFFFFF, 0))
        return where
    def hiddenchip(self):
        #(lower, upper) of the chip prepare --chip took from this 1.x host, or None. The recorded top must match the one looked under, since 1 MB of chip mirrors its record into the 2 MB slot.
        if not self.hiddenread:
            self.hiddenread = True
            cut = self.amiga.peek32(self.execlib.base + self.execlib.MaxLocMem) if self.execlib.version < 36 else None
            if cut and not self.covered(cut, 4):
                for (top, made) in HIDDENCHIPCUTS.items():
                    if made != cut:
                        continue
                    (magic, recorded, check) = struct.unpack(">III", self.readmem(top - self.STACKMARGIN, 12))
                    if magic == HIDDENCHIPMAGIC and recorded == top and check == ~top & 0xFFFFFFFF:
                        self.hidden = (cut, top)
                        break
        return self.hidden
    def chooseblock(self, dest, targetversion=None, want=None, aros=False):
        #Under an image in hidden chip when it fits there, but only for a v36+ target: a 1.x one keeps the cut MaxLocMem, so its AllocAbs of a block above that fails and drops every KickTag.
        hidden = self.hiddenchip() if dest is not None else None
        if hidden and hidden[0] + KICKBLOCKSIZE <= dest < hidden[1] and (targetversion or 0) >= 36:
            return dest - KICKBLOCKSIZE
        #The block must be readable the moment ColdCapture runs, so it goes in memory the motherboard decodes: slow if there is any, else chip.
        early = [head for head in self.executil.memheaders() if earlyram(head["lower"]) and head["upper"] - head["lower"] >= KICKBLOCKSIZE]
        #A prepare boot asks for chip by name, since the memory it is about to take away is the other kind.
        if want is not None:
            early = [head for head in early if head["type"] == want]
        if not early:
            raise Refused("no chip or slow RAM wide enough for the kick block, and nowhere else answers when ColdCapture runs.")
        best = min(early, key=lambda head: (MEMTYPES.index(head["type"]), -head["upper"]))
        #Directly below the image when the image is in that same region, so the two are one contiguous reservation under one trimmed mh_Upper.
        #Not merely because the image is in early memory, which is what used to decide it: an image in chip would drag the block into chip alongside it even where slow RAM existed, spending 32K of the only memory the chipset can reach and parking the block where a stale copper list can execute it. Slow is beyond the chipset entirely.
        if dest is not None and best["lower"] <= dest < best["upper"]:
            return dest - KICKBLOCKSIZE
        top = self.blockend(best["upper"] - self.stackmargin(targetversion, aros))
        if self.takeable(top - KICKBLOCKSIZE, KICKBLOCKSIZE):
            return top - KICKBLOCKSIZE
        #The top of the highest free run under the margin, when the running system holds the region's own top.
        fits = [end for (base, end) in ((base, self.blockend(min(base + span, top))) for (base, span) in self.freeruns(best)) if base + KICKBLOCKSIZE <= end]
        if not fits:
            raise Refused(f"no free run in {best['type']} {best['lower']:#x}..{top:#x} holds the {KICKBLOCKSIZE // 1024}K kick block.")
        return (max(fits) - KICKBLOCKSIZE) & ~7
    def blockend(self, end):
        #The highest end at or below this one whose block holds none of the words a 2.0 or later cold start writes when it sizes the memory at $C00000: one in the last 4K of every 256K there.
        #A socket whose ExecBase lay on a board has sized that memory before it reaches ColdCapture, and the stub then checks the image by the CRC-32 tables at the block's top.
        if not SLOWRAM[0] <= end - 1 < SLOWRAM[1]:
            return end
        step = (end - 1 & ~0x3FFFF) + 0x40000
        if end > step - 0x1000:
            return step - 0x1000
        return step - 0x41000 if end - KICKBLOCKSIZE < step - 0x40000 else end
    def socket(self):
        #The socket ROM as the hardware holds it: its top 32 bytes, then its first $400. A 68030 reads it through socketsnap.o with translation off for the moment, since a mapped kick shows its image at those addresses.
        if self.socketrom is None:
            if self.mmukind() == KICKMMU68030:
                buffer = self.execlib.AllocMem(SOCKETSNAP_SIZE, self.execlib.MEMF_PUBLIC)
                try:
                    self.amiga.callargs(addr=self.snip.getaddrasm("socketsnap.o"), a0=buffer, a6=self.execlib.base)
                    self.socketrom = self.readmem(buffer, SOCKETSNAP_SIZE)
                finally:
                    self.execlib.FreeMem(buffer, SOCKETSNAP_SIZE)
            else:
                top = self.readmem(0x1000000 - 32, 32)
                self.socketrom = top + self.readmem(0x1000000 - struct.unpack_from(">I", top, 32 - SIZEOFFSET)[0], 0x400)
        return self.socketrom
    def extmodules(self):
        #Whether a 512K socket ROM's exec found modules at $E00000, in a 1 MB ROM's extended half: only then is that address known to answer, and to hold this ROM's half and not a mirror.
        table = self.executil.resmodules()
        while table:
            for (entry,) in struct.iter_unpack(">I", self.readmem(table, 0x200)):
                if not entry:
                    return False
                if entry & 0x80000000:
                    table = entry & 0x7FFFFFFF
                    break
                if EXTBASE <= entry < EXTBASE + 0x80000:
                    return True
            else:
                table += 0x200
        return False
    def socketbase(self):
        return 0x1000000 - struct.unpack_from(">I", self.socket(), 32 - SIZEOFFSET)[0]
    def socketversion(self):
        return struct.unpack_from(">H", self.socket(), 32 + 12)[0]
    def socketreset(self):
        #The socket ROM's own bare reset, just before the start its header names: $FC00D0 under 1.2 and 1.3, $F800D0 under 2.04 and 3.1. None where no reset is there.
        reset = struct.unpack_from(">I", self.socket(), 32 + 4)[0] - 2
        at = 32 + reset - self.socketbase()
        return reset if 32 <= at < len(self.socket()) - 1 and self.socket()[at:at + 2] == b"\x4e\x70" else None
    def sized(self, base, size):
        #The first word in this range that the socket ROM will have written before the stub runs, or None: the one blockend keeps the block off, in the last 4K of every 256K of the memory at $C00000.
        #A 2.0 or later cold start sizes that memory before its ColdCapture call only where it cannot read ExecBase, as one on a board with no address yet. MEASURED 2026-12-07: a 3.1 image at $C80000 lost two such words and its kick was refused at the reset.
        if earlyram(self.execlib.base) or self.socketversion() < 36:
            return None
        return next((word for word in range(SLOWRAM[0] + 0x3F09A, SLOWRAM[1], 0x40000) if base - 1 <= word < base + size), None)
    def sizedtext(self, word):
        return f"holds {word:#x}, a word the socket ROM's cold start writes when it sizes the memory at $C00000, which it does before it can reach an ExecBase on a board, as this one is"
    def blockfree(self, dest, targetversion, aros):
        #Only the block chooseblock puts directly below the image needs the image's slot to free it; one at the top of another region is placed by its own free run.
        block = self.chooseblock(dest, targetversion, aros=aros)
        return block != dest - KICKBLOCKSIZE or self.takeable(block, KICKBLOCKSIZE)
    def chooseexec(self, length, taken, targetversion, walk):
        #Where kick --exec's exec goes: where choosedest would put an image, the highest-ranked memory as MEMTYPES ranks it on no board the stub's walk stops short of, at the top of its highest free run clear of the spans taken, the image's slot and the block, which are not reserved yet.
        for head in sorted(self.executil.memheaders(), key=lambda head: (MEMTYPES.index(head["type"]), -head["upper"])):
            #Outside chip and slow, which exec sizes itself, mh_Upper is AddMemList's base plus size while RAM ends on a 4K boundary: MEASURED 2026-12-05, a TF534's header 8 bytes into its 4 MB gives $40400008, 8 bytes into an alias of the board's start.
            top = head["upper"] - self.stackmargin(targetversion) if earlyram(head["lower"]) else head["upper"] & ~0xFFF
            free = [(base, min(base + span, top)) for (base, span) in self.freeruns(head)]
            for (lower, upper) in taken:
                free = [piece for (base, end) in free for piece in ((base, min(end, lower)), (max(base, upper), end)) if piece[0] < piece[1]]
            for (base, end) in sorted(free, key=lambda piece: -piece[1]):
                #A multiple of 8, as the free list keeps memory; its reboot needs a multiple of 4.
                at = (end - length) & ~7
                #Down below each word the socket ROM would write into it, which the stub's check of the exec would not survive.
                while at >= base and (word := self.sized(at, length)) is not None:
                    at = ((word & ~0xFFF) - length) & ~7
                if at >= base and not self.stopped(at, length, walk):
                    return (at, head["type"])
        raise Refused(f"no free run anywhere holds kick --exec's {length} bytes of exec clear of the image and the kick block; nothing on the Amiga was changed.")
    def freeruns(self, head):
        (runs, node) = ([], self.amiga.peek32(head["node"] + self.execlib.mh_First))
        while node:
            runs.append((node, self.amiga.peek32(node + self.execlib.mc_Bytes)))
            node = self.amiga.peek32(node + self.execlib.mc_Next)
        return runs
    def takeable(self, addr, size):
        #What reserve can take: a live KickMem region or memory no MemHeader covers needs no AllocAbs, and AllocAbs takes only what one free run holds whole.
        if any(base <= addr and addr + size <= base + length for (base, length) in self.livekickmem()):
            return True
        heads = [head for head in self.executil.memheaders() if head["lower"] <= addr and addr + size <= head["upper"]]
        if not heads:
            return True
        return any(base <= addr and addr + size <= base + span for (base, span) in self.freeruns(heads[0]))
    def livekickmem(self):
        #The regions the RUNNING system already took out of its own free memory when it processed KickMemPtr at cold start. A second AllocAbs over one of those fails, and that failure means the protection worked rather than that something else owns the memory.
        (regions, node) = ([], self.amiga.peek32(self.execlib.base + self.execlib.KickMemPtr))
        while node:
            for n in range(self.amiga.peek16(node + MEMLIST_NUMENTRIES)):
                entry = node + MEMLIST_ME + n * 8
                regions.append((self.amiga.peek32(entry), self.amiga.peek32(entry + 4)))
            node = self.amiga.peek32(node)
        return regions
    def imagefree(self, dest, size):
        #How much of an image the running exec holds as free memory: all of it where that exec sized the region for itself and nothing took the image out, and then whatever it allocates top-down lands on its own kickstart.
        heads = [head for head in self.executil.memheaders() if head["lower"] < dest + size and dest < head["upper"]]
        return sum(min(run + span, dest + size) - max(run, dest) for head in heads for (run, span) in self.freeruns(head) if run < dest + size and dest < run + span)
    def answers(self, addr, size):
        #Whether memory is certain to be there, for a read nobody asked for: chip and slow as exec sized them, a MemHeader's span, or a region KickMemPtr took. An MMU that maps only what its exec lists, as AROS's does on an A3000 and on any 68040, turns one read elsewhere into a bus fault the session does not survive (MEASURED 2026-11-10 at $200004).
        (chip, slow) = (self.amiga.peek32(self.execlib.base + self.execlib.MaxLocMem), self.amiga.peek32(self.execlib.base + self.execlib.MaxExtMem))
        return addr + size <= chip or SLOWRAM[0] <= addr and addr + size <= slow or self.covered(addr, size) or any(base <= addr and addr + size <= base + length for (base, length) in self.livekickmem())
    def covered(self, addr, size):
        #Whether any MemHeader spans it, which is not the same question as whether memory answers there: a prepare boot leaves the external bank present and out of every MemHeader, and that is exactly the state an image needs to occupy a whole bank.
        return any(head["lower"] <= addr and addr + size <= head["upper"] for head in self.executil.memheaders())
    def reserve(self, dest, size, block=None, execrange=None):
        #Only to stop the RUNNING system handing the region out before the reset. Afterwards the image is protected by its own ROM range table, which relocated with everything else, and the block by KickMemPtr.
        #The two are reserved SEPARATELY even when they are adjacent. Merging them into one AllocAbs looks tidier and is wrong: KickMemPtr names the block alone, so a merged range is never contained in what the running system already holds, and the call fails over the half it does hold.
        if block is None:
            block = dest - KICKBLOCKSIZE
        live = self.livekickmem()
        for (addr, span, what) in ((dest, size, "the image"), (block, KICKBLOCKSIZE, "the kick block")) + ((execrange + ("kick --exec's exec",),) if execrange else ()):
            if any(base <= addr and addr + span <= base + length for (base, length) in live):
                if self.dry:
                    raise Refused(f"{what} at {addr:#x} would go in memory the running kick holds, which a real run writes over in place and --dry-run does not touch.")
                continue
            #Memory in no MemHeader cannot be handed out, so there is nothing to take it out of, and AllocAbs there fails on memory that is perfectly good.
            if not self.covered(addr, span):
                continue
            got = self.execlib.AllocAbs(span, addr)
            if got != addr:
                raise Refused(f"AllocAbs of {span:#x} at {addr:#x} for {what} answered {got:#x}: something already owns that memory.")
            self.took(addr, span)
        return block
    def took(self, addr, span):
        self.taken.append((addr, span))
    def commit(self, addr=None):
        #Handed over to what the next reset reads, so a later refusal leaves it: one region, or with no address everything this run took. A dry run hands nothing over.
        if self.dry:
            return
        self.taken = [] if addr is None else [(base, span) for (base, span) in self.taken if base != addr]
    def giveback(self):
        while self.taken:
            (addr, span) = self.taken.pop()
            self.execlib.FreeMem(addr, span)
        if self.savedfree:
            self.snip.verifiedwritemem(self.savedfrom, self.savedfree)
        (self.dryblock, self.drymodules, self.drytags, self.savedfrom, self.savedfree) = (None, None, None, None, None)
    def dryblockinit(self, block):
        #A dry run into a kick's block reads and writes a copy of its directory and tag array, and puts its free space back at the end over the modules it laid there.
        if self.dryblock is None:
            (self.drymodules, self.drytags) = (self.modules(block), self.kicktags(block + KICKBLOCK_TAGS))
            #From the free mark up, where this run lays its modules: the modules below it may be running, and their data stays theirs.
            self.savedfrom = self.blockalloc(block, 0)
            self.savedfree = self.snip.verifiedreadmem(self.savedfrom, block + KICKBLOCK_TABLES - self.savedfrom) if self.savedfrom < block + KICKBLOCK_TABLES else b""
            self.dryblock = block
    def configdevs(self):
        #The identity cannot be read off the bus here: a board that has been given an address stops answering at $E80000, and by the time a kick is armed every board has one. expansion.library kept a decoded copy of what it read at configuration time, and that is the only surviving source.
        base = self.execlib.OldOpenLibrary(self.snip.getaddrstr("expansion.library"))
        if not base:
            return []
        try:
            return ExpansionLibrary(debugger=self.amiga, base=base, execlib=self.execlib).configdevs()
        finally:
            self.execlib.CloseLibrary(base)
    def boardrecords(self):
        #Recorded from the MemHeaders while they still exist. Memory the motherboard decodes is skipped: it is sized by the ROM every boot and comes back on its own, where an autoconfig board does not.
        #Chip and slow both, not chip alone. Slow RAM is not MEMF_CHIP, so the old test recorded it as a board -- MEASURED, "recorded board memory 0x00c00020..0x00d80000" on the first kick that ever had slow to record. That matters beyond tidiness: configboards used to match the recorded table BY SIZE, so a real Zorro II board asking for as many bytes as the slow region would be handed $C00000 and mapped over motherboard RAM.
        #Still recorded from the MemHeaders rather than from the ConfigDev list, because the table's other consumer is kickresident.S's AddMemList re-add, which must cover memory that has no ConfigDev at all, such as a region somebody AddMem'd.
        heads = [head for head in self.executil.memheaders() if not earlyram(head["lower"])]
        boards = self.configdevs()
        entries = []
        for head in heads:
            base = head["lower"] - MEMHEADERSIZE
            name = self.amiga.peek32(head["node"] + self.execlib.ln_Name)
            text = self.snip.verifiedreadmem(name, BOARDNAME).split(b"\0")[0] if name else b""
            #V36+ expansion.library merges adjacent memory boards into one MemHeader, and the stub configures boards, not regions, so every board inside one gets an entry of its own.
            inside = [dev for dev in boards if base <= dev["base"] < head["upper"]]
            if inside:
                for dev in inside:
                    entries.append((boards.index(dev), struct.pack(">IIHhHH", dev["base"], dev["size"], head["attributes"], head["pri"], dev["manufacturer"], dev["product"]) + text[:BOARDNAME - 1].ljust(BOARDNAME, b"\0")))
                continue
            #Containment rather than an exact base match: AddMemList puts the MemHeader at the board's start, but a region added any other way can sit further in, and board ranges do not overlap so this stays unambiguous.
            #No match leaves both fields zero, which configboards treats as "we do not know where this belongs" and refuses to configure. That is the right answer for memory no board provides: it must not be given an address.
            owner = [dev for dev in boards if dev["base"] <= base < dev["base"] + dev["size"]]
            (manufacturer, product) = (owner[0]["manufacturer"], owner[0]["product"]) if owner else (0, 0)
            #To the RAM's end, a 4K boundary, rather than mh_Upper, which a TF534's header 8 bytes in puts 8 bytes into an alias of the board's start.
            entries.append((len(boards), struct.pack(">IIHhHH", base, (head["upper"] & ~0xFFF) - base, head["attributes"], head["pri"], manufacturer, product) + text[:BOARDNAME - 1].ljust(BOARDNAME, b"\0")))
        #The table ends where KickTagPtr's array begins, and one entry too many would be written over it.
        if len(entries) > KICKBOARDROOM:
            raise Refused(f"{len(entries)} regions of board memory to record, and the kick block's table holds {KICKBOARDROOM}: this machine cannot be kicked as it is.")
        #In the order the boards were configured, which is the order they ask again after a reset, so identical boards take their entries in turn.
        entries.sort(key=lambda entry: entry[0])
        return (heads, [record for (order, record) in entries])
    def saveboards(self, page, records):
        (heads, entries) = records
        self.snip.verifiedwritemem(page + KICKBLOCK_BOARDS, struct.pack(">IH", KICKBOARDMAGIC, len(entries)) + b"".join(entries))
        return heads
    def loadboards(self, page):
        if self.amiga.peek32(page + KICKBLOCK_BOARDS) != KICKBOARDMAGIC:
            return None
        count = self.amiga.peek16(page + KICKBLOCK_BOARDS + 4)
        raw = self.readmem(page + KICKBLOCK_BOARDS + 6, count * KICKBOARDENTRY)
        boards = []
        for n in range(count):
            entry = raw[n * KICKBOARDENTRY:(n + 1) * KICKBOARDENTRY]
            (base, size, attributes, pri, manufacturer, product) = struct.unpack(">IIHhHH", entry[:KICKBOARD_NAME])
            boards.append({"base": base, "size": size, "attributes": attributes, "pri": pri,
                           "manufacturer": manufacturer, "product": product,
                           "name": entry[KICKBOARD_NAME:].split(b"\0")[0].decode("latin-1"),
                           "nameaddr": page + KICKBLOCK_BOARDS + 6 + n * KICKBOARDENTRY + KICKBOARD_NAME})
        return boards
    def restore(self, page, dest, size, execrange=(0, 0)):
        #Neither the image nor the block may be handed out, and the two are truncated against SEPARATELY because they need not be adjacent: the block belongs in memory that answers from reset, which is rarely where the image wants to live. kickresident.S does the same arithmetic on the Amiga.
        boards = self.loadboards(page)
        if not boards:
            raise Refused(f"no board table at {page + KICKBLOCK_BOARDS:#x}; this page was not written by a kick.")
        heads = self.executil.memheaders()
        (added, skipped, present, silent) = ([], [], [], [])
        for board in boards:
            top = board["base"] + board["size"]
            #kickresident.S's test, on the whole recorded range: a second AddMemList marks memory in use as free, and exec then hands the same addresses out twice.
            if any(head["lower"] < top and board["base"] < head["upper"] for head in heads):
                present.append(board)
                continue
            for (base, span) in ((dest, size), (page, KICKBLOCKSIZE), execrange):
                if board["base"] < base + span and top > base:
                    top = base
            if top - board["base"] <= MEMHEADERSIZE:
                skipped.append(board)
                continue
            if not self.remembers(board["base"]):
                silent.append(board)
                continue
            self.execlib.AddMemList(top - board["base"], board["attributes"], board["pri"], board["base"], board["nameaddr"])
            added.append((board, top))
        return (added, skipped, present, silent)
    #kickresident.S's pattern, written at a board's base with its complement beside it and read back before memory is believed to be there.
    MEMPATTERN = 0xA55A3CC3
    def remembers(self, base):
        #A board nothing gave an address reads the floating bus, and a header laid there ends the next walk of the memory list for ever: MEASURED under a kicked 1.3 behind a TF534's Zorro III RAM.
        #The complement goes in beside the pattern so that a bus which only remembers what was last driven cannot hand the pattern back.
        self.amiga.poke32(base, self.MEMPATTERN)
        self.amiga.poke32(base + 4, ~self.MEMPATTERN & 0xFFFFFFFF)
        return self.amiga.peek32(base) == self.MEMPATTERN
    def upload(self, image, dest):
        self.snip.packedwritemem(dest, image)
        return dest
    def stubinfo(self, addr):
        #The stub records where it put the image, so nothing downstream has to recompute a destination. That matters because choosedest reads the memory list, and a kick is exactly what breaks it.
        if addr & 1 or self.amiga.peek32(addr + COLDKICK_MAGIC) != COLDKICKMAGIC:
            return None
        return {"base": self.amiga.peek32(addr + COLDKICK_BASE),
                "size": self.amiga.peek32(addr + COLDKICK_SIZE),
                "span": self.amiga.peek32(addr + COLDKICK_SPAN),
                "serper": self.amiga.peek16(addr + COLDKICK_SERPER),
                "frames": self.amiga.peek16(addr + COLDKICK_FRAMES),
                "escape": self.amiga.peek16(addr + COLDKICK_ESCAPE) & 0xFF,
                "progress": self.amiga.peek16(addr + COLDKICK_PROGRESS),
                "sysbase": self.amiga.peek32(addr + COLDKICK_SYSBASE),
                "chkbase": self.amiga.peek32(addr + COLDKICK_CHKBASE),
                "boots": self.amiga.peek16(addr + COLDKICK_BOOTS),
                "retries": self.amiga.peek16(addr + COLDKICK_RETRIES),
                "retryframes": self.amiga.peek16(addr + COLDKICK_RETRYFRAMES),
                "attempts": self.amiga.peek16(addr + COLDKICK_ATTEMPTS),
                #$E80000 as the stub read it on the last failed attempt: a board still waiting for an address answers there, where a configured one has shifted out and leaves floating bus.
                "autocfg": self.amiga.peek32(addr + COLDKICK_AUTOCFG),
                "configured": self.amiga.peek16(addr + COLDKICK_CONFIGURED),
                "resets": self.amiga.peek16(addr + COLDKICK_RESETS),
                #ADKCON as the stub found it. Bit 11 set means Paula was holding TXD low, so any marker it sent went nowhere.
                "adkcon": self.amiga.peek16(addr + COLDKICK_ADKCON),
                "method": self.amiga.peek16(addr + COLDKICK_METHOD),
                "check": (self.amiga.peek32(addr + COLDKICK_CHECK), self.amiga.peek32(addr + COLDKICK_CHECK + 4)),
                "exec": self.amiga.peek32(addr + COLDKICK_EXEC),
                "execsize": self.amiga.peek32(addr + COLDKICK_EXECSIZE),
                "accept": self.amiga.peek16(addr + COLDKICK_ACCEPT),
                "accepts": self.amiga.peek16(addr + COLDKICK_ACCEPTS),
                "identity": self.amiga.peek32(addr + COLDKICK_IDENTITY)}
    def trailinfo(self):
        #The chip-RAM copy, which is the only witness left when the block itself could not be read at ColdCapture time. That is not hypothetical: it is how the fast-RAM wake-up race was found at all.
        if self.amiga.peek32(COLDKICKTRAIL) != COLDKICKTRAILMAGIC:
            return None
        return {"step": self.amiga.peek16(COLDKICKTRAIL + COLDKICKTRAIL_STEP),
                "boots": self.amiga.peek16(COLDKICKTRAIL + COLDKICKTRAIL_BOOTS),
                "base": self.amiga.peek32(COLDKICKTRAIL + COLDKICKTRAIL_BASE),
                "head": self.amiga.peek32(COLDKICKTRAIL + COLDKICKTRAIL_HEAD),
                "attempts": self.amiga.peek16(COLDKICKTRAIL + COLDKICKTRAIL_ATTEMPTS)}
    def findstub(self, running=False):
        #Located from the RUNNING kickstart, never from the memory list. KICKMASK is 512K, so a 256K image sits in the upper half of the window it answers with, and both pages are worth a look.
        window = self.runningkick()
        #Under kick --exec first the block the exec runs from, which nothing else names once a one-shot kick has booted.
        blocks = [self.execat] if self.execat is not None else []
        #The window at 0 holds a 256K image at $40000, the only place one fits in 512K of chip, and has nothing below it.
        blocks += [block for block in (window - KICKBLOCKSIZE, window + 0x40000 - KICKBLOCKSIZE) if block >= 0]
        #And the top of every region that answers from reset, because a block placed away from the image sits exactly there: the region was trimmed to end at it, so mh_Upper names it.
        blocks += [head["upper"] for head in self.executil.memheaders() if earlyram(head["lower"])]
        #A stub is only the live one if the image it names holds the kickstart now running, which for a 1 MB ROM is its kickstart ROM, the upper 512K. Without that test an earlier kick's stub, left in RAM and still carrying its magic, answers first and hands out its own stale base.
        #Each candidate is read only where memory is certain: mh_Upper of 2 MB of chip is $200000, which nothing decodes on an A3000 or A4000.
        for block in blocks:
            if self.answers(block, COLDKICKSTUBSIZE) and (info := self.stubinfo(block)) and info["base"] & KICKMASK <= window < info["base"] + info["size"]:
                return (block, info)
        #A kick that is armed but has not booted yet names an image the running kickstart is not, so the test above cannot match it. ColdCapture holds the block in exactly that state, which is the one loadmodule works in.
        (vector, mine) = self.armed()
        #A booted kick re-arms ColdCapture at every boot, and its block can lie where none of the above looks, as in chip below an image in fast RAM: with running it counts only by the same test.
        if running and not (mine and mine["base"] & KICKMASK <= window < mine["base"] + mine["size"]):
            return (None, None)
        return (vector, mine) if mine else (None, None)
    def armed(self):
        #A vector that is not ours is reported rather than overwritten, the same care unsetnmi and the traps tools take.
        vector = self.amiga.peek32(self.execlib.base + self.execlib.ColdCapture)
        if not vector:
            return (vector, None)
        return (vector, self.stubinfo(vector))
    def romupdate(self):
        #AmigaOS 3.9's ROM update leaves a Resident of this name, and the SetPatch that installed it installs it again on whatever boots next.
        if not 40 <= self.execlib.version <= 45:
            return 0
        name = b"AmigaOS ROM Update\0"
        where = self.execlib.AllocMem(len(name), self.execlib.MEMF_PUBLIC)
        try:
            self.amiga.writemem(where, name)
            return self.execlib.FindResident(where)
        finally:
            self.execlib.FreeMem(where, len(name))
    def setpatchexec(self):
        #With that update resident, exec 45 is its exec update, which SetPatch keeps in ColdCapture across warm reboots and puts back over a kick's stub.
        if self.execlib.version < 45 or not self.romupdate():
            return ""
        return f" It holds exec {self.execlib.version}.{self.execlib.revision}, the exec update AmigaOS 3.9's SetPatch installs: a warm reboot keeps it, and SetPatch puts it back over a kick's own. {SETPATCHADVICE}"
    def refuseforeign(self):
        (vector, mine) = self.armed()
        if not vector or mine:
            return None
        #Our own module guard holds it for modules registered against the running ROM, which a kick's stub replaces with its block's own at handover anyway.
        if (guard := self.guardinfo(vector - KICKGUARD_CAPTURE)):
            return guard
        raise Refused(f"ColdCapture already points at {vector:#x}, which is not one of our stubs. Refusing to overwrite it.{self.setpatchexec()}")
    def writekicktags(self, block, tags):
        #The array KickTagPtr names: Resident pointers, null terminated. Written whole rather than appended to, so the terminator is never momentarily missing on a machine that could reset mid-write.
        room = (KICKBLOCK_RESIDENT - KICKBLOCK_TAGS) // 4 - 1
        if len(tags) > room:
            raise Refused(f"{len(tags)} kick tags will not fit: the block has room for {room}.")
        if block == self.dryblock:
            self.drytags = list(tags)
            return tags
        self.snip.verifiedwritemem(block + KICKBLOCK_TAGS, struct.pack(f">{len(tags) + 1}I", *tags, 0))
        return tags
    def kicktags(self, tags):
        if self.dryblock is not None and tags == self.dryblock + KICKBLOCK_TAGS:
            return list(self.drytags)
        return [romtag for (slot, romtag) in self.executil.romtags(tags)]
    def modules(self, block):
        #The directory loadmodule keeps: (address, size) per entry, ended by a zero address. It is what the bump allocator counts from, so a module placed by an earlier run is never handed out twice.
        if block == self.dryblock:
            return list(self.drymodules)
        (found, addr) = ([], block + KICKBLOCK_MODULES)
        while addr < block + KICKBLOCK_FREE and (where := self.amiga.peek32(addr)):
            found.append((where, self.amiga.peek32(addr + 4)))
            addr += KICKMODULEENTRY
        return found
    def writemodules(self, block, entries):
        room = (KICKBLOCK_FREE - KICKBLOCK_MODULES) // KICKMODULEENTRY - 1
        if len(entries) > room:
            raise Refused(f"{len(entries)} loaded modules will not fit the directory: it has room for {room}.")
        if block == self.dryblock:
            self.drymodules = list(entries)
            return
        packed = b"".join(struct.pack(">II", where, size) for (where, size) in entries)
        self.snip.verifiedwritemem(block + KICKBLOCK_MODULES, packed + bytes(KICKMODULEENTRY))
    def blockalloc(self, block, size, align=4):
        #Modules are packed upward from the free mark, so where the next one goes is decided by what the directory already holds rather than by any stored pointer.
        top = max([block + KICKBLOCK_FREE] + [where + length for (where, length) in self.modules(block)])
        where = (top + align - 1) & ~(align - 1)
        if where + size > block + KICKBLOCK_TABLES:
            raise Refused(f"a {size} byte module does not fit: the free space ends at {block + KICKBLOCK_TABLES:#x}, below CRC-32's tables, and already reaches {top:#x}.")
        return where
    def checkmethod(self):
        #What coldkick checks an image and kickguard a body with: Fletcher-64W on a 68000 or 68010, about 1s per 512K at 7 MHz where CRC-32 takes 4; CRC-32 on anything faster, 0.63s at 14 MHz on a 68020. Either runs on any CPU, so a board added or pulled before the reset only changes the time.
        return CHECKFLETCHER if self.execlib.cputype() in ("68000", "68010") else CHECKCRC32
    def check(self, data, method):
        #The two longwords the stubs compare: fletcher64w.i's a and b, or crc32sliced.i's CRC and zero.
        return Checksum().fletcher64w(data) if method == CHECKFLETCHER else (zlib.crc32(data), 0)
    @staticmethod
    def checkname(method):
        return "Fletcher-64W" if method == CHECKFLETCHER else "CRC-32"
    #crc32sliced.i's four tables, as the stubs read them.
    CRCTABLES = b"".join(struct.pack(">I", value) for table in Crc("CRC-32/ISO-HDLC").sliced() for value in table)
    def romtags(self, image, base):
        #A Resident is found the way exec finds one: the $4AFC matchword whose rt_MatchTag points back at itself. Scanned on even addresses only, since that is the only place exec would look.
        found = []
        for offset in range(0, len(image) - self.execlib.rt_sizeof + 1, 2):
            if struct.unpack_from(">H", image, offset)[0] != self.execlib.RTC_MATCHWORD:
                continue
            if struct.unpack_from(">I", image, offset + self.execlib.rt_MatchTag)[0] == base + offset:
                found.append(offset)
        return found
    #BlizKick's own module format, from the blizkickmodule.i its package publishes for third-party module authors: a longword id that is also valid code, a flags word, and then a Resident the header marks "not relocated".
    #Its pointer fields are offsets from the RESIDENT rather than from the module, which two fields pin exactly -- BBlank's rt_EndSkip $52 and MoveVBR's $9a are their hunks' lengths once 6 is added, and rt_Name lands on the name string only with the same bias.
    (BKMODULE_ID, BKMODULE_RESIDENT, RTF_AUTOINIT) = (0x707A4E75, 6, 0x80)
    def blockmodule(self, block, code):
        #One of our own modules, BlizKick-shaped as kickmark.o and romfixmodule.o are, put in the armed block's free space and registered as loadmodule registers one there. Answers its RomTag.
        where = self.blockalloc(block, len(code))
        image = bytearray(code)
        self.blizkicktag(image, where)
        self.upload(bytes(image), where)
        if self.snip.amigakeysum(where, len(image)) != self.snip.keysum(bytes(image)):
            raise Refused(f"the module at {where:#x} does not read back as what was sent.")
        self.writemodules(block, self.modules(block) + [(where, len(image))])
        self.writekicktags(block, self.kicktags(block + KICKBLOCK_TAGS) + [where + self.BKMODULE_RESIDENT])
        return where + self.BKMODULE_RESIDENT
    def blizkicktag(self, image, base):
        #Returns the RomTag offset with the module's fields biased to where it landed, or None when this is not one. A BlizKick "patch" carries BKEP_ID $4e71 there instead of a matchword: it is code for editing a ROM image, not a resident, and nothing here can run it.
        if len(image) < self.BKMODULE_RESIDENT + self.execlib.rt_sizeof or struct.unpack_from(">I", image, 0)[0] != self.BKMODULE_ID:
            return None
        offset = self.BKMODULE_RESIDENT
        if struct.unpack_from(">H", image, offset)[0] != self.execlib.RTC_MATCHWORD:
            return None
        auto = image[offset + self.execlib.rt_Flags] & self.RTF_AUTOINIT
        table = offset + struct.unpack_from(">I", image, offset + self.execlib.rt_Init)[0]
        if auto and table + 16 > len(image):
            raise Refused(f"the module is a BlizKick auto-init one whose init table, at offset {table:#x}, lies outside its {len(image):#x} bytes: the file is damaged.")
        for field in (self.execlib.rt_MatchTag, self.execlib.rt_EndSkip, self.execlib.rt_Name, self.execlib.rt_IdString, self.execlib.rt_Init):
            (value,) = struct.unpack_from(">I", image, offset + field)
            struct.pack_into(">I", image, offset + field, value + base + offset)
        if auto:
            #An auto-init module's table holds its function table, structure initialiser and init routine the same way; its first longword is a size, and a pointer left zero is one it does not have.
            for slot in (4, 8, 12):
                (value,) = struct.unpack_from(">I", image, table + slot)
                if value:
                    struct.pack_into(">I", image, table + slot, value + base + offset)
        return offset
    #A module registered against the ROM in the socket needs no kick at all: KickMemPtr and KickTagPtr are ExecBase fields the ROM's OWN cold start processes, so one chunk of chip RAM, a RomTag and the triple are the whole mechanism. This is what LoadModule 1.1 does, and what it was written for -- loading scsi.device or a FastFileSystem into a machine whose ROM has neither.
    #The chunk carries its own MemList and KickTag array ahead of the module, so nothing outside it has to be found again: [exec's 8][MemList 24][tags 8][module].
    #THE FIRST 8 BYTES OF A KickMem REGION ARE EXEC'S: an AllocAbs that leaves free memory above what it took writes a MemChunk header, mc_Next then mc_Bytes, at the end of the block, which is the start of the region above, and first links that remainder through the old header, which is the block's own start when the block began the chunk ($F81DAA-$F81DB2 in 37.175, $F81FBA in 40.63, $FC18E0 in 34.5). The cold start sums the nodes BEFORE that walk and never again, so with the node at offset 0 the boot after refused the whole triple. MEASURED 2026-09-22: the crasher's chunk directly below kickfault's put 0x2f8, the free bytes above it, into ln_Pred; on 40.63 kickfault's own AllocAbs put 0x1fe800 into ln_Succ as well.
    (MODULECHUNK_MEMLIST, MODULECHUNK_TAGS, MODULECHUNK_IMAGE) = (8, 8 + MEMLISTENTRY, 8 + MEMLISTENTRY + 8)
    def triple(self):
        if self.pending:
            return self.pending
        return tuple(self.amiga.peek32(self.execlib.base + off) for off in (self.execlib.KickMemPtr, self.execlib.KickTagPtr, self.execlib.KickCheckSum))
    def allocmodule(self, size, want="chip", align=8):
        #Chip by default, because the incoming exec AllocAbs's a KickMem region before expansion.library has given any board an address -- the same reason the kick block is never on one. A body claimed by kickclaim instead is not in that list at all, which is what lets it name a board here. Never freed: a reboot is the only way the memory comes back, which is what LoadModule's own docs say of its own allocations too.
        #Placed from the TOP downward rather than wherever AllocMem lands. MEASURED: a chunk AllocMem gave at $c58 came back after the reset with the triple zeroed and nothing run, because the incoming exec builds its own early structures in low chip and wins the race for it. The kick block at the top of chip has never lost that AllocAbs once.
        #Walking the free list is also what keeps this clear of the image and the block: both are AllocAbs'd before any module is placed, so neither is in a run to be handed out.
        regions = [head for head in self.executil.memheaders() if head["type"] == want]
        if not regions:
            raise Refused(f"no {want} RAM to put a module in.")
        head = max(regions, key=lambda one: one["upper"])
        #Read the free list and place at the top of the HIGHEST run that fits, rather than stepping down asking AllocAbs each time: the running system holds chip in scattered pieces and that walk was hundreds of serial round trips. MEMF_REVERSE would do the same in one call but only on v36 and later, and the ROM in the socket is exactly what this must not assume.
        (runs, node) = ([], self.amiga.peek32(head["node"] + self.execlib.mh_First))
        while node:
            runs.append((node, self.amiga.peek32(node + self.execlib.mc_Bytes)))
            node = self.amiga.peek32(node + self.execlib.mc_Next)
        #Outside chip and slow, the RAM's end, a 4K boundary: a TF534's header 8 bytes in puts its mh_Upper 8 bytes into an alias of the board's start.
        limit = head["upper"] - self.STACKMARGIN if earlyram(head["lower"]) else head["upper"] & ~0xFFF
        fits = [(base, min(base + span, limit)) for (base, span) in runs if base + size <= min(base + span, limit)]
        if not fits:
            raise Refused(f"no free run in {want} below {limit:#x} takes a {size} byte module; the largest of {len(runs)} is {max((span for (base, span) in runs), default=0):#x}.")
        (base, top) = max(fits, key=lambda run: run[1])
        where = (top - size) & ~(align - 1)
        if (got := self.execlib.AllocAbs(size, where)) != where:
            raise Refused(f"AllocAbs of {size} at {where:#x}, the top of the highest free {want} run, answered {got:#x}.")
        self.took(where, size)
        return where
    def sysvarsvalid(self):
        #Gate 1, read-only. The ROM harvests the triple out of the outgoing ExecBase only if this checksum still matches what it covers, so a module registered into an ExecBase that fails it is silently dropped at the reset. softkick unkick INVALIDATES it deliberately, which makes "unkick then loadmodule" a trap worth naming rather than discovering.
        stored = self.amiga.peek16(self.execlib.base + self.execlib.ChkSum)
        return (stored, self.execlib.execchksum(self.amiga.readmem(self.execlib.base + self.execlib.SoftVer, 48)))
    def triplecheck(self):
        #The ROM rebuilds ExecBase at the next reset unless its sysvars sum, and drops a triple that does not check out: both met before anything is written.
        (stored, wanted) = self.sysvarsvalid()
        if stored != wanted:
            raise Refused(f"the running ExecBase's sysvars checksum is {stored:#06x} where its contents sum to {wanted:#06x}, so the ROM will rebuild ExecBase at the next reset and discard the triple with it. A softkick unkick does this on purpose; reset once and try again.")
        (oldmem, oldtags, oldsum) = self.triple()
        if oldtags and self.sumkickdata(oldtags, oldmem) != oldsum:
            raise Refused(f"the triple already in ExecBase does not check out ({self.sumkickdata(oldtags, oldmem):#010x} against {oldsum:#010x}), so adding to it would only make a bad list longer.")
        return (oldmem, oldtags, oldsum)
    def attachmodule(self, chunk, size, romtag):
        #Chained onto whatever the triple already names rather than replacing it, so a second module does not evict the first: the MemList links through ln_Succ, and the tag array through the bit-31 continuation the 1.3 autodocs document under SumKickData.
        (oldmem, oldtags, oldsum) = self.triplecheck()
        (memlist, tags) = (chunk + self.MODULECHUNK_MEMLIST, chunk + self.MODULECHUNK_TAGS)
        self.snip.verifiedwritemem(memlist, struct.pack(">IIBBIHII", oldmem, 0, NT_MEMORY, 0, 0, 1, chunk, size))
        self.snip.verifiedwritemem(tags, struct.pack(">II", romtag, (0x80000000 | oldtags) if oldtags else 0))
        total = self.sumkickdata(tags, memlist)
        self.pending = (memlist, tags, total)
        return self.pending
    def writetriple(self):
        #A module's last write, KickCheckSum last: a reset between the three leaves a sum exec rejects, never half a registration. 546, 550 and 554 are outside the sysvars checksum's words.
        if not self.dry:
            for (offset, value) in zip((self.execlib.KickMemPtr, self.execlib.KickTagPtr, self.execlib.KickCheckSum), self.pending):
                self.amiga.poke32(self.execlib.base + offset, value)
            self.commit()
        return self.pending
    #libraries/configregs: only one nibble per 16-bit word carries information, and it sits in D15-D12. So the longword the stub reads at $E80000 holds er_Type's high nibble in its top word and the low nibble in its bottom word, which is the whole safety gate for configuring a board -- type, and the size it is asking for.
    (ERT_TYPEMASK, ERT_NEWBOARD, ERT_ZORROIII, ERTF_MEMLIST, ERT_MEMMASK) = (0xC0, 0xC0, 0x80, 0x20, 0x07)
    #er_Type's low three bits, as the sizes they mean. Zero is the largest, which is the one place this encoding is not the obvious one.
    ERT_MEMSIZES = {0: 0x800000, 1: 0x10000, 2: 0x20000, 3: 0x40000, 4: 0x80000, 5: 0x100000, 6: 0x200000, 7: 0x400000}
    def autoconfig(self, reading):
        #Decoded from the one longword rather than from a fresh read, because the only moment this matters is ColdCapture and only the stub is there for it.
        kind = ((reading >> 24) & 0xF0) | ((reading >> 12) & 0x0F)
        if kind & self.ERT_TYPEMASK != self.ERT_NEWBOARD:
            return None
        return {"type": kind, "memory": bool(kind & self.ERTF_MEMLIST), "size": self.ERT_MEMSIZES[kind & self.ERT_MEMMASK]}
    def kickregions(self, block, dest, size, targetversion=None, execrange=None):
        #The block always, and the image too when it is in memory the motherboard decodes. Both halves of that are MEASURED and they pull against each other, so this is a trade rather than a rule: naming the image is what stops an ordinary HOST boot handing that chip RAM out, which wiped a 512K image at $180000 twice; but under the KICKED image that same range is excluded from exec's free list by the image's own relocated ROM range table, so the AllocAbs cannot succeed there, and one failure means no KickTag runs at all. Surviving wins, since without the image there is nothing to kick.
        #An expansion board stays out regardless: on the boot after a kick it has no address yet.
        #And only when a MemHeader covers it: after a prepare boot the bank holding the image is in none, so the incoming exec cannot allocate it either, and naming it is the one failed AllocAbs that drops every KickTag.
        #The exception is chip that prepare --chip hid from the host: a v36+ exec sizes all of chip itself whatever MaxLocMem it is handed (MEASURED 2026-10-13), so there it allocates.
        named = earlyram(dest) and (self.covered(dest, size) or (dest + size <= 0x200000 and (targetversion or 0) >= 36))
        #kick --exec's exec too where the incoming exec lists that memory itself, chip from $4000 and slow; on a board the resident keeps it out of what it adds.
        regions = sorted([(block, KICKBLOCKSIZE)] + ([(dest, size)] if named else []) + ([execrange] if execrange and earlyram(execrange[0]) and self.covered(*execrange) else []))
        merged = []
        for (base, span) in regions:
            if merged and merged[-1][0] + merged[-1][1] == base:
                merged[-1] = (merged[-1][0], merged[-1][1] + span)
            else:
                merged.append((base, span))
        return merged if earlyram(block) else []
    def writememlists(self, block, regions):
        #Written whole rather than appended to, so a machine that resets mid-write never sees a half-built chain. One MemEntry per MemList, which keeps each structure a fixed 24 bytes and the arithmetic obvious.
        if not regions:
            return 0
        room = (KICKBLOCK_FREE - KICKBLOCK_MEMLIST) // MEMLISTENTRY
        if len(regions) > room:
            raise Refused(f"{len(regions)} kick memory regions will not fit: the block has room for {room}.")
        blob = b""
        for (n, (base, span)) in enumerate(regions):
            succ = block + KICKBLOCK_MEMLIST + (n + 1) * MEMLISTENTRY if n + 1 < len(regions) else 0
            blob += struct.pack(">IIBBIHII", succ, 0, NT_MEMORY, 0, 0, 1, base, span)
        self.snip.verifiedwritemem(block + KICKBLOCK_MEMLIST, blob)
        return block + KICKBLOCK_MEMLIST
    def sumkickdata(self, tags, memlist=0, aros=False):
        #What the receiving exec recomputes to decide whether to honour the triple at all, mirrored here so a registration can be checked without a reset. Disassembled out of 34.5, 37.175 and 40.63, which agree: the accumulator starts at -1, and each MemList contributes 2*ml_NumEntries+4 longwords of ITSELF, ln_Succ included.
        #AROS's exec starts at 0, takes six longwords of every MemList whatever its count, adds the continuation links too, and answers -1 for a zero sum of anything at all.
        total = 0 if aros else 0xFFFFFFFF
        node = memlist
        while node:
            for n in range(MEMLISTENTRY // 4 if aros else 2 * self.amiga.peek16(node + MEMLIST_NUMENTRIES) + 4):
                total = (total + self.amiga.peek32(node + n * 4)) & 0xFFFFFFFF
            node = self.amiga.peek32(node)
        #The raw view rather than romtags(), since the array's own shape is what is summed -- but a continuation longword is NOT part of it. Exec tests bit 31 BEFORE it adds, at FC0A76 in 34.5, and follows the link without counting it.
        #MEASURED, and it cost a boot to find: a chained array whose link was summed made exec's own sum disagree, and a mismatch there is SILENT -- FC092E merely skips the memory and the tags, leaving the triple in place and nothing run.
        #The other way to trip it is two adjacent chunks with the node at the region's start, which exec's own AllocAbs then overwrites: see MODULECHUNK_MEMLIST.
        entries = list(self.executil.resarray(tags))
        for (slot, entry) in entries:
            if entry & 0x80000000 and not aros:
                continue
            total = (total + entry) & 0xFFFFFFFF
        if aros and not total and (memlist or any(not entry & 0x80000000 for (slot, entry) in entries)):
            return 0xFFFFFFFF
        return total
    def installresident(self, block, noaddmem=False, oneshot=False, stubdebug=False, keepserper=False, flushcache=False, accept=False, inheader=False, beforeexpansion=False):
        #Every RomTag pointer is absolute and only the host knows where the block landed, so all of them are patched here rather than computed on the Amiga.
        resident = bytearray(asmdata("kickresident.o"))
        if len(resident) != KICKRESIDENTSTUBSIZE:
            raise ValueError(f"kickresident.o is {len(resident)} bytes, not the {KICKRESIDENTSTUBSIZE} the layout records.")
        (base, strings) = (block + KICKBLOCK_RESIDENT, block + KICKBLOCK_STRINGS)
        flags = ((1 << KICKRESIDENTNOADDMEM) if noaddmem else 0) | ((1 << KICKRESIDENTONESHOT) if oneshot else 0) | ((1 << KICKRESIDENTDEBUG) if stubdebug else 0) | ((1 << KICKRESIDENTKEEPSERPER) if keepserper else 0) | ((1 << KICKRESIDENTFREEMEMFLUSH) if flushcache else 0) | ((1 << KICKRESIDENTACCEPT) if accept else 0) | ((1 << KICKRESIDENTINHEADER) if inheader else 0)
        struct.pack_into(">H", resident, KICKRESIDENT_FLAGS, flags)
        struct.pack_into(">I", resident, KICKRESIDENT_MATCHTAG, base + KICKRESIDENT_ROMTAG)
        struct.pack_into(">I", resident, KICKRESIDENT_ENDSKIP, base + KICKRESIDENTSTUBSIZE)
        struct.pack_into(">I", resident, KICKRESIDENT_NAME, strings)
        struct.pack_into(">I", resident, KICKRESIDENT_IDSTRING, strings + len(RESIDENTNAME))
        struct.pack_into(">I", resident, KICKRESIDENT_INIT, base + KICKRESIDENT_ENTRY)
        if beforeexpansion:
            resident[KICKRESIDENT_ROMTAG + self.execlib.rt_Pri] = KICKRESIDENTPRI1X
        self.snip.verifiedwritemem(strings, RESIDENTNAME + RESIDENTID + EARLYNAME + EARLYID)
        self.snip.verifiedwritemem(base, bytes(resident))
        self.writekicktags(block, [base + KICKRESIDENT_ROMTAG])
        #The block is ours again from here, so anything loadmodule placed in the free space is gone and the directory must say so or the allocator would count space nothing occupies.
        self.writemodules(block, [])
        return base
    #Where a kick can write the RTF_SINGLETASK RomTag that adds the recorded boards before exec moves ExecBase, as the image's offset, or None with the reason. The cold start scans the image's own range word by word, past each Resident's rt_EndSkip, so the tag goes in $FF fill outside every Resident's span; the last such run, nearest the checksum.
    #Only an image with that pass laid out as 2.0 to 3.2 lay it: expansion.library at 110 and exec.library at 105, both RTF_SINGLETASK, so that 109 falls between them.
    RTF_SINGLETASK = 2
    def earlysite(self, image, base):
        (spans, single) = ([], {})
        for offset in range(0, len(image) - 26, 2):
            if image[offset:offset + 2] != b"\x4a\xfc" or struct.unpack_from(">I", image, offset + 2)[0] != base + offset:
                continue
            (end, flags, pri, name) = struct.unpack_from(">IBxxbI", image, offset + 6)
            spans.append((offset, max(offset + 26, end - base)))
            if flags & self.RTF_SINGLETASK and base <= name < base + len(image):
                single[bytes(image[name - base:image.index(b"\0", name - base)])] = pri
        if single.get(b"expansion.library") != 110 or single.get(b"exec.library") != 105:
            return (None, "its RTF_SINGLETASK Residents are not expansion.library at 110 and exec.library at 105")
        runs = [(m.start(), m.end()) for m in re.finditer(rb"\xff{28,}", bytes(image[:len(image) - SUMOFFSET])) if not any(start <= m.start() < end or m.start() < start < m.end() for (start, end) in spans)]
        if not runs:
            return (None, "it has no run of 28 bytes of $FF outside every Resident's span for the RomTag to go in")
        return ((runs[-1][0] + 1) & ~1, None)
    def earlypatches(self, site, base, block):
        #The writes applypatches makes: rt_Init is the resident's RTF_SINGLETASK entry, and the name and id strings installresident puts after the resident's own.
        strings = block + KICKBLOCK_STRINGS + len(RESIDENTNAME) + len(RESIDENTID)
        tag = struct.pack(">HIIBBBbIII", 0x4AFC, base + site, base + site + 26, self.RTF_SINGLETASK, 1, 0, KICKRESIDENTEARLYPRI, strings, strings + len(EARLYNAME), block + KICKBLOCK_RESIDENT + KICKRESIDENT_EARLY)
        return [(site + n, struct.unpack_from(">H", tag, n)[0], 2) for n in range(0, len(tag), 2)]
    def coldbootflag(self):
        #Only a socket that tests the flag drops a kick over it, and clearing the flag is what such a socket does itself on every boot.
        return GARYTEST in self.socket()[32:]
    def denise(self):
        #DENISEID's low byte where four reads agree, or None: OCS Denise has no such register, and its reads are whatever the bus held.
        ids = {self.amiga.peek16(DENISEID) & 0xFF for n in range(4)}
        return ids.pop() if len(ids) == 1 else None
    def coldboot(self, cold):
        #Sets or clears the cold-boot flag where the socket tests one, and answers it as read back, or None. Set, that ROM takes the next reset as a cold boot: it drops ExecBase, and an A3000's turns off a 68030's MMU.
        if not self.coldbootflag():
            return None
        self.amiga.poke8(GARYCOLDBOOT, self.amiga.peek8(GARYCOLDBOOT) & 0x7F | (0x80 if cold else 0))
        return bool(self.amiga.peek8(GARYCOLDBOOT) & 0x80)
    def installgary(self, block):
        #After our resident in KickTagPtr's array, at the priority that runs it after the image's last Gayle probe.
        gary = bytearray(asmdata("kickgary.o"))
        if len(gary) != KICKGARYSTUBSIZE:
            raise ValueError(f"kickgary.o is {len(gary)} bytes, not the {KICKGARYSTUBSIZE} the layout records.")
        base = block + KICKBLOCK_GARY
        strings = base + KICKGARYSTUBSIZE
        struct.pack_into(">I", gary, KICKGARY_MATCHTAG, base + KICKGARY_ROMTAG)
        struct.pack_into(">I", gary, KICKGARY_ENDSKIP, strings + len(GARYNAME) + len(GARYID))
        struct.pack_into(">I", gary, KICKGARY_NAME, strings)
        struct.pack_into(">I", gary, KICKGARY_IDSTRING, strings + len(GARYNAME))
        struct.pack_into(">I", gary, KICKGARY_INIT, base + KICKGARY_ENTRY)
        self.snip.verifiedwritemem(base, bytes(gary) + GARYNAME + GARYID)
        self.writekicktags(block, self.kicktags(block + KICKBLOCK_TAGS) + [base + KICKGARY_ROMTAG])
        return base + KICKGARY_ROMTAG
    #The claimer's own strings ride immediately after its stub rather than in the block, since it is installed against a plain ROM too and there is no block to put them in then.
    (CLAIMNAME, CLAIMID, LATENAME) = (b"softkick.claim\0", b"softkick.claim 1.0\r\n\0", b"softkick.lateclaim\0")
    CLAIMSIZE = KICKCLAIMSTUBSIZE + len(CLAIMNAME) + len(CLAIMID) + len(LATENAME)
    def tagcopy(self, where, image, offset, base):
        #The Resident AND its name go into memory exec has from the start of its cold start, where its KickTag walk reads both; the body they belong to stays wherever it was placed.
        #The name is not optional and this is the one non-obvious thing in the whole split: exec's KickTag walk hands rt_Name straight to FindName and compares it byte by byte against every RomTag found so far, and that happens before any resident has run and therefore before fast RAM exists at all -- disassembled at FC0984 in 34.5, reached from the KickTag walk at FC0A28.
        #rt_IdString and rt_Init are left pointing into the body, since nothing reads either until the module itself runs, which is after the claim. rt_MatchTag becomes the copy's own address so our own scanners still recognise it; exec never checks it for a KickTag entry.
        copy = bytearray(image[offset:offset + self.execlib.rt_sizeof])
        (nameptr,) = struct.unpack_from(">I", copy, self.execlib.rt_Name)
        if not base <= nameptr < base + len(image):
            raise Refused(f"this module's rt_Name points at {nameptr:#x}, outside the {len(image)} bytes placed at {base:#x}, so its name cannot travel with its tag into memory exec can read at cold start.")
        name = image[nameptr - base:].split(b"\0")[0] + b"\0"
        struct.pack_into(">I", copy, self.execlib.rt_MatchTag, where)
        struct.pack_into(">I", copy, self.execlib.rt_Name, where + self.execlib.rt_sizeof)
        return bytes(copy) + name
    def claiminfo(self, romtag):
        #Recognised from its RomTag the way findstub recognises a stub from ColdCapture, so a second fast module extends the claimer already registered instead of installing another.
        base = romtag - KICKCLAIM_ROMTAG
        if base < 0 or self.amiga.peek32(base + KICKCLAIM_MAGIC) != KICKCLAIMMAGIC:
            return None
        return {"base": base, "count": self.amiga.peek16(base + KICKCLAIM_COUNT), "progress": self.amiga.peek16(base + KICKCLAIM_PROGRESS), "unchecked": self.amiga.peek16(base + KICKCLAIM_UNCHECKED), "bad": self.amiga.peek16(base + KICKCLAIM_BAD)}
    def findclaim(self, tags):
        for romtag in self.kicktags(tags):
            if (info := self.claiminfo(romtag)):
                return info
        return None
    def installclaim(self, where, serper, stubdebug=False, late=False):
        #Only against the ROM is its second pass registered, so only there may the first leave a body to it.
        claim = bytearray(asmdata("kickclaim.o"))
        if len(claim) != KICKCLAIMSTUBSIZE:
            raise ValueError(f"kickclaim.o is {len(claim)} bytes, not the {KICKCLAIMSTUBSIZE} the layout records.")
        strings = where + KICKCLAIMSTUBSIZE
        struct.pack_into(">H", claim, KICKCLAIM_FLAGS, ((1 << KICKCLAIMDEBUG) if stubdebug else 0) | ((1 << KICKCLAIMLATEFLAG) if late else 0))
        struct.pack_into(">H", claim, KICKCLAIM_SERPER, serper)
        struct.pack_into(">I", claim, KICKCLAIM_MATCHTAG, where + KICKCLAIM_ROMTAG)
        struct.pack_into(">I", claim, KICKCLAIM_ENDSKIP, where + self.CLAIMSIZE)
        struct.pack_into(">I", claim, KICKCLAIM_NAME, strings)
        struct.pack_into(">I", claim, KICKCLAIM_IDSTRING, strings + len(self.CLAIMNAME))
        struct.pack_into(">I", claim, KICKCLAIM_INIT, where + KICKCLAIM_ENTRY)
        for (field, value) in ((self.execlib.rt_MatchTag, where + KICKCLAIM_LATETAG), (self.execlib.rt_EndSkip, where + self.CLAIMSIZE), (self.execlib.rt_Name, strings + len(self.CLAIMNAME) + len(self.CLAIMID)), (self.execlib.rt_IdString, strings + len(self.CLAIMNAME)), (self.execlib.rt_Init, where + KICKCLAIM_LATE)):
            struct.pack_into(">I", claim, KICKCLAIM_LATETAG + field, value)
        self.snip.verifiedwritemem(where, bytes(claim) + self.CLAIMNAME + self.CLAIMID + self.LATENAME)
        self.laid.add(where)
        return where + KICKCLAIM_ROMTAG
    def claimed(self, base):
        #What the claimer will AllocAbs on the next boot, and what it already did on this one, read back the same way the module directory is.
        return [struct.unpack(">IIIII", self.readmem(base + KICKCLAIM_TABLE + n * KICKCLAIMENTRY, KICKCLAIMENTRY)) for n in range(self.amiga.peek16(base + KICKCLAIM_COUNT))]
    def claimentry(self, base, body, size, romtag, check):
        #Appended rather than rewritten, so a second fast module joins the first instead of evicting it, and the count is raised LAST so a reset mid-write never leaves the claimer walking an entry that is not there.
        count = self.claimroom(base)
        if self.dry and base not in self.laid:
            self.skips[base] = self.skips.get(base, 0) + 1
            return count + 1
        self.snip.verifiedwritemem(base + KICKCLAIM_TABLE + count * KICKCLAIMENTRY, struct.pack(">IIIII", body, size, romtag, *(check or (0, 0))))
        unchecked = self.amiga.peek16(base + KICKCLAIM_UNCHECKED) & ~(1 << count)
        self.amiga.poke16(base + KICKCLAIM_UNCHECKED, unchecked | (1 << count if check is None else 0))
        self.amiga.poke16(base + KICKCLAIM_COUNT, count + 1)
        return count + 1
    def claimroom(self, base):
        #A dry run leaves a claimer already in place as it is, and numbers its entries past the ones it would have added.
        count = self.amiga.peek16(base + KICKCLAIM_COUNT) + (self.skips.get(base, 0) if self.dry and base not in self.laid else 0)
        if count >= KICKCLAIMENTRIES:
            raise Refused(f"the claimer already holds {count} bodies, which is all its table has room for.")
        return count
    #The guard's strings ride after its stub for the claimer's reason: there is no block to put them in.
    (GUARDNAME, GUARDID) = (b"softkick.guard\0", b"softkick.guard 1.0\r\n\0")
    GUARDSIZE = KICKGUARDSTUBSIZE + len(GUARDNAME) + len(GUARDID)
    def guardinfo(self, base):
        if base <= 0 or self.amiga.peek32(base + KICKGUARD_MAGIC) != KICKGUARDMAGIC:
            return None
        (progress, count) = (self.amiga.peek16(base + KICKGUARD_PROGRESS), self.amiga.peek16(base + KICKGUARD_COUNT))
        return {"base": base, "progress": progress, "count": count, "boots": self.amiga.peek16(base + KICKGUARD_BOOTS), "failed": self.amiga.peek16(base + KICKGUARD_FAILED), "found": self.amiga.peek32(base + KICKGUARD_FOUND), "method": self.amiga.peek16(base + KICKGUARD_METHOD)}
    def findguard(self):
        #From ColdCapture while armed, else through the triple, which still names it on a boot whose ColdCapture exec has just cleared.
        vector = self.amiga.peek32(self.execlib.base + self.execlib.ColdCapture)
        if vector and (info := self.guardinfo(vector - KICKGUARD_CAPTURE)):
            return info
        for romtag in self.kicktags(self.triple()[1]):
            if (info := self.guardinfo(romtag - KICKGUARD_ROMTAG)):
                return info
        return None
    def guardspace(self, method):
        #The guard and its strings, and for CRC-32 its tables after them on a longword boundary, all in the one chunk the triple reserves.
        return (self.GUARDSIZE + 3 & ~3) + (len(self.CRCTABLES) if method == CHECKCRC32 else 0)
    def installguard(self, where, serper, frames, escape, method, stubdebug=False):
        guard = bytearray(asmdata("kickguard.o"))
        if len(guard) != KICKGUARDSTUBSIZE:
            raise ValueError(f"kickguard.o is {len(guard)} bytes, not the {KICKGUARDSTUBSIZE} the layout records.")
        strings = where + KICKGUARDSTUBSIZE
        tables = where + (self.GUARDSIZE + 3 & ~3)
        struct.pack_into(">HI", guard, KICKGUARD_METHOD, method, tables if method == CHECKCRC32 else 0)
        if method == CHECKCRC32:
            self.snip.verifiedwritemem(tables, self.CRCTABLES)
        struct.pack_into(">H", guard, KICKGUARD_FLAGS, (1 << KICKGUARDDEBUG) if stubdebug else 0)
        #Never zero frames: the window's counter is decrement-then-test, so a zero would hold it open for 65536.
        struct.pack_into(">HHH", guard, KICKGUARD_SERPER, serper, max(frames, 1), escape)
        struct.pack_into(">I", guard, KICKGUARD_MATCHTAG, where + KICKGUARD_ROMTAG)
        struct.pack_into(">I", guard, KICKGUARD_ENDSKIP, where + self.GUARDSIZE)
        struct.pack_into(">I", guard, KICKGUARD_NAME, strings)
        struct.pack_into(">I", guard, KICKGUARD_IDSTRING, strings + len(self.GUARDNAME))
        struct.pack_into(">I", guard, KICKGUARD_INIT, where + KICKGUARD_ENTRY)
        self.snip.verifiedwritemem(where, bytes(guard) + self.GUARDNAME + self.GUARDID)
        self.laid.add(where)
        return where + KICKGUARD_ROMTAG
    def armguard(self, base):
        if self.dry:
            return
        #For the first reset only; from then on the guard's own resident puts it back on every boot.
        self.amiga.poke32(self.execlib.base + self.execlib.ColdCapture, base + KICKGUARD_CAPTURE)
        #An unkick leaves the cold-boot flag set, over which the socket would drop this ExecBase and the vector with it.
        self.coldboot(False)
        self.execlib.sysvarschksum()
    def guarded(self, base):
        return [struct.unpack(">IIII", self.readmem(base + KICKGUARD_TABLE + n * KICKGUARDENTRY, KICKGUARDENTRY)) for n in range(self.amiga.peek16(base + KICKGUARD_COUNT))]
    def guardroom(self, base):
        #A dry run leaves a guard already in place as it is, and numbers its entries past the ones it would have added.
        count = self.amiga.peek16(base + KICKGUARD_COUNT) + (self.skips.get(base, 0) if self.dry and base not in self.laid else 0)
        if count >= KICKGUARDENTRIES:
            raise Refused(f"the guard already checks {count} bodies, which is all its table has room for; load this one with --nocheck.")
        return count
    def guardentry(self, base, body, size, check):
        #The count is raised last, as the claimer's is, so a reset mid-write never has the guard sum an entry that is not there.
        count = self.guardroom(base)
        if self.dry and base not in self.laid:
            self.skips[base] = self.skips.get(base, 0) + 1
            return count + 1
        self.snip.verifiedwritemem(base + KICKGUARD_TABLE + count * KICKGUARDENTRY, struct.pack(">IIII", body, size, *check))
        self.amiga.poke16(base + KICKGUARD_COUNT, count + 1)
        return count + 1
    def findfault(self, block=None):
        #The record carries its magic assembled in, so it can be FOUND rather than remembered -- which is the point of putting a magic there at all. The kick block is the bounded place to look, and the chip trail still names it after an escape has cleared the triple and with it every pointer that would otherwise lead here.
        if block is None:
            block = self.findstub()[0]
        if block is None and (trail := self.trailinfo()):
            block = trail["base"]
        if block is None:
            return None
        #From the free space only, never from the whole block: kickresident carries the same magic as the IMMEDIATE OPERAND of its own compare, and a scan from the block base finds that instruction instead of a record. Measured -- it answered $178af6, inside kickresident's code, for a record that was at $179020.
        raw = self.snip.verifiedreadmem(block + KICKBLOCK_FREE, KICKBLOCKSIZE - KICKBLOCK_FREE)
        at = raw.find(struct.pack(">I", KICKFAULTMAGIC))
        if at >= 0:
            return block + KICKBLOCK_FREE + at
        return None
    def faultmodule(self, tags):
        #kickfault's record sits immediately after its Resident, so the RomTag address the KickTag array already gives us locates it with no scanning: the module is assembled that way and the magic confirms it.
        for tag in self.kicktags(tags):
            if self.amiga.peek32(tag + self.execlib.rt_Name) and self.amiga.readstr(self.amiga.peek32(tag + self.execlib.rt_Name)) == b"kickfault":
                record = tag + self.execlib.rt_sizeof
                if self.amiga.peek32(record + KICKFAULT_MAGIC) == KICKFAULTMAGIC:
                    return record
        return None
    def decodefault(self, base):
        #kickfault assembles its magic in rather than writing it on the first fault, so that the host can find the record at all; whether anything was caught is what the count says.
        if not self.amiga.peek16(base + KICKFAULT_COUNT):
            return None
        raw = self.readmem(base, KICKFAULTSIZE)
        (count, vector) = struct.unpack_from(">HH", raw, KICKFAULT_COUNT)
        regs = struct.unpack_from(">15I", raw, KICKFAULT_REGS)
        frame = raw[KICKFAULT_FRAME:KICKFAULT_FRAME + KICKFAULT_FRAMESIZE]
        #A 68010 puts SR, PC and a format/vector word at the top of EVERY frame; a plain 68000 does that only for the short ones and shapes bus and address errors as function code, access address, instruction register, SR, PC.
        #WHICH SHAPE A FRAME HAS IS DECIDED BY THE FRAME, NOT BY AttnFlags. This asked exec what CPU it thought it had and chose the layout from the answer, and on a soft-kicked 1.3 that read a 68000-shaped group 0 frame as a 68010 one: it reported the faulted address as the PC, the instruction as the format word and the special status word as the SR, and every number in the record was wrong but plausible.
        #A 68010 stacks format $8 for a group 0 fault and a 68020 or 68030 $A or $B, so the word at +6 is that nibble and the vector's offset, $008 or $00C.
        #A 68000 stacks SSW, access address, INSTRUCTION, SR, PC, so its word at +6 is the instruction it was executing, and an OR, DIVU, DIVS or SBCD starts with $8 as a format word does. Only the offset rules those out: with a format's nibble and $008 or $00C below it an instruction is OR.B or CMP.B from an address register, or line A, and none of those can be executing when a group 0 fault is taken.
        #Which vector the word names stays a SEPARATE check, vectoragrees: a frame naming the other group 0 vector than its hook is still a frame, and that check is what caught the entry-stride bug.
        marker = struct.unpack_from(">H", frame, 6)[0]
        formatted = marker >> 12 in (8, 0xA, 0xB) and (marker & 0xFFF) in (8, 12)
        cycleframe = vector in (2, 3) and formatted and marker >> 12 != 8
        #A 68060 stacks format 4 for an access error, a 68040 format 7, and both format 2 for an address error. $4008 and $400C are NEGX.B on an address register, which no 68000 can be executing, but $7008 is MOVEQ #8,D0 and $200C MOVE.L A4,D0, so those two take the CPU to decide: exec calling it a 68010 or later, none of which stacks a 68000's frame, and fs-uae's 68010, which does for an address error, cannot have either word as the instruction, since neither touches memory.
        lateframe = vector in (2, 3) and (marker & 0xFFF) in (8, 12) and (marker >> 12 == 4 or marker >> 12 in (2, 7) and self.execlib.cputype() != "68000")
        longframe = vector in (2, 3) and not formatted and not lateframe
        if lateframe:
            (sr, pc) = struct.unpack_from(">HI", frame, 0)
            extra = {"format": marker, "vectoragrees": (marker & 0xFFF) // 4 == vector}
            if marker >> 12 == 7:
                #The special status word at +$0C and the faulted access's address at +$14.
                (extra["frameshape"], extra["ssw"], extra["accessed"]) = ("68040 format 7", struct.unpack_from(">H", frame, 12)[0], struct.unpack_from(">I", frame, 20)[0])
            elif marker >> 12 == 4:
                #The faulted access's address at +$08 and the fault status long word at +$0C.
                (extra["frameshape"], extra["accessed"], extra["fslw"]) = ("68060 format 4", *struct.unpack_from(">II", frame, 8))
            else:
                #The fetch's address at +$08 with bit 0 cleared, and only an odd one raises this, so the bit goes back.
                (extra["frameshape"], extra["accessed"], extra["oddfetch"]) = ("68040/68060 format 2", struct.unpack_from(">I", frame, 8)[0] | 1, True)
        elif cycleframe:
            #The special status word and pipe stages C and B at +$0A, and the data access's address at +$10 where the word's DF bit says a data access faulted.
            (sr, pc) = struct.unpack_from(">HI", frame, 0)
            extra = {"frameshape": f"68020/68030 format {marker >> 12:X}", "format": marker, "vectoragrees": (marker & 0xFFF) // 4 == vector}
            (extra["ssw"], extra["stagec"], extra["stageb"]) = struct.unpack_from(">HHH", frame, 10)
            if extra["ssw"] & 0x100:
                extra["accessed"] = struct.unpack_from(">I", frame, 16)[0]
        elif not longframe:
            (sr, pc) = struct.unpack_from(">HI", frame, 0)
            extra = {"frameshape": f"68010 format {marker >> 12}" if marker >> 12 or vector not in (2, 3) else "68000 short"}
            if self.execlib.cputype() != "68000" or marker >> 12 == 8:
                extra["format"] = marker
                #The format word names the vector outright, so the record can be checked against itself rather than believed. A mismatch means the frame is not the one the hooked vector belongs to, which is what a vector installed at the wrong address looks like from here, and is how kickfault's own 10-vs-12 byte entry stride was caught after it had faked 32 identical records.
                extra["vectoragrees"] = (marker & 0xFFF) // 4 == vector
                #A 68010 bus or address error carries the special status word and the address that faulted, which is the one number that says WHAT was dereferenced.
                if vector in (2, 3):
                    (extra["ssw"], extra["accessed"]) = struct.unpack_from(">HI", frame, 8)
        else:
            (sr, pc) = struct.unpack_from(">HI", frame, 8)
            #The 68000 group 0 frame has no format word and so nothing to check itself against; the instruction at +6 is reported instead, since it is what the faulted access belonged to.
            extra = {"frameshape": "68000 group 0", "instruction": marker,
                     "ssw": struct.unpack_from(">H", frame, 0)[0], "accessed": struct.unpack_from(">I", frame, 2)[0]}
        task = struct.unpack_from(">I", raw, KICKFAULT_TASK)[0]
        return {"task": task, "tasktype": raw[KICKFAULT_TASKTYPE], "taskpri": struct.unpack_from(">b", raw, KICKFAULT_TASKPRI)[0],
                "taskname": struct.unpack_from(">I", raw, KICKFAULT_TASKNAME)[0],
                "splower": struct.unpack_from(">I", raw, KICKFAULT_SPLOWER)[0],
                "sysstklower": struct.unpack_from(">I", raw, KICKFAULT_SYSSTKLOWER)[0],
                "sysstkupper": struct.unpack_from(">I", raw, KICKFAULT_SYSSTKUPPER)[0],
                "spupper": struct.unpack_from(">I", raw, KICKFAULT_SPUPPER)[0],
                "base": base, "count": count, "vector": vector, "what": KICKFAULTVECTORS.get(vector, "?"),
                "sr": sr, "pc": pc, "ssp": struct.unpack_from(">I", raw, KICKFAULT_SSP)[0],
                "d": regs[:8], "a": regs[8:], "frame": frame,
                "orig": struct.unpack_from(">%dI" % KICKFAULTVECTORS_HOOKED, raw, KICKFAULT_ORIG),
                "sysbase": struct.unpack_from(">I", raw, KICKFAULT_SYSBASE)[0], **extra}
    def guruinfo(self, record):
        #Bank 1: what the boot BEFORE this one was still holding a guru about, which is LastAlert and not the marker at address 0. Gated on the module's own flag bit rather than on any recorded value, since on 1.3 every one of them can legitimately be zero.
        if not self.amiga.peek16(record + KICKFAULT_FLAGS) & (1 << KICKFAULT_FLAGBIT_TOOK):
            return None
        return {"help": self.amiga.peek32(record + KICKFAULT_HELP),
                "alertdata": self.amiga.peek32(record + KICKFAULT_ALERTDATA),
                "task": self.amiga.peek32(record + KICKFAULT_GURUTASK),
                "cleared": bool(self.amiga.peek16(record + KICKFAULT_FLAGS) & (1 << KICKFAULT_FLAGBIT_CLEAR)),
                "lastalert": self.amiga.peek32(record + KICKFAULT_LASTALERT),
                "lastalert2": self.amiga.peek32(record + KICKFAULT_LASTALERT + 4)}
    def residentinfo(self, block):
        base = block + KICKBLOCK_RESIDENT
        if self.amiga.peek32(base + KICKRESIDENT_MAGIC) != KICKRESIDENTMAGIC:
            return None
        return {"base": base, "romtag": base + KICKRESIDENT_ROMTAG,
                "flags": self.amiga.peek16(base + KICKRESIDENT_FLAGS),
                "progress": self.amiga.peek16(base + KICKRESIDENT_PROGRESS)}
    def installcool(self, block):
        #Points CoolCapture at a Debug() in the kick block. ColdCapture is too early for Debug -- measured, it kills the machine -- but CoolCapture is called with exec up and before the resident walk, which is the window a kicked boot has been dying in. It rides in the ExecBase the host is running on, so the host ROM harvests it, the stub leaves it alone, and the KICKED exec harvests it in turn and calls it.
        cool = bytearray(asmdata("coolcapture.o"))
        if len(cool) != COOLCAPTURESTUBSIZE:
            raise ValueError(f"coolcapture.o is {len(cool)} bytes, not the {COOLCAPTURESTUBSIZE} the layout records.")
        self.snip.verifiedwritemem(block + KICKBLOCK_COOL, bytes(cool))
        return block + KICKBLOCK_COOL
    def arm(self, block, dest, size, serper=RAWIOSERPER, frames=ESCAPEFRAMES, escape=ESCAPECHAR, stubdebug=False, retries=RETRIES, retryframes=RETRYFRAMES, memlist=0, cool=0, prepare=False, method=CHECKFLETCHER, check=(0, 0), aros=False, span=0, zorro3=False, zorro3block=0, execrange=(0, 0), execcheck=(0, 0), identity=0):
        self.refuseforeign()
        stub = bytearray(asmdata("coldkick.o"))
        if len(stub) != COLDKICKSTUBSIZE:
            raise ValueError(f"coldkick.o is {len(stub)} bytes, not the {COLDKICKSTUBSIZE} the layout records.")
        struct.pack_into(">II", stub, COLDKICK_BASE, dest, size)
        #Neither count is ever zero, whatever was asked for: the stub's counter is decrement-then-test, so a zero would spin for 65536.
        struct.pack_into(">HHHH", stub, COLDKICK_SERPER, serper, max(frames, 1), escape, 0)
        struct.pack_into(">H", stub, COLDKICK_DEBUG, 1 if stubdebug else 0)
        struct.pack_into(">HH", stub, COLDKICK_RETRIES, retries, max(retryframes, 1))
        struct.pack_into(">I", stub, COLDKICK_MEMLIST, memlist)
        #A prepare boot takes no image and hands the machine straight back to the ROM, so base and size are unread.
        struct.pack_into(">H", stub, COLDKICK_PREPARE, 1 if prepare else 0)
        struct.pack_into(">H", stub, COLDKICK_AROSSUM, 1 if aros else 0)
        struct.pack_into(">BB", stub, COLDKICK_ZORRO3, zorro3block, 1 if zorro3 else 0)
        #The slot the image was reserved in, which for a hunk image runs past the size checked: its BSS is the incoming exec's working memory.
        struct.pack_into(">I", stub, COLDKICK_SPAN, span)
        #kick --exec's exec, which the stub checks after the image, by the image's method, and enters in its stead.
        struct.pack_into(">IIII", stub, COLDKICK_EXEC, *execrange, *execcheck)
        struct.pack_into(">I", stub, COLDKICK_IDENTITY, identity)
        #Only a 68020's or 68030's CACR takes these bits; a 68040's has other ones, and its caches go off with its MMU below.
        struct.pack_into(">I", stub, COLDKICK_CACR, 0x0808 if self.execlib.cputype() in ("68020", "68030") else 0)
        struct.pack_into(">H", stub, COLDKICK_MMU, self.mmukind())
        #The tables before the stub that names them, as everything else is written before the vector.
        if method == CHECKCRC32:
            self.snip.verifiedwritemem(block + KICKBLOCK_TABLES, self.CRCTABLES)
        struct.pack_into(">HIII", stub, COLDKICK_METHOD, method, *check, block + KICKBLOCK_TABLES if method == CHECKCRC32 else 0)
        addr = block
        self.snip.verifiedwritemem(addr, bytes(stub))
        #The safe copper list the stub points COP1LC at, written before the vector is armed so it can never be reached half-built.
        self.snip.verifiedwritemem(block + KICKBLOCK_COPPER, struct.pack(">II", COPPERSTOP, COPPERSTOP))
        #A dry run writes nothing the next reset reads: no trail cleared, no vector, no sum, no cold-boot flag.
        if self.dry:
            return addr
        #Cleared here so the trail's own counter starts from zero and cannot be read as an earlier run's.
        self.snip.verifiedwritemem(COLDKICKTRAIL, bytes(COLDKICKTRAILSIZE))
        self.amiga.poke32(self.execlib.base + self.execlib.ColdCapture, addr)
        self.commit()
        #An unkick leaves the cold-boot flag set, over which the socket would drop this ExecBase and the vector with it.
        self.coldboot(False)
        #Both vectors go in together, since one sysvarschksum covers them and CoolCapture is inside the same 24 words.
        self.amiga.poke32(self.execlib.base + self.execlib.CoolCapture, cool)
        #Without this the reset's own integrity check fails, exec is rebuilt from scratch, and the vector just planted goes with it. crashstrap arms CoolCapture the same way.
        self.execlib.sysvarschksum()
        #exec's alert path marks address 0 with 'HELP' while it runs, and leaving it set makes the next alert read as a recursive one.
        self.amiga.poke32(0, 0)
        return addr
    def mmukind(self):
        #Which of the stub's two MMU-off sequences this CPU runs: by AttnFlags from exec 36 on. An older exec calls a 68030 and a 68040 a 68020, so there the CPU is asked.
        cpu = self.execlib.cputype()
        if cpu == "68020" and self.execlib.version < 36:
            return self.amiga.callargs(addr=self.snip.getaddrasm("mmuprobe.o"), a6=self.execlib.base, result="d0")
        return {"68030": KICKMMU68030, "68040": KICKMMU68040, "68060": KICKMMU68040}.get(cpu, 0)
    def translates(self):
        #Whether a map would be obeyed, asked of the MMU itself by mmutest.o, which C:softkick runs too: a 68030 may take a TC and translate nothing.
        if self.mmukind() != KICKMMU68030:
            return False
        buffer = self.execlib.AllocMem(MMUTEST_SIZE, self.execlib.MEMF_PUBLIC)
        try:
            return self.amiga.callargs(addr=self.snip.getaddrasm("mmutest.o"), a0=buffer, a6=self.execlib.base, result="d0") == 1
        finally:
            self.execlib.FreeMem(buffer, MMUTEST_SIZE)
    def findmap(self):
        #(the RAM a board shows in the ROM window, as a Blizzard's MapROM does, or 0; the tops of the headers it could lie above): its firmware lists its RAM less the top 512K it shows there, and a SIMM's size is a power of two, so the header and that 512K span one. Read only there, and taken where it sums as the window does.
        tops = [head["upper"] for head in self.executil.memheaders() if head["attributes"] & self.execlib.MEMF_FAST and not (span := head["upper"] - head["lower"] + MEMHEADERSIZE + KICKWINDOW) & (span - 1)]
        if not tops:
            return (0, tops)
        shown = self.snip.amigakeysum(0x1000000 - KICKWINDOW, KICKWINDOW)
        #Its first 16 bytes before the sum: 1.5 MB of slow RAM at $C00000 spans a power of two too, and the 512K above it holds the custom chips' registers.
        head = self.amiga.readmem(0x1000000 - KICKWINDOW, 16)
        for top in tops:
            if self.amiga.readmem(top, 16) == head and self.snip.amigakeysum(top, KICKWINDOW) == shown:
                return (top, tops)
        return (0, tops)
    def maprom(self):
        (ram, tops) = self.findmap()
        if not tops:
            raise Refused("no fast memory header spans a power of two with the 512K above it, which is how a Blizzard's MapROM leaves the RAM it shows in the ROM window out of the memory list: MapROM is off, or there is none. Nothing on the Amiga was changed.")
        if not ram:
            raise Refused(f"the 512K above {', '.join(f'{top:#x}' for top in tops)} does not sum as the ROM window does, so the board does not show it there. Nothing on the Amiga was changed.")
        return ram
    def mmuentry(self, image, base):
        #A kick under the MMU enters the image through the area's routine, which has to do what the image's first instruction did: a lea to sp, or a bra.w. Answers (its offset, where the image goes on, the stack or 0).
        off = struct.unpack_from(">I", image, 4)[0] - base
        op = struct.unpack_from(">H", image, off)[0] if 2 <= off < len(image) - 6 else None
        if image[off - 2:off] != b"\x4e\x70" or op not in (0x4FF8, 0x4FF9, 0x6000):
            raise Refused(f"the image's entry at {base + off:#x} is not a reset followed by a lea to sp or a bra.w, so the MMU's handover cannot be made for it.")
        if op == 0x4FF8:
            return (off, base + off + 4, struct.unpack_from(">h", image, off + 2)[0] & 0xFFFFFFFF)
        if op == 0x4FF9:
            return (off, base + off + 6, struct.unpack_from(">I", image, off + 2)[0])
        return (off, base + off + 2 + struct.unpack_from(">h", image, off + 2)[0], 0)
    def mmuentrypatches(self, off, routine):
        #The header's jmp to the routine, the reset before the entry a nop, and the entry a bra.w back to that jmp: a reset a program makes with translation on ends at the socket ROM's entry address, and where the image's entry lies there too, it takes this way out.
        return [(4, routine, 4), (off - 2, 0x4E71, 2), (off, 0x6000, 2), (off + 2, (2 - (off + 2)) & 0xFFFF, 2)]
    def mmutables(self, area, windows, protected):
        #The tables at the area's KICKMMU_ROOT in mmu.library's own layout: a root of 16 MB stretches, a table of 256K ones for each 16 MB the map touches, and the area's own stretch in 1K pages so that only its four are write protected.
        #windows are (logical, physical, length) and protected (address, length), all whole 256K stretches; every descriptor carries used and modified, so the CPU never writes one.
        root = [(n << 24) | 0x19 for n in range(256)]
        tables = {}
        order = (KICKMMU_LOWTABLE, KICKMMU_COPYTABLE, KICKMMU_AREATABLE)
        def stretches(high):
            if high not in tables:
                if len(tables) == len(order):
                    raise Refused("the map would touch more than three 16 MB stretches, more than the MMU area holds tables for.")
                tables[high] = (order[len(tables)], [(high << 24) | (n << 18) | 0x19 for n in range(64)])
                root[high] = (area + tables[high][0]) | 0x0A
            return tables[high][1]
        stretches(0)
        for (logical, physical, length) in windows:
            for n in range(0, length, 0x40000):
                stretches((logical + n) >> 24)[((logical + n) >> 18) & 63] = (physical + n) | 0x1D
        for (addr, length) in protected:
            for n in range(0, length, 0x40000):
                stretches((addr + n) >> 24)[((addr + n) >> 18) & 63] = (addr + n) | 0x1D
        stretch = area >> 18
        pages = [(stretch << 18) | (n << 10) | 0x19 for n in range(256)]
        for n in range(KICKMMU_SIZE >> 10):
            pages[((area & 0x3FFFF) >> 10) + n] |= 4
        stretches(area >> 24)[stretch & 63] = (area + KICKMMU_PAGETABLE) | 0x0A
        data = bytearray(KICKMMU_SIZE - KICKMMU_ROOT)
        struct.pack_into(">256I", data, 0, *root)
        for (offset, table) in tables.values():
            struct.pack_into(">64I", data, offset - KICKMMU_ROOT, *table)
        struct.pack_into(">256I", data, KICKMMU_PAGETABLE - KICKMMU_ROOT, *pages)
        return bytes(data)
    def mmuarea(self, header, area, block, reset, goes, stack, windows, protected):
        #The 4K below the image: its header with the jmp on the routine, mmukick.o with its fields, the tables. Walked here before anything is armed, as the CPU will walk them.
        data = bytearray(KICKMMU_SIZE)
        routine = asmdata("mmukick.o")
        data[:len(routine)] = routine
        data[:KICKMMU_HEADERSIZE] = header[:KICKMMU_HEADERSIZE]
        struct.pack_into(">I", data, 4, area + KICKMMU_ENTRY)
        struct.pack_into(">II", data, KICKMMU_OFF_CRP, 0x80000002, area + KICKMMU_ROOT)
        struct.pack_into(">I", data, KICKMMU_OFF_TC, KICKMMU_TC)
        struct.pack_into(">IIII", data, KICKMMU_OFF_CONTINUE, goes, stack, reset, block)
        if KICKMMU_OFF_BLOCK + 4 > len(routine) or struct.unpack_from(">H", routine, KICKMMU_ENTRY - 2)[0] != 0x4E71:
            raise Refused("mmukick.o does not match the layout the host fills: rebuild the 68k side.")
        #The map both kickers' buildtables reads: each window, then each protected range onto itself.
        triples = windows + [(addr, addr, length) for (addr, length) in protected]
        if len(triples) >= KICKMMU_MAPS:
            raise Refused(f"the map has {len(triples)} ranges, more than the MMU area's {KICKMMU_MAPS - 1}.")
        for (n, triple) in enumerate(triples):
            struct.pack_into(">III", data, KICKMMU_MAP + 12 * n, *triple)
        data[KICKMMU_ROOT:] = self.mmutables(area, windows, protected)
        read = lambda addr: struct.unpack_from(">I", data, addr - area)[0]
        for (logical, physical, length) in windows:
            for probe in (logical, logical + length - 4, logical + length // 2 + 0x1234):
                if walk(read, KICKMMU_TC, area + KICKMMU_ROOT, probe) != (physical + probe - logical, True):
                    raise Refused(f"the tables built map {probe:#x} wrong; nothing was armed.")
        for probe in (0, 0x400, area, area + KICKMMU_SIZE - 4):
            if walk(read, KICKMMU_TC, area + KICKMMU_ROOT, probe) != (probe, area <= probe < area + KICKMMU_SIZE):
                raise Refused(f"the tables built map {probe:#x} wrong; nothing was armed.")
        return bytes(data)
    def buildtables(self, area):
        #mmukick.o's own builder, where the area lies: what C:softkick builds with, run here so the host's model above is held to it.
        if self.amiga.callargs(addr=area + KICKMMU_BUILD, a0=area, result="d0") != 0:
            raise Refused("the MMU area's table builder ran out of tables on the Amiga; nothing has been armed.")
    def disarm(self):
        (vector, mine) = self.armed()
        base = self.execlib.base
        self.amiga.poke32(base + self.execlib.ColdCapture, 0)
        #CoolCapture too: a diagnostic kick leaves a Debug() there, and a machine that drops into the debugger on every ordinary boot is worse than one that does not kick.
        self.amiga.poke32(base + self.execlib.CoolCapture, 0)
        #The triple as well, and NOT only when ColdCapture was set. An accepted one is written back into every ExecBase the machine builds afterwards and survives each warm reset, so a kick that has already booted leaves its resident registered even though its own vector is long gone. That is what turned a one-shot kick into a machine that ran the resident on every ROM boot until the free list came apart.
        for offset in (self.execlib.KickMemPtr, self.execlib.KickTagPtr, self.execlib.KickCheckSum):
            self.amiga.poke32(base + offset, 0)
        #Not sysvarschksum(): a checksum that cannot match is what forces the ROM to rebuild ExecBase, and with it anything still living there.
        self.execlib.invalidatesysvars()
        #Nothing of ours runs at the next reset, so where the socket has a cold-boot flag it is what turns off an MMU the running system leaves on.
        return (vector, self.coldboot(True))
