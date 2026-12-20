    include "stublayout.i"
COLOR00 equ $dff180
COP1LC equ $dff080
COP2LC equ $dff084
COPJMP1 equ $dff088
DMACON equ $dff096
SERPER equ $dff032
SERDAT equ $dff030
SERDATR equ $dff018
ADKCON equ $dff09e
ADKCONR equ $dff010
INTREQ equ $dff09c
INTF_RBF equ $0800
VHPOSR equ $dff006
POTGO equ $dff034
POTINP equ $dff016
CIAAPRA equ $bfe001
CIAASDR equ $bfec01
ESCAPEKEY equ $75 ;ESC pressed: its raw $45 as CIA-A's SDR holds it, rotated left a bit and inverted
;Counts in a row, two a frame, that the left button must be held alone, so two buttons pressed together are never taken for one
COLDKICK_BUTTONFRAMES equ 3
ColdCapture equ 42
KickMemPtr equ 546
KickTagPtr equ 550
KickCheckSum equ 554
ChkBase equ 38 ;the complement of ExecBase, and the other half of the gate the incoming exec applies
SoftVer equ 34 ;first of the 24 words the ExecBase checksum covers
ChkSum equ 82 ;and where it is stored, just past them
MaxExtMem equ 78 ;the top of external memory, which a pre-v36 cold start accepts as ZERO without probing
MaxLocMem equ 62
LIB_NEGSIZE equ 16 ;exec's own jump table, which moves with ExecBase when a prepare boot relocates it
LIB_POSSIZE equ 18
;The only trace there is on a machine with no serial and no disk, so it has to be unmistakably OURS.
;A saturated $0ce0 was indistinguishable from the exception vectors exec installs during early startup and replaces later, which cost real time: a coloured screen could not be attributed to us or to exec.
;These two are near-white pastels instead, which nothing in early exec paints: entered is a pale greenish yellow, handover a pale yellow green, and they differ enough in red to tell apart at a glance.
;The three outcomes below them are saturated and one each, so the screen alone names which one happened.
;Nothing paints on the way out, so whichever of them got there is the colour left standing.
COLOUR_ENTERED equ $0efa
COLOUR_HANDOVER equ $0bfa
COLOUR_RETRY equ $0f80
COLOUR_ESCAPE equ $0fff
COLOUR_BADSUM equ $0f00
;exec's ColdCapture, called from the kickstart's cold start before memory is configured. Supervisor, and ExecBase at 4 is still the one the ROM just validated, which is the only reason it called us at all. Nothing here may call a library or touch a stack it does not own.
start:
    jmp begin(pc) ;4EFA and four bytes. A bra would be shortened to two and move every offset below it.
;The data leads the stub so that editing the code cannot move a field the host patches.
    dc.l COLDKICK_MAGIC
kickbase:
    dc.l 0 ;where the relocated image was uploaded, patched at install
kicksize:
    dc.l 0
kickserper:
    dc.w 0 ;read off the running machine rather than computed, so it is whatever the debug link is using
kickframes:
    dc.w 0 ;counts, two a frame, to hold the window open, and it must not be zero: the counter is decrement-then-test
kickescape:
    dc.w 0 ;the one character that means stand aside, in the low byte
kickprogress:
    dc.w 0 ;how far we got, so a boot that did not kick can say why afterwards
kicksysbase:
    dc.l 0 ;the ExecBase the handover found, recorded because the host cannot know which one the ROM had built by then
kickchkbase:
    dc.l 0 ;its ChkBase as found, which says whether the ROM had finished that field before calling us
kickdebug:
    dc.w 0 ;non-zero: send the markers, so "did our code run at all" stops being a guess
kickboots:
    dc.w 0 ;how many times we have been entered, so progress can be attributed to a boot
kickretries:
    dc.w 0 ;checksum attempts beyond the first, patched at install
kickretryframes:
    dc.w 0 ;counts between them, and never zero for the same reason kickframes is not
kickattempts:
    dc.w 0 ;attempts this boot took, which is how late the memory woke measured in half-seconds
kickautocfg:
    dc.l 0 ;what E80000 held on the last failed attempt, since a board that has lost its address answers there
kickmemlist:
    dc.l 0 ;KickMemPtr's chain, patched at install, or zero when nothing needs protecting
kickadkcon:
    dc.w 0 ;ADKCONR as found at entry, so a silenced marker path can be told from one that never ran
kickconfigured:
    dc.w 0 ;boards given an address this boot
kickprepare:
    dc.w 0 ;non-zero makes this a prepare boot, patched at install
kickcacr:
    dc.l 0 ;written to CACR at handover: $0808 on a 68020 or 68030 clears both caches and leaves them off, as a hardware reset does, and zero leaves CACR alone
