import struct
import sys
from ..executils import ExecUtils
from ..resources import asmdata
from ..softkick import Refused, SoftKick
from ..stublayout import COLDKICKPROGRESS, KICKCLAIMASIDEBIT, KICKCLAIMEARLYBIT, KICKCLAIMLATEBIT, KICKCLAIMPROGRESS, KICKGUARD_CAPTURE, KICKGUARD_ESCAPE, KICKGUARD_FRAMES, KICKGUARD_ROMTAG, KICKGUARD_SERPER, KICKGUARDPROGRESS, KICKMMU68030, MEMLIST_ME, MEMLIST_NUMENTRIES, MMUTEST_SIZE
from ..romutils import RomUtils
from ._common import left, opensession
#misc.resource arbitrates the serial and parallel hardware and is only a name table: four owner-name pointers, one per unit, which is what a failed AllocMiscResource hands back.
#Reading it needs no allocation and no call, so it works on a parked machine that cannot safely be made to run anything.
#THE SLOT OFFSET COMES FROM A ROM DISASSEMBLY, NOT AN INCLUDE FILE, so the raw pointers print beside the names and --dump shows the base: a wrong guess has to look wrong rather than mislead later.
MISCSLOTS = 0x22
#AROS's MiscBase is a Node and a SignalSemaphore before them (rom/misc/misc_intern.h); exec 50 and up on a 68k is AROS's.
AROSMISCSLOTS = 0x3C
AROSEXEC = 50
MISCUNITS = ("MR_SERIALPORT", "MR_SERIALBITS", "MR_PARALLELPORT", "MR_PARALLELBITS")
NAMEMAX = 64
#lea 32(pc),a0 / pmove tc,(a0) / pmove tt0,4(a0) / pmove tt1,8(a0) / pmove crp,12(a0) / pmove srp,20(a0) / rte: Supervisor() runs it, and the seven longs land behind it.
MMUREAD = bytes.fromhex("41fa0020f0104200f0280a000004f0280e000008f0284e00000cf0284a0000144e73")
MMUREGS = 28
def register(subparsers):
    parser = subparsers.add_parser("info", help="Report what the Amiga is and where it stopped.")
    parser.set_defaults(run=run)
    sub = parser.add_subparsers(dest="infocommand")
    misc = sub.add_parser("misc", help="Say who owns each misc.resource unit, the serial and parallel hardware, allocating nothing and calling nothing.")
    misc.add_argument("--dump", action="store_true", help="Hexdump the resource base as well, for checking the slot offsets against an unfamiliar ROM.")
    misc.set_defaults(run=runmisc)
    tasks = sub.add_parser("tasks", help="List exec's tasks: the interrupted one, then the ready and waiting lists, with priority, tc_State and type. Peeks only.")
    tasks.set_defaults(run=runtasks)
    residents = sub.add_parser("residents", help="List the resident modules exec built the system from, in the order it ran them, following a link to a second table if there is one. Peeks only.")
    residents.set_defaults(run=runresidents)
    memory = sub.add_parser("memory", help="List exec's memory regions with what is free in each, then the totals AvailMem answers. The list is peeks only; the totals are four calls into exec, so this runs code on the machine.")
    memory.set_defaults(run=runmemory)
    mmu = sub.add_parser("mmu", help="Print a 68030's MMU registers: TC, the two transparent translation registers and the two root pointers, with what the first three enable. This runs code on the machine: one routine in memory it allocates and frees.")
    mmu.set_defaults(run=runmmu)
    execbase = sub.add_parser("execbase", help="Print what ExecBase hands the next reset: ChkBase and ChkSum, which decide whether it is kept, the three capture vectors and what ColdCapture runs, MaxLocMem, MaxExtMem, LastAlert, and the Kick triple with its sum, tags and memory. Peeks only.")
    execbase.set_defaults(run=runexecbase)
    return parser
