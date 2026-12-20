#!/usr/bin/env python3
#Fails the build when the two copies of a stub layout disagree, or when either has drifted from the stub the assembler actually emitted.
#The asm side cannot check itself: vasm evaluates ifne while parsing, before addresses settle, so an assertion on stubend-stub fires on every field whenever code precedes the template. Measured 2026-08-23. The artifact is the better witness anyway, being what the Amiga runs.
#A stale size is not cosmetic: unsetnmi.S, removenmi() and unhooktraps() all hand one to FreeMem.
import argparse, ast, re, struct, sys
#Each asm name and the host name holding the same value, or None where the host has no counterpart.
PAIRS = {"NMI_MAGIC": "NMIMAGIC", "NMI_STUBSIZE": "NMISTUBSIZE", "NMI_OFF_COUNTOP": "NMI_COUNTOP", "NMI_OFF_PUSH": "NMI_PUSH",
         "NMI_OFF_ENTRY": "NMI_ENTRYOP", "NMI_OFF_MAGIC": "NMI_MAGIC", "NMI_OFF_ORIG": "NMI_ORIG",
         "NMI_OFF_COUNT": "NMI_COUNT", "NMI_OFF_STACK": "NMI_STACK", "NMI_OFF_STACKSIZE": "NMI_STACKSIZE",
         "NMI_OFF_PROBE": "NMI_PROBE", "NMI_OFF_GONE": "NMI_GONE", "NMI_OFF_NEXT": "NMI_NEXT", "NMI_PROBESIZE": "NMIPROBESIZE",
         "NMI_OFF_ARM": "NMI_ARM", "NMI_OFF_RESTORE": "NMI_RESTORE", "NMI_OFF_REALENTRY": "NMI_REALENTRY", "NMI_OFF_HELD": "NMI_HELD", "NMI_OFF_SNAP": "NMI_SNAP", "NMI_ARMSIZE": "NMIARMSIZE",
         "RUNEXIT_OFF_ARM": "RUNEXIT_ARM", "RUNEXIT_OFF_HOOK": "RUNEXIT_HOOK", "RUNEXIT_OFF_WORK": "RUNEXIT_WORK", "RUNEXIT_OFF_RECORD": "RUNEXIT_RECORD", "RUNEXIT_SIZE": "RUNEXITSIZE", "RUNEXIT_BLOCK": "RUNEXITBLOCK",
         "CALLSTACKSIZE": "CALLSTACKSIZE", "TRAP_MAGIC": "TRAPMAGIC", "TRAP_STUBSIZE": "TRAPSTUBSIZE",
         "TRAP_OFF_CAUSE": None, "TRAP_OFF_ENTRY": None, "TRAP_OFF_MAGIC": "TRAP_MAGIC",
         "TRAP_OFF_ORIG": "TRAP_ORIG", "KICKMASK": "KICKMASK",
         "RBF_MAGIC": "RBFMAGIC", "RBF_OFF_MAGIC": "RBF_MAGIC", "RBF_OFF_TASK": "RBF_TASK",
         "RBF_OFF_MASK": "RBF_MASK", "RBF_OFF_ORIG": "RBF_ORIG", "RBF_OFF_BLOCK": "RBF_BLOCK",
         "RBF_OFF_SIZE": "RBF_SIZE", "RBF_OFF_ENTRY": "RBF_ENTRY", "RBF_OFF_ENTRYDATA": "RBF_ENTRYDATA", "RBF_OFF_VBR": "RBF_VBR", "RBF_DATASIZE": "RBFDATASIZE", "RBF_IVECT": "RBF_IVECT",
         "COLDKICK_MAGIC": "COLDKICKMAGIC", "COLDKICK_STUBSIZE": "COLDKICKSTUBSIZE",
         "COLDKICK_OFF_MAGIC": "COLDKICK_MAGIC", "COLDKICK_OFF_BASE": "COLDKICK_BASE",
         "COLDKICK_OFF_SIZE": "COLDKICK_SIZE", "COLDKICK_OFF_SERPER": "COLDKICK_SERPER",
         "COLDKICK_OFF_FRAMES": "COLDKICK_FRAMES", "COLDKICK_OFF_ESCAPE": "COLDKICK_ESCAPE",
         "COLDKICK_OFF_PROGRESS": "COLDKICK_PROGRESS", "COLDKICK_OFF_SYSBASE": "COLDKICK_SYSBASE", "COLDKICK_OFF_CHKBASE": "COLDKICK_CHKBASE", "COLDKICK_OFF_DEBUG": "COLDKICK_DEBUG", "COLDKICK_MARK": "COLDKICKMARK", "COLDKICK_TRAIL": "COLDKICKTRAIL",
         "COLDKICK_TRAILMAGIC": "COLDKICKTRAILMAGIC", "COLDKICK_TRAILSIZE": "COLDKICKTRAILSIZE",
         "COLDKICK_TRAIL_STEP": "COLDKICKTRAIL_STEP", "COLDKICK_TRAIL_BOOTS": "COLDKICKTRAIL_BOOTS",
         "COLDKICK_TRAIL_BASE": "COLDKICKTRAIL_BASE", "COLDKICK_TRAIL_HEAD": "COLDKICKTRAIL_HEAD",
         "COLDKICK_STEP_ENTERED": None, "COLDKICK_STEP_WINDOW": None, "COLDKICK_STEP_SUMMED": None, "COLDKICK_STEP_CONFIGURED": None, "COLDKICK_CONFIGMARK": "COLDKICKCONFIGMARK", "COLDKICK_RESETMARK": "COLDKICKRESETMARK", "COLDKICK_AGAINMARK": "COLDKICKAGAINMARK", "COLDKICK_HANDMARK": "COLDKICKHANDMARK", "COLDKICK_SUMMARK": "COLDKICKSUMMARK",
         "COLDKICK_ESCMARK": "COLDKICKESCMARK", "COLDKICK_OFF_BOOTS": "COLDKICK_BOOTS",
         "COLDKICK_RETRYMARK": "COLDKICKRETRYMARK", "COLDKICK_UNDOMARK": "COLDKICKUNDOMARK",
         "COLDKICK_PREPMARK": "COLDKICKPREPMARK", "COLDKICK_WINDOWMARK": None, "COLDKICK_BOARDMARK": None,
         "COLDKICK_TRAIL_ATTEMPTS": "COLDKICKTRAIL_ATTEMPTS", "COLDKICK_OFF_RETRIES": "COLDKICK_RETRIES",
         "COLDKICK_TRAIL_IMGHEAD": "COLDKICKTRAIL_IMGHEAD", "COLDKICK_TRAIL_IMGSUM": "COLDKICKTRAIL_IMGSUM",
         "COLDKICK_OFF_RETRYFRAMES": "COLDKICK_RETRYFRAMES", "COLDKICK_OFF_ATTEMPTS": "COLDKICK_ATTEMPTS",
         "COLDKICK_OFF_AUTOCFG": "COLDKICK_AUTOCFG", "COLDKICK_OFF_MEMLIST": "COLDKICK_MEMLIST", "COLDKICK_OFF_SPAN": "COLDKICK_SPAN", "COLDKICK_OFF_MMU": "COLDKICK_MMU", "COLDKICK_OFF_ZORRO3": "COLDKICK_ZORRO3", "COLDKICK_OFF_RESETTING": "COLDKICK_RESETTING", "COLDKICK_OFF_RESETS": "COLDKICK_RESETS", "COLDKICK_OFF_EXEC": "COLDKICK_EXEC", "COLDKICK_OFF_EXECSIZE": "COLDKICK_EXECSIZE", "COLDKICK_OFF_EXECCHECK": "COLDKICK_EXECCHECK", "KICKMMU_68030": "KICKMMU68030", "KICKMMU_68040": "KICKMMU68040", "COLDKICK_OFF_CACR": "COLDKICK_CACR", "COLDKICK_OFF_METHOD": "COLDKICK_METHOD", "COLDKICK_OFF_CHECK": "COLDKICK_CHECK", "COLDKICK_OFF_TABLES": "COLDKICK_TABLES", "COLDKICK_OFF_AROSSUM": "COLDKICK_AROSSUM", "CHECK_FLETCHER": "CHECKFLETCHER", "CHECK_CRC32": "CHECKCRC32", "COLDKICK_OFF_ADKCON": "COLDKICK_ADKCON", "COLDKICK_OFF_CONFIGURED": "COLDKICK_CONFIGURED", "COLDKICK_OFF_PREPARE": "COLDKICK_PREPARE",
         "KICKBLOCK_MEMLIST": "KICKBLOCK_MEMLIST", "KICKBLOCK_COOL": "KICKBLOCK_COOL", "KICKBLOCK_COPPER": "KICKBLOCK_COPPER", "COPPERSTOP": "COPPERSTOP",
         "COOLCAPTURE_STUBSIZE": "COOLCAPTURESTUBSIZE", "MEMLIST_NUMENTRIES": "MEMLIST_NUMENTRIES",
         "MEMLIST_ME": "MEMLIST_ME", "MEMLIST_ENTRY": "MEMLISTENTRY", "NT_MEMORY": "NT_MEMORY",
         "COLDKICK_ENTERED": None,
         "COLDKICK_BUTTON": None, "COLDKICK_CHARACTER": None, "COLDKICK_BADSUM": None,
         "COLDKICK_HANDOVER": None, "COLDKICK_PREPARED": None, "COLDKICK_KEY": None,
         "KICKBLOCK_SIZE": "KICKBLOCKSIZE", "KICKBLOCK_BOARDS": "KICKBLOCK_BOARDS",
         "KICKBLOCK_TAGS": "KICKBLOCK_TAGS", "KICKBLOCK_RESIDENT": "KICKBLOCK_RESIDENT",
         "KICKBLOCK_STRINGS": "KICKBLOCK_STRINGS", "KICKBLOCK_FREE": "KICKBLOCK_FREE", "KICKBLOCK_TABLES": "KICKBLOCK_TABLES",
         "KICKBLOCK_MODULES": "KICKBLOCK_MODULES", "KICKMODULE_ENTRY": "KICKMODULEENTRY",
         "KICKFAULT_MAGIC": "KICKFAULTMAGIC", "BKMODULE_ID": "BKMODULEID", "KICKFAULT_PRI": "KICKFAULTPRI", "KICKFAULT_MARK": "KICKFAULTMARK", "KICKFAULT_GURUMARK": "KICKFAULTGURUMARK", "KICKFAULT_CAUGHTBASE": "KICKFAULTCAUGHTBASE", "KICKFAULT_HELP": "KICKFAULTHELP", "KICKFAULT_GURUCOLOUR": "KICKFAULTGURUCOLOUR", "KICKFAULT_OFF_FLAGS": "KICKFAULT_FLAGS", "KICKFAULT_OFF_HELP": "KICKFAULT_HELP", "KICKFAULT_OFF_ALERTDATA": "KICKFAULT_ALERTDATA", "KICKFAULT_OFF_GURUTASK": "KICKFAULT_GURUTASK", "KICKFAULT_OFF_TASK": "KICKFAULT_TASK", "KICKFAULT_OFF_TASKTYPE": "KICKFAULT_TASKTYPE", "KICKFAULT_OFF_TASKPRI": "KICKFAULT_TASKPRI", "KICKFAULT_OFF_TASKNAME": "KICKFAULT_TASKNAME", "KICKFAULT_OFF_SPLOWER": "KICKFAULT_SPLOWER", "KICKFAULT_OFF_SPUPPER": "KICKFAULT_SPUPPER", "KICKFAULT_OFF_SYSSTKUPPER": "KICKFAULT_SYSSTKUPPER", "KICKFAULT_OFF_SYSSTKLOWER": "KICKFAULT_SYSSTKLOWER",
         "KICKFAULT_SIZE": "KICKFAULTSIZE", "KICKFAULT_OFF_LASTALERT": "KICKFAULT_LASTALERT", "KICKFAULT_VECTORS": "KICKFAULTVECTORS_HOOKED", "KICKFAULT_FRAMESIZE": "KICKFAULT_FRAMESIZE",
         "KICKFAULT_FLAGBIT_CLEAR": "KICKFAULT_FLAGBIT_CLEAR", "KICKFAULT_FLAGBIT_TOOK": "KICKFAULT_FLAGBIT_TOOK",
         "KICKFAULT_OFF_MAGIC": "KICKFAULT_MAGIC", "KICKFAULT_OFF_COUNT": "KICKFAULT_COUNT",
         "KICKFAULT_OFF_VECTOR": "KICKFAULT_VECTOR", "KICKFAULT_OFF_SSP": "KICKFAULT_SSP",
         "KICKFAULT_OFF_FRAME": "KICKFAULT_FRAME", "KICKFAULT_OFF_REGS": "KICKFAULT_REGS",
         "KICKFAULT_OFF_ORIG": "KICKFAULT_ORIG", "KICKFAULT_OFF_SYSBASE": "KICKFAULT_SYSBASE",
         "KICKBOARD_MAGIC": "KICKBOARDMAGIC", "KICKBOARD_COUNT": "KICKBOARD_COUNT",
         "KICKBOARD_FIRST": "KICKBOARD_FIRST", "KICKBOARD_ENTRY": "KICKBOARDENTRY", "KICKBOARD_ROOM": "KICKBOARDROOM",
         "KICKBOARD_BASE": "KICKBOARD_BASE", "KICKBOARD_SIZE": "KICKBOARD_SIZE",
         "KICKBOARD_ATTRIBUTES": "KICKBOARD_ATTRIBUTES", "KICKBOARD_PRI": "KICKBOARD_PRI",
         "KICKBOARD_MANUFACTURER": "KICKBOARD_MANUFACTURER", "KICKBOARD_PRODUCT": "KICKBOARD_PRODUCT",
         "KICKBOARD_NAME": "KICKBOARD_NAME", "MEMHEADER_SIZE": "MEMHEADERSIZE",
         "MEMHEADER_OFF_LOWER": "MEMHEADER_LOWER", "MEMHEADER_OFF_UPPER": "MEMHEADER_UPPER", "EXEC_MEMLIST": "EXECMEMLIST",
         "KICKRESIDENT_MAGIC": "KICKRESIDENTMAGIC", "KICKRESIDENT_STUBSIZE": "KICKRESIDENTSTUBSIZE",
         "KICKMMU_SIZE": "KICKMMU_SIZE", "KICKMMU_STUBSIZE": None, "KICKMMU_HEADERSIZE": "KICKMMU_HEADERSIZE", "KICKMMU_OFF_CRP": "KICKMMU_OFF_CRP", "KICKMMU_OFF_TC": "KICKMMU_OFF_TC", "KICKMMU_OFF_CONTINUE": "KICKMMU_OFF_CONTINUE", "KICKMMU_OFF_SP": "KICKMMU_OFF_SP", "KICKMMU_OFF_RESET": "KICKMMU_OFF_RESET", "KICKMMU_OFF_BLOCK": "KICKMMU_OFF_BLOCK", "KICKMMU_ENTRY": "KICKMMU_ENTRY", "KICKMMU_BUILD": "KICKMMU_BUILD", "KICKMMU_MAP": "KICKMMU_MAP", "KICKMMU_MAPS": "KICKMMU_MAPS", "KICKMMU_ROOT": "KICKMMU_ROOT", "KICKMMU_LOWTABLE": "KICKMMU_LOWTABLE", "KICKMMU_COPYTABLE": "KICKMMU_COPYTABLE", "KICKMMU_AREATABLE": "KICKMMU_AREATABLE", "KICKMMU_PAGETABLE": "KICKMMU_PAGETABLE", "KICKMMU_TC": "KICKMMU_TC", "MMUTEST_SIZE": "MMUTEST_SIZE", "KICKMARK_PORTSIZE": None, "SOCKETSNAP_SIZE": "SOCKETSNAP_SIZE",
         "KICKRESIDENT_PRI": "KICKRESIDENTPRI", "KICKRESIDENT_EARLYPRI": "KICKRESIDENTEARLYPRI", "KICKRESIDENT_PRI1X": "KICKRESIDENTPRI1X", "KICKRESIDENT_NOADDMEM": "KICKRESIDENTNOADDMEM", "KICKRESIDENT_ONESHOT": "KICKRESIDENTONESHOT",
         "KICKRESIDENT_DEBUG": "KICKRESIDENTDEBUG", "KICKRESIDENT_KEEPSERPER": "KICKRESIDENTKEEPSERPER", "KICKRESIDENT_FREEMEMFLUSH": "KICKRESIDENTFREEMEMFLUSH", "KICKRESIDENT_MARK": "KICKRESIDENTMARK",
         "KICKRESIDENT_ARMMARK": "KICKRESIDENTARMMARK", "COLDKICK_OFF_ACCEPT": "COLDKICK_ACCEPT", "COLDKICK_OFF_ACCEPTS": "COLDKICK_ACCEPTS", "COLDKICK_OFF_IDENTITY": "COLDKICK_IDENTITY", "KICKIDENTITY_STRETCH": "KICKIDENTITYSTRETCH", "COLDKICK_ACCEPTMARK": "COLDKICKACCEPTMARK", "KICKACCEPT_DISABLED": "KICKACCEPT_DISABLED", "KICKACCEPT_EARLY": "KICKACCEPT_EARLY", "KICKACCEPT_NOEXPANSION": "KICKACCEPT_NOEXPANSION", "KICKACCEPT_FOREIGN": "KICKACCEPT_FOREIGN", "KICKACCEPT_MISSING": "KICKACCEPT_MISSING", "KICKACCEPT_TAKEN": "KICKACCEPT_TAKEN", "KICKRESIDENT_ASIDEMARK": "KICKRESIDENTASIDEMARK",
         "KICKRESIDENT_OFF_MAGIC": "KICKRESIDENT_MAGIC", "KICKRESIDENT_OFF_FLAGS": "KICKRESIDENT_FLAGS",
         "KICKRESIDENT_OFF_PROGRESS": "KICKRESIDENT_PROGRESS",
         "KICKRESIDENT_OFF_ROMTAG": "KICKRESIDENT_ROMTAG",
         "KICKRESIDENT_OFF_MATCHTAG": "KICKRESIDENT_MATCHTAG",
         "KICKRESIDENT_OFF_ENDSKIP": "KICKRESIDENT_ENDSKIP", "KICKRESIDENT_OFF_NAME": "KICKRESIDENT_NAME",
         "KICKRESIDENT_OFF_IDSTRING": "KICKRESIDENT_IDSTRING", "KICKRESIDENT_OFF_INIT": "KICKRESIDENT_INIT",
         "KICKRESIDENT_OFF_ENTRY": "KICKRESIDENT_ENTRY", "KICKRESIDENT_OFF_EARLY": "KICKRESIDENT_EARLY", "KICKRESIDENT_OFF_ACCEPT": "KICKRESIDENT_ACCEPT", "KICKRESIDENT_ACCEPT": "KICKRESIDENTACCEPT", "KICKRESIDENT_INHEADER": "KICKRESIDENTINHEADER", "KICKRESIDENT_EARLYMARK": "KICKRESIDENTEARLYMARK", "KICKRESIDENT_ENTERED": None,
         "KICKRESIDENT_NOTABLE": None, "KICKRESIDENT_NOLVO": None, "KICKRESIDENT_DONE": None,
         "KICKRESIDENT_NOTKICKED": None, "KICKRESIDENT_ARMED": None,
         "KICKBLOCK_GARY": "KICKBLOCK_GARY", "KICKGARY_STUBSIZE": "KICKGARYSTUBSIZE", "KICKGARY_PRI": "KICKGARYPRI",
         "KICKGARY_OFF_ROMTAG": "KICKGARY_ROMTAG", "KICKGARY_OFF_MATCHTAG": "KICKGARY_MATCHTAG", "KICKGARY_OFF_ENDSKIP": "KICKGARY_ENDSKIP",
         "KICKGARY_OFF_NAME": "KICKGARY_NAME", "KICKGARY_OFF_IDSTRING": "KICKGARY_IDSTRING", "KICKGARY_OFF_INIT": "KICKGARY_INIT",
         "KICKGARY_OFF_ENTRY": "KICKGARY_ENTRY",
         "KICKCLAIM_MAGIC": "KICKCLAIMMAGIC", "KICKCLAIM_STUBSIZE": "KICKCLAIMSTUBSIZE",
         "KICKCLAIM_PRI": "KICKCLAIMPRI", "KICKCLAIM_DEBUG": "KICKCLAIMDEBUG",
         "KICKCLAIM_MARK": "KICKCLAIMMARK", "KICKCLAIM_FAILMARK": "KICKCLAIMFAILMARK",
         "KICKCLAIM_ENTRIES": "KICKCLAIMENTRIES", "KICKCLAIM_ENTRY": "KICKCLAIMENTRY",
         "KICKCLAIM_OFF_MAGIC": "KICKCLAIM_MAGIC", "KICKCLAIM_OFF_FLAGS": "KICKCLAIM_FLAGS", "KICKCLAIM_OFF_UNCHECKED": "KICKCLAIM_UNCHECKED", "KICKCLAIM_OFF_BAD": "KICKCLAIM_BAD", "KICKCLAIM_OFF_LEFT": "KICKCLAIM_LEFT", "KICKCLAIM_ENTRY_CHECK0": "KICKCLAIM_ENTRY_CHECK0", "KICKCLAIM_ENTRY_CHECK1": "KICKCLAIM_ENTRY_CHECK1",
         "KICKCLAIM_OFF_PROGRESS": "KICKCLAIM_PROGRESS", "KICKCLAIM_OFF_COUNT": "KICKCLAIM_COUNT",
         "KICKCLAIM_OFF_SERPER": "KICKCLAIM_SERPER", "KICKCLAIM_OFF_TABLE": "KICKCLAIM_TABLE",
         "KICKCLAIM_ENTRY_BASE": "KICKCLAIM_ENTRY_BASE", "KICKCLAIM_ENTRY_SIZE": "KICKCLAIM_ENTRY_SIZE",
         "KICKCLAIM_ENTRY_TAG": "KICKCLAIM_ENTRY_TAG", "KICKCLAIM_OFF_ROMTAG": "KICKCLAIM_ROMTAG",
         "KICKCLAIM_OFF_MATCHTAG": "KICKCLAIM_MATCHTAG", "KICKCLAIM_OFF_ENDSKIP": "KICKCLAIM_ENDSKIP",
         "KICKCLAIM_OFF_NAME": "KICKCLAIM_NAME", "KICKCLAIM_OFF_IDSTRING": "KICKCLAIM_IDSTRING",
         "KICKCLAIM_OFF_INIT": "KICKCLAIM_INIT", "KICKCLAIM_OFF_ENTRY": "KICKCLAIM_ENTRY", "KICKCLAIM_OFF_EARLY": "KICKCLAIM_EARLY", "KICKCLAIM_OFF_LATETAG": "KICKCLAIM_LATETAG", "KICKCLAIM_OFF_LATE": "KICKCLAIM_LATE", "KICKCLAIM_LATEPRI": "KICKCLAIMLATEPRI", "KICKCLAIM_LATEFLAG": "KICKCLAIMLATEFLAG", "KICKCLAIM_LATEBIT": "KICKCLAIMLATEBIT", "KICKCLAIM_EARLYBIT": "KICKCLAIMEARLYBIT", "KICKCLAIM_ASIDEBIT": "KICKCLAIMASIDEBIT",
         "KICKCLAIM_ENTERED": None, "KICKCLAIM_NOLVO": None, "KICKCLAIM_DONE": None,
         "KICKCLAIM_REFUSED": None, "KICKCLAIM_DEFERRED": None, "KICKCLAIM_MISMATCH": None,
         "KICKGUARD_MAGIC": "KICKGUARDMAGIC", "KICKGUARD_STUBSIZE": "KICKGUARDSTUBSIZE", "KICKGUARD_PRI": "KICKGUARDPRI",
         "KICKGUARD_DEBUG": "KICKGUARDDEBUG", "KICKGUARD_ENTRIES": "KICKGUARDENTRIES", "KICKGUARD_ENTRY": "KICKGUARDENTRY",
         "KICKGUARD_OFF_MAGIC": "KICKGUARD_MAGIC", "KICKGUARD_OFF_FLAGS": "KICKGUARD_FLAGS", "KICKGUARD_OFF_PROGRESS": "KICKGUARD_PROGRESS",
         "KICKGUARD_OFF_COUNT": "KICKGUARD_COUNT", "KICKGUARD_OFF_SERPER": "KICKGUARD_SERPER", "KICKGUARD_OFF_FRAMES": "KICKGUARD_FRAMES",
         "KICKGUARD_OFF_ESCAPE": "KICKGUARD_ESCAPE", "KICKGUARD_OFF_BOOTS": "KICKGUARD_BOOTS", "KICKGUARD_OFF_FAILED": "KICKGUARD_FAILED",
         "KICKGUARD_OFF_FOUND": "KICKGUARD_FOUND", "KICKGUARD_OFF_METHOD": "KICKGUARD_METHOD", "KICKGUARD_OFF_TABLES": "KICKGUARD_TABLES", "KICKGUARD_OFF_TABLE": "KICKGUARD_TABLE",
         "KICKGUARD_ENTRY_BASE": "KICKGUARD_ENTRY_BASE", "KICKGUARD_ENTRY_SIZE": "KICKGUARD_ENTRY_SIZE", "KICKGUARD_ENTRY_CHECK": "KICKGUARD_ENTRY_CHECK",
         "KICKGUARD_OFF_ROMTAG": "KICKGUARD_ROMTAG", "KICKGUARD_OFF_MATCHTAG": "KICKGUARD_MATCHTAG", "KICKGUARD_OFF_ENDSKIP": "KICKGUARD_ENDSKIP",
         "KICKGUARD_OFF_NAME": "KICKGUARD_NAME", "KICKGUARD_OFF_IDSTRING": "KICKGUARD_IDSTRING", "KICKGUARD_OFF_INIT": "KICKGUARD_INIT",
         "KICKGUARD_OFF_ENTRY": "KICKGUARD_ENTRY", "KICKGUARD_OFF_CAPTURE": "KICKGUARD_CAPTURE",
         "KICKGUARD_MARK": "KICKGUARDMARK", "KICKGUARD_PASSMARK": "KICKGUARDPASSMARK", "KICKGUARD_ESCMARK": "KICKGUARDESCMARK",
         "KICKGUARD_CHECKMARK": "KICKGUARDCHECKMARK", "KICKGUARD_ARMMARK": "KICKGUARDARMMARK",
         "KICKGUARD_ENTERED": None, "KICKGUARD_PASSED": None, "KICKGUARD_BUTTON": None, "KICKGUARD_CHARACTER": None, "KICKGUARD_BADCHECK": None, "KICKGUARD_REJOINED": None, "KICKGUARD_KEY": None,
         "AROS_MAGIC": "AROSMAGIC", "AROS_STUBSIZE": "AROSSTUBSIZE", "AROS_OFF_NMI": "AROS_NMI",
         "AROS_OFF_TRAP": "AROS_TRAP", "AROS_OFF_TRACE": "AROS_TRACE", "AROS_OFF_PROMOTE": "AROS_PROMOTE",
         "AROS_OFF_MAGIC": "AROS_MAGIC", "AROS_OFF_FRAME": "AROS_FRAME", "AROS_OFF_CAUSE": "AROS_CAUSE",
         "AROS_OFF_USP": "AROS_USP", "AROS_OFF_COUNT": "AROS_COUNT", "AROS_OFF_BOUNCE": "AROS_BOUNCE",
         "AROS_OFF_ORIGNMI": "AROS_ORIGNMI", "AROS_OFF_ORIGTRAP": "AROS_ORIGTRAP",
         "AROS_OFF_ORIGTRACE": "AROS_ORIGTRACE", "AROS_OFF_STACK": "AROS_STACK",
         "AROS_OFF_STACKSIZE": "AROS_STACKSIZE", "AROS_OFF_RETURN": "AROS_RETURN",
         "AROS_VBRTAG": "AROSVBRTAG", "AROS_OFF_GONE": "AROS_GONE", "AROS_OFF_HELDVBR": "AROS_HELDVBR", "AROS_OFF_GIVEVBR": "AROS_GIVEVBR", "AROS_OFF_VBRTAG": "AROS_VBRTAG",
         "AROS_FRAME_REGS": "AROSFRAME_REGS", "AROS_FRAME_SR": "AROSFRAME_SR", "AROS_FRAME_PC": "AROSFRAME_PC"}
