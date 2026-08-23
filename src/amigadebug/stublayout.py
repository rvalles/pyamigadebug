#The one place the two stub layouts live on the host side, mirroring src/amigadebug/asm/stublayout.i.
#helpers/checkstublayout.py fails the asm build when the two disagree, and pins the template against the assembled artifact rather than against the other source.
#A stale size here is not cosmetic: removenmi() and unhooktraps() both hand one to FreeMem.
#MAGIC leads the data in both stubs, so a field added later appends at the end and no tool's identity check moves.
#A kickstart image is 512K and 512K aligned, in ROM or soft-kicked into RAM.
KICKMASK = 0xFFF80000
NMIMAGIC = 0x4E4D4921
NMISTUBSIZE = 58
(NMI_COUNTOP, NMI_ENTRYOP, NMI_MAGIC, NMI_ORIG, NMI_COUNT, NMI_STACK, NMI_STACKSIZE) = (20, 34, 38, 42, 46, 50, 54)
NMITEMPLATE = bytes.fromhex("08170000671408170001670e08170002670852b9deadbeef4e732f3c0000001f4ef9deadbeef4e4d4921" + "00" * 16)
#Ten times the measured high-water for a session of exec calls, since from an NMI entry the interrupted task's own stack cannot be borrowed.
CALLSTACKSIZE = 1024
TRAPMAGIC = 0x54524150
TRAPSTUBSIZE = 20
(TRAP_MAGIC, TRAP_ORIG) = (12, 16)