kickmethod:
    dc.w 0 ;the image's check, CHECK_FLETCHER or CHECK_CRC32, the host's choice by CPU
kickcheck:
    dc.l 0,0 ;what the image must come to after relocation and every patch: Fletcher's a and b, or the CRC-32 and zero
kicktables:
    dc.l 0 ;CRC-32's four tables, which the host writes into the block
kickarossum:
    dc.w 0 ;non-zero: the image is AROS, so the triple is summed the way its SumKickData sums it
kickspan:
    dc.l 0 ;the image's whole slot, BSS and all, unread here: the resident takes it out of a MemHeader the incoming exec built over it
kickmmu:
    dc.w 0 ;KICKMMU_68030 or KICKMMU_68040 by AttnFlags, or by the CPU's own answer where exec is older than 36, since a lesser CPU traps on the instructions
kickzorro3:
    dc.w 0 ;non-zero: a Zorro III board gets its address here too, for an image whose expansion.library knows none
kickresetting:
    dc.w 0 ;non-zero across our own reset, so the entry after it goes on with the kick
kickresets:
    dc.w 0 ;how many such resets this kick has made
kickexec:
    dc.l 0 ;the exec softkick kick --exec placed, which the handover enters instead of the image, or zero
kickexecsize:
    dc.l 0
kickexeccheck:
    dc.l 0,0 ;what it must come to, by the image's method
kickaccept:
    dc.w 0 ;why the last entry with every board already placed took them or reset: the boot's low byte, then a KICKACCEPT code
kickaccepts:
    dc.w 0 ;entries that took the boards as the socket placed them
kickidentity:
    dc.l 0 ;what was kicked, for the next KICK to compare: a CRC-32 of the image's 32 KB Fletcher-64W sums, its patch files and NOFIX, or zero
begin:
;No stack of our own: the ROM's is valid here, $400 from 2.04 on and $40000 on 1.3, and it is the one every kick has run on.
    lea start(pc),a1
;A 1.x host has taken the pending alert before it calls us: 33.180 and 34.5 clear 'HELP' at 0 and hold $100/$104 in d6/d7, or -1 in d6 when there was none ($FC3100 in 34.5), where v36 and up leave the marker to the incoming image's own cold start. So it goes back, over the $100/$104 still under it, or no image kicked from a 1.x socket sees its own alert.
;a5 is our return address into the host ROM: $FC0184 in the 256K 1.x ROMs, below $FC0000 in every 512K one ($F801B8 in 37.175, $F80218 in 40.63).
    cmpa.l #$fc0000,a5
    bcs.b .noalert
    moveq #-1,d0
    cmp.l d0,d6
    beq.b .noalert
    move.l #KICKFAULT_HELP,$0.w
.noalert
    move.w #$7fff,DMACON ;the copper would paint over every colour below, and the incoming image wants DMA off anyway
;And point the copper at a list that does nothing, so that whenever DMA comes back on -- by us, by the incoming image before it has set its own list, or by anything else -- the copper cannot run off into whatever happens to be in chip RAM. With a 512K image parked there that is dense kickstart code, and a copper executing it writes garbage to every custom register it can reach.
    lea KICKBLOCK_COPPER(a1),a0
    move.l a0,COP1LC
    move.l a0,COP2LC
    move.w d0,COPJMP1 ;any write strobes it, so the copper restarts from the safe list rather than mid-garbage
    move.w #COLOUR_ENTERED,COLOR00
;The chip-RAM trail FIRST, before anything is written into the block. Recording where the stub thinks it is, and what the block's first longword reads as, is what separates "the stub never ran" from "it ran and its own writes went nowhere".
    lea COLDKICK_TRAIL.w,a0
    move.l #COLDKICK_TRAILMAGIC,(a0)
    move.w #COLDKICK_STEP_ENTERED,COLDKICK_TRAIL_STEP(a0)
    addq.w #1,COLDKICK_TRAIL_BOOTS(a0)
    move.l a1,COLDKICK_TRAIL_BASE(a0)
    move.l (a1),COLDKICK_TRAIL_HEAD(a0)
    clr.w COLDKICK_TRAIL_ATTEMPTS(a0)
    move.w #COLDKICK_ENTERED,COLDKICK_OFF_PROGRESS(a1)
    clr.w COLDKICK_OFF_ATTEMPTS(a1)
    clr.w COLDKICK_OFF_CONFIGURED(a1)
;Counted every time, flag or no flag: without it progress cannot be told apart from the previous boot's.
    addq.w #1,COLDKICK_OFF_BOOTS(a1)