def readinclude(path):
    values = {}
    for line in open(path):
        if (m := re.match(r"^([A-Za-z_][A-Za-z0-9_]*) +equ +(\$[0-9A-Fa-f]+|\d+)", line)):
            text = m.group(2)
            values[m.group(1)] = int(text[1:], 16) if text.startswith("$") else int(text)
    return values
def readmodule(path):
    #Executed from source rather than imported: an import consults __pycache__, which is keyed on mtime and size, so two edits of the same length within one second are served the stale bytecode. That bit while testing this very script, and it would quietly hide a real drift.
    namespace = {}
    exec(compile(open(path).read(), path, "exec"), namespace)
    return namespace
parser = argparse.ArgumentParser(description="Check the asm and host copies of the stub layouts against each other and against the assembled stub.")
parser.add_argument("--include", required=True, help="asm/include/stublayout.i")
parser.add_argument("--module", required=True, help="the stublayout.py mirroring it")
parser.add_argument("--artifact", required=True, help="an assembled binary carrying the NMI template, e.g. setnmi")
parser.add_argument("--arossad", required=True, help="the assembled arossad.o, whose offsets are checked directly")
parser.add_argument("--nmiprobe", required=True, help="the assembled nmiprobe.o, likewise")
parser.add_argument("--nmiarm", required=True, help="the assembled nmiarm.o, likewise")
parser.add_argument("--runexit", required=True, help="the assembled runexit.o, whose size and patched fields are checked directly")
parser.add_argument("--coldkick", required=True, help="the assembled coldkick.o, whose offsets are checked directly")
parser.add_argument("--kickresident", required=True, help="the assembled kickresident.o, likewise")
parser.add_argument("--kickclaim", required=True, help="the assembled kickclaim.o, likewise")
parser.add_argument("--kickgary", required=True, help="the assembled kickgary.o, likewise")
parser.add_argument("--kickguard", required=True, help="the assembled kickguard.o, likewise")
parser.add_argument("--kickfault", required=True, help="the assembled kickfault.o, whose record and fault entries are checked directly")
parser.add_argument("--kickpatch", required=True, help="kickpatch.py, whose ROMFIXES C:softkick carries as romfixtable")
parser.add_argument("--softkick", required=True, help="the assembled C:softkick, which must hold romfixtable as ROMFIXES serializes")
parser.add_argument("--kickimage", required=True, help="kickimage.py, whose EMULATORBUILDS C:softkick carries as emulatorbuilds")
parser.add_argument("--romutils", required=True, help="romutils.py, whose KEYEDROM C:softkick carries as keyedrom")
args = parser.parse_args()
asm = readinclude(args.include)
host = readmodule(args.module)
failures = []
if (missing := sorted(set(PAIRS) - set(asm))):
    failures.append(f"{args.include} defines none of: {', '.join(missing)}")
