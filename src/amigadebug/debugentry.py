from .node import Node
from .resources import asmdata
from .stublayout import AROSMAGIC, AROSSTUBSIZE, AROS_BOUNCE, AROS_COUNT, AROS_GONE, AROS_MAGIC, AROS_ORIGNMI, AROS_STACK, AROS_STACKSIZE, CALLSTACKSIZE, KICKMASK, NMIARMSIZE, NMIMAGIC, NMIPROBESIZE, NMISTUBSIZE, NMITEMPLATE, NMI_ARM, NMI_COUNT, NMI_COUNTOP, NMI_ENTRYOP, NMI_GONE, NMI_HELD, NMI_MAGIC, NMI_NEXT, NMI_ORIG, NMI_PROBE, NMI_PUSH, NMI_REALENTRY, NMI_RESTORE, NMI_SNAP, NMI_STACK, NMI_STACKSIZE, RBFDATASIZE, RBFMAGIC, RBF_BLOCK, RBF_IVECT, RBF_MAGIC, RBF_SIZE, RBF_VBR, TRAPMAGIC, TRAPSTUBSIZE, TRAP_MAGIC, TRAP_ORIG
import struct
#Two debugger families exist and the kickstart version cannot tell them apart -- Hyperion's 3.1.4 and 3.2.x are v46 and v47 with ROM-Wack, 3.0/3.1 are v39/40 with SAD -- so each is found by its entry instruction.
#Always match the whole six-byte instruction, never the bare $F1E2D3C4 constant: it also occurs in v39+ ROMs inside an unrelated exec routine, and again as the cmpi.l operand two instructions later.
ROMWACKENTRY = bytes.fromhex("2f3cf1e2d3c4")
SADNMI = bytes.fromhex("2f3c534144bf")
SADCRASH = bytes.fromhex("2f3c53414421")
RTE = bytes.fromhex("4e73")
#The distance back from exec's own rt_EndSkip, which tracks the end of the module far more stably than its start; setnmi.S walks the same words.
SCANBYTES = 0x2000
#And past it: 3.0's exec keeps SAD behind its resident, its entries $130 and $19A above rt_EndSkip (39.106 and 39.65), where every other kickstart's lie below.
SCANPAST = 0x400
NMIVECTOR = 0x7C
LEVEL3VECTOR = 0x6C
def heldvbr(amiga):
    #setrbf holds the VBR it found across its Debug() and puts it back after, so that table, not the one a ROM-Wack entry leaves live, is the machine's.
    data = amiga.peek32(amiga.peek32(4) + RBF_IVECT)
    if not data or data & 1:
        return 0
    area = amiga.readmem(data, RBFDATASIZE)
    (magic, block, size, vbr) = (struct.unpack_from(">I", area, at)[0] for at in (RBF_MAGIC, RBF_BLOCK, RBF_SIZE, RBF_VBR))
    if magic != RBFMAGIC or data + RBFDATASIZE > block + size:
        return 0
    return vbr
def entryvbr(amiga):
    #SAD's frame keeps VBR as the entry found it; a ROM-Wack entry zeroes it on 1.3, 2.04 and 3.1.4 and keeps it on 3.2, and AROS keeps it too, which our tools and AROS stub zero around its Debug().
    if amiga.debugger == "SAD":
        return amiga.peek32(amiga._ctxframe + amiga.SAD_VBR)
    if amiga.debugger == "RomWack":
        return heldvbr(amiga)
    return 0
def vectorbase(session):
    #Where the CPU takes its vectors: setvbr, some bootblocks and some ROM modules move VBR off 0.
    (amiga, execlib) = (session.amiga, session.execlib)
    if not execlib or execlib.cputype() == "68000":
        return 0
    #Woken and not yet handed over: once a debugger has the machine, its entry is the record, setrbf's included.
    woken = session.proxy and amiga.woken and amiga.live
    if not woken and (base := entryvbr(amiga)):
        return base
    #3.2's ROM-Wack entry keeps a moved VBR and records it nowhere, so without setrbf's record only the CPU can say; a woken proxy had no entry to read it from.
    kept = amiga.debugger == "RomWack" and execlib.version >= 47
    if kept and not woken and not session.snip:
        session._startsnippets()
    if woken or kept:
        return amiga.callargs(addr=session.snip.getaddrasm("vbr.o"), a6=execlib.base, result="d0")
    return 0
