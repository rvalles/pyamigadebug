import struct
import time
from .doslibrary import DosLibrary
from .executils import ExecUtils
from .node import Node
#Makes a shell build the machine's boot shell, from a bootblock's Debug() entry, before dos.library has run its rt_Init.
#dos.library's rt_Init calls FindResident("shell") and reads that module's rt_Init as two segment addresses, not as code (37.175's ROM, #128): it MKBADDRs them into the boot process's seglist[4] (BCPL, behind "CLI") and seglist[8] (C, behind "shell" and "BootShell"), and CliInit AddSegments all three with system = -1.
#So on 2.0 and up the hook is the slot naming "shell" in exec's ResModules table, which is in RAM: one poke, in time while dos.library is not yet a library.
#1.2 and 1.3 have no exec module named "shell" (#132): BootCLI swaps the boot CLI's seglist instead, as dos adds its process (#133, #143).
def dosstarted(amiga, execlib):
    #Its rt_Init adds dos.library to LibList, so its absence places this entry before it; at maybedebug's, the first AddTask is a Run's and not the boot CLI's (#143).
    node = amiga.peek32(execlib.base + execlib.LibList)
    while (succ := amiga.peek32(node)):
        if amiga.readmem(amiga.peek32(node + Node.ln_Name), 12) == b"dos.library\0":
            return True
        node = succ
    return False