;UARTBRK first, before anything is sent. Recorded as found and then cleared, so the markers cannot be silenced by whatever the previous system left in Paula -- and so "the stub did not run" and "the stub ran and could not speak" stop looking identical from the host.
    move.w ADKCONR,COLDKICK_OFF_ADKCON(a1)
    move.w #$0800,ADKCON ;bit 15 clear means CLEAR, so this drops UARTBRK alone
    move.w COLDKICK_OFF_SERPER(a1),SERPER
    moveq #COLDKICK_MARK,d0
    bsr sendmark
    move.w COLDKICK_OFF_FRAMES(a1),d2
;The entry before our own reset held the whole window; this one looks just long enough for a held button to count, and for a byte.
    tst.w COLDKICK_OFF_RESETTING(a1)
    beq.b .window
    moveq #COLDKICK_AGAINMARK,d0
    bsr sendmark
    moveq #COLDKICK_BUTTONFRAMES,d2
.window
    bsr waitframes
    tst.w d0
    bne escaped
    move.w #COLDKICK_STEP_WINDOW,COLDKICK_TRAIL+COLDKICK_TRAIL_STEP.w
    moveq #COLDKICK_WINDOWMARK,d0
    bsr sendmark
;A PREPARE boot kicks nothing. It moves ExecBase into chip and zeroes MaxExtMem, and the machine comes back with no external memory at all -- so the whole slow bank is free for an image to occupy outright, which is what makes a 512K image fit an A500's 512K trapdoor. Only exec's own structures were ever in the way.
;BOTH halves are needed and the second is the one that is easy to miss: zeroing MaxExtMem alone leaves the old ExecBase exactly where 1.3 put it, at $C00276, because ACCEPTING a handed-over ExecBase is precisely the path that keeps it. MEASURED: the machine then boots on an ExecBase no MemHeader covers and takes an exception into the ROM's default vector, which is the yellow screen, ten LED blinks and a reset at $FC05FA.
;$400 is where the jump table belongs, so the base is $400 plus lib_NegSize -- what the ROM itself computes in lea $400.w,a6 / suba.w #$FD8A,a6 on a machine that has no external memory to find.
;Returning a6 rather than a rejoin address is what keeps this host-independent: 34.5, 37.175 and 40.63 all dispatch ColdCapture with a6 holding the ExecBase they just validated, and all three go on using a6 after.
    tst.w COLDKICK_OFF_PREPARE(a1)
    beq.b notprepare
    move.l $4.w,a2
    move.w LIB_NEGSIZE(a2),d2
    lea $400.w,a6
    adda.w d2,a6
    move.w LIB_POSSIZE(a2),d3
    add.w d2,d3
    lsr.w #1,d3
    subq.w #1,d3
    movea.l a2,a0
    suba.w d2,a0
    movea.l a6,a4
    suba.w d2,a4
.prepcopy
    move.w (a0)+,(a4)+
    dbra d3,.prepcopy
    clr.l MaxExtMem(a6)
    move.l a6,d0
    not.l d0
    move.l d0,ChkBase(a6)
;The checksum covers MaxExtMem and ChkBase covers the address, so both are refitted for the copy: this boot's gates are already behind us, but the next reset applies them again and a failure throws it all away.
    lea SoftVer(a6),a0
    moveq #23,d1
    moveq #0,d0
.prepsum
    add.w (a0)+,d0
    dbra d1,.prepsum
    not.w d0
    move.w d0,ChkSum(a6)
    move.l a6,$4.w
    move.w #COLDKICK_PREPARED,COLDKICK_OFF_PROGRESS(a1)
    moveq #COLDKICK_PREPMARK,d0
    bsr sendmark
;Back into the ROM's own cold start rather than into an image, with a5 untouched and a6 now the copy.
    jmp (a5)
notprepare:
    bsr mmuoff
    bsr unconfigured
    move.w COLDKICK_OFF_RETRIES(a1),d5
    bsr configboards
    moveq #COLDKICK_BOARDMARK,d0
    bsr sendmark
attempt:
    addq.w #1,COLDKICK_OFF_ATTEMPTS(a1)
    move.w COLDKICK_OFF_ATTEMPTS(a1),COLDKICK_TRAIL+COLDKICK_TRAIL_ATTEMPTS.w
;For the trail: a board image that will not sum usually means the board has no address yet, and MEASURED, $E80000 then reads $E02A002A, an unconfigured Zorro II board, where a configured one leaves floating bus.
    move.l $e80000,COLDKICK_OFF_AUTOCFG(a1)
    move.l COLDKICK_OFF_BASE(a1),a0
    move.l COLDKICK_OFF_SIZE(a1),d0
;Jumping into an image that fails its check is what turns a bad upload into a machine that has to be power cycled.
;The kickstart's own sum was the check until 2026-10-14: it misses longwords swapped or changed in pairs that cancel, and $00000000 against $FFFFFFFF.
    bsr imagecheck
    cmp.l COLDKICK_OFF_CHECK(a1),d0
    bne.b .bad
    cmp.l COLDKICK_OFF_CHECK+4(a1),d1
    bne.b .bad