def putvector(amiga, base, offset, value):
    #The table at 0 takes it too wherever it held the same: a ROM-Wack entry on 1.3, 2.04 and 3.1.4 zeroes VBR, and one saved original then still fits both.
    if base and amiga.peek32(offset) == amiga.peek32(base + offset):
        amiga.poke32(offset, value)
    amiga.poke32(base + offset, value)
    return
def kickregion(amiga, execlib):
    #exec's own name string is inside the running kickstart wherever that was mapped, which is the only portable way to recognise a default handler: an address range says nothing once AllocMem hands out 32-bit fast RAM or the kickstart is soft-kicked into RAM.
    return amiga.peek32(execlib.base + execlib.ln_Name) & KICKMASK
def strappark(session):
    #Whether a resume goes back into a debugstrap boot block, the one place the long at address 0 is read as how the boot should go on.
    amiga = session.amiga
    #SAD's debug loop holds the machine for a session with snippets, and what a resume goes back to is the entry that loop keeps.
    entry = session.execlib._loopentry if session.indebugloop else amiga.context
    #AROS's plain Debug() leaves no frame to tell by.
    if amiga.debugger not in ("RomWack", "SAD"):
        return False
    #By reads alone, which a call proxy answers itself: a debugger's own method asked through it, calledbytask() among them, ends the proxy.
    if entry["xcpt"] not in (0, amiga.CALLPADCAUSE) or entry["sr"] & 0x2000:
        return False
    #ROM-Wack stops inside Debug(), its caller's return address on the user stack; SAD's frame is the caller's own, stopped after the call.
    back = amiga.peek32(entry["usp"]) if amiga.debugger == "RomWack" else entry["pc"]
    if amiga.peek32(back - 4) != amiga.DEBUGCALL:
        return False
    block = asmdata("bootblock_debugstrap.o")
    #By its banner, which names the two answers, so that another build's block is known too: only the code around them moves.
    name = b"bootblock_debugstrap"
    wanted = [name] + [line for line in block[block.index(name):].split(b"\n") if line.lstrip().startswith(b"$FFFFFFF")]
    #As much as this build's block holds past its own call, so the read ends inside any block whose call lies no later.
    rest = amiga.readmem(back, len(block) - block.index(struct.pack(">I", amiga.DEBUGCALL)) - 4)
    return all(line in rest for line in wanted)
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
        #3.x's own level-7 default, and where SetPatch's NMI patch aims 2.0x's: still the kickstart's, but NMI does nothing there.
        if head.startswith(RTE) and target & KICKMASK == region:
            return "rte"
    if target & KICKMASK == region:
        return "default"
    return "foreign"
def findentry(session, sadsignature):
    (amiga, execlib) = (session.amiga, session.execlib)
    resident = execlib.FindResident(session.snip.getaddrstr("exec.library"))
    if not resident:
        raise SystemExit("FindResident could not find exec.library in this kickstart")
    anchor = amiga.peek32(resident + execlib.rt_EndSkip)
    #The session's readmem, the proxy's while it runs, so a woken session scans without handing over to a debugger whose entry zeroes VBR.
    window = amiga.readmem(anchor - SCANBYTES, SCANBYTES + SCANPAST)
    for (kind, signature) in (("romwack", ROMWACKENTRY), ("sad", sadsignature)):
        #rfind, since setnmi.S walks backwards from the window's top and takes the first it meets.
        found = window.rfind(signature)
        if found >= 0:
            return (kind, anchor - SCANBYTES + found)
    raise SystemExit("neither debugger's entry instruction is in this kickstart")
#AROS is its own case throughout: findentry() scans a kickstart for the two Commodore debuggers' entry instructions and correctly finds neither, and the stub it installs is written verbatim rather than patched.
#m68k_exception.c leaves vector 31 unset, commented "for debuggers", but a booted AROS holds a real handler there: measured 2026-09-02, an interrupt prologue inside AROS's own image rather than the bare RTE a Commodore ROM leaves.
#The same region test still tells it from anything else, since AROS is soft-kicked into RAM 512K aligned exactly like a kickstart and exec's own name string lands inside it.
def arosnmistate(amiga):
    target = amiga.peek32(NMIVECTOR)
    #From the base the backend read at attach, since a frameless entry has no ExecLibrary: building one calls, and the stub is what makes calls possible.
    return (classify(amiga, target, AROSMAGIC, AROS_MAGIC, amiga.peek32(amiga.execbase + Node.ln_Name) & KICKMASK), target)