#And the other way: a name PAIRS does not list is checked against nothing, which is how COLDKICK_OFF_PREPARE came to sit on the stub's first instruction.
if (unlisted := sorted(set(asm) - set(PAIRS))):
    failures.append(f"{args.include} defines {', '.join(unlisted)}, which PAIRS does not list: pair each with its host name, or with None")
for (asmname, hostname) in sorted(PAIRS.items()):
    if hostname is None or asmname not in asm:
        continue
    if hostname not in host:
        failures.append(f"{args.module} has no {hostname}, the counterpart of {asmname}")
    elif host[hostname] != asm[asmname]:
        failures.append(f"{asmname} is {asm[asmname]:#x} but {hostname} is {host[hostname]:#x}")
#The template is patched at install, so only the fixed bytes are comparable: the two operands and the data tail are not.
(size, magicoff, template) = (host["NMISTUBSIZE"], host["NMI_MAGIC"], host["NMITEMPLATE"])
patched = set(range(host["NMI_COUNTOP"], host["NMI_COUNTOP"] + 4)) | set(range(host["NMI_ENTRYOP"], host["NMI_ENTRYOP"] + 4)) | set(range(host["NMI_ORIG"], size))
blob = open(args.artifact, "rb").read()
#Anchored on the magic rather than on the opcodes, so a perturbed opcode is reported as a mismatch instead of as a template nobody can find.
#The magic occurs more than once: setnmi also compares against it to recognise a stub already installed. Take the closest candidate and report how it differs.
def differing(start):
    stub = blob[start:start + size]
    return [n for n in range(size) if n not in patched and stub[n] != template[n]]
