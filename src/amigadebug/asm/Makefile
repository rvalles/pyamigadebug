as = vasmm68k_mot
asflags = -Fbin -phxass #-quiet
hunkflags = -Fhunkexe -kick1hunks -phxass
prepbb = ../../../helpers/bootblock_prepare.py
checkpic = ../../../helpers/checkpic.py
checkstublayout = ../../../helpers/checkstublayout.py
#All the -Fbin; they get copied/run at arbitrary addr w/o relocation. The hunk tools are relocated by the loader.
picsources = arossad.S debug.S orange.S debugloop.S crc16.S crc16_xmodem.S crc32_nolut.S crc32.S memrecv.S memsend.S memsend_bne.S floppyxfer.S flashid.S flashprog.S flasherase.S floppystep.S bootblock_dos.S bootblock_debug.S bootblock_optdebug.S bootblock_strapexit.S bootblock_warmdos.S bootblock_noboot.S
.PHONY: all piccheck layoutcheck
#all leads because the first target is what a bare make builds: with piccheck first, make ran the checks and built nothing.
all: piccheck arossad.o debug.o debug maybedebug setrbf unsetrbf checkrbf rbfstatus softreset hardreset setnmi unsetnmi checknmi nmistatus settrap unsettrap checktrap trapstatus orange.o debugloop.o crc16.o crc16_xmodem.o crc32_nolut.o crc32c_nolut.o crc32.o crc32c.o memrecv.o memsend.o memsend_bne.o bootblock_dos.dd bootblock_debug.dd bootblock_optdebug.dd bootblock_debugstrap.dd bootblock_strapexit.dd bootblock_warmdos.dd bootblock_noboot.dd floppyxfer.o flashid.o flashprog.o flasherase.o floppystep.o
	@$(MAKE) --no-print-directory layoutcheck
piccheck:
	@echo "* checking every -Fbin source is position independent..."
	@python3 $(checkpic) --as $(as) --flags "$(asflags)" $(picsources)
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -Dcrc32c" crc32.S crc32_nolut.S
layoutcheck: stublayout.i bootblock_optdebug.dd arossad.o
	@echo "* checking the stub layouts agree with the host's and with the assembled stubs..."
	@python3 $(checkstublayout) --include stublayout.i --module ../stublayout.py --artifact bootblock_optdebug.dd --arossad arossad.o
arossad.o: arossad.S stublayout.i
	@echo "* assembling arossad (entry stub for AROS's own debugger, which builds the frame AROS will not give us)..."
	$(as) $(asflags) $< -o $@
debug.o: debug.S
	@echo "* assembling debug (snippet to re-enter the debugger after a call)..."
	$(as) $(asflags) $< -o $@
debug: debug.S
	@echo "* assembling debug (cli/wb tool to just enter the debugger)..."
	$(as) $(hunkflags) $< -o $@
maybedebug: maybedebug.S
	@echo "* assembling maybedebug (cli tool for s:startup-sequence: enters the debugger only if address 0 was armed)..."
	$(as) $(hunkflags) $< -o $@
setrbf: setrbf.S stublayout.i
	@echo "* assembling setrbf (cli tool to install a serial-triggered debugger entry, then exit)..."
	$(as) $(hunkflags) $< -o $@
unsetrbf: unsetrbf.S stublayout.i
	@echo "* assembling unsetrbf (cli tool to undo setrbf, restoring the vector and freeing everything it took)..."
	$(as) $(hunkflags) $< -o $@
checkrbf: checkrbf.S stublayout.i
	@echo "* assembling checkrbf (cli tool to report whether the RBF vector holds a setrbf entry)..."
	$(as) $(hunkflags) $< -o $@
rbfstatus: rbfstatus.S
	@echo "* assembling rbfstatus (cli tool to print who owns the serial port, as misc.resource records it)..."
	$(as) $(hunkflags) $< -o $@
softreset: softreset.S
	@echo "* assembling softreset (cli/wb tool to reset like the Ctrl-Amiga-Amiga combo)..."
	$(as) $(hunkflags) $< -o $@
hardreset: hardreset.S
	@echo "* assembling hardreset (cli/wb tool to force a cold reboot via corrupting execbase)..."
	$(as) $(hunkflags) $< -o $@
setnmi: setnmi.S stublayout.i arosdetect.i arossad.o
	@echo "* assembling setnmi (cli/wb tool to point the level-7 vector at this ROMs debugger NMI entry, RomWack stub or SADs own)..."
	$(as) $(hunkflags) $< -o $@
settrap: settrap.S stublayout.i arosdetect.i
	@echo "* assembling settrap (cli/wb tool to point the fault vectors at the debugger, so a crash keeps its frame)..."
	$(as) $(hunkflags) $< -o $@
unsettrap: unsettrap.S stublayout.i
	@echo "* assembling unsettrap (cli tool to undo settrap, restoring each vector and freeing its stub)..."
	$(as) $(hunkflags) $< -o $@
checktrap: checktrap.S stublayout.i
	@echo "* assembling checktrap (cli tool to report whether the fault vectors hold a debugger entry)..."
	$(as) $(hunkflags) $< -o $@
trapstatus: trapstatus.S stublayout.i
	@echo "* assembling trapstatus (cli tool to print each fault vector and whether it is a settrap stub)..."
	$(as) $(hunkflags) $< -o $@