def installarosnmi(session):
    amiga = session.amiga
    (state, old) = arosnmistate(amiga)
    if state == "ours":
        return (state, old, False)
    if state not in ("unset", "default", "rte"):
        raise SystemExit(f"the level-7 vector holds {old:#x}, which is {state}; refusing to overwrite a handler that is not a default")
    #AM, not a call: an entry that arrived without a register frame cannot make one, and installing the stub is what gives later entries a frame at all.
    stub = amiga.allocatememory(AROSSTUBSIZE)
    image = asmdata("arossad.o")
    amiga.writemem(stub, image)
    if amiga.readmem(stub, AROSSTUBSIZE) != image:
        amiga.freememory(stub)
        raise SystemExit(f"the stub at {stub:#x} did not land intact; not installing it")
    amiga.poke32(stub + AROS_ORIGNMI, old)
    try:
        callstack = amiga.allocatememory(CALLSTACKSIZE)
    except BufferError:
        #Worth installing without one: the host refuses to call rather than borrowing the interrupted task's stack.
        callstack = 0
    if callstack:
        amiga.poke32(stub + AROS_STACK, callstack)
        amiga.poke32(stub + AROS_STACKSIZE, CALLSTACKSIZE)
    #Written last, so a stray NMI part way through cannot land on a half-built stub.
    amiga.poke32(NMIVECTOR, stub)
    return ("ours", stub, True)
def removearosnmi(session):
    amiga = session.amiga
    (state, target) = arosnmistate(amiga)
    if state != "ours":
        raise SystemExit(f"the level-7 vector holds {target:#x}, which is {state}; nothing of ours to remove")
    #The ROM-Wack stub jumps into the debugger and never comes back, so freeing it under a parked machine costs nothing. This one is what the machine returns THROUGH: Debug() returns into it, and its own code restores USP and rte's from there.
    #So freeing it while parked in it leaves the resume executing whatever the allocator has since put in its place.
    if amiga.frame is not None:
        raise SystemExit(f"this entry came in through the stub at {target:#x} and will resume through it; refusing to free code the machine is standing in. Resume, re-enter through Debug(), and remove from there")
    (orig, stack) = (amiga.peek32(target + AROS_ORIGNMI), amiga.peek32(target + AROS_STACK))
    #Restored before anything is freed, so the vector never points at memory that is back on the free list.
    amiga.poke32(NMIVECTOR, orig)
    amiga.freememory(target)
    #Nothing may read the stub's fields again once it is back on the free list.
    amiga.stub = None
    if stack and amiga.callstack is None:
        amiga.freememory(stack)
        return (state, 0)
    return (state, stack)
def nmistate(amiga, execlib, base):
    if amiga.debugger == "AROSSAD":
        return arosnmistate(amiga)
    target = amiga.peek32(base + NMIVECTOR)
    return (classify(amiga, target, NMIMAGIC, NMI_MAGIC, kickregion(amiga, execlib)), target)
def nmichain(amiga, stub):
    #What the stub's jmp passes on its way to the debugger's entry: the probe on a 68020 or later, then the VBR restorer where ROM-Wack zeroes VBR.
    entry = amiga.peek32(stub + NMI_ENTRYOP)
    if (probe := entry == stub + NMI_PROBE):
        entry = amiga.peek32(stub + NMI_NEXT)
    if (arm := entry == stub + NMI_ARM):
        entry = amiga.peek32(stub + NMI_REALENTRY)
    return (probe, arm, entry)