found = [i for i in range(len(blob) - size + 1) if blob[i + magicoff:i + magicoff + 4] == struct.pack(">I", host["NMIMAGIC"])]
if not found:
    failures.append(f"no NMI stub in {args.artifact}: its magic appears nowhere at offset {magicoff} of a {size} byte window")
elif (offsets := differing(min(found, key=lambda i: len(differing(i))))):
    failures.append(f"NMITEMPLATE differs from the stub assembled into {args.artifact} at offsets {offsets}")
#The AROS stub is written verbatim rather than patched, so its offsets are checked against the artifact itself instead of against a template.
aros = open(args.arossad, "rb").read()
if len(aros) != host["AROSSTUBSIZE"]:
    failures.append(f"{args.arossad} is {len(aros)} bytes but AROSSTUBSIZE is {host['AROSSTUBSIZE']}")
if aros[host["AROS_MAGIC"]:host["AROS_MAGIC"] + 4] != struct.pack(">I", host["AROSMAGIC"]):
    failures.append(f"{args.arossad} has no AROS magic at offset {host['AROS_MAGIC']}")
#The jsr the host looks below a frame for. Its address is what tells our own frame from anyone else's.
if aros[host["AROS_RETURN"] - 4:host["AROS_RETURN"]] != bytes.fromhex("4EAEFF8E"):
    failures.append(f"{args.arossad} has no jsr -114(a6) ending at AROS_RETURN {host['AROS_RETURN']}")
