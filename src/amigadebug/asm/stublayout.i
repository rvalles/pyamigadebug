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
CALLSTACKSIZE equ 1024 ;ten times the measured high-water for a session of exec calls
TRAP_MAGIC equ $54524150 ;TRAP
TRAP_STUBSIZE equ 20
TRAP_OFF_CAUSE equ 2 ;the pushed vector number, since a plain 68000 puts none in its frame
TRAP_OFF_ENTRY equ 8
TRAP_OFF_MAGIC equ 12
TRAP_OFF_ORIG equ 16
KICKMASK equ $FFF80000 ;kickstart images are 512K and 512K-aligned, in ROM or soft-kicked into RAM