;And the exec it enters instead, wherever that lies, under the same retries.
    move.l COLDKICK_OFF_EXEC(a1),d0
    beq.b summed
    movea.l d0,a0
    move.l COLDKICK_OFF_EXECSIZE(a1),d0
    bsr imagecheck
    cmp.l COLDKICK_OFF_EXECCHECK(a1),d0
    bne.b .bad
    cmp.l COLDKICK_OFF_EXECCHECK+4(a1),d1
    beq.b summed
.bad
;What it saw goes in the chip trail before anything else, because "the image is wrong" and "the memory is not there" are the two hypotheses and only the bytes themselves separate them.
    move.l d0,COLDKICK_TRAIL+COLDKICK_TRAIL_IMGSUM.w
    move.l COLDKICK_OFF_BASE(a1),a0
    move.l (a0),COLDKICK_TRAIL+COLDKICK_TRAIL_IMGHEAD.w
    move.w #COLOUR_RETRY,COLOR00
    moveq #COLDKICK_RETRYMARK,d0
    bsr sendmark
    tst.w d5
    beq badsum
    subq.w #1,d5
    move.w COLDKICK_OFF_RETRYFRAMES(a1),d2
    bsr waitframes
    tst.w d0
    bne escaped
    bra attempt
summed:
    move.w #COLOUR_HANDOVER,COLOR00
    move.w #COLDKICK_STEP_SUMMED,COLDKICK_TRAIL+COLDKICK_TRAIL_STEP.w
    move.w #COLDKICK_HANDOVER,COLDKICK_OFF_PROGRESS(a1)
    moveq #COLDKICK_HANDMARK,d0
    bsr sendmark
    move.l $4.w,a2
    move.l a2,COLDKICK_OFF_SYSBASE(a1)
    move.l ChkBase(a2),COLDKICK_OFF_CHKBASE(a1)
;A 1.x image keeps the ExecBase it is handed and, with MaxExtMem set, puts the slow MemHeader at ExecBase+588 and the chip one at $400, as if ExecBase were at the bottom of slow where its own cold start builds it.
;A 2.x or 3.x socket hands over its temporary one in chip ($738 in 37.175), and that header then spans chip and its mirror, so the copy goes to $C00000 under its jump table. 1.0 and 1.1 carry $FFFF as their version and are left alone.
;With no slow it puts the chip MemHeader at ExecBase+588 instead, and an A3000 or A4000 socket hands over its ExecBase in 32-bit RAM, so that header lands in the board: the copy goes to $400 under its jump table, as a PREPARE boot's does.
    movea.l COLDKICK_OFF_BASE(a1),a0
    cmpi.w #36,12(a0)
    bhs.b .based
    lea $C00000,a3
    move.l MaxExtMem(a2),d0
    bne.b .slow
    lea $400.w,a3
    cmpa.l MaxLocMem(a2),a2
    blo.b .based
    bra.b .rebase
.slow
    cmpa.l a3,a2
    blo.b .rebase
    cmpa.l d0,a2
    blo.b .based
.rebase
    move.w LIB_NEGSIZE(a2),d2
    move.w LIB_POSSIZE(a2),d3
    add.w d2,d3
    lsr.w #1,d3
    subq.w #1,d3
    movea.l a2,a0
    suba.w d2,a0
    movea.l a3,a2
.rebasecopy
    move.w (a0)+,(a3)+
    dbra d3,.rebasecopy
    adda.w d2,a2
    move.l a2,$4.w
.based
;The Kick triple rides in the ExecBase the ROM just validated, so $4 must SURVIVE the handover. The incoming exec harvests six longwords from it -- the three capture vectors and these three -- and only then builds its own; the old one is never preserved, it just has to look valid for that long.
;KickMemPtr names only memory the motherboard decodes, and the host is what decides that: exec AllocAbs's every region here before any KickTag runs, and the rule beside the field in the NDK is that ONE failure means no KickTag runs at all, so an expansion board in this chain would lose the resident as well.
    lea KICKBLOCK_TAGS(a1),a0
    move.l a0,KickTagPtr(a2)
    move.l COLDKICK_OFF_MEMLIST(a1),KickMemPtr(a2)
;SumKickData, computed here rather than called: once a kick persists, a6 is the TARGET exec, and an old enough kickstart has no such LVO to call. Disassembled out of 34.5, 37.175 and 40.63, which carry the same routine and differ only in encoding: THE ACCUMULATOR STARTS AT -1, an entry with bit 31 set is a continuation address rather than a module, and a zero ends the array.
    moveq #-1,d0
;The MemList chain first, 2*ml_NumEntries+4 longwords of each, i.e. the whole structure including every ml_ME. ln_Succ is taken before the sum walks over it, since the sum covers that longword too.
    move.l COLDKICK_OFF_MEMLIST(a1),d2
    beq.b .tags