#Each table slot must be a jmp d16(pc). vasm shortens a bra whose target is near, which would silently move every offset below it.
for (name, off) in (("NMI", host["AROS_NMI"]), ("TRAP", host["AROS_TRAP"]), ("TRACE", host["AROS_TRACE"])):
    if aros[off:off + 2] != bytes.fromhex("4EFA"):
        failures.append(f"{args.arossad} offset {off} is not a jmp d16(pc), so the {name} entry has moved")
#The host writes the give slot only where the tag is, so the tag, the two slots below it and the end of the stub must agree.
if aros[host["AROS_VBRTAG"]:host["AROS_VBRTAG"] + 4] != struct.pack(">I", host["AROSVBRTAG"]) or host["AROS_VBRTAG"] + 4 != len(aros) or (host["AROS_HELDVBR"], host["AROS_GIVEVBR"]) != (host["AROS_VBRTAG"] - 8, host["AROS_VBRTAG"] - 4):
    failures.append(f"{args.arossad} does not end in its two VBR slots and the tag at AROS_VBRTAG {host['AROS_VBRTAG']}")
#The probe's count sits behind its state byte and the spare one, in front of the two VBR slots.
if host["AROS_GONE"] != host["AROS_HELDVBR"] - 4 or any(aros[host["AROS_GONE"] - 2:host["AROS_GONE"] + 4]):
    failures.append(f"{args.arossad} has no zeroed state bytes and count ending at AROS_HELDVBR {host['AROS_HELDVBR']}, where AROS_GONE {host['AROS_GONE']} puts them")
#The long the stub pushes is patched in front of SAD's entry, so it must be the operand between the move's opcode and the jmp's.
if template[host["NMI_PUSH"] - 2:host["NMI_PUSH"]] != bytes.fromhex("2F3C") or template[host["NMI_PUSH"] + 4:host["NMI_ENTRYOP"]] != bytes.fromhex("4EF9"):
    failures.append(f"NMI_PUSH {host['NMI_PUSH']} is not the operand of a move.l #,-(sp) that the jmp at NMI_ENTRYOP {host['NMI_ENTRYOP']} follows")
#The probe is copied right after the stub and the restorer right after the probe, so its size places both, and its count and patched target close it.
probe = open(args.nmiprobe, "rb").read()
if host["NMI_PROBE"] != size or len(probe) != host["NMIPROBESIZE"] - host["NMI_PROBE"] or host["NMI_ARM"] != host["NMIPROBESIZE"]:
    failures.append(f"{args.nmiprobe} is {len(probe)} bytes, which NMI_PROBE {host['NMI_PROBE']}, NMIPROBESIZE {host['NMIPROBESIZE']} and NMI_ARM {host['NMI_ARM']} do not lay out behind a {size} byte stub")
if (host["NMI_GONE"], host["NMI_NEXT"]) != (host["NMIPROBESIZE"] - 8, host["NMIPROBESIZE"] - 4) or any(probe[-10:]):
    failures.append(f"{args.nmiprobe} does not end in zeroed state bytes, NMI_GONE {host['NMI_GONE']} and NMI_NEXT {host['NMI_NEXT']}")
#Its lea must reach those two bytes, which the count and the target are addressed from.
if probe[:4] != bytes.fromhex("2F0841FA") or 4 + struct.unpack(">h", probe[4:6])[0] != len(probe) - 10:
    failures.append(f"{args.nmiprobe} does not open by saving a0 and pointing it at its state byte")
#The restorer is copied right after the probe, its two fields patched or written at run time and its snapshot allocated past it, so the artifact answers for where each lands.
arm = open(args.nmiarm, "rb").read()
if len(arm) != host["NMI_SNAP"] - host["NMI_ARM"]:
    failures.append(f"{args.nmiarm} is {len(arm)} bytes but NMI_SNAP - NMI_ARM is {host['NMI_SNAP'] - host['NMI_ARM']}")
if host["NMIARMSIZE"] != host["NMI_SNAP"] + 62 * 4:
    failures.append(f"NMIARMSIZE is {host['NMIARMSIZE']}, not NMI_SNAP plus the 62 vectors the snapshot holds")