def run(args):
    #No snippets: everything here is a handful of peeks, bar one routine the video line may run under 1.0 and 1.1, and bootstrapping the transport would allocate memory for nothing. Attaching disables interrupts either way, which the wire needs.
    #No proxy either: the debugger and the machine state it stopped are what this prints.
    session = opensession(args, snippets=False, proxy=False)
    try:
        amiga = session.amiga
        execlib = session.execlib
        print(f"debugger:  {amiga.debugger}")
        if amiga.debugger == "SAD":
            print(f"           bugged: {amiga.sadbug}, entry: {amiga.entry}")
        if amiga.debugger == "AROSSAD":
            print(f"           stub: {hex(amiga.stub) if amiga.stub else 'none'}, entry: {amiga.entry or 'no register frame'}")
        print(f"execbase:  {amiga.execbase:#x}")
        print(f"exec:      v{execlib.version}.{execlib.revision}")
        attnflags = amiga.peek16(execlib.base + execlib.AttnFlags)
        print(f"attnflags: {attnflags:#06x} {attnflags:#011b}")
        print(f"cpu:       {execlib.cputype()}")
        print(f"fpu:       {execlib.fputype() or 'none'}")
        print(f"video:     {'PAL' if execlib.is_pal(session.quiet) else 'NTSC'}")
        romutil = RomUtils(debugger=amiga, execlib=execlib)
        print(f"rom:       {romutil.getaddr():#x} size {romutil.getsize():#x} kickstart {romutil.getversion()}.{romutil.getrevision()}")
        if romutil.hasextrom():
            print(f"extrom:    present")
        print("machine state:")
        for (name, value) in amiga.getmachinestate().items():
            if isinstance(value, list):
                print(f"  {name}: {' '.join(f'{item:08x}' for item in value)}")
            else:
                print(f"  {name}: {value:#x}")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def _runprinter(args, printer):
    #Peeks only, so no snippets: a wake the proxy answers is read through it in milliseconds, and any other session peeks through the debugger and installs nothing.
    session = opensession(args, snippets=False)
    try:
        printer(ExecUtils(debugger=session.amiga, execlib=session.execlib))
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def runtasks(args):
    return _runprinter(args, ExecUtils.printtasklist)
def runresidents(args):
    return _runprinter(args, ExecUtils.printresidentlist)
def _printmemory(executil):
    executil.printmemheaders()
    executil.availdump()
    return
def runmemory(args):
    return _runprinter(args, _printmemory)
def ttwords(value):
    #A transparent translation register: the address base and its mask of bits not compared, enable, cache inhibit.
    if not value & 0x8000:
        return "off"
    (base, mask) = (value >> 24, (value >> 16) & 0xFF)
    reach = "every address" if mask == 0xFF else f"addresses {base:#04x}xxxxxx" if not mask else f"addresses {base:#04x}xxxxxx under mask {mask:#04x}"
    return f"on: {reach} untranslated" + (", cache inhibited" if value & 0x400 else "")
def runmmu(args):
    session = opensession(args, snippets=False)
    try:
        amiga = session.amiga
        execlib = session.execlib
        cpu = execlib.cputype()
        #A 1.x exec knows nothing after the 68020, so there the CPU is asked; the routine is an F-line exception on a CPU without these registers.
        if cpu != "68030" and not (cpu == "68020" and execlib.version < 36 and uploaded(amiga, execlib, asmdata("mmuprobe.o"), 0, a6=execlib.base) == KICKMMU68030):
            raise SystemExit(f"exec v{execlib.version} reports a {cpu}: these are a 68030's registers, and nothing is run to read them on anything else.")
        (tc, tt0, tt1, crphigh, crplow, srphigh, srplow) = mmuregs(amiga, execlib)
        if tc & 0x80000000:
            fields = [(tc >> shift) & 15 for shift in (20, 16, 12, 8, 4, 0)]
            pages = f"on: {1 << fields[0]} byte pages, initial shift {fields[1]}, index bits {fields[2]}, {fields[3]}, {fields[4]}, {fields[5]}" + (", a supervisor root" if tc & 0x02000000 else "")
        else:
            pages = "off"
        print(f"tc:        {tc:#010x}  {pages}")
        print(f"tt0:       {tt0:#010x}  {ttwords(tt0)}")
        print(f"tt1:       {tt1:#010x}  {ttwords(tt1)}")
        print(f"crp:       {crphigh:#010x} {crplow:#010x}")
        print(f"srp:       {srphigh:#010x} {srplow:#010x}")
        if (tt0 & 0xFF8000) == 0xFF8000 or (tt1 & 0xFF8000) == 0xFF8000:
            print("           a register enabled for every address: no translation table is read, whatever tc says")
        print(f"translates: {'yes, a page of a map of ours read another page' if translates(amiga, execlib) else 'no, a page of a map of ours read its own memory: the MMU is disabled or missing, whatever tc says'}")
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def mmuregs(amiga, execlib):
    #A 68030's TC, TT0, TT1, CRP and SRP as they stand, read by MMUREAD in supervisor mode.
    size = len(MMUREAD) + MMUREGS
    addr = execlib.AllocMem(size, execlib.MEMF_PUBLIC)
    try:
        amiga.writemem(addr, MMUREAD)
        if amiga.readmem(addr, len(MMUREAD)) != MMUREAD:
            raise Refused(f"the MMU's reader did not land intact at {addr:#x}, so it was not run. Nothing on the Amiga was changed.")
        execlib.ClearCacheU()
        execlib.libcall(lvo=execlib.LVOSupervisor, a5=addr)
        return struct.unpack(">7I", amiga.readmem(addr + len(MMUREAD), MMUREGS))
    finally:
        execlib.FreeMem(addr, size)
