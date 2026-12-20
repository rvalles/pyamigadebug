;The one place the two stub layouts live, so the tools that BUILD a stub and the tools that READ one cannot drift apart.
;src/amigadebug/stublayout.py mirrors this for the host side, and helpers/checkstublayout.py fails the build when the two disagree.
;A stale size here is not cosmetic: unsetnmi.S and the host's traps unhook both hand one to FreeMem.
;setnmi.S and settrap.S still lay their templates out with labels, and assert against these rather than take them on trust.
;MAGIC leads the data in both, so a field added later appends at the end and no tool's identity check moves.
NMI_MAGIC equ $4E4D4921 ;NMI!
NMI_STUBSIZE equ 58
NMI_OFF_COUNTOP equ 20 ;the bounce counter's absolute operand, patched at install
NMI_OFF_PUSH equ 28 ;the long pushed for the entry: the vector number ROM-Wack's reads, patched to SAD's own mark in front of SAD's
NMI_OFF_ENTRY equ 34 ;the jmp's target, patched at install
NMI_OFF_MAGIC equ 38
NMI_OFF_ORIG equ 42
NMI_OFF_COUNT equ 46
NMI_OFF_STACK equ 50
NMI_OFF_STACKSIZE equ 54
;snippet/nmiprobe.S appended on a 68020 or later, which takes level-7 edges nobody sent; the jmp then targets NMI_OFF_PROBE, which goes on to NMI_OFF_NEXT.
NMI_OFF_PROBE equ 58
NMI_OFF_GONE equ 136 ;the edges it dropped
NMI_OFF_NEXT equ 140
NMI_PROBESIZE equ 144
;snippet/nmiarm.S appended behind the probe's room, used or not, where ROM-Wack zeroes VBR (a 68010+ below exec 47); the chain then passes NMI_OFF_ARM, which goes on to NMI_OFF_REALENTRY.
NMI_OFF_ARM equ 144
NMI_OFF_RESTORE equ 204 ;what the level-3 vector at 0 holds while armed
NMI_OFF_REALENTRY equ 276
NMI_OFF_HELD equ 280
NMI_OFF_SNAP equ 284 ;vectors 2 to 63 at 0, past the copied image
NMI_ARMSIZE equ 532
;snippet/runexit.S, a run's exit: one copy per run, with vbrhold's snapshot past it in the block.
RUNEXIT_OFF_ARM equ 2 ;non-zero where the receive interrupt is to be armed on the way out
RUNEXIT_OFF_HOOK equ 4 ;callproxy.o's hook entry, patched at launch
RUNEXIT_OFF_WORK equ 8 ;the proxy's workspace, likewise
RUNEXIT_OFF_RECORD equ 16 ;the run's record: the return code
RUNEXIT_SIZE equ 272
RUNEXIT_BLOCK equ 520 ;with the 62 vectors vbrhold.i keeps
CALLSTACKSIZE equ 4096 ;1.3's dos veneer frames each call at sp-1500, MEASURED 1552 bytes deep
TRAP_MAGIC equ $54524150 ;TRAP
TRAP_STUBSIZE equ 20
TRAP_OFF_CAUSE equ 2 ;the pushed vector number, since a plain 68000 puts none in its frame
TRAP_OFF_ENTRY equ 8
TRAP_OFF_MAGIC equ 12
TRAP_OFF_ORIG equ 16
;setrbf's resident block, which is not a stub but is read by checkrbf and unsetrbf the same way, so it belongs to the same contract.
;These offsets are into the DATA AREA, which is what the Interrupt's is_Data points at, so a reader reaches everything from the vector alone without knowing where the block starts.
;MAGIC leads it, as in the two stubs above, so a field added later appends at the end and no identity check moves.
RBF_MAGIC equ $52424621 ;RBF!
RBF_OFF_MAGIC equ 0
RBF_OFF_TASK equ 4 ;the daemon to signal, and the one unsetrbf removes
RBF_OFF_MASK equ 8
RBF_OFF_ORIG equ 12 ;the Interrupt SetIntVector replaced, so unsetrbf can put it back
RBF_OFF_BLOCK equ 16 ;the AllocMem'd base, recorded because the data area sits inside it
RBF_OFF_SIZE equ 20
RBF_OFF_ENTRY equ 24 ;what the daemon calls on the magic byte, as it would Debug(): 0 for Debug() itself
RBF_OFF_ENTRYDATA equ 28 ;handed to that entry in a1
RBF_OFF_VBR equ 32 ;VBR as the daemon found it, held across its Debug() and put back after; 0 otherwise
RBF_DATASIZE equ 36
RBF_IVECT equ 216 ;exec's IntVects[INTB_RBF], 84 + 11*12. Not part of our block, but the one place every RBF tool starts from.
KICKMASK equ $FFF80000 ;kickstart images are 512K and 512K-aligned, in ROM or soft-kicked into RAM
;coldkick.S, the ColdCapture stub that hands a reset over to a kickstart image in RAM. Written verbatim then patched, so like arossad.S its offsets are checked against the artifact rather than a template.
;The data leads it, behind one jmp d16(pc), so editing the code cannot move a field the host patches.
COLDKICK_MAGIC equ $434B4943 ;CKIC
COLDKICK_STUBSIZE equ 2362 ;KICKBLOCK_BOARDS follows it, so growing it past that means moving the board table
COLDKICK_OFF_MAGIC equ 4
COLDKICK_OFF_BASE equ 8 ;where the relocated image was uploaded
COLDKICK_OFF_SIZE equ 12
COLDKICK_OFF_SERPER equ 16 ;set before the escape window, since the ROM's value cannot be relied on
COLDKICK_OFF_FRAMES equ 18 ;counts, two a frame, the escape window stays open, and never zero
COLDKICK_OFF_ESCAPE equ 20 ;the one character that means stand aside, in the low byte of the word
COLDKICK_OFF_PROGRESS equ 22 ;how far the stub got, left behind so a boot that did not kick can say why
COLDKICK_OFF_SYSBASE equ 24 ;the ExecBase the handover actually found at $4, which is not knowable from the host
COLDKICK_OFF_CHKBASE equ 28 ;and the ChkBase it found there, to settle whether the ROM had already filled it in
COLDKICK_OFF_DEBUG equ 32 ;non-zero makes the stub send COLDKICK_MARK out of SERDAT, to prove it ran at all
COLDKICK_MARK equ $4b ;'K', sent on entry: the ROM really did call ColdCapture
COLDKICK_HANDMARK equ $48 ;'H', sent at handover: the image checksummed and we are jumping into it
COLDKICK_RETRYMARK equ $52 ;'R', one per failed checksum attempt, so counting them measures how late the memory woke
COLDKICK_SUMMARK equ $53 ;'S', sent when the image did not checksum and the retries are spent
COLDKICK_ESCMARK equ $58 ;'X', sent when the button, ESC or the escape character stood us aside
COLDKICK_UNDOMARK equ $45 ;'E', sent from the escape hatch itself: the kick is torn down and the host ROM gets the machine
COLDKICK_OFF_BOOTS equ 34 ;entries counted, so a breadcrumb says WHICH boot wrote it
;An image in fast RAM is not necessarily readable when ColdCapture runs, so a checksum failure is retried before the escape hatch is taken. On this rig the cause turned out not to be a slow board but an UNCONFIGURED one, which no amount of retrying reaches -- see COLDKICK_OFF_AUTOCFG -- but a board that is merely slow is the ordinary case the retries exist for.
COLDKICK_OFF_RETRIES equ 36 ;extra attempts allowed, zero for an image the host put in chip or slow RAM
COLDKICK_OFF_RETRYFRAMES equ 38 ;counts between attempts, and never zero: the counter is decrement-then-test
COLDKICK_OFF_ATTEMPTS equ 40 ;how many it actually took, which is the measurement
COLDKICK_OFF_AUTOCFG equ 42 ;the first longword of the autoconfig space, which says whether a board is sitting there waiting to be given an address
COLDKICK_OFF_MEMLIST equ 46 ;what to plant in KickMemPtr, or zero for none: the host decides, since only it knows whether anything needs AllocAbs protection
;ADKCON bit 11 is UARTBRK, and it is the ONLY thing in Paula's serial surface that can silence a transmit: SERDAT has no enable of its own, SERPER only sets the rate, and the handshake lines live on CIA-B which cannot touch TXD. While UARTBRK is set Paula holds TXD low and every SERDAT write vanishes, which is exactly what twelve silent passes looked like. Recorded as found and then forced clear.
COLDKICK_OFF_ADKCON equ 50
COLDKICK_OFF_CONFIGURED equ 52 ;boards this boot gave an address to, so a kick that needed none is told apart from one that could not
;Non-zero means PREPARE rather than kick: zero MaxExtMem in the ExecBase and go back into the ROM's own cold start, so the machine comes up with no external memory and the whole slow bank is free for an image to occupy outright. Appended at the end, so no identity check above it moves.
COLDKICK_OFF_PREPARE equ 54
COLDKICK_OFF_CACR equ 56 ;what the handover writes to CACR: $0808 on a 68020 or 68030, zero to leave it alone
COLDKICK_OFF_METHOD equ 60 ;the image's check, CHECK_FLETCHER or CHECK_CRC32
COLDKICK_OFF_CHECK equ 62 ;two longwords the check must come to: Fletcher's a and b, or the CRC-32 and zero
COLDKICK_OFF_TABLES equ 70 ;CRC-32's four sliced tables, at KICKBLOCK_TABLES in the block
COLDKICK_OFF_AROSSUM equ 74 ;non-zero for an AROS image, whose SumKickData sums the triple its own way
COLDKICK_OFF_SPAN equ 76 ;the image's whole slot, past COLDKICK_OFF_SIZE where a hunk image's BSS goes unchecked: what the resident AllocAbs's
COLDKICK_OFF_MMU equ 80 ;which MMU the stub turns off before it reads outside chip, or zero for a CPU with none
COLDKICK_OFF_ZORRO3 equ 82 ;low byte non-zero: the stub places a Zorro III board too, for an image whose expansion.library knows none; high byte: how many of them it looks for at $FF000000, where an A3000's or A4000's ask
COLDKICK_OFF_RESETTING equ 84 ;non-zero across the stub's own reset, so the entry after it does not reset again
COLDKICK_OFF_RESETS equ 86 ;resets the stub has made so that the boards ask at $E80000 again, the socket ROM having configured them before ColdCapture
COLDKICK_OFF_EXEC equ 88 ;the exec softkick kick --exec placed, which the stub checks after the image and enters in its stead, or zero
COLDKICK_OFF_EXECSIZE equ 92
COLDKICK_OFF_EXECCHECK equ 96 ;the two longwords its check must come to, by the image's method
COLDKICK_OFF_ACCEPT equ 104 ;the resident's last verdict on boards the socket had already placed: the low byte of that boot's count, then a KICKACCEPT code
COLDKICK_OFF_ACCEPTS equ 106 ;entries that took the boards as the socket placed them, where they used to reset
COLDKICK_OFF_IDENTITY equ 108 ;what was kicked, which the next kick compares with what it is asked to kick, or zero for none
KICKIDENTITY_STRETCH equ $8000 ;the identity takes its image a stretch at a time, so C:softkick can stream it through this much before a slot is reserved
KICKMMU_68030 equ 1 ;pmove to TC, TT0 and TT1
KICKMMU_68040 equ 2 ;cpusha, then movec to CACR, TC and the four TT registers, a 68060's too
;The check coldkick makes of an image and kickguard of a body, the host's choice by AttnFlags: fletcher64w.i on a 68000 or 68010, crc32sliced_cpu.i on anything faster, which takes the 68020 loop wherever the CPU running it has one.
CHECK_FLETCHER equ 0
CHECK_CRC32 equ 1
;A second trail, in CHIP RAM this time, because the kick block is the thing under suspicion: a stub that cannot be read at ColdCapture time cannot report that from inside itself. $1D0 is just past the $180..$1CB the ROM's own exception handler writes, and that area is measured to survive a boot untouched.
COLDKICK_TRAIL equ $1d0
COLDKICK_TRAILMAGIC equ $434B5452 ;CKTR
COLDKICK_TRAIL_STEP equ 4 ;how far the stub got, from chip RAM rather than from the block
COLDKICK_TRAIL_BOOTS equ 6
COLDKICK_TRAIL_BASE equ 8 ;where the stub computes itself to be, which catches an entry at the wrong offset
COLDKICK_TRAIL_HEAD equ 12 ;the first longword of the block AS THE STUB READS IT
COLDKICK_TRAIL_ATTEMPTS equ 16
;What the last failed attempt actually saw, which is the difference between "the image is wrong" and "the memory holding it is not answering". Measured safe: $180..$1EF survives a boot of the host ROM untouched.
COLDKICK_TRAIL_IMGHEAD equ 18 ;the image's first longword, $11144EF9 when the board is answering
COLDKICK_TRAIL_IMGSUM equ 22 ;and the first longword of the check it came to, so a near miss is distinguishable from noise
COLDKICK_TRAILSIZE equ 26
COLDKICK_STEP_ENTERED equ 1
COLDKICK_STEP_WINDOW equ 2
COLDKICK_STEP_SUMMED equ 3
COLDKICK_STEP_CONFIGURED equ 4
COLDKICK_ENTERED equ 1
COLDKICK_BUTTON equ 2
COLDKICK_CHARACTER equ 3
COLDKICK_BADSUM equ 4
COLDKICK_HANDOVER equ 5
COLDKICK_PREPARED equ 6 ;zeroed MaxExtMem and went back into the ROM, so this boot kicks nothing
COLDKICK_KEY equ 7 ;stood aside for ESC pressed during the window
COLDKICK_CONFIGMARK equ $43 ;'C', sent when a board was given the address the kick recorded for it
COLDKICK_WINDOWMARK equ $57 ;'W', sent once the escape window has closed with nobody standing us aside
COLDKICK_BOARDMARK equ $42 ;'B', sent once configboards has returned, so a fault inside it shows as its absence
COLDKICK_RESETMARK equ $55 ;'U', sent just before the stub resets because nothing asked at $E80000 though the kick recorded boards
COLDKICK_AGAINMARK equ $54 ;'T', sent right after K on the entry that follows that reset
;The two above exist because the trail cannot be read after the fact: COLDKICK_TRAIL sits at $1d0, inside the exception vector table, and a host boot writes a default handler over it. Between the entry mark and the first checksum there was nothing on the wire at all, which is precisely the stretch a kick was dying in on 2026-09-18, so the steps the trail records are now also spoken.
COLDKICK_PREPMARK equ $50 ;'P', sent when a prepare boot has zeroed MaxExtMem and is handing back to the ROM
COLDKICK_ACCEPTMARK equ $41 ;'A', sent instead of U when the boards the socket placed are taken as they stand
;The resident's verdicts, as COLDKICK_OFF_ACCEPT keeps them.
KICKACCEPT_DISABLED equ 1 ;the host did not ask for it
KICKACCEPT_EARLY equ 2 ;the cold start's own ColdCapture, where a board answering placed is not the socket's doing
KICKACCEPT_NOEXPANSION equ 3 ;no expansion.library in the socket's library list
KICKACCEPT_FOREIGN equ 4 ;a ConfigDev that is not Zorro II, is shut up, or is not a recorded board at its recorded base and size
KICKACCEPT_MISSING equ 5 ;a recorded board with no ConfigDev
KICKACCEPT_TAKEN equ 6
;The kick block, one reserved region carved out immediately below the image. Everything a kick leaves behind lives here, and is reset-proof by construction: the incoming exec is never told this memory exists, since the resident re-adds the board truncated below it, so nothing can allocate over it and no AllocAbs has to succeed for it. That is what lets KickMemPtr stay null, whose all-or-nothing rule the NDK spells out beside the field: if ANY of its AllocAbs fail, no KickTag runs at all.
KICKBLOCK_SIZE equ $8000
KICKBLOCK_BOARDS equ $940 ;the autoconfig memory recorded at kick time, which the incoming exec cannot rediscover
KICKBLOCK_TAGS equ $AB0 ;KickTagPtr's array of Resident pointers, null terminated
KICKBLOCK_RESIDENT equ $BB0
KICKBLOCK_STRINGS equ $1018 ;rt_Name and rt_IdString, written by the host so the artifact carries no text
;coolcapture.S, which the host points CoolCapture at when a kick has to be diagnosed. It lives in the block rather than in the snippet pool because the snippet pool is fast RAM the kicked exec never hears about, and because CoolCapture has to survive the reset that is being investigated.
KICKBLOCK_COOL equ $1008
COOLCAPTURE_STUBSIZE equ 8
;A copper list that is nothing but an end-of-list wait. The copper fetches only from CHIP RAM, so a stale COP1LC pointing into a 512K image parked there makes it execute kickstart bytes as copper instructions the moment anything enables COPEN -- and a copper can write any custom register, ADKCON and COLOR00 included. Two longwords of $FFFFFFFE make that window inert.
KICKBLOCK_COPPER equ $1010
COPPERSTOP equ $fffffffe
;KickMemPtr's chain of MemLists, one per region that has to be taken out of the incoming exec's free memory. Only regions the motherboard decodes belong here: exec AllocAbs's every one of them before any KickTag runs, and ONE failure means no KickTag runs at all, so naming an expansion board would lose everything. That also rules out trimming MaxLocMem/MaxExtMem for the SAME region -- trimmed memory is not in the list to be allocated from, so the two protections cannot both cover one range.
KICKBLOCK_MEMLIST equ $1080
MEMLIST_NUMENTRIES equ 14
MEMLIST_ME equ 16
MEMLIST_ENTRY equ 24 ;a MemList carrying exactly one MemEntry, which is what we build
NT_MEMORY equ 10
;Where the resident records the first fault of a kicked boot. It sits in the block because that is the one region the incoming exec is never told about, so the record survives the reset the fault causes and is still there to read on the boot after. The frame is kept RAW: a 68000 shapes its bus and address error frames differently from a 68010, and the host knows which CPU it is talking to.
KICKFAULT_MAGIC equ $464C5421 ;FLT!
BKMODULE_ID equ $707A4E75 ;moveq #'z',d0 / rts, which is BlizKick's module marker and is also valid code
KICKFAULT_PRI equ 118 ;above expansion.library's 110 on all three kickstarts, and below 1.3's exec at 120: first of everything the kick installs, and well above alert.hook at 5 or -55
KICKFAULT_MARK equ $46 ;'F', sent when the recorder has hooked its vectors
KICKFAULT_GURUMARK equ $47 ;'G', sent when a guru was still pending from the boot before
;'a' plus the entry index, sent the moment a fault is caught. A crash that gurus leaves the record unreadable until somebody resets the machine by hand, so which vector it was has to reach the wire before that.
;LOWER CASE ON PURPOSE: based at '@' the sixth and seventh entries would send 'F' and 'G', which are already this module's install and guru marks.
KICKFAULT_CAUGHTBASE equ $61
;exec's alert path marks address 0 with 'HELP' while it runs, and the NEXT boot's cold start copies the alert number from $100 into LastAlert and carries on. The marker is the carrier between two boots, NOT a flag anything tests to decide whether to display -- that is LastAlert.
KICKFAULT_HELP equ $48454C50
KICKFAULT_GURUCOLOUR equ $f00 ;red, so a cleared guru is still impossible to miss on the screen
KICKFAULT_OFF_FLAGS equ 144
;Bit 0 is the host's switch and is set by default; bit 1 is the module's answer. Without the second bit a bank 1 that was never filled is indistinguishable from one whose LastAlert genuinely read zero, and on 1.3 every field it holds can legitimately be zero.
KICKFAULT_FLAGBIT_CLEAR equ 0
KICKFAULT_FLAGBIT_TOOK equ 1
KICKFAULT_OFF_HELP equ 146 ;what address 0 held, kept as evidence the alert path ran and never as the gate
KICKFAULT_OFF_ALERTDATA equ 150 ;ExecBase+74, recorded raw rather than interpreted
KICKFAULT_OFF_GURUTASK equ 154 ;ThisTask as the boot found it
;The task the fault happened in, and enough of its TCB to say WHICH task. The host knows the two it could legitimately be -- the interrupted task the session hijacks, and the call task the session builds -- so anything else is the answer to a different question. The stack bounds say whether the SSP was even inside it.
KICKFAULT_OFF_TASK equ 158
KICKFAULT_OFF_TASKTYPE equ 162 ;ln_Type
KICKFAULT_OFF_TASKPRI equ 163 ;ln_Pri
KICKFAULT_OFF_TASKNAME equ 164 ;ln_Name, a pointer, since the string may be gone by the time it is read
KICKFAULT_OFF_SPLOWER equ 168
KICKFAULT_OFF_SPUPPER equ 172
;The SYSTEM stack, which is the one the SSP in this record belongs to when the fault was in supervisor mode. Without it there is no way to tell a supervisor stack legitimately sitting below the task's stack from one that has run off its own bottom, and that is the whole question the register dump raises.
KICKFAULT_OFF_SYSSTKUPPER equ 176
KICKFAULT_OFF_SYSSTKLOWER equ 180
;LastAlert, ExecBase+514: the alert number and the task, and THE FLAG alert.hook tests before it draws a guru. AlertData at +74 was MEASURED reading zero, so the number was never there.
KICKFAULT_OFF_LASTALERT equ 184
KICKFAULT_SIZE equ 192
KICKFAULT_OFF_MAGIC equ 0
KICKFAULT_OFF_COUNT equ 4 ;every fault counts, but only the first fills the record
KICKFAULT_OFF_VECTOR equ 6
KICKFAULT_OFF_SSP equ 8 ;where the frame started, which is the supervisor stack at the fault
KICKFAULT_OFF_FRAME equ 12
KICKFAULT_FRAMESIZE equ 24 ;to a 68040 access error's fault address at +$14; a 68020/030's is at +$10
KICKFAULT_OFF_REGS equ 36 ;d0-d7 then a0-a6, ascending
KICKFAULT_VECTORS equ 11 ;settrap.S's vetted group, 2-7, 10, 11, 14, 15 and 24 -- see kickfault.S for why 8 and 9 are out
KICKFAULT_OFF_ORIG equ 96 ;each hooked vector as it was, so the chain puts the machine back on its old path
KICKFAULT_OFF_SYSBASE equ 140 ;$4 as the fault found it, since a6 alone cannot say whether it WAS SysBase
KICKBLOCK_MODULES equ $1200 ;what loadmodule has placed in the free space: address and size per entry, zero terminated
KICKMODULE_ENTRY equ 8
KICKBLOCK_FREE equ $1280 ;where loaded modules land, handed out by the host a block at a time
KICKBLOCK_TABLES equ $7000 ;CRC-32's four sliced tables when the kick is checked by CRC, so loaded modules end below them
KICKBOARD_MAGIC equ $424F4152 ;BOAR
KICKBOARD_COUNT equ 4
KICKBOARD_FIRST equ 6
KICKBOARD_ENTRY equ 36
KICKBOARD_ROOM equ 10 ;the entries that fit before KICKBLOCK_TAGS, which layoutcheck recomputes; both kickers refuse a machine with more
KICKBOARD_BASE equ 0
KICKBOARD_SIZE equ 4
KICKBOARD_ATTRIBUTES equ 8
KICKBOARD_PRI equ 10
KICKBOARD_MANUFACTURER equ 12 ;with the product below, what tells two equal-sized boards apart; zero in both means no ConfigDev claimed the region
KICKBOARD_PRODUCT equ 14
KICKBOARD_NAME equ 16 ;inline, because a name pointer has to stay valid and the block is reserved for good
MEMHEADER_SIZE equ 32 ;exec builds the MemHeader at the base it is given, so mh_Lower is that far on
MEMHEADER_OFF_LOWER equ 20
MEMHEADER_OFF_UPPER equ 24
EXEC_MEMLIST equ 322 ;SysBase->MemList, confirmed on the rig: its head walks $200000, $400 and the tail
;kickresident.S, the RTF_COLDSTART module the incoming exec reaches through KickTagPtr. It re-adds the autoconfig memory that a kick loses, because autoconfig answers once per power-on.
;Priority 109 puts it immediately below expansion.library, which is 110 in BOTH 1.3 and 2.04 and is what would normally have added that memory: the board appears at exactly the point in the sequence it should, with expansion.library already run and unable to be confused by a list it did not build.
;The strings live in the block rather than in the artifact, so editing the code cannot move them.
KICKRESIDENT_MAGIC equ $4B524553 ;KRES
KICKRESIDENT_STUBSIZE equ 1008
;The MMU area a kick on a 68030 puts directly below its image, BASE and SIZE covering both: mmukick.o, then the tables in mmu.library's own layout.
KICKMMU_SIZE equ $1000
KICKMMU_STUBSIZE equ 468 ;mmukick.o, which C:softkick carries
KICKMMU_HEADERSIZE equ 16 ;the image's header, its jmp pointed at the entry below
KICKMMU_OFF_CRP equ 16
KICKMMU_OFF_TC equ 24
KICKMMU_OFF_CONTINUE equ 28
KICKMMU_OFF_SP equ 32
KICKMMU_OFF_RESET equ 36
KICKMMU_OFF_BLOCK equ 40
KICKMMU_ENTRY equ 54 ;past the nop a reboot to the header's entry less 2 lands on
KICKMMU_BUILD equ 48 ;buildtables, a0 the area
KICKMMU_MAP equ $300 ;the map's (logical, physical, length) triples, ended by a zero length
KICKMMU_MAPS equ 16 ;triples the map holds, its end included
KICKMMU_ROOT equ $400
KICKMMU_LOWTABLE equ $800 ;the 64 stretches of 256K of the first 16 MB, the windows among them
KICKMMU_COPYTABLE equ $900 ;those of the copy's 16 MB
KICKMMU_AREATABLE equ $A00 ;those of the area's, when that is another
KICKMMU_PAGETABLE equ $C00 ;the 256 pages of 1K of the area's own stretch
SOCKETSNAP_SIZE equ $420 ;socketsnap.i's: the socket ROM's top 32 bytes, then its first $400
MMUTEST_SIZE equ $1600 ;mmutest.i's buffer: its three tables on 16 bytes, then two 1K pages on 1K
KICKMMU_TC equ $82A08680 ;mmu.library's own: 1K pages, 8, 6 and 8 index bits, a supervisor root
KICKRESIDENT_OFF_MAGIC equ 0
KICKRESIDENT_OFF_FLAGS equ 4
KICKRESIDENT_OFF_PROGRESS equ 6
KICKRESIDENT_OFF_ROMTAG equ 8 ;what rt_MatchTag has to point at, and what goes in the KickTag array
KICKRESIDENT_OFF_MATCHTAG equ 10
KICKRESIDENT_OFF_ENDSKIP equ 14
KICKRESIDENT_OFF_NAME equ 22
KICKRESIDENT_OFF_IDSTRING equ 26
KICKRESIDENT_OFF_INIT equ 30
KICKRESIDENT_OFF_EARLY equ 34 ;a jmp d16(pc) to the RTF_SINGLETASK entry, which a RomTag the host writes into the image names
KICKRESIDENT_OFF_ACCEPT equ 38 ;a jmp d16(pc) to the check coldkick calls when the socket has placed the boards itself
KICKRESIDENT_OFF_ENTRY equ 42 ;rt_Init, past the two
KICKRESIDENT_PRI equ 109
KICKRESIDENT_PRI1X equ 111 ;a 1.x target's instead: its expansion.library calls each board's DiagPoint at 110, and one that sizes RAM no MemHeader covers writes over what the kick holds there
KICKRESIDENT_EARLYPRI equ 109 ;the RTF_SINGLETASK RomTag both kickers write into the image: between expansion.library's 110 and exec.library's 105
KICKRESIDENT_NOADDMEM equ 0 ;bits in the flags word
KICKRESIDENT_ONESHOT equ 1
KICKRESIDENT_DEBUG equ 2 ;send the markers below, since at RTF_COLDSTART the wire is the only output there is
KICKRESIDENT_KEEPSERPER equ 3 ;send them at the rate already set: AROS's DebugInit has run by then, and nothing would set its SAD's rate back
KICKRESIDENT_FREEMEMFLUSH equ 4 ;a 1.x image on a 68020 or 68030: clear the instruction cache after every FreeMem
KICKRESIDENT_ACCEPT equ 5 ;the host wrote the RTF_SINGLETASK RomTag into the image, so boards the socket placed are worth taking as they stand
KICKRESIDENT_INHEADER equ 6 ;a board the resident adds ends its header at the board's top, what the kick holds inside it, for an MMU setup that maps RAM by MemHeader
;'M' on entry, so "did the KickTag hook run at all" stops being unanswerable: exec processes KickMemPtr FIRST and runs no KickTag whatever if one AllocAbs fails, so an M proves the memory reservation took.
;The letters with the high bit set, deliberately: unlike the stub's, these arrive while the OS is booting and printing, and a plain 'A' or 'M' is indistinguishable from the debugger's own register banner.
KICKRESIDENT_MARK equ $cd ;'M'|$80
KICKRESIDENT_ARMMARK equ $c1 ;'A'|$80, re-armed for the next reset
KICKRESIDENT_ASIDEMARK equ $ce ;'N'|$80, stood aside because this boot is not the kicked image
KICKRESIDENT_EARLYMARK equ $c5 ;'E'|$80, the RTF_SINGLETASK entry, before exec moves ExecBase
KICKRESIDENT_ENTERED equ 1
KICKRESIDENT_NOTKICKED equ 2
KICKRESIDENT_NOTABLE equ 3
KICKRESIDENT_NOLVO equ 4
KICKRESIDENT_DONE equ 5
KICKRESIDENT_ARMED equ 6
;kickgary.S, which clears the A3000/A4000 cold-boot flag an A500/A600 image's Gayle probe sets. At a fixed place in the block, its strings straight after it.
KICKBLOCK_GARY equ $fa0
KICKGARY_STUBSIZE equ 64
KICKGARY_OFF_ROMTAG equ 0
KICKGARY_OFF_MATCHTAG equ 2
KICKGARY_OFF_ENDSKIP equ 6
KICKGARY_OFF_NAME equ 14
KICKGARY_OFF_IDSTRING equ 18
KICKGARY_OFF_INIT equ 22
KICKGARY_OFF_ENTRY equ 26
KICKMARK_PORTSIZE equ 34 ;its port, MP_SIZE, which romfix frees when it takes the port down
KICKGARY_PRI equ 9 ;below scsi.device's 10, whose probe is the last one in 40.63
;kickclaim.S, the module that claims a loadmodule body KickMemPtr cannot name. A body in fast RAM is in no MemHeader when exec walks KickMemPtr, so naming one there would fail its AllocAbs and discard every KickTag with it; claiming it afterwards, once expansion.library or our own resident has added the board, is what makes a body outside chip possible at all.
;Priority 108 puts it below the memory resident's 109, so the board is in the list whichever of the two added it, and above every module it protects, since exec reads a module's rt_Init only when it runs it.
;The table leads the code so editing the body cannot move it, and the host writes it from outside.
KICKCLAIM_MAGIC equ $4B434C4D ;KCLM
KICKCLAIM_STUBSIZE equ 996
KICKCLAIM_OFF_MAGIC equ 0
KICKCLAIM_OFF_FLAGS equ 4
KICKCLAIM_OFF_PROGRESS equ 6
KICKCLAIM_OFF_COUNT equ 8
KICKCLAIM_OFF_SERPER equ 10 ;its own, since this can run with no kick block to read one from
KICKCLAIM_OFF_UNCHECKED equ 12 ;bit n: entry n's body is not checked, as NOCHECK asked
KICKCLAIM_OFF_BAD equ 14 ;bit n: entry n's body did not check out this boot, and its module was neutered
KICKCLAIM_OFF_LEFT equ 16 ;bit n: entry n's body was missing at the first pass this boot, and left to the second
KICKCLAIM_OFF_TABLE equ 18
KICKCLAIM_ENTRIES equ 15 ;as many as the module directory holds, so a fast body is never what runs out first
KICKCLAIM_ENTRY equ 20
KICKCLAIM_ENTRY_BASE equ 0
KICKCLAIM_ENTRY_SIZE equ 4
KICKCLAIM_ENTRY_TAG equ 8 ;the tag copy, so a body that could not be claimed can have its module neutered
KICKCLAIM_ENTRY_CHECK0 equ 12 ;fletcher64w.i's a and b over the body as registered
KICKCLAIM_ENTRY_CHECK1 equ 16
KICKCLAIM_OFF_ROMTAG equ 318
KICKCLAIM_OFF_MATCHTAG equ 320
KICKCLAIM_OFF_ENDSKIP equ 324
KICKCLAIM_OFF_NAME equ 332
KICKCLAIM_OFF_IDSTRING equ 336
KICKCLAIM_OFF_INIT equ 340
KICKCLAIM_OFF_EARLY equ 344 ;a jmp d16(pc) to the RTF_SINGLETASK claim, which the resident's early entry calls once it has listed the boards
KICKCLAIM_OFF_LATETAG equ 348 ;the second pass's RomTag, registered against the ROM alone
KICKCLAIM_OFF_LATE equ 374 ;a jmp d16(pc) to the second pass, which the late tag's rt_Init names
KICKCLAIM_OFF_ENTRY equ 378
KICKCLAIM_PRI equ 108
KICKCLAIM_DEBUG equ 0 ;bit in the flags word
KICKCLAIM_EARLYBIT equ 15 ;in the progress word: the early pass claimed this boot, so the RTF_COLDSTART entry stands aside
KICKCLAIM_ASIDEBIT equ 14 ;in the progress word: and it did, leaving the early pass's code below it
KICKCLAIM_MARK equ $d0 ;'P'|$80, entered and about to claim
KICKCLAIM_FAILMARK equ $d2 ;'R'|$80, at least one body was already owned
KICKCLAIM_ENTERED equ 1
KICKCLAIM_NOLVO equ 2
KICKCLAIM_DONE equ 3
KICKCLAIM_REFUSED equ 4
KICKCLAIM_DEFERRED equ 5 ;a body was missing at the first pass, and the second has not run
KICKCLAIM_MISMATCH equ 6 ;a body did not check out, and its module was neutered
KICKCLAIM_LATEPRI equ 104 ;just below diag init's 105, where a board's own code may list its RAM
KICKCLAIM_LATEFLAG equ 1 ;bit in the flags word, set against the ROM: a body missing at the first pass is left to the second
KICKCLAIM_LATEBIT equ 13 ;in the progress word: the second pass ran for a body left to it
;kickguard.S, the ColdCapture guard for modules registered against the ROM in the socket: an escape window, and a check of each body it was given.
;Either one clears the Kick triple before exec reads it, breaks ExecBase and resets, so the next boot is a cold one; its resident re-arms ColdCapture, which exec clears before calling it.
KICKGUARD_MAGIC equ $4B475244 ;KGRD
KICKGUARD_STUBSIZE equ 1586
KICKGUARD_OFF_MAGIC equ 0
KICKGUARD_OFF_FLAGS equ 4
KICKGUARD_OFF_PROGRESS equ 6
KICKGUARD_OFF_COUNT equ 8
KICKGUARD_OFF_SERPER equ 10
KICKGUARD_OFF_FRAMES equ 12
KICKGUARD_OFF_ESCAPE equ 14
KICKGUARD_OFF_BOOTS equ 16
KICKGUARD_OFF_FAILED equ 18
KICKGUARD_OFF_FOUND equ 20 ;the first longword of the check the failing body gave
KICKGUARD_OFF_METHOD equ 24 ;CHECK_FLETCHER or CHECK_CRC32, for every body alike
KICKGUARD_OFF_TABLES equ 26 ;CRC-32's four sliced tables, which the host writes after the guard's strings
KICKGUARD_OFF_TABLE equ 30
KICKGUARD_ENTRIES equ 15
KICKGUARD_ENTRY equ 16
KICKGUARD_ENTRY_BASE equ 0
KICKGUARD_ENTRY_SIZE equ 4
KICKGUARD_ENTRY_CHECK equ 8 ;two longwords: Fletcher's a and b, or the CRC-32 and zero
KICKGUARD_OFF_ROMTAG equ 270
KICKGUARD_OFF_MATCHTAG equ 272
KICKGUARD_OFF_ENDSKIP equ 276
KICKGUARD_OFF_NAME equ 284
KICKGUARD_OFF_IDSTRING equ 288
KICKGUARD_OFF_INIT equ 292
KICKGUARD_OFF_ENTRY equ 296
KICKGUARD_OFF_CAPTURE equ 344 ;what ColdCapture points at
KICKGUARD_PRI equ 127
KICKGUARD_DEBUG equ 0 ;bit in the flags word
KICKGUARD_MARK equ $51 ;'Q', ColdCapture entered
KICKGUARD_PASSMARK equ $56 ;'V', the window closed and every body's check matched
KICKGUARD_ESCMARK equ $5a ;'Z', the button, ESC or the escape character dropped the triple
KICKGUARD_CHECKMARK equ $44 ;'D', a body's check did not match and the triple was dropped
KICKGUARD_ARMMARK equ $d5 ;'U'|$80, the resident re-armed ColdCapture
KICKGUARD_ENTERED equ 1
KICKGUARD_PASSED equ 2
KICKGUARD_BUTTON equ 3
KICKGUARD_CHARACTER equ 4
KICKGUARD_BADCHECK equ 5
KICKGUARD_REJOINED equ 6 ;every check matched, and the boot stepped past 1.x's MaxLocMem gate
KICKGUARD_KEY equ 7 ;ESC pressed during the window dropped the triple
;arossad.S, the entry stub for AROS's own debugger. Unlike the two above nothing in it is patched at install, so the host writes it verbatim and these are read offsets only.
;The jump table and the data lead the stub so that editing its body cannot move any of them.
AROS_MAGIC equ $41534144 ;ASAD
AROS_STUBSIZE equ 334
AROS_OFF_NMI equ 0 ;vector 31, and the only one AROS leaves free for us
AROS_OFF_TRAP equ 4 ;vector 47, borrowed only while a call is in flight
AROS_OFF_TRACE equ 8 ;vector 9
AROS_OFF_PROMOTE equ 12 ;a bare trap, to give an entry that arrived without a frame one of ours
AROS_OFF_MAGIC equ 16
AROS_OFF_FRAME equ 20 ;where the movem area starts, and zero when not parked in the stub
AROS_OFF_CAUSE equ 24
AROS_OFF_USP equ 28
AROS_OFF_COUNT equ 32
AROS_OFF_BOUNCE equ 36
AROS_OFF_ORIGNMI equ 40
AROS_OFF_ORIGTRAP equ 44
AROS_OFF_ORIGTRACE equ 48
AROS_OFF_STACK equ 52
AROS_OFF_STACKSIZE equ 56
AROS_OFF_RETURN equ 90 ;the jsr's return address, so the longword below a frame identifies it as ours
AROS_VBRTAG equ $41564252 ;AVBR, which a stub built before the VBR hold does not carry
AROS_OFF_GONE equ 318 ;the level-7 edges its probe dropped on a 68020 or later
AROS_OFF_HELDVBR equ 322 ;VBR as an entry found it moved, held at 0 until the hand-back; 0 when nothing is held
AROS_OFF_GIVEVBR equ 326 ;set by the host to the held VBR just before its hand-back, which the exit puts back and clears
AROS_OFF_VBRTAG equ 330
AROS_FRAME_REGS equ 0 ;d0-d7 then a0-a6, 15 longwords, in ascending order
AROS_FRAME_SR equ 60 ;SR and PC sit here for every frame format; only the total size varies
AROS_FRAME_PC equ 62
