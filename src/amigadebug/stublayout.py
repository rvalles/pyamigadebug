#The one place the two stub layouts live on the host side, mirroring src/amigadebug/asm/include/stublayout.i.
#helpers/checkstublayout.py fails the asm build when the two disagree, and pins the template against the assembled artifact rather than against the other source.
#A stale size here is not cosmetic: removenmi() and unhooktraps() both hand one to FreeMem.
#MAGIC leads the data in both stubs, so a field added later appends at the end and no tool's identity check moves.
#A kickstart image is 512K and 512K aligned, in ROM or soft-kicked into RAM.
KICKMASK = 0xFFF80000
#'K', the byte --stub-debug makes the stub send the moment ColdCapture is entered.
COLDKICKMARK = 0x4B
#'H', sent at handover, once the image has checksummed and the stub is jumping into it.
COLDKICKHANDMARK = 0x48
#'R' for each failed checksum attempt, 'S' when the retries are spent, 'X' when the button, ESC or the escape character stood the stub aside, 'E' from the escape hatch handing the machine back to the host ROM.
COLDKICKRETRYMARK = 0x52
COLDKICKSUMMARK = 0x53
#'C', sent when a board was given the address the kick recorded for it.
COLDKICKCONFIGMARK = 0x43
#'U', sent just before the stub resets because nothing asked at $E80000 though the kick recorded boards.
COLDKICKRESETMARK = 0x55
#'T', sent right after K on the entry that follows that reset.
COLDKICKAGAINMARK = 0x54
COLDKICKESCMARK = 0x58
COLDKICKUNDOMARK = 0x45
#A second trail in CHIP RAM, because the kick block is the thing under suspicion: a stub that cannot be read at ColdCapture time cannot report that from inside itself. Just past the $180..$1CB the ROM's own exception handler uses.
COLDKICKTRAIL = 0x1D0
COLDKICKTRAILMAGIC = 0x434B5452
COLDKICKTRAILSIZE = 26
(COLDKICKTRAIL_STEP, COLDKICKTRAIL_BOOTS, COLDKICKTRAIL_BASE, COLDKICKTRAIL_HEAD, COLDKICKTRAIL_ATTEMPTS) = (4, 6, 8, 12, 16)
#What the last failed attempt actually read at the image base, and the first longword of the check it came to: the only thing that separates a bad image from memory that is not answering.
(COLDKICKTRAIL_IMGHEAD, COLDKICKTRAIL_IMGSUM) = (18, 22)
COLDKICKSTEP = {0: "never ran", 1: "entered", 2: "past the escape window", 3: "image summed, handing over", 4: "configured a board"}
#coldkick.S, the ColdCapture stub that hands a reset over to a kickstart image in RAM. Written verbatim then patched, so like arossad.S its offsets are checked against the artifact rather than a template.
COLDKICKMAGIC = 0x434B4943
COLDKICKSTUBSIZE = 2362
(COLDKICK_MAGIC, COLDKICK_BASE, COLDKICK_SIZE, COLDKICK_SERPER, COLDKICK_FRAMES, COLDKICK_ESCAPE, COLDKICK_PROGRESS, COLDKICK_SYSBASE, COLDKICK_CHKBASE, COLDKICK_DEBUG, COLDKICK_BOOTS) = (4, 8, 12, 16, 18, 20, 22, 24, 28, 32, 34)
#An image in fast RAM is not necessarily readable when ColdCapture runs, so a checksum failure is retried before the escape hatch is taken. COLDKICK_AUTOCFG says whether the reason is a board with no address yet, which retrying cannot reach.
(COLDKICK_RETRIES, COLDKICK_RETRYFRAMES, COLDKICK_ATTEMPTS, COLDKICK_AUTOCFG, COLDKICK_MEMLIST, COLDKICK_ADKCON, COLDKICK_CONFIGURED) = (36, 38, 40, 42, 46, 50, 52)
#Non-zero means PREPARE rather than kick: zero MaxExtMem and return to the ROM, leaving a machine with no external memory and the whole slow bank free for an image to occupy outright.
COLDKICK_PREPARE = 54
COLDKICK_CACR = 56
#The image's check, the host's choice by AttnFlags, and what it must come to after relocation and every patch: Fletcher's a and b, or the CRC-32 and zero. The kickstart's own sum, the check until 2026-10-14, misses longwords swapped or changed in cancelling pairs.
(COLDKICK_METHOD, COLDKICK_CHECK, COLDKICK_TABLES) = (60, 62, 70)
#Non-zero for an AROS image, whose SumKickData sums the triple its own way.
COLDKICK_AROSSUM = 74
#The image's whole slot, past COLDKICK_SIZE where a hunk image's BSS goes unchecked: what the resident AllocAbs's out of a MemHeader the incoming exec built over the image.
COLDKICK_SPAN = 76
#Which MMU the stub turns off before it reads outside chip: a RESET instruction leaves it on under the old system's tables.
COLDKICK_MMU = 80
#Non-zero makes the stub place a Zorro III board too, for an image whose expansion.library knows none.
COLDKICK_ZORRO3 = 82
#Non-zero across the stub's own reset; and how many it has made, the socket ROM having configured the boards before ColdCapture.
(COLDKICK_RESETTING, COLDKICK_RESETS) = (84, 86)
#The exec softkick kick --exec placed, which the stub checks after the image by the same method and enters in its stead; zero for none.
(COLDKICK_EXEC, COLDKICK_EXECSIZE, COLDKICK_EXECCHECK) = (88, 92, 96)
#The resident's verdict on boards the socket had already placed when it called ColdCapture, the low byte of that boot's count first; and how many entries took them as they stood.
(COLDKICK_ACCEPT, COLDKICK_ACCEPTS) = (104, 106)
#What was kicked, which the next kick compares with what it is asked to kick, or zero for none: kickidentity()'s value.
COLDKICK_IDENTITY = 108
KICKIDENTITYSTRETCH = 0x8000
COLDKICKACCEPTMARK = 0x41
(KICKACCEPT_DISABLED, KICKACCEPT_EARLY, KICKACCEPT_NOEXPANSION, KICKACCEPT_FOREIGN, KICKACCEPT_MISSING, KICKACCEPT_TAKEN) = (1, 2, 3, 4, 5, 6)
KICKACCEPTVERDICT = {0: "never asked", 1: "not asked for by the host", 2: "the cold start's own call, before any board had an address", 3: "no expansion.library in the socket's list", 4: "a placed board that is not a recorded Zorro II board at its recorded base and size", 5: "a recorded board the socket did not place", 6: "taken as placed"}
(KICKMMU68030, KICKMMU68040) = (1, 2)
#coldkick's and kickguard's check: asm/include/fletcher64w.i on a 68000 or 68010, crc32sliced_cpu.i over four tables on anything faster, which takes the 68020 loop wherever the CPU running it has one.
(CHECKFLETCHER, CHECKCRC32) = (0, 1)
#'P', sent when a prepare boot has zeroed MaxExtMem and is handing back. Bare ASCII where kickclaim's is $D0, the same rule that keeps stub-time markers apart from the ones sent while the OS is printing.
COLDKICKPREPMARK = 0x50
#How far the stub got, which is the only witness a boot that did not kick leaves behind.
COLDKICKPROGRESS = {0: "never ran", 1: "entered", 2: "stood aside, left button held", 3: "stood aside, escape character received", 4: "refused, the image or its exec failed its check on every attempt", 5: "handed over to the image", 6: "prepared: MaxExtMem zeroed and the ROM given the machine back", 7: "stood aside, ESC pressed"}
#The kick block: one reserved region below the image, holding everything a kick leaves behind. Reset-proof by construction, since the incoming exec is never told this memory exists, which is what lets KickMemPtr stay null and its all-or-nothing AllocAbs rule stay irrelevant.
KICKBLOCKSIZE = 0x8000
(KICKBLOCK_BOARDS, KICKBLOCK_TAGS, KICKBLOCK_RESIDENT, KICKBLOCK_STRINGS, KICKBLOCK_FREE) = (0x940, 0xAB0, 0xBB0, 0x1018, 0x1280)
#CRC-32's four sliced tables when the kick is checked by CRC; loaded modules end below them.
KICKBLOCK_TABLES = 0x7000
#coolcapture.S, which the host points CoolCapture at when a kick has to be diagnosed: ColdCapture is too early for Debug(), and the snippet pool is fast RAM the kicked exec never hears about.
(KICKBLOCK_COOL, COOLCAPTURESTUBSIZE) = (0x1008, 8)
#A copper list of nothing but an end-of-list wait: the copper fetches only from chip RAM, so a stale COP1LC pointing into a 512K image parked there would have it execute kickstart bytes as copper instructions, writing garbage to any custom register including ADKCON and COLOR00.
(KICKBLOCK_COPPER, COPPERSTOP) = (0x1010, 0xFFFFFFFE)
#KickMemPtr's chain of MemLists, one per region the incoming exec must AllocAbs away. Only memory the motherboard decodes belongs here: one failed AllocAbs and no KickTag runs at all, so an expansion board would lose the resident too. That also rules out trimming MaxLocMem/MaxExtMem for the SAME region, since trimmed memory is not in the list to be allocated from.
KICKBLOCK_MEMLIST = 0x1080
(MEMLIST_NUMENTRIES, MEMLIST_ME) = (14, 16)
MEMLISTENTRY = 24
NT_MEMORY = 10
#Where the resident records the first fault of a kicked boot, in the one region the incoming exec is never told about, so it survives the reset the fault causes and can be read on the boot after.
#The frame is kept raw because a 68000 shapes its bus and address error frames differently from a 68010, and only the host knows which CPU it is talking to.
#What loadmodule has placed in the free space, as address and size per entry, zero terminated. It is the bump allocator's only state, the listing softkick status prints, and what a fresh install clears -- one slot rather than three mechanisms.
(KICKBLOCK_MODULES, KICKMODULEENTRY) = (0x1200, 8)
KICKFAULTMAGIC = 0x464C5421
#BlizKick's module marker, which kickfault carries so loadmodule needs no special case for it.
BKMODULEID = 0x707A4E75
#Above expansion.library's 110, so the recorder's vectors are in before anything else the kick installs.
KICKFAULTPRI = 118
#'F', sent when the recorder has hooked its vectors.
KICKFAULTMARK = 0x46
#'G', sent when a guru was still pending from the boot before.
KICKFAULTGURUMARK = 0x47
#'a' plus the entry index, sent the moment a fault is caught, because a machine that then gurus stops answering and its record cannot be read. Lower case so entries 6 and 7 do not collide with the 'F' and 'G' marks.
KICKFAULTCAUGHTBASE = 0x61
#exec's alert path marks address 0 with 'HELP' while it runs, and the next boot's cold start copies the alert number from $100 into LastAlert and carries on. The marker is the carrier between two boots, not the flag that decides whether a guru is displayed -- that is LastAlert.
KICKFAULTHELP = 0x48454C50
KICKFAULTGURUCOLOUR = 0xF00
(KICKFAULT_FLAGS, KICKFAULT_HELP, KICKFAULT_ALERTDATA, KICKFAULT_GURUTASK) = (144, 146, 150, 154)
#Bit 0 is the host's switch and is set by default; bit 1 is the module's answer, because a bank 1 that was never filled is otherwise indistinguishable from one whose LastAlert genuinely read zero.
(KICKFAULT_FLAGBIT_CLEAR, KICKFAULT_FLAGBIT_TOOK) = (0, 1)
#settrap.S's vetted group, 2-7, 10, 11, 14, 15 and 24; 8 is Supervisor()'s own door and 9 is the debugger's -- see kickfault.S.
KICKFAULTVECTORS_HOOKED = 11
#The task the fault happened in, and enough of its TCB to identify it against the two the host already knows.
(KICKFAULT_TASK, KICKFAULT_TASKTYPE, KICKFAULT_TASKPRI, KICKFAULT_TASKNAME) = (158, 162, 163, 164)
(KICKFAULT_SPLOWER, KICKFAULT_SPUPPER) = (168, 172)
#The SYSTEM stack, which is what the SSP belongs to on a supervisor-mode fault.
(KICKFAULT_SYSSTKUPPER, KICKFAULT_SYSSTKLOWER) = (176, 180)
#LastAlert, ExecBase+514: the alert number and the task, and the flag alert.hook tests before drawing a guru.
KICKFAULT_LASTALERT = 184
KICKFAULTSIZE = 192
(KICKFAULT_MAGIC, KICKFAULT_COUNT, KICKFAULT_VECTOR, KICKFAULT_SSP, KICKFAULT_FRAME, KICKFAULT_REGS, KICKFAULT_ORIG, KICKFAULT_SYSBASE) = (0, 4, 6, 8, 12, 36, 96, 140)
KICKFAULT_FRAMESIZE = 24
KICKFAULTVECTORS = {2: "bus error", 3: "address error", 4: "illegal instruction", 5: "divide by zero", 6: "CHK", 7: "TRAPV", 8: "privilege violation", 9: "trace", 10: "line A", 11: "line F", 13: "coprocessor protocol violation", 14: "format error", 15: "uninitialised interrupt", 24: "spurious interrupt"}
#The recorded autoconfig memory, which the incoming exec cannot rediscover because autoconfig answers once per power-on.
KICKBOARDMAGIC = 0x424F4152
#36 rather than 32 since the identity went in.
KICKBOARDENTRY = 36
#The entries that fit before KICKBLOCK_TAGS. Both kickers refuse a machine with more, and layoutcheck recomputes it, so a stub that grows cannot shrink the table unnoticed.
KICKBOARDROOM = 10
(KICKBOARD_BASE, KICKBOARD_SIZE, KICKBOARD_ATTRIBUTES, KICKBOARD_PRI) = (0, 4, 8, 10)
#er_Manufacturer and er_Product together identify a board, where size alone cannot tell two equal ones apart. Zero in both means no ConfigDev claimed the region, and the stub then refuses to give it an address.
(KICKBOARD_MANUFACTURER, KICKBOARD_PRODUCT, KICKBOARD_NAME) = (12, 14, 16)
(KICKBOARD_COUNT, KICKBOARD_FIRST) = (4, 6)
#exec builds the MemHeader at the base it is given, so a node reporting mh_Lower is that many bytes further on.
MEMHEADERSIZE = 32
(MEMHEADER_LOWER, MEMHEADER_UPPER) = (20, 24)
#SysBase->MemList, confirmed on the rig: its head walks the board header, the chip header and the tail sentinel.
EXECMEMLIST = 322
#kickresident.S, the RTF_COLDSTART module the incoming exec reaches through KickTagPtr. Priority 109 puts it immediately below expansion.library, which is 110 in both 1.3 and 2.04 and is what would normally have added that memory.
KICKRESIDENTMAGIC = 0x4B524553
KICKRESIDENTSTUBSIZE = 1008
KICKMMU_SIZE = 0x1000
KICKMMU_HEADERSIZE = 16
KICKMMU_OFF_CRP = 16
KICKMMU_OFF_TC = 24
KICKMMU_OFF_CONTINUE = 28
KICKMMU_OFF_SP = 32
KICKMMU_OFF_RESET = 36
KICKMMU_OFF_BLOCK = 40
KICKMMU_ENTRY = 54
KICKMMU_BUILD = 48
KICKMMU_MAP = 0x300
KICKMMU_MAPS = 16
KICKMMU_ROOT = 0x400
KICKMMU_LOWTABLE = 0x800
KICKMMU_COPYTABLE = 0x900
KICKMMU_AREATABLE = 0xA00
KICKMMU_PAGETABLE = 0xC00
SOCKETSNAP_SIZE = 0x420
MMUTEST_SIZE = 0x1600
KICKMMU_TC = 0x82A08680
KICKRESIDENTPRI = 109
#The RTF_SINGLETASK RomTag both kickers write into the image, between expansion.library's 110 and exec.library's 105.
KICKRESIDENTEARLYPRI = 109
#A 1.x target's instead: its expansion.library calls each board's DiagPoint at 110, and one that sizes RAM no MemHeader covers writes over what the kick holds there.
KICKRESIDENTPRI1X = 111
(KICKRESIDENT_MAGIC, KICKRESIDENT_FLAGS, KICKRESIDENT_PROGRESS, KICKRESIDENT_ROMTAG, KICKRESIDENT_MATCHTAG, KICKRESIDENT_ENDSKIP, KICKRESIDENT_NAME, KICKRESIDENT_IDSTRING, KICKRESIDENT_INIT, KICKRESIDENT_ENTRY) = (0, 4, 6, 8, 10, 14, 22, 26, 30, 42)
#The RTF_SINGLETASK entry a RomTag in the image names, and the check coldkick calls when the socket has placed the boards itself: each a jmp d16(pc) at a fixed offset.
(KICKRESIDENT_EARLY, KICKRESIDENT_ACCEPT) = (34, 38)
KICKRESIDENTNOADDMEM = 0
KICKRESIDENTONESHOT = 1
KICKRESIDENTDEBUG = 2
KICKRESIDENTKEEPSERPER = 3
KICKRESIDENTFREEMEMFLUSH = 4
KICKRESIDENTACCEPT = 5
KICKRESIDENTINHEADER = 6
#'M' on entry, which proves the KickTag hook ran at all -- and with it that KickMemPtr's AllocAbs succeeded, since one failure means no KickTag runs. 'A' re-armed, 'N' stood aside because this boot is not the kicked image.
#The letters with the high bit set, since unlike the stub's these arrive while the OS is booting and printing, and a plain 'A' or 'M' is indistinguishable from the debugger's own register banner.
(KICKRESIDENTMARK, KICKRESIDENTARMMARK, KICKRESIDENTASIDEMARK, KICKRESIDENTEARLYMARK) = (0xCD, 0xC1, 0xCE, 0xC5)
KICKRESIDENTPROGRESS = {0: "never ran", 1: "entered", 2: "stood aside, this boot is not the kicked image", 3: "no board table in the block", 4: "the target exec has no AddMemList", 5: "memory re-added, one-shot so the tag is gone", 6: "memory re-added and ColdCapture re-armed"}
#kickgary.S, which clears the A3000/A4000 cold-boot flag an A500/A600 image's Gayle probe sets. At a fixed place in the block, its strings straight after it.
KICKBLOCK_GARY = 0xFA0
KICKGARYSTUBSIZE = 64
(KICKGARY_ROMTAG, KICKGARY_MATCHTAG, KICKGARY_ENDSKIP, KICKGARY_NAME, KICKGARY_IDSTRING, KICKGARY_INIT, KICKGARY_ENTRY) = (0, 2, 6, 14, 18, 22, 26)
KICKGARYPRI = 9
#kickclaim.S, which AllocAbs's the module bodies KickMemPtr cannot name. A body outside chip is in no MemHeader when exec walks KickMemPtr, so one named there would fail and discard every KickTag; claiming it afterwards is what makes a body in fast possible.
#Priority 108 puts it below the memory resident's 109, so the board is in the list whichever of the two added it, and above every module it protects, since exec reads a module's rt_Init only when it runs it.
#Against the ROM a second RomTag at 104 tries again what 108 found missing: every 2.0+ ROM runs diag init at 105, where a board's own code may list its RAM, as the Blizzard 1230-IV's does.
KICKCLAIMMAGIC = 0x4B434C4D
KICKCLAIMSTUBSIZE = 996
(KICKCLAIMPRI, KICKCLAIMLATEPRI) = (108, 104)
(KICKCLAIM_MAGIC, KICKCLAIM_FLAGS, KICKCLAIM_PROGRESS, KICKCLAIM_COUNT, KICKCLAIM_SERPER, KICKCLAIM_TABLE) = (0, 4, 6, 8, 10, 18)
#Words with a bit an entry: a body not to check, as --nocheck asked; one that did not check out this boot; one missing at the first pass this boot and left to the second.
(KICKCLAIM_UNCHECKED, KICKCLAIM_BAD, KICKCLAIM_LEFT) = (12, 14, 16)
(KICKCLAIMENTRIES, KICKCLAIMENTRY) = (15, 20)
#The body, its size, its tag copy, and fletcher64w.i's a and b over it as registered.
(KICKCLAIM_ENTRY_BASE, KICKCLAIM_ENTRY_SIZE, KICKCLAIM_ENTRY_TAG, KICKCLAIM_ENTRY_CHECK0, KICKCLAIM_ENTRY_CHECK1) = (0, 4, 8, 12, 16)
(KICKCLAIM_ROMTAG, KICKCLAIM_MATCHTAG, KICKCLAIM_ENDSKIP, KICKCLAIM_NAME, KICKCLAIM_IDSTRING, KICKCLAIM_INIT, KICKCLAIM_ENTRY) = (318, 320, 324, 332, 336, 340, 378)
#The second pass's RomTag, whose fields sit at exec's rt_ offsets from it, and the jmp d16(pc) its rt_Init names.
(KICKCLAIM_LATETAG, KICKCLAIM_LATE) = (348, 374)
#A jmp d16(pc) to the RTF_SINGLETASK claim, which the resident's early entry calls once it has listed the boards.
KICKCLAIM_EARLY = 344
#The progress word's top bits: the early pass claimed this boot, and the RTF_COLDSTART entry then stood aside, leaving the early pass's code below them.
(KICKCLAIMEARLYBIT, KICKCLAIMASIDEBIT) = (15, 14)
#Bit 13: the second pass ran for a body left to it, which the flags word's bit 1 allows against the ROM alone.
(KICKCLAIMLATEBIT, KICKCLAIMLATEFLAG) = (13, 1)
KICKCLAIMDEBUG = 0
(KICKCLAIMMARK, KICKCLAIMFAILMARK) = (0xD0, 0xD2)
KICKCLAIMPROGRESS = {0: "never ran", 1: "entered", 2: "the target exec has no AllocAbs", 3: "every body claimed", 4: "a body was already owned, and its module was neutered", 5: "a body was missing at priority 108, and the pass at 104 that tries it again has not run", 6: "a body did not check out after the reset, and its module was neutered"}
#kickguard.S, the ColdCapture guard for modules registered against the ROM in the socket: an escape window, and a check of each body it was given. Either one clears the Kick triple before exec reads it, breaks ExecBase and resets, so the next boot is a cold one; its resident re-arms ColdCapture, which exec clears before calling it.
KICKGUARDMAGIC = 0x4B475244
KICKGUARDSTUBSIZE = 1586
KICKGUARDPRI = 127
(KICKGUARD_MAGIC, KICKGUARD_FLAGS, KICKGUARD_PROGRESS, KICKGUARD_COUNT, KICKGUARD_SERPER, KICKGUARD_FRAMES, KICKGUARD_ESCAPE, KICKGUARD_BOOTS, KICKGUARD_FAILED, KICKGUARD_FOUND, KICKGUARD_METHOD, KICKGUARD_TABLES, KICKGUARD_TABLE) = (0, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 26, 30)
(KICKGUARDENTRIES, KICKGUARDENTRY) = (15, 16)
(KICKGUARD_ENTRY_BASE, KICKGUARD_ENTRY_SIZE, KICKGUARD_ENTRY_CHECK) = (0, 4, 8)
(KICKGUARD_ROMTAG, KICKGUARD_MATCHTAG, KICKGUARD_ENDSKIP, KICKGUARD_NAME, KICKGUARD_IDSTRING, KICKGUARD_INIT, KICKGUARD_ENTRY, KICKGUARD_CAPTURE) = (270, 272, 276, 284, 288, 292, 296, 344)
KICKGUARDDEBUG = 0
#'Q' entered, 'V' every check matched, 'Z' escaped, 'D' a check did not match: bare, being sent at ColdCapture as the kick stub's are. The resident's 'U' carries the high bit, being sent while the OS boots.
(KICKGUARDMARK, KICKGUARDPASSMARK, KICKGUARDESCMARK, KICKGUARDCHECKMARK, KICKGUARDARMMARK) = (0x51, 0x56, 0x5A, 0x44, 0xD5)
KICKGUARDPROGRESS = {0: "never ran", 1: "entered", 2: "every check matched", 3: "the left button dropped every module", 4: "the escape character dropped every module", 5: "a body's check did not match, so every module was dropped", 6: "every check matched, and the boot rejoined past 1.x's MaxLocMem gate, keeping its chip", 7: "ESC dropped every module"}
NMIMAGIC = 0x4E4D4921
NMISTUBSIZE = 58
(NMI_COUNTOP, NMI_PUSH, NMI_ENTRYOP, NMI_MAGIC, NMI_ORIG, NMI_COUNT, NMI_STACK, NMI_STACKSIZE) = (20, 28, 34, 38, 42, 46, 50, 54)
NMITEMPLATE = bytes.fromhex("08170000671408170001670e08170002670852b9deadbeef4e732f3c0000001f4ef9deadbeef4e4d4921" + "00" * 16)
#nmiprobe.o appended on a 68020 or later: the jmp targets NMI_PROBE, which counts a dropped edge in NMI_GONE and passes a held NMI to NMI_NEXT.
(NMI_PROBE, NMI_GONE, NMI_NEXT) = (58, 136, 140)
NMIPROBESIZE = 144
#nmiarm.o appended behind the probe's room where ROM-Wack zeroes VBR: the chain passes NMI_ARM, and the level-3 vector at 0 holds NMI_RESTORE while armed.
(NMI_ARM, NMI_RESTORE, NMI_REALENTRY, NMI_HELD, NMI_SNAP) = (144, 204, 276, 280, 284)
NMIARMSIZE = 532
#runexit.o, a run's exit: one copy per run in a block of RUNEXITBLOCK bytes, its hook entry, workspace and arm flag patched at launch, its record's address what the proxy's greeting names the run by.
(RUNEXIT_ARM, RUNEXIT_HOOK, RUNEXIT_WORK, RUNEXIT_RECORD) = (2, 4, 8, 16)
(RUNEXITSIZE, RUNEXITBLOCK) = (272, 520)
#From an NMI entry the interrupted task's own stack cannot be borrowed, so every call runs on this one.
#1.3's dos veneer frames each call at sp-1500: Lock and UnLock were MEASURED writing 1552 bytes below the top under 34.5.
CALLSTACKSIZE = 4096
TRAPMAGIC = 0x54524150
TRAPSTUBSIZE = 20
(TRAP_MAGIC, TRAP_ORIG) = (12, 16)
#setrbf's resident block. The offsets are into the data area the Interrupt's is_Data points at, so a reader reaches everything from the vector alone.
RBFMAGIC = 0x52424621
(RBF_MAGIC, RBF_TASK, RBF_MASK, RBF_ORIG, RBF_BLOCK, RBF_SIZE, RBF_ENTRY, RBF_ENTRYDATA, RBF_VBR) = (0, 4, 8, 12, 16, 20, 24, 28, 32)
RBFDATASIZE = 36
#exec's IntVects[INTB_RBF], 84 + 11*12: where every RBF tool starts from.
RBF_IVECT = 216
#arossad.S, for AROS's own debugger. Nothing in it is patched at install, so there is no template to pin: the host writes the assembled bytes verbatim and these are read offsets only.
AROSMAGIC = 0x41534144
AROSSTUBSIZE = 334
(AROS_NMI, AROS_TRAP, AROS_TRACE, AROS_PROMOTE, AROS_MAGIC, AROS_FRAME, AROS_CAUSE, AROS_USP, AROS_COUNT, AROS_BOUNCE, AROS_ORIGNMI, AROS_ORIGTRAP, AROS_ORIGTRACE, AROS_STACK, AROS_STACKSIZE, AROS_RETURN) = (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 90)
#After the code, so an older build's offsets above stay readable: VBR held by an entry, the value the host gives back at its hand-back, and the tag a build without them lacks.
AROSVBRTAG = 0x41564252
(AROS_GONE, AROS_HELDVBR, AROS_GIVEVBR, AROS_VBRTAG) = (318, 322, 326, 330)
#Within the frame the stub builds: d0-d7 then a0-a6 ascending, and SR and PC where every frame format puts them.
(AROSFRAME_REGS, AROSFRAME_SR, AROSFRAME_PC) = (0, 60, 62)