#Each entry opens by making room for its jump and saving registers, so a moved entry shows as a wrong opcode.
for (name, regs) in (("NMI_ARM", "48E7C0C0"), ("NMI_RESTORE", "48E7C0E0")):
    at = host[name] - host["NMI_ARM"]
    if arm[at:at + 6] != bytes.fromhex("598F" + regs):
        failures.append(f"{args.nmiarm} offset {at} is not the subq/movem that {name} starts with")
for name in ("NMI_REALENTRY", "NMI_HELD"):
    at = host[name] - host["NMI_ARM"]
    if arm[at:at + 4] != bytes(4):
        failures.append(f"{args.nmiarm} offset {at} is not the zeroed {name} field")
#runexit.S checks its own offsets as it assembles; what is left is its size, which the host allocates by, and that the fields the host patches are empty.
runexit = open(args.runexit, "rb").read()
if len(runexit) != host["RUNEXITSIZE"] or host["RUNEXITBLOCK"] != host["RUNEXITSIZE"] + 62 * 4 or any(runexit[host["RUNEXIT_ARM"]:host["RUNEXIT_RECORD"] + 4]):
    failures.append(f"{args.runexit} is {len(runexit)} bytes with RUNEXITSIZE {host['RUNEXITSIZE']} and RUNEXITBLOCK {host['RUNEXITBLOCK']}, or its fields are not zero")
#coldkick is patched at install like the NMI stub, but its data leads the code rather than trailing it, so the artifact answers for the offsets directly and no template is needed.
cold = open(args.coldkick, "rb").read()
if len(cold) != host["COLDKICKSTUBSIZE"]:
    failures.append(f"{args.coldkick} is {len(cold)} bytes but COLDKICKSTUBSIZE is {host['COLDKICKSTUBSIZE']}")
if cold[host["COLDKICK_MAGIC"]:host["COLDKICK_MAGIC"] + 4] != struct.pack(">I", host["COLDKICKMAGIC"]):
    failures.append(f"{args.coldkick} has no coldkick magic at offset {host['COLDKICK_MAGIC']}")
#The fields the host patches are the COLDKICK_OFF_ names, found by prefix rather than listed: each must lie before the code the jmp at 0 enters, and still read as the zero it was assembled with.
code = 2 + struct.unpack(">h", cold[2:4])[0]
fields = sorted((value, name) for (name, value) in asm.items() if name.startswith("COLDKICK_OFF_") and name != "COLDKICK_OFF_MAGIC")
for ((off, name), end) in zip(fields, [value for (value, name) in fields[1:]] + [code]):
    if off + 2 > code:
        failures.append(f"{args.coldkick} field {name} at {off} is not before the code, which starts at {code}")
    elif cold[off:end] != bytes(end - off):
        failures.append(f"{args.coldkick} offset {off} is not the zeroed {name} field")
#A jmp d16(pc) leads it, because vasm would shorten a bra whose target is near and move every field below.
if cold[0:2] != bytes.fromhex("4EFA"):
    failures.append(f"{args.coldkick} does not start with a jmp d16(pc), so its data no longer leads the code")
#Both stubs are written into the kick block at fixed offsets, so a stub that outgrows its slot silently overwrites whatever follows. That is not theoretical: coldkick grew from 234 to 318 bytes and wrote straight over the board table, and the only symptom was a resident reporting no table to work from.
for (what, size, limit, next) in ((args.coldkick, host["COLDKICKSTUBSIZE"], host["KICKBLOCK_BOARDS"], "the board table"),
                                  (args.kickresident, host["KICKRESIDENTSTUBSIZE"], host["KICKBLOCK_GARY"] - host["KICKBLOCK_RESIDENT"], "the gary resident"),
                                  (args.kickgary, host["KICKGARYSTUBSIZE"], host["KICKBLOCK_COOL"] - host["KICKBLOCK_GARY"], "the CoolCapture stub")):
    if size > limit:
        failures.append(f"{what} is {size} bytes but only {limit} are free before {next} in the kick block")
#The board table ends where KickTagPtr's array begins, so the count both kickers refuse beyond has to follow every move of either.
room = (host["KICKBLOCK_TAGS"] - host["KICKBLOCK_BOARDS"] - host["KICKBOARD_FIRST"]) // host["KICKBOARDENTRY"]
if host["KICKBOARDROOM"] != room:
    failures.append(f"KICKBOARDROOM is {host['KICKBOARDROOM']} but {room} entries fit between the board table's head and KICKBLOCK_TAGS")
#The resident is patched at install too, and exec enters it at rt_Init rather than at offset 0, so the data leads it behind no jump and the RomTag has to sit where the host expects to patch it.
res = open(args.kickresident, "rb").read()
if len(res) != host["KICKRESIDENTSTUBSIZE"]:
    failures.append(f"{args.kickresident} is {len(res)} bytes but KICKRESIDENTSTUBSIZE is {host['KICKRESIDENTSTUBSIZE']}")
if res[host["KICKRESIDENT_MAGIC"]:host["KICKRESIDENT_MAGIC"] + 4] != struct.pack(">I", host["KICKRESIDENTMAGIC"]):
    failures.append(f"{args.kickresident} has no kickresident magic at offset {host['KICKRESIDENT_MAGIC']}")
if res[host["KICKRESIDENT_ROMTAG"]:host["KICKRESIDENT_ROMTAG"] + 2] != bytes.fromhex("4AFC"):
    failures.append(f"{args.kickresident} has no RTC_MATCHWORD at KICKRESIDENT_ROMTAG {host['KICKRESIDENT_ROMTAG']}")
#rt_Pri decides where the module lands in the coldstart order, which is the whole reason it re-adds memory before anything allocates.
if res[host["KICKRESIDENT_ROMTAG"] + 13] != host["KICKRESIDENTPRI"]:
    failures.append(f"{args.kickresident} rt_Pri is {res[host['KICKRESIDENT_ROMTAG'] + 13]}, not the {host['KICKRESIDENTPRI']} KICKRESIDENTPRI names")
for (name, width) in (("KICKRESIDENT_FLAGS", 2), ("KICKRESIDENT_PROGRESS", 2), ("KICKRESIDENT_MATCHTAG", 4), ("KICKRESIDENT_ENDSKIP", 4), ("KICKRESIDENT_NAME", 4), ("KICKRESIDENT_IDSTRING", 4), ("KICKRESIDENT_INIT", 4)):
    if res[host[name]:host[name] + width] != bytes(width):
        failures.append(f"{args.kickresident} offset {host[name]} is not the zeroed {name} field")
#The two extra entries are jmp d16(pc)'s at fixed offsets behind the data block, so the RomTag in the image and the stub's call cannot land mid-instruction.
for name in ("KICKRESIDENT_EARLY", "KICKRESIDENT_ACCEPT"):
    if res[host[name]:host[name] + 2] != bytes.fromhex("4EFA"):
        failures.append(f"{args.kickresident} offset {host[name]} is not the jmp d16(pc) {name} names")
#The entry is whatever follows the fixed data block, so a movem there is the cheapest proof the block has not grown or shrunk under the host's patch offsets.
if res[host["KICKRESIDENT_ENTRY"]:host["KICKRESIDENT_ENTRY"] + 2] != bytes.fromhex("48E7"):
    failures.append(f"{args.kickresident} offset {host['KICKRESIDENT_ENTRY']} is not the movem the code starts with, so the data block has moved")
#The gary resident is its RomTag and three instructions; patched at install, so its fields must be zero and its entry the bclr.
gary = open(args.kickgary, "rb").read()
if len(gary) != host["KICKGARYSTUBSIZE"]:
    failures.append(f"{args.kickgary} is {len(gary)} bytes but KICKGARYSTUBSIZE is {host['KICKGARYSTUBSIZE']}")