def translates(amiga, execlib):
    #mmutest.o, which the kickers run too: TC and the TT registers as found are put back, and the root pointers where they were ever loaded.
    return uploaded(amiga, execlib, asmdata("mmutest.o"), MMUTEST_SIZE, a6=execlib.base) == 1
def uploaded(amiga, execlib, code, room, **regs):
    #A snippet this session has no snippet transport for, run from memory of its own with room bytes after it, which a0 names: d0 back.
    addr = execlib.AllocMem(len(code) + room, execlib.MEMF_PUBLIC)
    try:
        amiga.writemem(addr, code)
        if amiga.readmem(addr, len(code)) != code:
            raise SystemExit(f"The routine did not land intact at {addr:#x}; refusing to run it in supervisor mode.")
        execlib.ClearCacheU()
        return amiga.callargs(addr=addr, a0=addr + len(code), result="d0", **regs)
    finally:
        execlib.FreeMem(addr, len(code) + room)
def runexecbase(args):
    session = opensession(args, snippets=False)
    try:
        printexecbase(session.amiga, session.execlib)
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
def whereis(executil, addr):
    if 0x00F80000 <= addr < 0x01000000 or 0x00E00000 <= addr < 0x00E80000:
        return "in the ROM"
    for head in executil.memheaders():
        if head["lower"] <= addr < head["upper"]:
            return f"in {head['type']} RAM"
    return "in no memory exec lists"
def printexecbase(amiga, execlib):
    base = execlib.base
    kicker = SoftKick(debugger=amiga, execlib=execlib, snippets=None)
    chkbase = amiga.peek32(base + execlib.ChkBase)
    (stored, wanted) = kicker.sysvarsvalid()
    kept = chkbase == ~base & 0xFFFFFFFF and stored == wanted
    print(f"ExecBase:     {base:#010x}")
    print(f"ChkBase:      {chkbase:#010x}" + ("" if chkbase == ~base & 0xFFFFFFFF else f", NOT ExecBase's complement {~base & 0xFFFFFFFF:#010x}"))
    print(f"ChkSum:       {stored:#06x}" + ("" if stored == wanted else f", NOT the {wanted:#06x} its words need"))
    print("  so a warm reset is likely to keep this ExecBase and what it holds" if kept else "  so the next reset builds a new ExecBase, and nothing below survives it")
    (vector, mine) = kicker.armed()
    guard = kicker.guardinfo(vector - KICKGUARD_CAPTURE) if vector else None
    #1.x drops an ExecBase whose MaxLocMem is above $80000 once ColdCapture returns; a kicked image's gate is patched open, and the guard steps past it.
    if kept and execlib.version < 36 and amiga.peek32(base + execlib.MaxLocMem) > 0x80000 and not mine and not guard:
        print("  if ColdCapture steps past 1.x's gate, as SetPatch R's does; else MaxLocMem above $80000 makes 1.x drop it" if vector else "  except that MaxLocMem is above $80000, so 1.x drops it anyway: the triple, CoolCapture and WarmCapture are lost")
    what = "" if not vector else f", the module guard at {guard['base']:#010x}" if guard else f", a kick stub armed for {(mine['span'] if mine['exec'] else mine['size']) // 1024}K at {mine['base']:#x}" if mine else f", not one of ours, {whereis(kicker.executil, vector)}"
    print(f"ColdCapture:  {vector:#010x}{what}")
    if guard:
        (serper, counts, escape) = (amiga.peek16(guard["base"] + offset) for offset in (KICKGUARD_SERPER, KICKGUARD_FRAMES, KICKGUARD_ESCAPE))
        print(f"  its window: {counts} counts at two a frame ({counts / 100:.2f}s at 50 Hz), escape character {escape:#04x} at SERPER {serper}")
        print(f"  its record: {KICKGUARDPROGRESS.get(guard['progress'], guard['progress'])}, on boot {guard['boots']}, checking {guard['count']} body(s)")
    elif mine:
        print(f"  its window: {mine['frames']} counts at two a frame ({mine['frames'] / 100:.2f}s at 50 Hz), escape character {mine['escape']:#04x} at SERPER {mine['serper']}")
        print(f"  its record: {COLDKICKPROGRESS.get(mine['progress'], mine['progress'])}, on entry {mine['boots']}")
    for (name, offset) in (("CoolCapture", execlib.CoolCapture), ("WarmCapture", execlib.WarmCapture)):
        value = amiga.peek32(base + offset)
        print(f"{name + ':':<13} {value:#010x}" + (f", {whereis(kicker.executil, value)}" if value else ""))
    print(f"MaxLocMem:    {amiga.peek32(base + execlib.MaxLocMem):#010x}")
    print(f"MaxExtMem:    {amiga.peek32(base + execlib.MaxExtMem):#010x}")
    alert = struct.unpack(">2I", amiga.readmem(base + execlib.LastAlert, 8))
    print(f"LastAlert:    {alert[0]:#010x} {alert[1]:#010x}" + (", none" if alert[0] == 0xFFFFFFFF else ""))
    #KickMemPtr, KickTagPtr and KickCheckSum came with 1.2.
    if execlib.version < 33:
        return
    (memptr, tagptr, ksum) = kicker.triple()
    total = kicker.sumkickdata(tagptr, memptr, aros=execlib.version >= AROSEXEC) if memptr or tagptr else ksum
    print(f"KickMemPtr:   {memptr:#010x}")
    print(f"KickTagPtr:   {tagptr:#010x}")
    print(f"KickCheckSum: {ksum:#010x}" + ("" if total == ksum else f", NOT the {total:#010x} they sum to, so the next reset takes none of them"))
    for tag in kicker.kicktags(tagptr):
        print(f"  tag {tag:#010x} pri {amiga.speek8(tag + execlib.rt_Pri)} version {amiga.peek8(tag + execlib.rt_Version)} {ownername(amiga, amiga.peek32(tag + execlib.rt_Name))}")
        if (held := kicker.guardinfo(tag - KICKGUARD_ROMTAG)) and not (guard and held["base"] == guard["base"]):
            print(f"    the module guard: {KICKGUARDPROGRESS.get(held['progress'], held['progress'])}, on boot {held['boots']}, checking {held['count']} body(s)")
        if (claim := kicker.claiminfo(tag)):
            code = claim["progress"] & ~(1 << KICKCLAIMEARLYBIT | 1 << KICKCLAIMASIDEBIT | 1 << KICKCLAIMLATEBIT)
            print(f"    the body claimer: {KICKCLAIMPROGRESS.get(code, code)}, holding {claim['count']} body(s)")
    node = memptr
    while node:
        for n in range(amiga.peek16(node + MEMLIST_NUMENTRIES)):
            (where, size) = struct.unpack(">II", amiga.readmem(node + MEMLIST_ME + n * 8, 8))
            print(f"  memory {where:#010x}..{where + size:#010x}")
        node = amiga.peek32(node)
    return