def installnmi(session):
    if session.amiga.debugger == "AROSSAD":
        return installarosnmi(session) + (0,)
    (amiga, execlib) = (session.amiga, session.execlib)
    #Before VBR is read: the scan can hand a woken session over to a debugger whose entry zeroes VBR.
    (kind, entry) = findentry(session, SADNMI)
    base = vectorbase(session)
    (state, old) = nmistate(amiga, execlib, base)
    if state in ("ours", "sadnmi"):
        return (state, old, False, base)
    if state not in ("unset", "default", "rte"):
        raise SystemExit(f"the level-7 vector holds {old:#x}, which is {state}; refusing to overwrite a handler that is not a default")
    #A 68020 or later takes level-7 edges nobody sent, measured on a TF534's 68030, and the probe behind the stub drops them.
    probe = execlib.cputype() not in ("68000", "68010")
    if kind == "sad" and not probe:
        #SAD's ROM already holds a complete NMI entry, so nothing is allocated.
        putvector(amiga, base, NMIVECTOR, entry)
        return ("sadnmi", entry, True, base)
    #1.3's, 2.04's and 3.1.4's ROM-Wack zero VBR at entry and leave by one rte, so a table moved before the NMI comes back only through the restorer; 3.2's keeps VBR, and a restorer it never fires would undo a later deliberate VBR 0.
    arm = kind == "romwack" and execlib.cputype() != "68000" and execlib.version < 47
    stub = execlib.AllocMem(NMIARMSIZE if arm else NMIPROBESIZE if probe else NMISTUBSIZE, execlib.MEMF_PUBLIC)
    #The restorer sits behind the probe's room whether or not the probe runs, so every offset is fixed.
    image = bytearray(NMITEMPLATE) + (asmdata("nmiprobe.o") if probe or arm else b"") + (asmdata("nmiarm.o") if arm else b"")
    struct.pack_into(">I", image, NMI_COUNTOP, stub + NMI_COUNT)
    struct.pack_into(">I", image, NMI_ORIG, old)
    if kind == "sad":
        #In front of SAD the stub pushes SAD's own long and enters past SAD's push of it.
        image[NMI_PUSH:NMI_PUSH + 4] = SADNMI[2:]
        entry += len(SADNMI)
    #Linked from its far end: the debugger's entry, the restorer in front of it, the probe in front of that.
    if arm:
        struct.pack_into(">I", image, NMI_REALENTRY, entry)
        entry = stub + NMI_ARM
    if probe:
        struct.pack_into(">I", image, NMI_NEXT, entry)
        entry = stub + NMI_PROBE
    struct.pack_into(">I", image, NMI_ENTRYOP, entry)
    amiga.writemem(stub, bytes(image))
    if amiga.readmem(stub, len(image)) != bytes(image):
        raise SystemExit(f"the stub at {stub:#x} did not land intact; not installing it")
    try:
        #None in front of SAD, which allocates a call stack of its own.
        callstack = execlib.AllocMem(CALLSTACKSIZE, execlib.MEMF_PUBLIC) if kind == "romwack" else 0
    except BufferError:
        #Worth installing without one: the host refuses to call rather than borrowing the interrupted task's stack.
        callstack = 0
    if callstack:
        amiga.poke32(stub + NMI_STACK, callstack)
        amiga.poke32(stub + NMI_STACKSIZE, CALLSTACKSIZE)
    #A 68020+ may hold instruction cache lines for this memory from code that ran there before.
    execlib.ClearCacheU()
    #Written last, so a stray NMI part way through cannot land on a half-built stub.
    putvector(amiga, base, NMIVECTOR, stub)
    return ("ours", stub, True, base)
