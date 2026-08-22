import struct
#Two debugger families exist and the kickstart version cannot tell them apart -- Hyperion 3.2.x is v45/47 with ROM-Wack, 3.0/3.1 are v39/40 with SAD -- so each is found by its entry instruction.
#Always match the whole six-byte instruction, never the bare $F1E2D3C4 constant: it also occurs in v39+ ROMs inside an unrelated exec routine, and again as the cmpi.l operand two instructions later.
ROMWACKENTRY = bytes.fromhex("2f3cf1e2d3c4")
SADNMI = bytes.fromhex("2f3c534144bf")
SADCRASH = bytes.fromhex("2f3c53414421")
#The distance back from exec's own rt_EndSkip, which tracks the end of the module far more stably than its start; setnmi.S walks the same $1000 words.
SCANBYTES = 0x2000
NMIVECTOR = 0x7C
#A kickstart image is 512K and 512K aligned, in ROM or soft-kicked into RAM.
KICKMASK = 0xFFF80000
NMIMAGIC = 0x4E4D4921
NMISTUBSIZE = 58
(NMI_COUNTOP, NMI_ENTRYOP, NMI_MAGIC, NMI_ORIG, NMI_COUNT, NMI_STACK, NMI_STACKSIZE) = (20, 34, 38, 42, 46, 50, 54)
#Byte for byte the template in setnmi.S and bootblock_optdebug.S. Three longwords are patched; the rest is position independent.
NMITEMPLATE = bytes.fromhex("08170000671408170001670e08170002670852b9deadbeef4e732f3c0000001f4ef9deadbeef4e4d4921" + "00" * 16)
#Ten times the measured high-water for a session of exec calls, since from an NMI entry the interrupted task's own stack cannot be borrowed.
CALLSTACKSIZE = 1024
def kickregion(amiga, execlib):
    #exec's own name string is inside the running kickstart wherever that was mapped, which is the only portable way to recognise a default handler: an address range says nothing once AllocMem hands out 32-bit fast RAM or the kickstart is soft-kicked into RAM.
    return amiga.peek32(execlib.base + execlib.ln_Name) & KICKMASK
def classify(amiga, target, magic, magicoffset, region):
    #MAGIC before any address test, for the same reason.
    if not target:
        return "unset"
    if not target & 1:
        if amiga.peek32(target + magicoffset) == magic:
            return "ours"
        head = amiga.readmem(target, 6)
        if head == SADNMI:
            return "sadnmi"
        if head == SADCRASH:
            return "sadcrash"
    if target & KICKMASK == region:
        return "default"
    return "foreign"
def findentry(session, sadsignature):
    (amiga, execlib) = (session.amiga, session.execlib)
    resident = execlib.FindResident(session.snip.getaddrstr("exec.library"))
    if not resident:
        raise SystemExit("FindResident could not find exec.library in this kickstart")
    anchor = amiga.peek32(resident + execlib.rt_EndSkip)
    window = session.snip.readmem(anchor - SCANBYTES, SCANBYTES)
    for (kind, signature) in (("romwack", ROMWACKENTRY), ("sad", sadsignature)):
        #rfind, since the entry sits below the anchor and setnmi.S walks backwards to it.
        found = window.rfind(signature)
        if found >= 0:
            return (kind, anchor - SCANBYTES + found)
    raise SystemExit("neither debugger's entry instruction is in this kickstart")
def nmistate(amiga, execlib):
    target = amiga.peek32(NMIVECTOR)
    return (classify(amiga, target, NMIMAGIC, NMI_MAGIC, kickregion(amiga, execlib)), target)
def installnmi(session):
    (amiga, execlib) = (session.amiga, session.execlib)
    (state, old) = nmistate(amiga, execlib)
    if state in ("ours", "sadnmi"):
        return (state, old, False)
    if state not in ("unset", "default"):
        raise SystemExit(f"the level-7 vector holds {old:#x}, which is {state}; refusing to overwrite a handler that is not a default")
    (kind, entry) = findentry(session, SADNMI)
    if kind == "sad":
        #SAD's ROM already holds a complete NMI entry, so nothing is allocated.
        amiga.poke32(NMIVECTOR, entry)
        return ("sadnmi", entry, True)
    stub = execlib.AllocMem(NMISTUBSIZE, execlib.MEMF_PUBLIC)
    image = bytearray(NMITEMPLATE)
    struct.pack_into(">I", image, NMI_COUNTOP, stub + NMI_COUNT)
    struct.pack_into(">I", image, NMI_ENTRYOP, entry)
    struct.pack_into(">I", image, NMI_ORIG, old)
    amiga.writemem(stub, bytes(image))
    if amiga.readmem(stub, NMISTUBSIZE) != bytes(image):
        raise SystemExit(f"the stub at {stub:#x} did not land intact; not installing it")
    try:
        callstack = execlib.AllocMem(CALLSTACKSIZE, execlib.MEMF_PUBLIC)
    except BufferError:
        #Worth installing without one: the host refuses to call rather than borrowing the interrupted task's stack.
        callstack = 0
    if callstack:
        amiga.poke32(stub + NMI_STACK, callstack)
        amiga.poke32(stub + NMI_STACKSIZE, CALLSTACKSIZE)
    #Written last, so a stray NMI part way through cannot land on a half-built stub.
    amiga.poke32(NMIVECTOR, stub)
    return ("ours", stub, True)
def removenmi(session):
    (amiga, execlib) = (session.amiga, session.execlib)
    (state, target) = nmistate(amiga, execlib)
    if state == "sadnmi":
        #The do-nothing RTE that is the default sits immediately in front of SAD's entry.
        if amiga.peek16(target - 2) != 0x4E73:
            raise SystemExit(f"no RTE at {target - 2:#x}; refusing to guess what the vector held before")
        amiga.poke32(NMIVECTOR, target - 2)
        return (state, 0)
    if state != "ours":
        raise SystemExit(f"the level-7 vector holds {target:#x}, which is {state}; nothing of ours to remove")
    orig = amiga.peek32(target + NMI_ORIG)
    stack = amiga.peek32(target + NMI_STACK)
    size = amiga.peek32(target + NMI_STACKSIZE)
    #Restored before anything is freed, so the vector never points at memory that is back on the free list.
    amiga.poke32(NMIVECTOR, orig)
    execlib.FreeMem(target, NMISTUBSIZE)
    #unsetnmi.S can free the call stack because it runs on its own process stack. We cannot when the debugger has adopted it: every call, this FreeMem included, runs on it, and the session's own call task TCB is carved from it.
    if stack and size and amiga.callstack is None:
        execlib.FreeMem(stack, size)
        return (state, 0)
    return (state, stack if stack and size else 0)