if gary[host["KICKGARY_ROMTAG"]:host["KICKGARY_ROMTAG"] + 2] != bytes.fromhex("4AFC"):
    failures.append(f"{args.kickgary} has no RTC_MATCHWORD at KICKGARY_ROMTAG {host['KICKGARY_ROMTAG']}")
if gary[host["KICKGARY_ROMTAG"] + 13] != host["KICKGARYPRI"]:
    failures.append(f"{args.kickgary} rt_Pri is {gary[host['KICKGARY_ROMTAG'] + 13]}, not the {host['KICKGARYPRI']} KICKGARYPRI names")
for name in ("KICKGARY_MATCHTAG", "KICKGARY_ENDSKIP", "KICKGARY_NAME", "KICKGARY_IDSTRING", "KICKGARY_INIT"):
    if gary[host[name]:host[name] + 4] != bytes(4):
        failures.append(f"{args.kickgary} offset {host[name]} is not the zeroed {name} field")
if gary[host["KICKGARY_ENTRY"]:host["KICKGARY_ENTRY"] + 4] != bytes.fromhex("41FA") + struct.pack(">h", host["KICKGARY_ROMTAG"] - host["KICKGARY_ENTRY"] - 2):
    failures.append(f"{args.kickgary} offset {host['KICKGARY_ENTRY']} is not its lea romtag(pc),a0, so the RomTag has moved")
#The claimer is patched at install like the resident, but it is bump-allocated rather than written to a fixed block offset, so it has no slot to outgrow and none of the checks above apply to it.
#Its table leads the code, so the entry check below is what catches a body whose size changed under the host's write offsets.
claim = open(args.kickclaim, "rb").read()
if len(claim) != host["KICKCLAIMSTUBSIZE"]:
    failures.append(f"{args.kickclaim} is {len(claim)} bytes but KICKCLAIMSTUBSIZE is {host['KICKCLAIMSTUBSIZE']}")
if claim[host["KICKCLAIM_MAGIC"]:host["KICKCLAIM_MAGIC"] + 4] != struct.pack(">I", host["KICKCLAIMMAGIC"]):
    failures.append(f"{args.kickclaim} has no kickclaim magic at offset {host['KICKCLAIM_MAGIC']}")
if claim[host["KICKCLAIM_ROMTAG"]:host["KICKCLAIM_ROMTAG"] + 2] != bytes.fromhex("4AFC"):
    failures.append(f"{args.kickclaim} has no RTC_MATCHWORD at KICKCLAIM_ROMTAG {host['KICKCLAIM_ROMTAG']}")
if claim[host["KICKCLAIM_ROMTAG"] + 13] != host["KICKCLAIMPRI"]:
    failures.append(f"{args.kickclaim} rt_Pri is {claim[host['KICKCLAIM_ROMTAG'] + 13]}, not the {host['KICKCLAIMPRI']} KICKCLAIMPRI names")
#The table is what the host writes into, so it has to assemble as the zeroed run its own entry count describes.
if claim[host["KICKCLAIM_TABLE"]:host["KICKCLAIM_TABLE"] + host["KICKCLAIMENTRIES"] * host["KICKCLAIMENTRY"]] != bytes(host["KICKCLAIMENTRIES"] * host["KICKCLAIMENTRY"]):
    failures.append(f"{args.kickclaim} offset {host['KICKCLAIM_TABLE']} is not {host['KICKCLAIMENTRIES']} zeroed entries of {host['KICKCLAIMENTRY']} bytes")
for (name, width) in (("KICKCLAIM_FLAGS", 2), ("KICKCLAIM_PROGRESS", 2), ("KICKCLAIM_COUNT", 2), ("KICKCLAIM_SERPER", 2), ("KICKCLAIM_UNCHECKED", 2), ("KICKCLAIM_BAD", 2), ("KICKCLAIM_LEFT", 2), ("KICKCLAIM_MATCHTAG", 4), ("KICKCLAIM_ENDSKIP", 4), ("KICKCLAIM_NAME", 4), ("KICKCLAIM_IDSTRING", 4), ("KICKCLAIM_INIT", 4)):
    if claim[host[name]:host[name] + width] != bytes(width):
        failures.append(f"{args.kickclaim} offset {host[name]} is not the zeroed {name} field")
if claim[host["KICKCLAIM_EARLY"]:host["KICKCLAIM_EARLY"] + 2] != bytes.fromhex("4EFA"):
    failures.append(f"{args.kickclaim} offset {host['KICKCLAIM_EARLY']} is not the jmp d16(pc) KICKCLAIM_EARLY names, which the resident's early entry calls")
#The second pass's RomTag, which the host patches by exec's rt_ offsets from it: MatchTag 2, EndSkip 6, Pri 13, Name 14, IdString 18, Init 22.
late = host["KICKCLAIM_LATETAG"]
if claim[late:late + 2] != bytes.fromhex("4AFC") or claim[late + 13] != host["KICKCLAIMLATEPRI"]:
    failures.append(f"{args.kickclaim} offset {late} is not the second pass's RomTag at KICKCLAIMLATEPRI {host['KICKCLAIMLATEPRI']}")
for field in (2, 6, 14, 18, 22):
    if claim[late + field:late + field + 4] != bytes(4):
        failures.append(f"{args.kickclaim} offset {late + field} is not a zeroed field of the second pass's RomTag")
if claim[host["KICKCLAIM_LATE"]:host["KICKCLAIM_LATE"] + 2] != bytes.fromhex("4EFA"):
    failures.append(f"{args.kickclaim} offset {host['KICKCLAIM_LATE']} is not the jmp d16(pc) KICKCLAIM_LATE names, which the second pass's rt_Init points at")
if claim[host["KICKCLAIM_ENTRY"]:host["KICKCLAIM_ENTRY"] + 2] != bytes.fromhex("48E7"):
    failures.append(f"{args.kickclaim} offset {host['KICKCLAIM_ENTRY']} is not the movem the code starts with, so the table has moved")
#The guard is laid out as the claimer is, plus a second entry for ColdCapture, which is where a stale offset would send the cold start.
guard = open(args.kickguard, "rb").read()
if len(guard) != host["KICKGUARDSTUBSIZE"]:
    failures.append(f"{args.kickguard} is {len(guard)} bytes but KICKGUARDSTUBSIZE is {host['KICKGUARDSTUBSIZE']}")
if guard[host["KICKGUARD_MAGIC"]:host["KICKGUARD_MAGIC"] + 4] != struct.pack(">I", host["KICKGUARDMAGIC"]):
    failures.append(f"{args.kickguard} has no kickguard magic at offset {host['KICKGUARD_MAGIC']}")
if guard[host["KICKGUARD_ROMTAG"]:host["KICKGUARD_ROMTAG"] + 2] != bytes.fromhex("4AFC"):
    failures.append(f"{args.kickguard} has no RTC_MATCHWORD at KICKGUARD_ROMTAG {host['KICKGUARD_ROMTAG']}")
if guard[host["KICKGUARD_ROMTAG"] + 13] != host["KICKGUARDPRI"]:
    failures.append(f"{args.kickguard} rt_Pri is {guard[host['KICKGUARD_ROMTAG'] + 13]}, not the {host['KICKGUARDPRI']} KICKGUARDPRI names")
if guard[host["KICKGUARD_TABLE"]:host["KICKGUARD_TABLE"] + host["KICKGUARDENTRIES"] * host["KICKGUARDENTRY"]] != bytes(host["KICKGUARDENTRIES"] * host["KICKGUARDENTRY"]):
    failures.append(f"{args.kickguard} offset {host['KICKGUARD_TABLE']} is not {host['KICKGUARDENTRIES']} zeroed entries of {host['KICKGUARDENTRY']} bytes")
