;The fault recorder, as a module loadmodule installs with no special-casing at all. It carries a BlizKick module header -- bkm_ID, flags, and a Resident whose pointers are offsets from the Resident itself -- so the host path already built and proven against BlizKick's own MoveVBR loads it unchanged, and this needs no hunk assembler that the rest of the build does not already have.
;Its whole value is being EARLY: rt_Pri is above expansion.library's 110 so the vectors are in place before anything else the kick installs can run, where the copy inside kickresident hooked them only after the memory work and caught the ciaa.resource fault by luck of it arriving seconds later.
    include "stublayout.i"
;How many of faulttable's entries to install. The record always carries slots for all of them, so this changes no offset and needs no layout change -- it exists so a boot-breaking vector can be ATTRIBUTED by bisection rather than guessed at, which is the mistake that widened the set in one step.
    ifnd KICKFAULT_HOOKED
KICKFAULT_HOOKED equ KICKFAULT_VECTORS
    endc
SERDAT equ $dff030
COLOR00 equ $dff180
AlertData equ 74
ThisTask equ 276
LastAlert equ 514
ln_Type equ 8
ln_Pri equ 9
ln_Name equ 10
tc_SPLower equ 58
tc_SPUpper equ 62
SysStkUpper equ 54
SysStkLower equ 58
SERDATR equ $dff018
start:
    dc.l BKMODULE_ID
    dc.w 0 ;bkm_Flags: neither SingleMode nor ReplaceMode, since nothing in ROM shares this name
romtag:
    dc.w $4afc
    dc.l 0 ;rt_MatchTag, which the host biases to this Resident's own address
    dc.l endskip-romtag
    dc.b 1 ;RTF_COLDSTART
    dc.b 1 ;version
    dc.b 0 ;NT_UNKNOWN, matching the ROM residents that merely run code
    dc.b KICKFAULT_PRI
    dc.l name-romtag
    dc.l idstring-romtag
    dc.l init-romtag
endskip:
;The record. Its magic is assembled in rather than written on the first fault, so the host can FIND it in a module it did not place itself; whether anything was caught is what the count says.
record:
    dc.l KICKFAULT_MAGIC
    dc.w 0 ;count
    dc.w 0 ;vector
    dc.l 0 ;ssp
    dcb.b KICKFAULT_FRAMESIZE,0
    dcb.b 60,0 ;d0-d7/a0-a6 as the entry found them
    dcb.l KICKFAULT_VECTORS,0 ;the handlers displaced, one per vector, to chain to
    dc.l 0 ;SysBase as the fault found it, which is what settled the double-add crash
;Bank 1: what the PREVIOUS boot was still holding a guru about, which bank 0 cannot see because the boot that faults is not the boot that reports. Recorded raw rather than interpreted: the one offset that would name the alert outright is unverified, and guessing it has been wrong twice already.
    dc.w 1 ;flags, bit 0: clear the pending alert once recorded. Set by default, and the host can clear it.
    dc.l 0 ;what address 0 held
    dc.l 0 ;ExecBase+AlertData
    dc.l 0 ;ThisTask
    dc.l 0 ;the task the fault happened in
    dc.b 0,0 ;its ln_Type and ln_Pri
    dc.l 0 ;its ln_Name, kept as a pointer since the string may be gone by the time this is read
    dc.l 0,0 ;its tc_SPLower and tc_SPUpper, which say whether the SSP was even inside it
    dc.l 0,0 ;SysStkUpper and SysStkLower, the stack the SSP actually belongs to on a supervisor fault
    dc.l 0,0 ;LastAlert's first two longwords, since AlertData measured zero and the number is somewhere
init:
    movem.l d0-d2/a0-a4,-(sp)
    lea record(pc),a1
    lea KICKFAULT_OFF_ORIG(a1),a2
;The vectors are named by faulttable, which also carries each entry's offset -- see the note there.
    lea faulttable(pc),a3
    moveq #KICKFAULT_HOOKED-1,d2
.hook
;Cleared EVERY time round: hookone returns with the displaced handler in d0, and move.b only replaces the low byte, so a stale high word here builds a wild a0 and the install writes our pointer into it.
    moveq #0,d0
    move.b (a3)+,d0
    lsl.w #2,d0
    movea.l d0,a0 ;the vector's own address, since the set is not contiguous
;The entry's own offset, which the ASSEMBLER computed from the labels. Striding by a hand-written size is what broke this: the branch below assembles short, so the entries are 10 bytes where the constant said 12, and vectors 3, 4 and 11 were installed 2, 4 and 6 bytes into the middle of an instruction. See faulttable.
    moveq #0,d1
    move.b (a3)+,d1
    lea faultentries(pc),a4
    adda.w d1,a4
    bsr.b hookone
    dbra d2,.hook
    moveq #KICKFAULT_MARK,d0
    bsr sendmark
    bsr.b takeguru
    movem.l (sp)+,d0-d2/a0-a4
    moveq #0,d0
    rts