class BootShell(object):
    #rt_Flags stays zero: InitCode() calls rt_Init for RTF_COLDSTART and the like, and ours is a data array exec would then run as code.
    #The ROM's own shell module's priority: it decides nothing where a slot is replaced rather than added, but keeps the tag honest for whoever reads the list.
    FLAGS = 0
    PRI = -122
    #Offsets inside the one block, all derived rather than fixed, since the block holds absolute pointers into itself.
    ARRAY = 0
    TAG = 8
    TAGSIZE = 26
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        self.snip = kwargs["snippets"]
        self.executil = ExecUtils(debugger=self.amiga, execlib=self.execlib, snippets=self.snip)
        return
    def romshell(self):
        #Read before anything is changed: its version is copied into ours so the list stays honest, and its address is what restore() needs.
        (slot, romtag) = self.executil.findresident("shell")
        return dict([("slot", slot)] + list(self.executil.resident(romtag).items()))
    def _block(self, base, segment, version, idstring):
        name = b"shell\0"
        ident = idstring.encode("latin-1") + b"\0"
        nameoff = (self.TAG + self.TAGSIZE + 3) & ~3
        identoff = (nameoff + len(name) + 3) & ~3
        size = (identoff + len(ident) + 3) & ~3
        block = bytearray(size)
        #Both entries name the same segment, so the build must start as a C entry and a BCPL one at once, as dshell's combined stub does: harmless as ori.b run from byte 0, with a binding table for the BCPL entry.
        struct.pack_into(">II", block, self.ARRAY, segment, segment)
        struct.pack_into(">HIIBBbbIII", block, self.TAG,
                         self.execlib.RTC_MATCHWORD, base + self.TAG, base + size,
                         self.FLAGS, version, 0, self.PRI,
                         base + nameoff, base + identoff, base + self.ARRAY)
        block[nameoff:nameoff + len(name)] = name
        block[identoff:identoff + len(ident)] = ident
        return bytes(block)
    def install(self, data, idstring="amigadebug boot shell"):
        #Built once against a base of zero only to learn its size, since the allocation has to exist before the pointers into it can be resolved. Same shape as dosutils._wrapperblock, for the same reason.
        rom = self.romshell()
        segment = self.executil.loadsegment(data)
        size = len(self._block(0, segment, rom["version"], idstring))
        base = self.execlib.AllocMem(size, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        if not base:
            raise MemoryError(f"AllocMem() refused {size} bytes for the RomTag.")
        self.snip.verifiedwritemem(base, self._block(base, segment, rom["version"], idstring))
        self.execlib.ClearCacheU()
        #base + TAG: the slot names the RomTag, which sits after the segment array; a slot naming anything else leaves FindResident("shell") finding nothing, and the boot with no shell at all.
        old = self.executil.replaceresident("shell", base + self.TAG)
        return {"romtag": base + self.TAG, "segment": segment, "old": old, "slot": rom["slot"], "size": size}
    def restore(self, old, slot=None):
        #Nothing of ours is freed: the boot may already have bound it into a seglist, and a reset takes it anyway.
        #A slot given outright, as found before the install, since a tag written wrong takes "shell" out of the list and the name no longer finds it.
        if slot is None:
            return self.executil.replaceresident("shell", old)
        was = self.amiga.peek32(slot)
        self.amiga.poke32(slot, old)
        return was
class BootCLI(object):
    #dos builds 1.2's and 1.3's boot CLI from a seglist array in its own code, so the swap is of the process's pr_SegList, between its AddTask and its first run, which is when GLOBIN binds it.
    #Nine longwords, entry 4 the CLI's GLOBAL 1: +0x14 to +0x1c hold segments the count leaves out and dos reads by fixed offset, so the copy keeps them all and replaces entry 4 in place (#143).
    ARRAYBYTES = 0x24
    SHELLSLOT = 4
    #exec's jump table is in RAM even with the kickstart in flash, and dos adds every process through it.
    ADDTASK = -282
    NAME = b"Initial CLI"
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs.get("execlib")
        self.snip = kwargs.get("snippets")
        return
    def prepare(self, data):
        #At the park, with calls, since nothing can be allocated once the boot runs.
        segment = ExecUtils(debugger=self.amiga, execlib=self.execlib, snippets=self.snip).loadsegment(data)
        size = self.ARRAYBYTES + 4
        block = self.execlib.AllocMem(size, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        if not block:
            raise MemoryError(f"AllocMem() refused {size} bytes for the seglist array.")
        #A size at -4, since dos FreeMems pr_SegList by it when the CLI ends.
        self.snip.verifiedwritemem(block, struct.pack(">I", size))
        return {"segment": segment, "array": block + 4}
    def ride(self, prepared, timeout):
        #From a session with no calls, which never Disabled: the boot runs between stops.
        amiga = self.amiga
        slot = amiga.peek32(4) + self.ADDTASK
        amiga.setbreak(slot, sticky=True)
        amiga.resume()
        deadline = time.monotonic() + timeout
        while True:
            stop = amiga.waitstop(max(deadline - time.monotonic(), 0.1))
            if stop["reason"] != "breakpoint" or stop["pc"] != slot:
                amiga.clearbreak(slot)
                return {"stop": stop}
            task = stop["state"]["a"][1]
            if amiga.peek8(task + Node.ln_Type) == Node.NT_PROCESS and amiga.readmem(amiga.peek32(task + Node.ln_Name), len(self.NAME) + 1) == self.NAME + b"\0":
                break
            amiga.startcont()
        array = amiga.peek32(task + DosLibrary.pr_SegList) << 2
        raw = bytearray(amiga.readmem(array, self.ARRAYBYTES))
        romshell = struct.unpack_from(">I", raw, 4 * self.SHELLSLOT)[0] << 2
        struct.pack_into(">I", raw, 4 * self.SHELLSLOT, prepared["segment"] >> 2)
        amiga.writemem(prepared["array"], bytes(raw))
        #Checked before dos is pointed at it: an array written wrong boots the CLI into whatever a bad entry names.
        written = amiga.readmem(prepared["array"], self.ARRAYBYTES) == raw
        if written:
            amiga.poke32(task + DosLibrary.pr_SegList, prepared["array"] >> 2)
        amiga.clearbreak(slot)
        #Not resume(): the stop is inside AddTask under its Forbid, and resume() from it left 1.3 at pc $55C (#133); startcont() is the path proven on iron (#143).
        amiga.startcont()
        return {"task": task, "romarray": array, "romshell": romshell, "written": written}