def removenmi(session):
    if session.amiga.debugger == "AROSSAD":
        return removearosnmi(session) + (0,)
    (amiga, execlib) = (session.amiga, session.execlib)
    base = vectorbase(session)
    (state, target) = nmistate(amiga, execlib, base)
    if state == "sadnmi":
        #The do-nothing RTE that is the default sits immediately in front of SAD's entry.
        if amiga.peek16(target - 2) != 0x4E73:
            raise SystemExit(f"no RTE at {target - 2:#x}; refusing to guess what the vector held before")
        putvector(amiga, base, NMIVECTOR, target - 2)
        return (state, 0, base)
    if state != "ours":
        raise SystemExit(f"the level-7 vector holds {target:#x}, which is {state}; nothing of ours to remove")
    orig = amiga.peek32(target + NMI_ORIG)
    stack = amiga.peek32(target + NMI_STACK)
    size = amiga.peek32(target + NMI_STACKSIZE)
    (probe, arm, _) = nmichain(amiga, target)
    #Restored before anything is freed, so the vector never points at memory that is back on the free list.
    putvector(amiga, base, NMIVECTOR, orig)
    if arm and amiga.peek32(LEVEL3VECTOR) == target + NMI_RESTORE:
        #Armed by the stay this session runs in: its level-3 original goes back, and VBR stays 0 after the resume.
        amiga.poke32(LEVEL3VECTOR, amiga.peek32(target + NMI_SNAP + (27 - 2) * 4))
    execlib.FreeMem(target, NMIARMSIZE if arm else NMIPROBESIZE if probe else NMISTUBSIZE)
    #unsetnmi.S can free the call stack because it runs on its own process stack. We cannot when the debugger has adopted it: every call, this FreeMem included, runs on it, and the session's own call task TCB is carved from it.
    if stack and size and amiga.callstack is None:
        execlib.FreeMem(stack, size)
        return (state, 0, base)
    return (state, stack if stack and size else 0, base)
#Every fault vector exec leaves on its generic ladder, minus the reserved ones that cannot fire and the TRAPs that belong to application software.
TRAPGROUP = (2, 3, 4, 5, 6, 7, 10, 11, 14, 15, 24)
VECTORNAMES = {0: "reset SSP", 1: "reset PC", 2: "bus error", 3: "address error", 4: "illegal instruction",
               5: "divide by zero", 6: "CHK", 7: "TRAPV", 8: "privilege violation", 9: "trace",
               10: "line A", 11: "line F", 13: "coprocessor protocol", 14: "format error",
               15: "uninitialised interrupt", 24: "spurious interrupt", 25: "level 1 autovector",
               26: "level 2 autovector", 27: "level 3 autovector", 28: "level 4 autovector",
               29: "level 5 autovector", 30: "level 6 autovector", 31: "level 7 autovector"}
for _trap in range(16):
    VECTORNAMES[32 + _trap] = f"TRAP #{_trap}"
def vectorname(vector):
    return VECTORNAMES.get(vector, "reserved")
def readvectors(amiga, base):
    return list(struct.unpack(">64I", amiga.readmem(base, 256)))
def defaulttable(amiga, execlib, table):
    #Every stub of ours records what it replaced, so the ladder can be measured against the table as exec left it however many vectors are already hooked. Anchoring on a live vector 4 breaks the moment vector 4 is the one hooked.
    region = kickregion(amiga, execlib)
    restored = list(table)
    for vector in range(64):
        target = table[vector]
        #Only somewhere outside the kickstart can be a stub of ours, which keeps this to a peek per hooked vector rather than per vector.
        if target and not target & 1 and target & KICKMASK != region and amiga.peek32(target + TRAP_MAGIC) == TRAPMAGIC:
            restored[vector] = amiga.peek32(target + TRAP_ORIG)
    return restored
#Each range is anchored on a vector this tool never hooks, so hooking one member cannot move the anchor and make the rest read as foreign. 16 is reserved on every 68000 family part, 32 is TRAP #0.
LADDERS = ((4, 24, 16), (32, 47, 32), (48, 63, 48))
#Off the ladder by design, so structure cannot vouch for them and hookable() reads what they point at: 2 and 3 share a handler on every ROM, and 1.3 gives 24 its own, which alerts AN_BogusExcpt.
OFFLADDER = (2, 3, 24)
def onladder(table, vector):
    #exec builds a two-byte stub per vector it does not use, so a vector still on that ladder is untouched and safe to take over.
    for (first, last, anchor) in LADDERS:
        #2.04 leaves Line A pointing one byte into its own slot, so tolerate the odd address rather than reading it as foreign.
        fits = lambda member: abs(table[member] - (table[anchor] + 2 * (member - anchor))) <= 1
        #The anchor fits itself whatever it holds, so it needs another rung to agree: 1.3 leaves 48 to 63 all 0.
        if first <= vector <= last:
            return fits(vector) if vector != anchor else any(fits(member) for member in range(first, last + 1) if member != anchor)
    #25 to 31 are the live interrupt autovectors and are never ours to take.
    return False
