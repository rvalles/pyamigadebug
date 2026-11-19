#The one place the two stub layouts live on the host side, mirroring src/amigadebug/asm/include/stublayout.i.
#helpers/checkstublayout.py fails the asm build when the two disagree, and pins the template against the assembled artifact rather than against the other source.
#A stale size here is not cosmetic: removenmi() and unhooktraps() both hand one to FreeMem.
#MAGIC leads the data in both stubs, so a field added later appends at the end and no tool's identity check moves.
#A kickstart image is 512K and 512K aligned, in ROM or soft-kicked into RAM.
KICKMASK = 0xFFF80000
NMIMAGIC = 0x4E4D4921
NMISTUBSIZE = 58
(NMI_COUNTOP, NMI_ENTRYOP, NMI_MAGIC, NMI_ORIG, NMI_COUNT, NMI_STACK, NMI_STACKSIZE) = (20, 34, 38, 42, 46, 50, 54)
NMITEMPLATE = bytes.fromhex("08170000671408170001670e08170002670852b9deadbeef4e732f3c0000001f4ef9deadbeef4e4d4921" + "00" * 16)
#nmiarm.o appended where ROM-Wack zeroes VBR: the jmp targets NMI_ARM, and the level-3 vector at 0 holds NMI_RESTORE while armed.
(NMI_ARM, NMI_RESTORE, NMI_REALENTRY, NMI_HELD, NMI_SNAP) = (58, 118, 190, 194, 198)
NMIARMSIZE = 446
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
AROSSTUBSIZE = 244
(AROS_NMI, AROS_TRAP, AROS_TRACE, AROS_PROMOTE, AROS_MAGIC, AROS_FRAME, AROS_CAUSE, AROS_USP, AROS_COUNT, AROS_BOUNCE, AROS_ORIGNMI, AROS_ORIGTRAP, AROS_ORIGTRACE, AROS_STACK, AROS_STACKSIZE, AROS_RETURN) = (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 90)
#After the code, so an older build's offsets above stay readable: VBR held by an entry, the value the host gives back at its hand-back, and the tag a build without them lacks.
AROSVBRTAG = 0x41564252
(AROS_HELDVBR, AROS_GIVEVBR, AROS_VBRTAG) = (232, 236, 240)
#Within the frame the stub builds: d0-d7 then a0-a6 ascending, and SR and PC where every frame format puts them.
(AROSFRAME_REGS, AROSFRAME_SR, AROSFRAME_PC) = (0, 60, 62)