for (name, width) in (("KICKGUARD_FLAGS", 2), ("KICKGUARD_PROGRESS", 2), ("KICKGUARD_COUNT", 2), ("KICKGUARD_SERPER", 2), ("KICKGUARD_FRAMES", 2), ("KICKGUARD_ESCAPE", 2), ("KICKGUARD_BOOTS", 2), ("KICKGUARD_FAILED", 2), ("KICKGUARD_FOUND", 4), ("KICKGUARD_METHOD", 2), ("KICKGUARD_TABLES", 4), ("KICKGUARD_MATCHTAG", 4), ("KICKGUARD_ENDSKIP", 4), ("KICKGUARD_NAME", 4), ("KICKGUARD_IDSTRING", 4), ("KICKGUARD_INIT", 4)):
    if guard[host[name]:host[name] + width] != bytes(width):
        failures.append(f"{args.kickguard} offset {host[name]} is not the zeroed {name} field")
if guard[host["KICKGUARD_ENTRY"]:host["KICKGUARD_ENTRY"] + 2] != bytes.fromhex("2F0A"):
    failures.append(f"{args.kickguard} offset {host['KICKGUARD_ENTRY']} is not the move.l a2,-(sp) the resident starts with, so the table has moved")
if guard[host["KICKGUARD_CAPTURE"]:host["KICKGUARD_CAPTURE"] + 4] != bytes.fromhex("48E7FFFE"):
    failures.append(f"{args.kickguard} offset {host['KICKGUARD_CAPTURE']} is not the movem the ColdCapture entry starts with")
#kickfault is neither patched nor written to a fixed slot, so none of the checks above fit it. What it needs checking for is the bug it actually had: its fault entries were 10 bytes while a constant said 12, so three of four vectors were installed inside instructions and the module faked 32 records before anybody noticed.
fault = open(args.kickfault, "rb").read()
record = fault.find(struct.pack(">I", host["KICKFAULTMAGIC"]))
if record < 0:
    failures.append(f"{args.kickfault} has no kickfault magic anywhere, so its record cannot be located")
else:
    #The flags word is the one non-zero field the record assembles with, so finding it where KICKFAULT_FLAGS says proves the dcb runs above it are the sizes the constants claim.
    if fault[record + host["KICKFAULT_FLAGS"]:record + host["KICKFAULT_FLAGS"] + 2] != struct.pack(">H", 1 << host["KICKFAULT_FLAGBIT_CLEAR"]):
        failures.append(f"{args.kickfault} offset {host['KICKFAULT_FLAGS']} of the record is not the flags word assembled with bit {host['KICKFAULT_FLAGBIT_CLEAR']} set")
    blank = [n for n in range(4, host["KICKFAULTSIZE"]) if fault[record + n] and n not in (host["KICKFAULT_FLAGS"], host["KICKFAULT_FLAGS"] + 1)]
    if blank:
        failures.append(f"{args.kickfault} record is not zero except for its magic and flags, at offsets {blank}")
    #init follows the record immediately, so a movem there is the proof KICKFAULTSIZE is the size the record actually assembles to.
    if fault[record + host["KICKFAULTSIZE"]:record + host["KICKFAULTSIZE"] + 2] != bytes.fromhex("48E7"):
        failures.append(f"{args.kickfault} offset {host['KICKFAULTSIZE']} of the record is not the movem init starts with, so KICKFAULTSIZE is not the assembled size")
#Every fault entry starts subq.l #4,sp / movem.l d0-d7/a0-a6,-(sp) / moveq #n,d0, and carries its own index. Finding them by that shape means the check never has to know how long one is, which is the mistake being guarded against.
entries = [i for i in range(len(fault) - 8) if fault[i:i + 7] == bytes.fromhex("598F48E7FFFE70")]
if len(entries) != host["KICKFAULTVECTORS_HOOKED"]:
    failures.append(f"{args.kickfault} has {len(entries)} fault entries but KICKFAULTVECTORS_HOOKED is {host['KICKFAULTVECTORS_HOOKED']}")
elif [fault[i + 7] for i in entries] != list(range(len(entries))):
    failures.append(f"{args.kickfault} fault entries carry indices {[fault[i + 7] for i in entries]}, not 0..{len(entries) - 1} in order")
else:
    #faulttable is (vector, offset from the first entry) pairs, and the offsets are what the install loop adds to reach an entry. Recomputing them from the entries themselves is the check: if the table and the code ever disagree again, this is where it shows.
    offsets = bytes(i - entries[0] for i in entries)
    at = [i for i in range(0, len(fault) - 2 * len(entries), 2) if bytes(fault[i + 1:i + 1 + 2 * len(entries):2]) == offsets]
    if not at:
        failures.append(f"{args.kickfault} has no faulttable whose entry offsets are {list(offsets)}, the ones its own entries assemble to")
    else:
        #Distinct and in range, NOT ascending: the table is ordered by what is proven rather than by number, because KICKFAULT_HOOKED installs a prefix of it and the safe vectors have to come first.
        vectors = list(fault[at[0]:at[0] + 2 * len(entries):2])
        if len(set(vectors)) != len(vectors) or min(vectors) < 2 or max(vectors) > 47:
            failures.append(f"{args.kickfault} faulttable names vectors {vectors}, which are not distinct within 2..47")
#Read as the literal it is, since kickpatch.py's relative imports keep it from running alone.
fixes = [ast.literal_eval(node.value) for node in ast.parse(open(args.kickpatch).read()).body if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "ROMFIXES"][0]
table = b"".join(struct.pack(">6HIH", length, wanted, first, last, anchorat, int(anchor, 16), crc, len(steps) // 2) + bytes.fromhex(steps) + b"\0" * (len(steps) // 2 & 1) for (name, first, last, wanted, length, anchorat, anchor, crc, steps) in fixes) + b"\0\0"
if (count := open(args.softkick, "rb").read().count(table)) != 1:
    failures.append(f"{args.softkick} holds kickpatch.py's ROMFIXES as its romfixtable {count} times rather than once")
sites = [ast.literal_eval(node.value) for node in ast.parse(open(args.kickpatch).read()).body if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "ROMSITES"][0]
table = b"".join(struct.pack(">H", int(first, 16)) + b"".join(struct.pack(">2H", off, length) for (off, length) in chunks) + struct.pack(">2HI", 0, 0, crc) for (first, chunks, crc) in sites.values())
if (count := open(args.softkick, "rb").read().count(table)) != 1:
    failures.append(f"{args.softkick} holds kickpatch.py's ROMSITES as its romsitetable {count} times rather than once")
builds = [ast.literal_eval(node.value) for node in ast.parse(open(args.kickimage).read()).body if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "EMULATORBUILDS"][0]
table = b"".join(struct.pack(">I", checksum) for checksum in builds) + bytes(4)
if (count := open(args.softkick, "rb").read().count(table)) != 1:
    failures.append(f"{args.softkick} holds kickimage.py's EMULATORBUILDS as its emulatorbuilds {count} times rather than once")
keyed = [ast.literal_eval(node.value) for node in ast.parse(open(args.romutils).read()).body if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "KEYEDROM"][0]
if (count := open(args.softkick, "rb").read().count(keyed)) != 1:
    failures.append(f"{args.softkick} holds romutils.py's KEYEDROM as its keyedrom {count} times rather than once")
if failures:
    print("checkstublayout: " + "\ncheckstublayout: ".join(failures), file=sys.stderr)
    raise SystemExit(1)
print(f"checkstublayout: {len(PAIRS)} layout values agree, the template matches the stub in {args.artifact}, and {args.arossad}, {args.nmiprobe}, {args.nmiarm}, {args.coldkick}, {args.kickresident}, {args.kickgary}, {args.kickclaim}, {args.kickguard} and {args.kickfault} match their offsets")
