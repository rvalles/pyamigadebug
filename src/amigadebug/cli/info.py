import struct
import sys
from ..executils import ExecUtils
from ..resources import asmdata
from ..stublayout import KICKMMU68030, MMUTEST_SIZE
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
        size = len(MMUREAD) + MMUREGS
        addr = execlib.AllocMem(size, execlib.MEMF_PUBLIC)
        try:
            amiga.writemem(addr, MMUREAD)
            if amiga.readmem(addr, len(MMUREAD)) != MMUREAD:
                raise SystemExit(f"The routine did not land intact at {addr:#x}; refusing to run it in supervisor mode.")
            execlib.ClearCacheU()
            execlib.libcall(lvo=execlib.LVOSupervisor, a5=addr)
            (tc, tt0, tt1, crphigh, crplow, srphigh, srplow) = struct.unpack(">7I", amiga.readmem(addr + len(MMUREAD), MMUREGS))
        finally:
            execlib.FreeMem(addr, size)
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