.memlist
    move.l d2,a0
    move.l (a0),d2
    moveq #0,d1
    move.w MEMLIST_NUMENTRIES(a0),d1
    add.l d1,d1
    addq.l #4,d1
.memword
    add.l (a0)+,d0
    subq.l #1,d1
    bne.b .memword
    tst.l d2
    bne.b .memlist
.tags
    lea KICKBLOCK_TAGS(a1),a0
.sumtags
    move.l (a0)+,d1
    beq.b .sumdone
    btst #31,d1
    bne.b .sumlink
    add.l d1,d0
    bra.b .sumtags
;A continuation address is followed but NOT summed: exec tests bit 31 before it adds, at FC0A76, so summing the link makes the sum disagree with the one the ROM recomputes and the whole triple is skipped in silence.
.sumlink
    bclr #31,d1
    move.l d1,a0
    bra.b .sumtags
.sumdone
;AROS's starts at 0 and turns a zero total into -1, and a mismatch clears the triple. Its 6 longwords per MemList and its summed links agree with the above on our flat array and one-entry MemLists.
    tst.w COLDKICK_OFF_AROSSUM(a1)
    beq.b .sumstore
    addq.l #1,d0
    bne.b .sumstore
    moveq #-1,d0
.sumstore
    move.l d0,KickCheckSum(a2)
;ColdCapture is the very trampoline that got us here, so leaving it set makes the image's own cold start call us again, forever.
;The host ROM has ALREADY cleared ColdCapture before calling us -- measured in fs-uae, its dispatch does clr.l (a6,$2a) between taking our address and jumping, so clearing it here is restating what is already true rather than undoing anything.
    clr.l ColdCapture(a2)
;ChkBase MEASURED as stale at this point: the stub recorded 0x002007a0 in the ExecBase at $738, which is the address of the PREVIOUS ExecBase rather than this one's complement. So the ROM has not written it by the time it calls ColdCapture, and the incoming exec's gate tests ChkBase == ~SysBase. Without this the whole ExecBase is rejected, the six longwords are never harvested, and the resident never runs.
    move.l a2,d0
    not.l d0
    move.l d0,ChkBase(a2)
;And the checksum recomputed last, since ChkBase and ColdCapture both sit inside the words it covers.
    lea SoftVer(a2),a0
    moveq #23,d1
    moveq #0,d0
.sumvars
    add.w (a0)+,d0
    dbra d1,.sumvars
    not.w d0
    move.w d0,ChkSum(a2)
;Our reboot is a RESET instruction, which leaves CACR and every cached line as the old system had them, and a 1.x image only ever enables its instruction cache without clearing it
    move.l COLDKICK_OFF_CACR(a1),d0
    beq.b .cacheleft
    machine 68020
    movec d0,cacr
    machine 68000
.cacheleft
    move.l COLDKICK_OFF_BASE(a1),a0
;exec 45.20's header starts as a kickstart's does, so the image's other modules come up under it.
    move.l COLDKICK_OFF_EXEC(a1),d0
    beq.b .enter
    movea.l d0,a0
.enter
    lea $400.w,sp
    jmp 2(a0) ;the 4EF9 in the image's own header, so it cold starts exactly as a ROM at that address would
;A socket whose ExecBase was in a board's memory configured every board before calling us, so nothing asks at $E80000 and no board would get a ConfigDev or run its DiagArea. $4 is the socket's copy in chip by now, so pointed at us it carries one more reset that finds every board asking. Trashes d0, d1, d3, a0, a2.
unconfigured:
    tst.w COLDKICK_OFF_RESETTING(a1)
    bne.b .after
    lea KICKBLOCK_BOARDS(a1),a2
    cmp.l #KICKBOARD_MAGIC,(a2)
    bne.b .done
    move.w KICKBOARD_COUNT(a2),d3
    beq.b .done
    lea KICKBOARD_FIRST(a2),a0
;A board means an entry with an identity: one without is memory no board provides, which never asks at $E80000.
.entry
    tst.w KICKBOARD_MANUFACTURER(a0)
    bne.b .recorded
    lea KICKBOARD_ENTRY(a0),a0
    subq.w #1,d3
    bne.b .entry
    bra.b .done
.recorded
;The top bit of er_Type, in the byte at the block's start: set for a Zorro II board asking, $C0, and for a Zorro III one, $80, as configboards reads them.
    tst.b $e80000
    bmi.b .done
;Unless every recorded board is where the table puts it and nothing besides, as the resident reads the socket's own ConfigDevs; then they are taken as they stand.
    jsr KICKBLOCK_RESIDENT+KICKRESIDENT_OFF_ACCEPT(a1)
    beq.b .done
    move.l $4.w,a2
    move.l a1,ColdCapture(a2)
    move.l a2,d0
    not.l d0
    move.l d0,ChkBase(a2)
    lea SoftVer(a2),a0
    moveq #23,d1
    moveq #0,d0
