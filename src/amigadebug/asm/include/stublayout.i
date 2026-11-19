;The one place the two stub layouts live, so the tools that BUILD a stub and the tools that READ one cannot drift apart.
;src/amigadebug/stublayout.py mirrors this for the host side, and helpers/checkstublayout.py fails the build when the two disagree.
;A stale size here is not cosmetic: unsetnmi.S and the host's traps unhook both hand one to FreeMem.
;setnmi.S, settrap.S and bootblock_optdebug.S still lay their templates out with labels, and assert against these rather than take them on trust.
;MAGIC leads the data in both, so a field added later appends at the end and no tool's identity check moves.
NMI_MAGIC equ $4E4D4921 ;NMI!
NMI_STUBSIZE equ 58
NMI_OFF_COUNTOP equ 20 ;the bounce counter's absolute operand, patched at install
NMI_OFF_ENTRY equ 34 ;the jmp's target, patched at install
NMI_OFF_MAGIC equ 38
NMI_OFF_ORIG equ 42
NMI_OFF_COUNT equ 46
NMI_OFF_STACK equ 50
NMI_OFF_STACKSIZE equ 54
;snippet/nmiarm.S appended where ROM-Wack zeroes VBR (a 68010+ below exec 47); the jmp then targets NMI_OFF_ARM, which goes on to NMI_OFF_REALENTRY.
NMI_OFF_ARM equ 58
NMI_OFF_RESTORE equ 118 ;what the level-3 vector at 0 holds while armed
NMI_OFF_REALENTRY equ 190
NMI_OFF_HELD equ 194
NMI_OFF_SNAP equ 198 ;vectors 2 to 63 at 0, past the copied image
NMI_ARMSIZE equ 446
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
;arossad.S, the entry stub for AROS's own debugger. Unlike the two above nothing in it is patched at install, so the host writes it verbatim and these are read offsets only.
;The jump table and the data lead the stub so that editing its body cannot move any of them.
AROS_MAGIC equ $41534144 ;ASAD
AROS_STUBSIZE equ 244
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
AROS_OFF_HELDVBR equ 232 ;VBR as an entry found it moved, held at 0 until the hand-back; 0 when nothing is held
AROS_OFF_GIVEVBR equ 236 ;set by the host to the held VBR just before its hand-back, which the exit puts back and clears
AROS_OFF_VBRTAG equ 240
AROS_FRAME_REGS equ 0 ;d0-d7 then a0-a6, 15 longwords, in ascending order
AROS_FRAME_SR equ 60 ;SR and PC sit here for every frame format; only the total size varies
AROS_FRAME_PC equ 62
