as = vasmm68k_mot
out = out
#Sources are grouped by what the thing IS; every build product lands in one directory, which is what the package ships and what clean removes.
#$(out) is on the include path because setnmi incbins the built arossad.o, nmiprobe.o and nmiarm.o, the first of which used to sit beside it.
asflags = -Fbin -phxass -Iinclude -I$(out) #-quiet
#-nosym because vasm puts a symbol table in every hunk executable by default, and nothing on either side of the wire reads it.
hunkflags = -Fhunkexe -kick1hunks -phxass -nosym -Iinclude -I$(out)
prepbb = ../../../helpers/bootblock_prepare.py
checkpic = ../../../helpers/checkpic.py
checkstublayout = ../../../helpers/checkstublayout.py
vpath %.S snippet boot exe
vpath %.i include
$(shell mkdir -p $(out))
blobs = arossad nmiprobe nmiarm coldkick kickresident mmukick kickmark kickgary kickclaim kickguard kickfault coolcapture bootahead debug orange debugloop crc16 crc16_xmodem crc16_1lut crc16_xmodem_1lut crc16_020 crc16_xmodem_020 crc32 crc32c crc32_020 crc32c_020 crc32_1lut crc32c_1lut crc32_nolut crc32c_nolut fletcher16 fletcher32 fletcher64w compare blockpack blockunpack lz4pack lz4pack_020 lz4unpack_unsafe zx0unpack_unsafe deflateunpack_unsafe lz4unpack zx0unpack zx0unpack_020 deflateunpack deflateunpack_020 adler32 adler32_020 memrecv memsend memsend_bne memsend_simple callproxy runexit floppyxfer fxsend fxrecv floppystep flashid flashprog flasherase ataio vbrmodule vbr mmuprobe mmutest socketsnap romfixmodule romfixmodule-noaga beamtop maprom
commands = debug maybedebug setrbf unsetrbf checkrbf rbfstatus softreset hardreset setnmi unsetnmi checknmi nmistatus settrap unsettrap checktrap trapstatus wbdepth wbmono checkcpu setvbr unsetvbr checkvbr vbrstatus softkick romfix
bootblocks = dos debug optdebug debugstrap strapexit warmdos noboot
#Deliberate crashers, one per vector kickfault is meant to catch. Built by `make faultymodules` and NOT part of artifacts: they are test fixtures, not something the package should ship.
#2 needs a real BERR off the 84berry, and 15 and 24 come from the interrupt acknowledge cycle, so no source can raise them.
#0 raises no exception: it calls Alert() with a deadend code, the only way to leave a pending alert on 1.3.
#2 is bait: it spins until the 84berry asserts BERR, the only bus error this machine can have.
faultyvectors = 0 2 3 4 5 6 7 10 11 14
#The .desc sidecars and nativeobjs.list are read through the same resources shim as the artifacts, so they are copied in rather than looked up at their source.
descs = $(patsubst boot/%,$(out)/%,$(wildcard boot/*.desc))
artifacts = $(addsuffix .o,$(addprefix $(out)/,$(blobs))) $(addprefix $(out)/,$(commands)) $(addsuffix .dd,$(addprefix $(out)/bootblock_,$(bootblocks))) $(descs) $(out)/nativeobjs.list
#All the -Fbin; they get copied/run at arbitrary addr w/o relocation. The hunk tools are relocated by the loader.
picsources = $(addprefix snippet/,arossad.S nmiprobe.S nmiarm.S coldkick.S kickresident.S mmukick.S kickmark.S kickgary.S kickclaim.S kickguard.S kickfault.S coolcapture.S bootahead.S orange.S debugloop.S crc16.S crc16_xmodem.S crc16_1lut.S crc16_xmodem_1lut.S crc16_020.S crc32_nolut.S crc32.S crc32_020.S crc32_1lut.S fletcher16.S fletcher32.S fletcher64w.S compare.S blockpack.S blockunpack.S lz4pack.S lz4unpack_unsafe.S zx0unpack_unsafe.S deflateunpack_unsafe.S lz4unpack.S zx0unpack.S adler32.S adler32_020.S memrecv.S memsend.S memsend_bne.S memsend_simple.S callproxy.S runexit.S floppyxfer.S fxsend.S fxrecv.S flashid.S flashprog.S flasherase.S ataio.S floppystep.S vbrmodule.S vbr.S mmuprobe.S mmutest.S socketsnap.S romfixmodule.S beamtop.S maprom.S) $(addprefix boot/,bootblock_dos.S bootblock_debug.S bootblock_optdebug.S bootblock_strapexit.S bootblock_warmdos.S bootblock_noboot.S) exe/debug.S
.PHONY: all piccheck layoutcheck faultymodules inflatetest clean
#all leads because the first target is what a bare make builds: with piccheck first, make ran the checks and built nothing.
all: piccheck $(artifacts)
	@$(MAKE) --no-print-directory layoutcheck
piccheck:
	@echo "* checking every -Fbin source is position independent..."
	@python3 $(checkpic) --as $(as) --flags "$(asflags)" $(picsources)
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -DROMFIX_NOAGA" snippet/romfixmodule.S
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -Dcrc32c" snippet/crc32.S snippet/crc32_020.S snippet/crc32_1lut.S snippet/crc32_nolut.S
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -Dcrc16xmodem" snippet/crc16_020.S
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -DCPU020" snippet/lz4pack.S snippet/zx0unpack.S
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -Iexe" snippet/deflateunpack.S
	@python3 $(checkpic) --as $(as) --flags "$(asflags) -Iexe -DCPU020" snippet/deflateunpack.S
	@for v in $(faultyvectors); do python3 $(checkpic) --as $(as) --flags "$(asflags) -DFAULTVEC=$$v" snippet/faultymodule.S || exit 1; done
layoutcheck: include/stublayout.i $(out)/setnmi $(out)/arossad.o $(out)/nmiprobe.o $(out)/nmiarm.o $(out)/coldkick.o $(out)/kickresident.o $(out)/kickgary.o $(out)/kickclaim.o $(out)/kickguard.o $(out)/kickfault.o $(out)/runexit.o $(out)/softkick ../kickpatch.py ../kickimage.py ../romutils.py
	@echo "* checking the stub layouts agree with the host's and with the assembled stubs..."
	@python3 $(checkstublayout) --include include/stublayout.i --module ../stublayout.py --artifact $(out)/setnmi --arossad $(out)/arossad.o --nmiprobe $(out)/nmiprobe.o --nmiarm $(out)/nmiarm.o --coldkick $(out)/coldkick.o --kickresident $(out)/kickresident.o --kickgary $(out)/kickgary.o --kickclaim $(out)/kickclaim.o --kickguard $(out)/kickguard.o --kickfault $(out)/kickfault.o --runexit $(out)/runexit.o --kickpatch ../kickpatch.py --softkick $(out)/softkick --kickimage ../kickimage.py --romutils ../romutils.py
faultymodules: $(addsuffix .o,$(addprefix $(out)/faulty,$(faultyvectors)))
$(out)/faulty%.o: snippet/faultymodule.S
	@echo "* assembling faultymodule for vector $*..."
	$(as) $(asflags) -DFAULTVEC=$* $< -o $@
$(out)/%.desc: boot/%.desc
	@echo "* copying $* bootblock description..."
	@cp $< $@
$(out)/nativeobjs.list: nativeobjs.list
	@echo "* copying the GUI's native object list..."
	@cp $< $@
$(out)/coldkick.o: coldkick.S stublayout.i fletcher64w.i crc32sliced_cpu.i crc32sliced_020.i crc32sliced.i
	@echo "* assembling coldkick (ColdCapture stub that hands a reset over to a kickstart image in RAM)..."
	$(as) $(asflags) $< -o $@
$(out)/kickresident.o: kickresident.S stublayout.i
	@echo "* assembling kickresident (the module a kicked exec runs to re-add the memory autoconfig will not offer twice)..."
	$(as) $(asflags) $< -o $@
$(out)/mmukick.o: mmukick.S stublayout.i
	@echo "* assembling mmukick (the MMU area a 68030 kick puts below its image: the handover that turns translation on, and the way out of the image's reboots)..."
	$(as) $(asflags) $< -o $@
$(out)/kickmark.o: kickmark.S stublayout.i
	@echo "* assembling kickmark (the module that plants a marked SetPatch-01 port under a kick the MMU maps or protects, so SetPatch 1.x stays off the ROM)..."
	$(as) $(asflags) $< -o $@
$(out)/kickgary.o: kickgary.S stublayout.i
	@echo "* assembling kickgary (the late resident that clears the A3000/A4000 cold-boot flag an A600 image's Gayle probe sets)..."
	$(as) $(asflags) $< -o $@
$(out)/kickclaim.o: kickclaim.S stublayout.i
	@echo "* assembling kickclaim (the module that claims a loadmodule body KickMemPtr cannot name, so a body can live in fast RAM)..."
	$(as) $(asflags) $< -o $@
$(out)/kickguard.o: kickguard.S stublayout.i fletcher64w.i crc32sliced_cpu.i crc32sliced_020.i crc32sliced.i
	@echo "* assembling kickguard (the ColdCapture escape window and CRC check for modules registered against the socket ROM)..."
	$(as) $(asflags) $< -o $@
$(out)/kickfault.o: kickfault.S stublayout.i
	@echo "* assembling kickfault (the fault recorder, as a module loadmodule installs like any other)..."
	$(as) $(asflags) $< -o $@
$(out)/coolcapture.o: coolcapture.S
	@echo "* assembling coolcapture (the capture vector a kicked boot can be diagnosed from, since ColdCapture is too early for Debug)..."
	$(as) $(asflags) $< -o $@
$(out)/arossad.o: arossad.S stublayout.i nmiprobe.i
	@echo "* assembling arossad (entry stub for AROS's own debugger, which builds the frame AROS will not give us)..."
	$(as) $(asflags) $< -o $@
$(out)/nmiprobe.o: nmiprobe.S nmiprobe.i
	@echo "* assembling nmiprobe (the level-7 probe the NMI stub carries on a 68020 or later, which drops an edge nobody is holding)..."
	$(as) $(asflags) $< -o $@
$(out)/nmiarm.o: nmiarm.S
	@echo "* assembling nmiarm (the VBR restorer the ROM-Wack NMI stub carries where the debugger's entry zeroes VBR)..."
	$(as) $(asflags) $< -o $@
$(out)/debug.o: debug.S
	@echo "* assembling debug (snippet to re-enter the debugger after a call)..."
	$(as) $(asflags) $< -o $@
$(out)/debug: debug.S vbrhold.i
	@echo "* assembling debug (cli/wb tool to just enter the debugger)..."
	$(as) $(hunkflags) -Dcommand $< -o $@
$(out)/maybedebug: maybedebug.S vbrhold.i
	@echo "* assembling maybedebug (cli tool for s:startup-sequence: enters the debugger only if address 0 was armed)..."
	$(as) $(hunkflags) $< -o $@
$(out)/setrbf: setrbf.S stublayout.i vbrhold.i cacheclear.i
	@echo "* assembling setrbf (cli tool to install a serial-triggered debugger entry, then exit)..."
	$(as) $(hunkflags) $< -o $@
$(out)/unsetrbf: unsetrbf.S stublayout.i
	@echo "* assembling unsetrbf (cli tool to undo setrbf, restoring the vector and freeing everything it took)..."
	$(as) $(hunkflags) $< -o $@
$(out)/checkrbf: checkrbf.S stublayout.i
	@echo "* assembling checkrbf (cli tool to report whether the RBF vector holds a setrbf entry)..."
	$(as) $(hunkflags) $< -o $@
$(out)/rbfstatus: rbfstatus.S
	@echo "* assembling rbfstatus (cli tool to print who owns the serial port, as misc.resource records it)..."
	$(as) $(hunkflags) $< -o $@
$(out)/softreset: softreset.S
	@echo "* assembling softreset (cli/wb tool to reset like the Ctrl-Amiga-Amiga combo)..."
	$(as) $(hunkflags) $< -o $@
$(out)/hardreset: hardreset.S
	@echo "* assembling hardreset (cli/wb tool to force a cold reboot via corrupting execbase)..."
	$(as) $(hunkflags) $< -o $@
$(out)/setnmi: setnmi.S stublayout.i arosdetect.i getvbr.i vecput.i cacheclear.i $(out)/arossad.o $(out)/nmiprobe.o $(out)/nmiarm.o
	@echo "* assembling setnmi (cli/wb tool to point the level-7 vector at this ROMs debugger NMI entry, RomWack stub or SADs own)..."
	$(as) $(hunkflags) $< -o $@
$(out)/settrap: settrap.S stublayout.i arosdetect.i getvbr.i vecput.i cacheclear.i
	@echo "* assembling settrap (cli/wb tool to point the fault vectors at the debugger, so a crash keeps its frame)..."
	$(as) $(hunkflags) $< -o $@
$(out)/unsettrap: unsettrap.S stublayout.i getvbr.i vecput.i
	@echo "* assembling unsettrap (cli tool to undo settrap, restoring each vector and freeing its stub)..."
	$(as) $(hunkflags) $< -o $@
$(out)/checktrap: checktrap.S stublayout.i getvbr.i
	@echo "* assembling checktrap (cli tool to report whether the fault vectors hold a debugger entry)..."
	$(as) $(hunkflags) $< -o $@
$(out)/trapstatus: trapstatus.S stublayout.i getvbr.i
	@echo "* assembling trapstatus (cli tool to print each fault vector and whether it is a settrap stub)..."
	$(as) $(hunkflags) $< -o $@
$(out)/unsetnmi: unsetnmi.S stublayout.i getvbr.i vecput.i
	@echo "* assembling unsetnmi (cli/wb tool to undo setnmi, freeing a RomWack stub or pointing back at SADs RTE)..."
	$(as) $(hunkflags) $< -o $@
$(out)/checknmi: checknmi.S stublayout.i getvbr.i
	@echo "* assembling checknmi (cli/wb tool to report whether the level-7 vector holds a debugger NMI entry)..."
	$(as) $(hunkflags) $< -o $@
$(out)/nmistatus: nmistatus.S stublayout.i getvbr.i
	@echo "* assembling nmistatus (cli tool to print the level-7 vector and which debugger NMI entry it holds)..."
	$(as) $(hunkflags) $< -o $@
$(out)/wbdepth: wbdepth.S
	@echo "* assembling wbdepth (cli tool to set the Workbench screen's depth, freeing or adding its planes)..."
	$(as) $(hunkflags) $< -o $@
$(out)/wbmono: wbdepth.S
	@echo "* assembling wbmono (wbdepth fixed at one plane, silent)..."
	$(as) $(hunkflags) -Dmono $< -o $@
$(out)/checkcpu: checkcpu.S
	@echo "* assembling checkcpu (cli tool to answer whether the CPU is at least a 68000, 68010 or 68020, as CPU CHECK does)..."
	$(as) $(hunkflags) $< -o $@
$(out)/setvbr: setvbr.S vbr.i getvbr.i
	@echo "* assembling setvbr (cli tool to move the 68010+ vector table into fast RAM)..."
	$(as) $(hunkflags) $< -o $@
$(out)/unsetvbr: unsetvbr.S vbr.i getvbr.i
	@echo "* assembling unsetvbr (cli tool to put the vector table back at 0 and free setvbr's table)..."
	$(as) $(hunkflags) $< -o $@
$(out)/checkvbr: checkvbr.S vbr.i getvbr.i
	@echo "* assembling checkvbr (cli tool to report whether the vector table has been moved from 0)..."
	$(as) $(hunkflags) $< -o $@
$(out)/vbrstatus: vbrstatus.S vbr.i getvbr.i
	@echo "* assembling vbrstatus (cli tool to print where the vector table is and how it differs from the table at 0)..."
	$(as) $(hunkflags) $< -o $@
#-Iexe for softkick's own parts in exe/softkick, which only it includes; its code is past 32K, so a far branch becoming an absolute jump, which LoadSeg relocates, is expected and not warned of.
$(out)/softkick: softkick.S stublayout.i mmuprobe.i socketsnap.i mmutest.i $(out)/mmukick.o $(out)/kickmark.o $(out)/romfixmodule.o $(out)/maprom.o fletcher64w.i crc32sliced_cpu.i crc32sliced_020.i crc32sliced.i $(wildcard exe/softkick/*.i) $(out)/coldkick.o $(out)/kickresident.o $(out)/kickgary.o $(out)/coolcapture.o $(out)/kickclaim.o $(out)/kickguard.o
	@echo "* assembling softkick (cli tool that soft-kicks an image from the Amiga itself, arming the stubs the host would)..."
	$(as) $(hunkflags) -nowarn=2047 -Iexe $< -o $@
#softkick with an INFLATE verb for the inflater's corpus, a fixture like the faulty modules and not shipped.
inflatetest: $(out)/inflatetest
$(out)/inflatetest: softkick.S stublayout.i fletcher64w.i crc32sliced_cpu.i crc32sliced_020.i crc32sliced.i $(wildcard exe/softkick/*.i) $(out)/coldkick.o $(out)/kickresident.o $(out)/kickgary.o $(out)/coolcapture.o $(out)/kickclaim.o $(out)/kickguard.o
	@echo "* assembling inflatetest (softkick with an INFLATE verb, for the inflater's corpus test)..."
	$(as) $(hunkflags) -nowarn=2047 -Iexe -Dinflatetest $< -o $@
$(out)/vbrmodule.o: vbrmodule.S stublayout.i vbr.i getvbr.i
	@echo "* assembling vbrmodule (resident that moves the vector table into fast RAM at boot, for softkick loadmodule)..."
	$(as) $(asflags) $< -o $@
$(out)/romfixmodule.o: romfixmodule.S stublayout.i romfix.i $(wildcard snippet/romfix/*.i)
	@echo "* assembling romfixmodule (resident with our own fixes for faults in kickstarts 1.2 to 3.1, for softkick loadmodule)..."
	$(as) $(asflags) -Isnippet $< -o $@
$(out)/romfixmodule-noaga.o: romfixmodule.S stublayout.i romfix.i $(wildcard snippet/romfix/*.i)
	@echo "* assembling romfixmodule-noaga (romfixmodule that leaves an AA machine's chip set as it booted, as romfix NOAGA does)..."
	$(as) $(asflags) -Isnippet -DROMFIX_NOAGA $< -o $@
$(out)/romfix: romfix.S romfix.i $(out)/romfixmodule.o
	@echo "* assembling romfix (cli tool that installs romfixmodule.o's fixes from a startup-sequence, where SetPatch would run)..."
	$(as) $(hunkflags) $< -o $@
$(out)/vbr.o: vbr.S getvbr.i
	@echo "* assembling vbr (snippet returning VBR, so the host reads the vector table the CPU uses)..."
	$(as) $(asflags) $< -o $@
$(out)/socketsnap.o: socketsnap.S socketsnap.i stublayout.i
	@echo "* assembling socketsnap (snippet reading the socket ROM as the hardware holds it, translation off for the moment where a map is on)..."
	$(as) $(asflags) $< -o $@
$(out)/mmutest.o: mmutest.S mmutest.i stublayout.i
	@echo "* assembling mmutest (snippet asking a 68030's MMU whether it translates, by a map of our own for a moment)..."
	$(as) $(asflags) $< -o $@
$(out)/mmuprobe.o: mmuprobe.S mmuprobe.i stublayout.i
	@echo "* assembling mmuprobe (snippet asking the CPU which MMU registers it has, where exec is too old to know a 68030)..."
	$(as) $(asflags) $< -o $@
$(out)/floppystep.o: floppystep.S floppystep.i
	@echo "* assembling floppystep (snippet to step a drive's head, for reaching a Gotek's direct access cylinder)..."
	$(as) $(asflags) $< -o $@
$(out)/bootahead.o: bootahead.S
	@echo "* assembling bootahead (run from 1.3's strap in dos.library's place: heads the boot list with another volume's node)..."
	$(as) $(asflags) $< -o $@
$(out)/orange.o: orange.S
	@echo "* assembling orange (set COLOR0 infinite loop)..."
	$(as) $(asflags) $< -o $@
$(out)/debugloop.o: debugloop.S
	@echo "* assembling debugloop (SAD timeout workaround)..."
	$(as) $(asflags) $< -o $@
$(out)/crc16.o: crc16.S
	@echo "* assembling crc16 (CRC-16/KERMIT)..."
	$(as) $(asflags) $< -o $@
$(out)/crc16_xmodem.o: crc16_xmodem.S
	@echo "* assembling crc16_xmodem (CRC-16/XMODEM)..."
	$(as) $(asflags) $< -o $@
$(out)/crc16_1lut.o: crc16_1lut.S
	@echo "* assembling crc16_1lut (CRC-16/KERMIT, one table)..."
	$(as) $(asflags) $< -o $@
$(out)/crc16_xmodem_1lut.o: crc16_xmodem_1lut.S
	@echo "* assembling crc16_xmodem_1lut (CRC-16/XMODEM, one table)..."
	$(as) $(asflags) $< -o $@
$(out)/crc16_020.o: crc16_020.S crc16sliced_020.i crc32sliced_020.i crc16tables.i
	@echo "* assembling crc16_020 (CRC-16/KERMIT for a 68020 and up)..."
	$(as) $(asflags) $< -o $@
$(out)/crc16_xmodem_020.o: crc16_020.S crc16sliced_020.i crc32sliced_020.i crc16tables.i
	@echo "* assembling crc16_xmodem_020 (CRC-16/XMODEM for a 68020 and up)..."
	$(as) $(asflags) $< -Dcrc16xmodem -o $@
$(out)/crc32.o: crc32.S crc32sliced.i crc32tables.i
	@echo "* assembling crc32 (CRC-32/ISO-HDLC)..."
	$(as) $(asflags) $< -o $@
$(out)/crc32c.o: crc32.S crc32sliced.i crc32tables.i
	@echo "* assembling crc32c (CRC-32/ISCSI)..."
	$(as) $(asflags) $< -Dcrc32c -o $@
$(out)/crc32_020.o: crc32_020.S crc32sliced_020.i crc32tables.i
	@echo "* assembling crc32_020 (CRC-32/ISO-HDLC for a 68020 and up)..."
	$(as) $(asflags) $< -o $@
$(out)/crc32c_020.o: crc32_020.S crc32sliced_020.i crc32tables.i
	@echo "* assembling crc32c_020 (CRC-32/ISCSI for a 68020 and up)..."
	$(as) $(asflags) $< -Dcrc32c -o $@
$(out)/crc32_1lut.o: crc32_1lut.S
	@echo "* assembling crc32_1lut (CRC-32/ISO-HDLC, one table)..."
	$(as) $(asflags) $< -o $@
$(out)/crc32c_1lut.o: crc32_1lut.S
	@echo "* assembling crc32c_1lut (CRC-32/ISCSI, one table)..."
	$(as) $(asflags) $< -Dcrc32c -o $@
$(out)/crc32_nolut.o: crc32_nolut.S
	@echo "* assembling crc32 w/o lut (CRC-32/ISO-HDLC)..."
	$(as) $(asflags) $< -o $@
$(out)/crc32c_nolut.o: crc32_nolut.S
	@echo "* assembling crc32c w/o lut (CRC-32/ISCSI)..."
	$(as) $(asflags) $< -Dcrc32c -o $@
$(out)/fletcher16.o: fletcher16.S
	@echo "* assembling fletcher16 (Fletcher-16)..."
	$(as) $(asflags) $< -o $@
$(out)/fletcher32.o: fletcher32.S
	@echo "* assembling fletcher32 (Fletcher-32)..."
	$(as) $(asflags) $< -o $@
$(out)/fletcher64w.o: fletcher64w.S fletcher64w.i
	@echo "* assembling fletcher64w (Fletcher over longwords, folded and whitened)..."
	$(as) $(asflags) $< -o $@
$(out)/compare.o: compare.S
	@echo "* assembling compare (two buffers longword by longword)..."
	$(as) $(asflags) $< -o $@
$(out)/beamtop.o: beamtop.S
	@echo "* assembling beamtop (the beam's highest line over a whole frame, past 262 on PAL's alone)..."
	$(as) $(asflags) $< -o $@
$(out)/maprom.o: maprom.S
	@echo "* assembling maprom (an image over the RAM a board shows in the ROM window, then a reset into it)..."
	$(as) $(asflags) $< -o $@
$(out)/blockpack.o: blockpack.S
	@echo "* assembling blockpack (a chunk's units packed for the line, behind the chunk's CRC)..."
	$(as) $(asflags) $< -o $@
$(out)/blockunpack.o: blockunpack.S
	@echo "* assembling blockunpack (a packed chunk unpacked into its units, then their CRC)..."
	$(as) $(asflags) $< -o $@
$(out)/lz4pack.o: lz4pack.S
	@echo "* assembling lz4pack (data packed as one LZ4 block)..."
	$(as) $(asflags) $< -o $@
$(out)/lz4pack_020.o: lz4pack.S
	@echo "* assembling lz4pack_020 (the same, its literals copied by longwords)..."
	$(as) $(asflags) -DCPU020 $< -o $@
#The three _unsafe decoders are other people's, kept as they came under thirdparty/ with their licences; each wrapper adds the registers and the CRC. They trust their stream, and are for one the line has vouched for.
$(out)/lz4unpack_unsafe.o: lz4unpack_unsafe.S thirdparty/lz4-68k/lz4_fastest.asm
	@echo "* assembling lz4unpack_unsafe (an LZ4 block unpacked into its units by lz4-68k, then their CRC)..."
	$(as) $(asflags) $< -o $@
$(out)/zx0unpack_unsafe.o: zx0unpack_unsafe.S thirdparty/unzx0_68000/unzx0_68000.S
	@echo "* assembling zx0unpack_unsafe (a ZX0 stream unpacked into its units by unzx0_68000, then their CRC)..."
	$(as) $(asflags) $< -o $@
$(out)/deflateunpack_unsafe.o: deflateunpack_unsafe.S thirdparty/inflate/inflate.asm
	@echo "* assembling deflateunpack_unsafe (a gzip member's DEFLATE stream unpacked into its units by Keir Fraser's inflate, then their CRC)..."
	$(as) $(asflags) $< -o $@
#The unpackers that no stream can lead outside it and the units are ours. DEFLATE's is softkick's inflater, whose sources lie under exe/.
$(out)/lz4unpack.o: lz4unpack.S
	@echo "* assembling lz4unpack (an LZ4 block unpacked into its units, every length and offset checked, then their CRC)..."
	$(as) $(asflags) $< -o $@
$(out)/zx0unpack.o: zx0unpack.S
	@echo "* assembling zx0unpack (a ZX0 stream unpacked into its units, every count and offset checked, then their CRC)..."
	$(as) $(asflags) $< -o $@
$(out)/zx0unpack_020.o: zx0unpack.S
	@echo "* assembling zx0unpack_020 (the same for a 68020 up, long copies by longwords at any address)..."
	$(as) $(asflags) -DCPU020 $< -o $@
$(out)/deflateunpack.o: deflateunpack.S exe/softkick/inflate.i crc32sliced.i
	@echo "* assembling deflateunpack (a gzip member unpacked into its units by the tree's own inflater, under the member's own CRC)..."
	$(as) $(asflags) -Iexe $< -o $@
$(out)/deflateunpack_020.o: deflateunpack.S exe/softkick/inflate.i crc32sliced_020.i
	@echo "* assembling deflateunpack_020 (the same, its CRC a 68020's)..."
	$(as) $(asflags) -Iexe -DCPU020 $< -o $@
$(out)/adler32.o: adler32.S
	@echo "* assembling adler32 (Adler-32)..."
	$(as) $(asflags) $< -o $@
$(out)/adler32_020.o: adler32_020.S adler32_020.i
	@echo "* assembling adler32_020 (Adler-32 for a 68020 and up)..."
	$(as) $(asflags) $< -o $@
$(out)/memsend.o: memsend.S
	@echo "* assembling memory send w/dbra loop..."
	$(as) $(asflags) $< -o $@
$(out)/memsend_bne.o: memsend_bne.S
	@echo "* assembling memory send w/movl+bne loop..."
	$(as) $(asflags) $< -o $@
$(out)/memsend_simple.o: memsend_simple.S
	@echo "* assembling memory send w/dbra loop, no CRC or RLE..."
	$(as) $(asflags) $< -o $@
$(out)/memrecv.o: memrecv.S
	@echo "* assembling memory receive..."
	$(as) $(asflags) $< -o $@
$(out)/callproxy.o: callproxy.S
	@echo "* assembling the call proxy (library calls and memory access by framed requests over Paula)..."
	$(as) $(asflags) $< -o $@
$(out)/runexit.o: runexit.S stublayout.i vbrhold.i
	@echo "* assembling runexit (a run's exit, which calls the call proxy's hook entry from the exiting program)..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_dos.o: bootblock_dos.S
	@echo "* assembling bootblock that returns with d0=0 a0=dos_init..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_dos.dd: $(out)/bootblock_dos.o
	@echo "* preparing bootblock that returns with d0=0 a0=dos_init..."
	$(prepbb) $< $@
$(out)/bootblock_debug.o: bootblock_debug.S
	@echo "* assembling bootblock that calls debug..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_debug.dd: $(out)/bootblock_debug.o
	@echo "* preparing bootblock that calls debug..."
	$(prepbb) $< $@
$(out)/bootblock_optdebug.o: bootblock_optdebug.S vbrhold.i
	@echo "* assembling bootblock that optionally calls debug..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_optdebug.dd: $(out)/bootblock_optdebug.o
	@echo "* preparing bootblock that optionally calls debug..."
	$(prepbb) $< $@
$(out)/bootblock_debugstrap.o: bootblock_debugstrap.S vbrhold.i
	@echo "* assembling bootblock that calls debug and lets it steer the strap..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_debugstrap.dd: $(out)/bootblock_debugstrap.o
	@echo "* preparing bootblock that calls debug and lets it steer the strap..."
	$(prepbb) $< $@
$(out)/bootblock_strapexit.o: bootblock_strapexit.S
	@echo "* assembling bootblock that causes strap to actually return..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_strapexit.dd: $(out)/bootblock_strapexit.o
	@echo "* preparing bootblock that causes strap to actually return..."
	$(prepbb) $< $@
$(out)/bootblock_warmdos.o: bootblock_warmdos.S
	@echo "* assembling bootblock that causes strap to actually return and start dos via WarmCapture()..."
	$(as) $(asflags) $< -o $@
$(out)/bootblock_warmdos.dd: $(out)/bootblock_warmdos.o
	@echo "* preparing bootblock that causes strap to actually return and start dos via WarmCapture()..."
	$(prepbb) $< $@
$(out)/bootblock_noboot.dd: bootblock_noboot.S
	@echo "* assembling bootblock that AmigaOS won't recognize as bootable..."
	$(as) $(asflags) $< -o $@
$(out)/floppyxfer.o: floppyxfer.S floppystep.i
	@echo "* assembling floppy xfer..."
	$(as) $(asflags) $< -o $@
$(out)/fxsend.o: fxsend.S
	@echo "* assembling fxsend (floppy xfer's buffer sent as it lies or packed, its CRC taken on the way)..."
	$(as) $(asflags) $< -o $@
$(out)/fxrecv.o: fxrecv.S
	@echo "* assembling fxrecv (floppy xfer's buffer received as a stream and unpacked)..."
	$(as) $(asflags) $< -o $@
$(out)/flashid.o: flashid.S
	@echo "* assembling flash autoselect identification..."
	$(as) $(asflags) $< -o $@
$(out)/flasherase.o: flasherase.S
	@echo "* assembling flash sector erase command sequence..."
	$(as) $(asflags) $< -o $@
$(out)/flashprog.o: flashprog.S
	@echo "* assembling flash word programming loop..."
	$(as) $(asflags) $< -o $@
$(out)/ataio.o: ataio.S
	@echo "* assembling one ATA PIO command on a Gayle-style IDE task file..."
	$(as) $(asflags) $< -o $@
clean:
	@echo "* Removing build artifacts..."
	rm -rf $(out)