.sum
    add.w (a0)+,d0
    dbra d1,.sum
    not.w d0
    move.w d0,ChkSum(a2)
    st.b COLDKICK_OFF_RESETTING(a1)
    addq.w #1,COLDKICK_OFF_RESETS(a1)
;Counted as one boot, which is what the user sees.
    subq.w #1,COLDKICK_OFF_BOOTS(a1)
    moveq #COLDKICK_RESETMARK,d0
    bsr sendmark
;The ROM's own reset just before its start, as undo takes it: the RESET line is what makes a configured board ask again.
    move.l $f80004,a0
    subq.l #2,a0
    jmp (a0)
.after
    clr.w COLDKICK_OFF_RESETTING(a1)
.done
    rts
;A reboot by RESET instruction, ours and AROS's, leaves the MMU on under the old system's tables, where $E80000 is an access fault and a 68030's socket ROM dies in its own cold start. Off as a hardware reset leaves it, and a 68040's caches with it: only those tables kept I/O out of its data cache. Trashes d0.
mmuoff:
    move.w COLDKICK_OFF_MMU(a1),d0
    beq.b .left
    subq.w #KICKMMU_68030,d0
    bne.b .mmu040
    clr.l -(sp)
    machine 68030
    pmove (sp),tc
    pmove (sp),tt0
    pmove (sp),tt1
    machine 68000
    addq.l #4,sp
    bra.b .left
.mmu040
    moveq #0,d0
    machine 68040
    cpusha bc
    movec d0,cacr
    movec d0,tc
    movec d0,itt0
    movec d0,itt1
    movec d0,dtt0
    movec d0,dtt1
    machine 68000
.left
    rts
badsum:
    move.w #COLDKICK_BADSUM,COLDKICK_OFF_PROGRESS(a1)
    move.w #COLOUR_BADSUM,COLOR00
    moveq #COLDKICK_SUMMARK,d0
    bsr.b sendmark
    bra.b undo
escaped:
;waitframes answers with the progress code of whichever escape fired, so the two share everything below.
    move.w d0,COLDKICK_OFF_PROGRESS(a1)
    move.w #COLOUR_ESCAPE,COLOR00
    moveq #COLDKICK_ESCMARK,d0
    bsr.b sendmark
undo:
    moveq #COLDKICK_UNDOMARK,d0
    bsr.b sendmark
    bsr mmuoff
;Deliberately paints nothing: the colour that got here is the one that says WHY, and overwriting it would make a refused image and a requested escape look identical on a machine with no serial.
;Clearing ColdCapture does both halves of the undo at once: it disarms us, and it breaks the sysvar checksum that covers it, so the ROM rebuilds ExecBase instead of calling us again on the next reset.
    move.l $4.w,a0
    clr.l ColdCapture(a0)
;And the triple explicitly, rather than trusting the rebuild to take it: this is the path that exists to get the machine out, so it must leave nothing registered. A persistent kick sets these on every boot, and they sit outside the words the checksum covers, so nothing else here would clear them.
    clr.l KickMemPtr(a0)
    clr.l KickTagPtr(a0)
    clr.l KickCheckSum(a0)
;Into the bare reset just before the host ROM's start: a restart without one leaves a configured board outside autoconfig space, and its memory unlisted.
    move.l $f80004,a0 ;the start the host ROM's header names; a 256K ROM mirrors here too
    subq.l #2,a0
    jmp (a0)
;A register of the block at a3, its offset in d0, out in d0's low byte. Only the top nibble of a byte read there is the board's: the register's high one at its offset and its low one a4 further on, 2 in the Zorro II block and $100 in the Zorro III one. d1 and a0 are scratch.
cfgbyte:
    lea 0(a3,d0.w),a0
    moveq #-16,d1
    and.b (a0),d1
    move.b 0(a0,a4.l),d0
    lsr.b #4,d0
    or.b d1,d0
    rts
;Give any board still sitting in the autoconfig space the address the kick recorded for it, so an image in fast RAM is actually there by the time the checksum runs. The ROM does this itself only when it has to reach an old ExecBase inside the board, which is exactly the boot a persistent kick never gets -- MEASURED, $E80000 reads $E02A002A at ColdCapture on every second boot and $002A002A on every first one.
;Refused unless the size the board asks for matches a size the kick recorded, because the recorded table is the only thing that says where a board belongs, and a base written from a guess maps it over something else.
configboards:
    movem.l d0-d7/a0-a4,-(sp)
    moveq #0,d4 ;a bit per entry given out this boot, so identical boards take their entries in turn; bit 31: the board asking is Zorro III
    move.b COLDKICK_OFF_ZORRO3(a1),d7 ;the Zorro III boards still to come that the host has us look for at $FF000000
    lea KICKBLOCK_BOARDS(a1),a2
    cmp.l #KICKBOARD_MAGIC,(a2)
    bne .done
    tst.w KICKBOARD_COUNT(a2)
    beq .done