def findresource(execlib, wanted):
    for (node, header) in execlib.nodeheaders(execlib.base + execlib.ResourceList):
        (lnsucc, lnpred, lntype, lnpri, nameptr, name) = execlib.nodeheaderwithname(header)
        if name == wanted:
            return (node, lntype)
    return (None, None)
def ownername(amiga, ptr):
    #Bounded deliberately: readstr() walks until it meets a NUL, and a pointer out of an unverified slot could walk a long way.
    if not ptr:
        return None
    maxpc = getattr(amiga, "maxpc", None)
    if maxpc is not None and ptr > maxpc:
        return f"unreadable on this CPU, above {maxpc:#x}"
    #An ODD address is not rejected: a name is a byte string and can sit at one, as setrbf's does, and readmem handles it. Refusing them hid a valid owner when a payload's layout shifted by a byte.
    return amiga.readstrn(ptr, NAMEMAX).decode("latin-1")
def runmisc(args):
    session = opensession(args, snippets=False)
    try:
        amiga = session.amiga
        execlib = session.execlib
        (base, lntype) = findresource(execlib, b"misc.resource")
        if base is None:
            raise SystemExit("misc.resource is not in exec's resource list, so nothing here can be answered.")
        mismatch = "" if lntype == execlib.NT_RESOURCE else f"  *** ln_Type {lntype}, not NT_RESOURCE {execlib.NT_RESOURCE}"
        print(f"misc.resource: {base:#x}{mismatch}")
        slots = base + (AROSMISCSLOTS if execlib.version >= AROSEXEC else MISCSLOTS)
        for (unit, unitname) in enumerate(MISCUNITS):
            slot = slots + unit*4
            ptr = amiga.peek32(slot)
            owner = ownername(amiga, ptr)
            print(f"  {unit} {unitname:16s} {slot:#010x} -> {ptr:#010x}  {owner if owner else 'free'}")
        if args.dump:
            window = amiga.readmem(base, 0x40)
            for offset in range(0, len(window), 16):
                row = window[offset:offset+16]
                print(f"  {base+offset:#010x}  " + " ".join(f"{b:02x}" for b in row))
    finally:
        session.close()
    print(left(session), file=sys.stderr)
    return 0