;A deadend alert reboots the machine itself and the guru is drawn by the boot AFTER the crash, from LastAlert. So the flag to clear is LastAlert, and this makes alert.hook's own test: it compares ExecBase+514 against $FFFFFFFF and draws nothing when they match. Disassembled identically at $FC3138, $F83AB2 and $F8366C.
;THE MARKER AT ADDRESS 0 IS NOT THE FLAG, and testing it here cannot work on 1.3 at all: 34.5's cold start clears it at $FC3112, in the same branch that consumes it, so no resident ever sees it.
;Clearing the flag also removes a circuit breaker -- a machine that gurus every cycle then loops instead of stopping -- so it is announced first, on the screen and on the wire, and only then cleared.
takeguru:
    move.l $4.w,a0
    move.l LastAlert(a0),d0
    addq.l #1,d0 ;$ffffffff+1 is zero, which is alert.hook's test written without a literal
    bne.b .pending
    rts
.pending
    move.l $0.w,KICKFAULT_OFF_HELP(a1) ;kept as evidence that the alert path ran, never as the gate
    move.l AlertData(a0),KICKFAULT_OFF_ALERTDATA(a1)
    move.l ThisTask(a0),KICKFAULT_OFF_GURUTASK(a1)
    move.l LastAlert(a0),KICKFAULT_OFF_LASTALERT(a1)
    move.l LastAlert+4(a0),KICKFAULT_OFF_LASTALERT+4(a1)
    move.w #KICKFAULT_GURUCOLOUR,COLOR00
    moveq #KICKFAULT_GURUMARK,d0
    bsr.b sendmark
    bset #KICKFAULT_FLAGBIT_TOOK,KICKFAULT_OFF_FLAGS+1(a1)
    btst #KICKFAULT_FLAGBIT_CLEAR,KICKFAULT_OFF_FLAGS+1(a1)
    beq.b .none
    moveq #-1,d0
    move.l d0,LastAlert(a0)
.none
    rts
;Never keep OUR OWN handler as the thing to chain to. Exec rebuilds these vectors on every boot, but a vector that ever survived one would make the chain call itself forever, which hangs where the fault it was catching would merely have crashed.
hookone:
    move.l (a0),d0
    cmp.l a4,d0
    beq.b .keep
    move.l d0,(a2)
.keep
    addq.l #4,a2
    move.l a4,(a0)
    rts
;One entry point per vector, carrying its own index, because a plain 68000 puts NO vector number in its bus and address error frames -- the same reason settrap.S pushes one rather than reading the frame.
;The longword reserved before the registers is what the chain returns through: once the registers are restored there is none left to hold an address, and an rts through that slot leaves the stack pointer exactly at the exception frame, which is where the old handler has to find it.
faultentry macro
    subq.l #4,sp
    movem.l d0-d7/a0-a6,-(sp)
    moveq #\1,d0
    bra.w faultcommon
    endm
faultentries:
fault2:
    faultentry 0
fault3:
    faultentry 1
fault4:
    faultentry 2
fault11:
    faultentry 3
fault10:
    faultentry 4
fault5:
    faultentry 5
fault6:
    faultentry 6
fault7:
    faultentry 7
fault14:
    faultentry 8
fault15:
    faultentry 9
fault24:
    faultentry 10
;THE SET IS settrap.S's, which was vetted on hardware on 2026-08-22: every fault vector exec leaves on its ladder, minus what cannot fire or is not ours. Deriving a second set here was how this module ended up hooking four vectors and trusting none.
;VECTOR 8 IS OUT, and not because of the stride bug: with the install already fixed, hooking it still put the machine in a reboot loop -- K H F M A, then K C H F G M A over and over, our own recorder catching each cycle's guru. $F805BA installs Supervisor()'s own entry there, so exec walks through vector 8 in ordinary control flow and chaining it is fatal.
;VECTOR 9 IS OUT because ROM-Wack owns the trace vector outright on 2.04, and hooking all of 2..11 put the machine in a boot loop that its own guru named, 8000 0009. 5, 6 and 7 were tarred by that same run and are back in: divide by zero, CHK and TRAPV are genuine faults, not control flow.
;VECTOR 10 IS IN because a running 2.04 has it odd: this module displaces its even default, $F809F2, on the rig as in fs-uae, but by the time 2.04 is up it reads $F809F3 (what sets the bit is not located; SetPatch 37.28 clears it), and an unhooked Line A then takes an address error on the fetch, which is exactly what this module's first honest record was, $001809F3 accessed on an image based at $180000.
;VECTOR NUMBER AND ENTRY OFFSET IN ONE TABLE, both written by the assembler from the labels themselves, so no constant can drift from the code the way KICKFAULT_ENTRYSIZE did. The entries may be any size now.
;ORDERED BY WHAT IS PROVEN, because KICKFAULT_HOOKED installs a PREFIX of this table. The first four are the set that booted before today; 10 follows because an unhooked one disguises a Line A as an address error; then the arithmetic faults, then the three that have never been raised here at all.
faulttable:
    dc.b 2,fault2-faultentries
    dc.b 3,fault3-faultentries
    dc.b 4,fault4-faultentries
    dc.b 11,fault11-faultentries
    dc.b 10,fault10-faultentries
    dc.b 5,fault5-faultentries
    dc.b 6,fault6-faultentries
    dc.b 7,fault7-faultentries
    dc.b 14,fault14-faultentries
    dc.b 15,fault15-faultentries
    dc.b 24,fault24-faultentries
    even