.board
    lea $e80000,a3
    lea 2.w,a4
.block
;Decoded rather than trusted: $C0 in er_Type's top bits is what says a Zorro II board is answering at all, and anything else is a configured board's floating bus.
    moveq #0,d0
    bsr cfgbyte
    move.b d0,d3 ;cfgbyte uses d1 as scratch, and the size is decoded from this after three more reads
    bclr #31,d4
    and.b #$c0,d0
    cmp.b #$c0,d0
    beq.b .known
;A Zorro III board, $80, only where the host asks: 1.3's ConfigChain stops at one and places nothing behind it, where 2.0 and later place it themselves.
    cmp.b #$80,d0
    bne .other
    tst.w COLDKICK_OFF_ZORRO3(a1)
    beq .done
    bset #31,d4
.known
;er_Manufacturer and er_Product, which together say WHICH board is asking. Size cannot: two boards of the same size are indistinguishable by it and would be handed each other's address, silently.
;Inverted where er_Type is not. The whole rom portion is stored in one's complement except that one field, which configregs.h and ReadExpansionRom's autodoc both state outright.
    moveq #0,d5
    moveq #$04,d0
    bsr cfgbyte
    not.b d0
    move.b d0,d5 ;er_Product
    moveq #0,d6
    moveq #$10,d0
    bsr cfgbyte
    not.b d0
    move.b d0,d6
    lsl.w #8,d6
    moveq #$14,d0
    bsr cfgbyte
    not.b d0
    move.b d0,d6 ;er_Manufacturer, its high byte then its low
;No board's manufacturer is 0, which is what a block nothing drives comes to where its bus reads as ones.
    tst.w d6
    beq .other
;The size it is asking for, from er_Type's low three bits. Zero means eight megabytes, which is the one entry in this encoding that is not the obvious one.
    moveq #7,d0
    and.b d3,d0
    lea sizes(pc),a0
    lsl.w #2,d0
    move.l (a0,d0.w),d0
    lea KICKBOARD_FIRST(a2),a0
    move.w KICKBOARD_COUNT(a2),d3
    moveq #0,d2
.scan
    btst d2,d4
    bne.b .next
;An entry the host recorded with no ConfigDev behind it carries zero in both identity fields, and is skipped outright rather than merely failing to match: memory no board provides must never be given an address, and leaving that to "no real board reports zero" would rest on a bus read we do not control.
    tst.w KICKBOARD_MANUFACTURER(a0)
    beq.b .next
;All three must agree, which is what tells two boards of the same size apart.
    cmp.w KICKBOARD_MANUFACTURER(a0),d6
    bne.b .next
    cmp.w KICKBOARD_PRODUCT(a0),d5
    bne.b .next
;A Zorro III board spreads its size over er_Type, er_Flags and a sub-size, so its identity and its turn alone pick the entry.
    tst.l d4
    bmi.b .found
    cmp.l KICKBOARD_SIZE(a0),d0
    beq.b .found
.next
    lea KICKBOARD_ENTRY(a0),a0
    addq.w #1,d2
    subq.w #1,d3
    bne.b .scan
    bra .done ;nothing recorded matches this board, so we do not know where it belongs and will not invent an address
.found
    bset d2,d4
    move.l KICKBOARD_BASE(a0),d2
    swap d2 ;the base address byte, bits 16-23 of where the board goes, is now the low byte
    tst.l d4
    bpl.b .zorro2
;As expansion.library 37 writes it: bits 23-16 as a byte, which the board only holds, then bits 31-16 as the word that places it.
    move.b d2,$48(a3)
    move.w d2,$44(a3)
    subq.b #1,d7
    bra.b .placed
.zorro2
;Written twice, which is what lets one sequence serve both nibble-wide and byte-wide boards: the low nibble first to ec_BaseAddress+2 in D15-D12, then the whole byte to ec_BaseAddress in D15-D8, which is the write that latches. Commodore's own libraries/configregs.h states this ordering; reversed it fails silently on a nibble-wide board and looks correct on every other.
    move.b d2,d3
    lsl.b #4,d3
    move.b d3,$4a(a3)
    move.b d2,$48(a3)
.placed
    addq.w #1,COLDKICK_OFF_CONFIGURED(a1)
    move.w #COLDKICK_STEP_CONFIGURED,COLDKICK_TRAIL+COLDKICK_TRAIL_STEP.w
    moveq #COLDKICK_CONFIGMARK,d0
    bsr.b sendmark
