import struct
from .executils import ExecUtils
#Makes a shell build the machine's boot shell, from a bootblock's Debug() entry, before dos.library has run its rt_Init.
#dos.library's rt_Init calls FindResident("shell") and reads that module's rt_Init as two segment addresses, not as code (37.175's ROM, #128): it MKBADDRs them into the boot process's seglist[4] (BCPL, behind "CLI") and seglist[8] (C, behind "shell" and "BootShell"), and CliInit AddSegments all three with system = -1.
#So the hook is the slot naming "shell" in exec's ResModules table, which is in RAM: one poke, in time while dos.library is not yet a library.
#2.0 and up: a 1.3 ROM has no exec module named "shell", and its DOS residents are CLI, Restart and FileHandler (#132, #133).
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