faultcommon:
    lea record(pc),a1
    lea 64(sp),a2 ;the exception frame, which stays exactly as it was
    addq.w #1,KICKFAULT_OFF_COUNT(a1)
;WHICH entry caught it, as a letter from '@', sent before anything else can go wrong. A machine that faults and then gurus stops answering, and the record is unreadable until somebody resets it by hand -- so the one fact worth having early is which vector this was, and the wire is the only channel that early.
;d0 is the entry index and .chain still needs it, hence the save; a2 was taken before the push.
    move.l d0,-(sp)
    addi.b #KICKFAULT_CAUGHTBASE,d0
    bsr.b sendmark
    move.l (sp)+,d0
    cmp.w #1,KICKFAULT_OFF_COUNT(a1)
    bne.b .chain ;the first fault is the one worth keeping; later ones only add to the count
;The vector number comes from the table, not from the index plus two: the set is not contiguous.
    move.w d0,d1
    add.w d1,d1 ;the table is (vector, entry offset) pairs, so the vector for entry N is at 2N
    lea faulttable(pc),a3
    move.b (a3,d1.w),d1
    and.w #$ff,d1
    move.w d1,KICKFAULT_OFF_VECTOR(a1)
    move.l a2,KICKFAULT_OFF_SSP(a1)
    move.l $4.w,KICKFAULT_OFF_SYSBASE(a1)
    lea KICKFAULT_OFF_FRAME(a1),a3
    move.l a2,a4
    moveq #KICKFAULT_FRAMESIZE/4-1,d1
.frame
    move.l (a4)+,(a3)+
    dbra d1,.frame
    lea KICKFAULT_OFF_REGS(a1),a3
    move.l sp,a4
    moveq #14,d1
.regs
    move.l (a4)+,(a3)+
    dbra d1,.regs
;Which task was running, and enough of its TCB to name it. Guarded, because by here the machine is already executing garbage and a null or odd ThisTask would fault again INSIDE the handler, which turns a crash that records itself into one that does not.
    move.l $4.w,a3
    move.l SysStkUpper(a3),KICKFAULT_OFF_SYSSTKUPPER(a1)
    move.l SysStkLower(a3),KICKFAULT_OFF_SYSSTKLOWER(a1)
    move.l ThisTask(a3),d1
    move.l d1,KICKFAULT_OFF_TASK(a1)
    beq.b .chain
    btst #0,d1
    bne.b .chain
    movea.l d1,a3
    move.b ln_Type(a3),KICKFAULT_OFF_TASKTYPE(a1)
    move.b ln_Pri(a3),KICKFAULT_OFF_TASKPRI(a1)
    move.l ln_Name(a3),KICKFAULT_OFF_TASKNAME(a1)
    move.l tc_SPLower(a3),KICKFAULT_OFF_SPLOWER(a1)
    move.l tc_SPUpper(a3),KICKFAULT_OFF_SPUPPER(a1)
.chain
    lsl.w #2,d0
    lea KICKFAULT_OFF_ORIG(a1),a2
    move.l (a2,d0.w),60(sp)
    movem.l (sp)+,d0-d7/a0-a6
    rts
;A byte out of SERDAT, the only witness that exists at RTF_COLDSTART. Unconditional here, unlike the stub's: a module the host chose to load is one the host wants to hear from.
sendmark:
    move.w SERDATR,d1
    btst #13,d1
    beq.b sendmark
    and.w #$ff,d0
    or.w #$0100,d0
    move.w d0,SERDAT
    rts
name:
    dc.b "kickfault",0
idstring:
    dc.b "kickfault 1.0",13,10,0
    even