unsetnmi: unsetnmi.S stublayout.i
	@echo "* assembling unsetnmi (cli/wb tool to undo setnmi, freeing a RomWack stub or pointing back at SADs RTE)..."
	$(as) $(hunkflags) $< -o $@
checknmi: checknmi.S stublayout.i
	@echo "* assembling checknmi (cli/wb tool to report whether the level-7 vector holds a debugger NMI entry)..."
	$(as) $(hunkflags) $< -o $@
nmistatus: nmistatus.S stublayout.i
	@echo "* assembling nmistatus (cli tool to print the level-7 vector and which debugger NMI entry it holds)..."
	$(as) $(hunkflags) $< -o $@
floppystep.o: floppystep.S floppystep.i
	@echo "* assembling floppystep (snippet to step a drive's head, for reaching a Gotek's direct access cylinder)..."
	$(as) $(asflags) $< -o $@
orange.o: orange.S
	@echo "* assembling orange (set COLOR0 infinite loop)..."
	$(as) $(asflags) $< -o $@
debugloop.o: debugloop.S
	@echo "* assembling debugloop (SAD timeout workaround)..."
	$(as) $(asflags) $< -o $@
crc16.o: crc16.S
	@echo "* assembling crc16 (CRC-16/KERMIT)..."
	$(as) $(asflags) $< -o $@
crc16_xmodem.o: crc16_xmodem.S
	@echo "* assembling crc16_xmodem (CRC-16/XMODEM)..."
	$(as) $(asflags) $< -o $@
crc32.o: crc32.S
	@echo "* assembling crc32 (CRC-32/ISO-HDLC)..."
	$(as) $(asflags) $< -o $@
crc32c.o: crc32.S
	@echo "* assembling crc32c (CRC-32/ISCSI)..."
	$(as) $(asflags) $< -Dcrc32c -o $@
crc32_nolut.o: crc32_nolut.S
	@echo "* assembling crc32 w/o lut (CRC-32/ISO-HDLC)..."
	$(as) $(asflags) $< -o $@
crc32c_nolut.o: crc32_nolut.S
	@echo "* assembling crc32c w/o lut (CRC-32/ISCSI)..."
	$(as) $(asflags) $< -Dcrc32c -o $@
memsend.o: memsend.S
	@echo "* assembling memory send w/dbra loop..."
	$(as) $(asflags) $< -o $@
memsend_bne.o: memsend_bne.S
	@echo "* assembling memory send w/movl+bne loop..."
	$(as) $(asflags) $< -o $@
memrecv.o: memrecv.S
	@echo "* assembling memory receive..."
	$(as) $(asflags) $< -o $@
bootblock_dos.o: bootblock_dos.S
	@echo "* assembling bootblock that returns with d0=0 a0=dos_init..."
	$(as) $(asflags) $< -o $@
bootblock_dos.dd: bootblock_dos.o
	@echo "* preparing bootblock that returns with d0=0 a0=dos_init..."
	$(prepbb) $< $@
bootblock_debug.o: bootblock_debug.S
	@echo "* assembling bootblock that calls debug..."
	$(as) $(asflags) $< -o $@
bootblock_debug.dd: bootblock_debug.o
	@echo "* preparing bootblock that calls debug..."
	$(prepbb) $< $@
bootblock_optdebug.o: bootblock_optdebug.S stublayout.i
	@echo "* assembling bootblock that optionally calls debug..."
	$(as) $(asflags) $< -o $@
bootblock_optdebug.dd: bootblock_optdebug.o
	@echo "* preparing bootblock that optionally calls debug..."
	$(prepbb) $< $@
bootblock_debugstrap.o: bootblock_debugstrap.S
	@echo "* assembling bootblock that calls debug and lets it steer the strap..."
	$(as) $(asflags) $< -o $@
bootblock_debugstrap.dd: bootblock_debugstrap.o
	@echo "* preparing bootblock that calls debug and lets it steer the strap..."
	$(prepbb) $< $@
bootblock_strapexit.o: bootblock_strapexit.S
	@echo "* assembling bootblock that causes strap to actually return..."
	$(as) $(asflags) $< -o $@
bootblock_strapexit.dd: bootblock_strapexit.o
	@echo "* preparing bootblock that causes strap to actually return..."
	$(prepbb) $< $@
bootblock_warmdos.o: bootblock_warmdos.S
	@echo "* assembling bootblock that causes strap to actually return and start dos via WarmCapture()..."
	$(as) $(asflags) $< -o $@
bootblock_warmdos.dd: bootblock_warmdos.o
	@echo "* preparing bootblock that causes strap to actually return and start dos via WarmCapture()..."
	$(prepbb) $< $@
bootblock_noboot.dd: bootblock_noboot.S
	@echo "* assembling bootblock that AmigaOS won't recognize as bootable..."
	$(as) $(asflags) $< -o $@
floppyxfer.o: floppyxfer.S floppystep.i
	@echo "* assembling floppy xfer..."
	$(as) $(asflags) $< -o $@
flashid.o: flashid.S
	@echo "* assembling flash autoselect identification..."
	$(as) $(asflags) $< -o $@
flasherase.o: flasherase.S
	@echo "* assembling flash sector erase command sequence..."
	$(as) $(asflags) $< -o $@
flashprog.o: flashprog.S
	@echo "* assembling flash word programming loop..."
	$(as) $(asflags) $< -o $@
clean:
	@echo "* Removing build artifacts..."
	rm -f debug softreset hardreset setnmi unsetnmi checknmi nmistatus settrap trapstatus *.o *.dd