def hookable(amiga, table, region, vector):
    if vector in OFFLADDER:
        return classify(amiga, table[vector], TRAPMAGIC, TRAP_MAGIC, region) in ("default", "ours")
    return onladder(table, vector)
def trapstub(vector, entry, original):
    #The cause has to be pushed here: a plain 68000 puts no vector number in its exception frame, so a vector pointing straight at the shared entry reports whatever happened to be on the stack.
    return struct.pack(">HIHIII", 0x2F3C, vector, 0x4EF9, entry, TRAPMAGIC, original)
def trapgroup(execlib):
    #Line F is the FPU's escape rather than a fault where one is fitted.
    return tuple(vector for vector in TRAPGROUP if not (vector == 11 and execlib.fputype()))
def checkvectors(vectors):
    #$0 and $4 are not handlers: $4 holds ExecBase, and the reset SSP and PC come from the ROM overlaid at $0. --force is about who owns a vector, not which ones exist.
    #The table is read once, so a repeated vector hooks over its own stub or frees it twice, TRAP_MAGIC sitting past the MemChunk header a free writes.
    checked = []
    for vector in vectors:
        if not 2 <= vector <= 63:
            raise ValueError(f"vector {vector} is outside the exception vectors this can touch, 2 to 63.")
        if vector in checked:
            raise ValueError(f"vector {vector} is listed more than once.")
        checked.append(vector)
    return tuple(checked)
def hooktraps(session, vectors, force):
    vectors = checkvectors(vectors)
    (amiga, execlib) = (session.amiga, session.execlib)
    #Before VBR is read, as in installnmi().
    (kind, entry) = findentry(session, SADCRASH)
    base = vectorbase(session)
    region = kickregion(amiga, execlib)
    table = readvectors(amiga, base)
    defaults = defaulttable(amiga, execlib, table)
    ours = [vector for vector in vectors if classify(amiga, table[vector], TRAPMAGIC, TRAP_MAGIC, region) == "ours"]
    #Every vector is judged before any is taken, so a refusal leaves the machine as it was found.
    taken = [vector for vector in vectors if vector not in ours and not hookable(amiga, defaults, region, vector)]
    if taken and not force:
        held = "; ".join(f"vector {vector} ({vectorname(vector)}) holds {defaults[vector]:#x}" for vector in taken)
        them = "it" if len(taken) == 1 else "them"
        raise SystemExit(f"{held}: not on exec's generic ladder, so something is using {them}. Nothing was hooked; pass --force to take {them} anyway.")
    hooked = []
    for vector in vectors:
        if vector in ours:
            continue
        if kind == "sad":
            #SAD's crash entry pushes its own cause, so nothing is allocated and the causes cannot be told apart afterwards.
            putvector(amiga, base, vector * 4, entry)
            hooked.append((vector, entry))
            continue
        stub = execlib.AllocMem(TRAPSTUBSIZE, execlib.MEMF_PUBLIC)
        image = trapstub(vector, entry, table[vector])
        amiga.writemem(stub, image)
        if amiga.readmem(stub, TRAPSTUBSIZE) != image:
            raise SystemExit(f"the stub for vector {vector} at {stub:#x} did not land intact; not installing it")
        putvector(amiga, base, vector * 4, stub)
        hooked.append((vector, stub))
    return (kind, hooked, base)
def unhooktraps(session, vectors):
    vectors = checkvectors(vectors)
    (amiga, execlib) = (session.amiga, session.execlib)
    base = vectorbase(session)
    region = kickregion(amiga, execlib)
    table = readvectors(amiga, base)
    freed = []
    for vector in vectors:
        state = classify(amiga, table[vector], TRAPMAGIC, TRAP_MAGIC, region)
        if state == "sadcrash":
            raise SystemExit(f"vector {vector} points at SAD's crash entry, which allocated nothing and recorded nothing to put back; reboot to restore the defaults")
        if state != "ours":
            continue
        stub = table[vector]
        #Restored before the free, so the vector never points at memory that is back on the free list.
        putvector(amiga, base, vector * 4, amiga.peek32(stub + TRAP_ORIG))
        execlib.FreeMem(stub, TRAPSTUBSIZE)
        freed.append(vector)
    return (freed, base)