;A configured board shifts out of the space and the next one appears, so the walk continues until nothing answers or no entry is left to match, every entry being given out once.
    bra .board
.other
;Nothing asks in the Zorro II block. An A3000's or A4000's Zorro III boards ask in a block of their own, read only while one the host counted is still to come: an address nothing answers there may be a bus error.
    move.l a3,d0
    bmi.b .done
    tst.b d7
    ble.b .done
    lea $ff000000,a3
    lea $100.w,a4
    bra .block
.done
;THE RESTORE MUST MATCH THE SAVE. It read d0-d4 against a d0-d6 save, so eight bytes stayed on the stack and the rts took a1, the kick block base, for its return address: the stub jumped back into its own entry and did it for ever. MEASURED 2026-09-18, once markers were added either side of this call: K W K W with no B between. d5 and d6 came in with the board identity matching, and widening the save without the restore is what did it.
    movem.l (sp)+,d0-d7/a0-a4
    rts
sizes:
    dc.l $800000,$10000,$20000,$40000,$80000,$100000,$200000,$400000
;A byte straight out of SERDAT, and deliberately NOT exec's Debug(): at ColdCapture there is no task and no stack Debug() can use, and calling it kills the machine -- measured, a blink and a reset with no debugger at all. This needs nothing but the SERPER already set, and the host sees it however far the boot afterwards gets. d0 = the byte; it returns once the byte has left the shifter, since undo's reset stops Paula mid-byte.
sendmark:
    tst.w COLDKICK_OFF_DEBUG(a1)
    beq.b .done
    and.w #$ff,d0
    or.w #$0100,d0 ;the stop bit an 8-bit byte needs
    move.w d0,SERDAT
.drain
    btst #4,SERDATR ;TSRE, bit 12 of the word; the write cleared it
    beq.b .drain
.done
    rts
;One wait counting the beam reaching line 0 or 256, twice a frame, shared by the opening escape window and the delay between checksum retries, so a machine that is still retrying is exactly as reachable as one that has not started. d2 = counts in, d0 = 0 out for a window that simply expired, or the progress code of whichever escape fired.
;The left button counts only with the right one up: both held through a reset is how 3.x's early startup menu is asked for.
;ESC counts as the press CIA-A's SDR still holds, with no ICR read and no handshake, so a window nobody uses leaves the keyboard and the CIA as it found them.
waitframes:
    move.w #$ff00,POTGO ;the pot pins driven high, so a held right button reads low in POTINP
    moveq #0,d1
.frame
;RBF latches until INTREQ is written, so polling once per spin of the beam wait cannot miss a byte.
;A byte that is NOT ours is cleared and ignored: 0x7f is poked at boot to catch optdebug and 0xed to wake setrbf, and neither may abort a kick.
    move.w SERDATR,d3
    btst #14,d3
    beq.b .noserial
    move.w #INTF_RBF,INTREQ
    cmp.b COLDKICK_OFF_ESCAPE+1(a1),d3
    beq.b .character
.noserial
    cmpi.b #ESCAPEKEY,CIAASDR
    beq.b .key
;The line's low eight bits alone, read as the register's high byte, which costs no mask: the stub must end before the board table.
    tst.b VHPOSR
    bne.b .frame ;wait for the beam to reach line 0 or 256, both of which VHPOSR shows as 0
.online
    tst.b VHPOSR
    beq.b .online ;and to leave it again, so each such line counts once
    addq.w #1,d1
    btst #6,CIAAPRA
    bne.b .noleft ;left button up, active low, the same test bootblock_optdebug makes
    btst #10,POTINP
    bne.b .left ;right button up
.noleft
    moveq #0,d1
.left
    cmpi.w #COLDKICK_BUTTONFRAMES,d1
    bhs.b .button
    subq.w #1,d2
    bne.b .frame
    moveq #0,d0
    bra.b .potgo
.key
    moveq #COLDKICK_KEY,d0
    bra.b .potgo
.character
    moveq #COLDKICK_CHARACTER,d0
    bra.b .potgo
.button
    moveq #COLDKICK_BUTTON,d0
.potgo
    clr.w POTGO ;the pot pins back to inputs, as the reset left them
    rts
;a0 = the image, d0 = its size: d0 and d1 = the check COLDKICK_OFF_METHOD names. Leaves a1 and d2-d7 alone.
imagecheck:
    tst.w COLDKICK_OFF_METHOD(a1)
    beq fletcher64w
    move.l a1,-(sp)
    move.l COLDKICK_OFF_TABLES(a1),a1
    moveq #0,d1
    bsr crc32sliced_cpu
    moveq #0,d1
    move.l (sp)+,a1
    rts
    include "fletcher64w.i"
    include "crc32sliced_cpu.i"
