import struct
import time
from .doslibrary import DosLibrary
from .executils import ExecUtils
from .expansionlibrary import ExpansionLibrary
from .node import Node
from .resources import asmdata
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
class BootList(object):
    #expansion.library's MountList: the BootNodes dos.library mounts as it starts, the one the strap booted as the boot volume. By peeks and pokes alone, as a bootblock's Debug() is no place to call from.
    #A device node's Startup is a FileSysStartupMsg only for a filesystem, and a number or a string for other handlers, so it is followed only into RAM exec lists or the ROM.
    ROM = (0x00f80000, 0x01000000)
    #The strap enters a boot block by movem.l d2-d7/a2-a6,-(sp) and jsr 12(a0), in every strap from 37.23 to 47.2, so its registers lie on the stack above its return address: a2 its record of the drive it is booting, a3 that record's IORequest, a5 ExpansionBase, a6 ExecBase.
    STRAPFRAME = struct.Struct(">12I")
    STRAPCALL = bytes.fromhex("4ea8000c")
    STRAPSEARCH = 512
    STRAPIOREQUEST = 0x1c
    STRAPBOOTNODE = 8
    #1.3's strap keeps no such record. It makes the floppy's own node (DF0, trackdisk.device unit 0, by MakeDosNode and AddDosNode at priority 5) only when the boot block has returned, and dos.library boots the list's head, then mounts every floppy drive but the boot volume's itself.
    #A node merely put ahead of the strap's leaves DF0 mounted twice (34.5), so bootahead.o runs in dos.library's place once the strap is done: the boot block's own load of dos's rt_Init from its RomTag, movea.l d0,a0 and movea.l 22(a0),a0, is replaced by the routine's address.
    AHEAD = "bootahead.o"
    DOSLOAD = bytes.fromhex("204020680016")
    AHEADLOAD = bytes.fromhex("207c")
    BLOCKSIZE = 1024
    #What the strap gives MakeDosNode for DF0: 12 longs follow, 512-byte blocks, 2 surfaces, 11 blocks a track, 2 reserved, cylinders 0 to 79, 5 buffers of chip memory.
    FLOPPYENV = (12, 128, 0, 2, 1, 11, 2, 0, 0, 0, 79, 5, 2)
    FLOPPYPRI = 5
    dr_UnitID = 48
    DRT_AMIGA = 0
    def __init__(self, debugger, execlib):
        (self.amiga, self.execlib) = (debugger, execlib)
        self.base = next((node for (node, header) in execlib.nodeheaders(execlib.base + execlib.LibList) if execlib.nodeheaderwithname(header)[5] == b"expansion.library"), 0)
        if not self.base:
            raise ValueError("expansion.library is not in exec's library list")
        self.head = self.base + ExpansionLibrary.MountList
        self.readable = [self.ROM] + [(head["lower"], head["upper"]) for head in ExecUtils(debugger=debugger, execlib=execlib).memheaders()]
        return
    def _bptr(self, value):
        addr = (value << 2) & 0xffffffff
        return addr if value < 1 << 30 and any(lower <= addr < upper for (lower, upper) in self.readable) else 0
    def _bstr(self, addr):
        length = self.amiga.peek8(addr)
        text = self.amiga.readmem(addr + 1, length).rstrip(b"\0") if length else b""
        return text.decode("latin-1") if text and all(32 < c < 127 for c in text) else None
    def nodes(self):
        #In list order: each BootNode's address and priority, its DOS name, and for a filesystem its exec device, unit and environment vector.
        (amiga, found) = (self.amiga, [])
        for (node, header) in self.execlib.nodeheaders(self.head):
            (succ, pred, lntype, pri, configdev) = self.execlib.nodeheader(header)
            devnode = amiga.peek32(node + ExpansionLibrary.bn_DeviceNode)
            entry = {"node": node, "devnode": devnode, "pri": pri, "name": self._bstr(amiga.peek32(devnode + DosLibrary.dol_Name) << 2) or f"{devnode:#x}", "device": None, "unit": None, "env": ()}
            fssm = self._bptr(amiga.peek32(devnode + DosLibrary.dn_Startup))
            if fssm:
                (unit, device, environ) = struct.unpack(">3I", amiga.readmem(fssm, 12))
                (device, environ) = (self._bptr(device), self._bptr(environ))
                name = self._bstr(device) if device else None
                longs = amiga.peek32(environ) + 1 if environ else 0
                if name is not None and 0 < longs <= 64:
                    (entry["device"], entry["unit"], entry["env"]) = (name, unit, struct.unpack(f">{longs}I", amiga.readmem(environ, longs * 4)))
            found.append(entry)
        return found
    def strapchoice(self):
        #The strap's record of the drive whose boot block is running and the BootNode it holds, or None where no boot block's frame is on the stack.
        #As the block returns the strap Removes that node and AddHeads it to the MountList, whose head dos.library boots: so the list's order at the block's Debug() decides nothing, and this longword everything.
        #The frame is known by what it holds, not by an address: a6, a5, a3 inside a2's record, a return address behind a jsr 12(a0), and in the record a node of the list.
        (amiga, execlib) = (self.amiga, self.execlib)
        (sp, task) = (amiga.getreg("sp"), amiga.peek32(execlib.base + execlib.CurTask))
        #No further than the top of the stack the entry was made on, the task's or the supervisor's.
        stacks = ([struct.unpack(">2I", amiga.readmem(task + execlib.tc_SPLower, 8))] if task else []) + [(amiga.peek32(execlib.base + execlib.SysStkLower), amiga.peek32(execlib.base + execlib.SysStkUpper))]
        top = next((upper for (lower, upper) in stacks if lower <= sp < upper), sp)
        stack = amiga.readmem(sp, min(top - sp, self.STRAPSEARCH)) if top > sp else b""
        records = set()
        for at in range(0, len(stack) - self.STRAPFRAME.size + 1, 2):
            (back, d2, d3, d4, d5, d6, d7, a2, a3, a4, a5, a6) = self.STRAPFRAME.unpack_from(stack, at)
            if a6 == execlib.base and a5 == self.base and a3 == a2 + self.STRAPIOREQUEST and amiga.readmem(back - 4, 4) == self.STRAPCALL:
                records.add(a2)
        if len(records) != 1:
            return None
        record = records.pop()
        node = amiga.peek32(record + self.STRAPBOOTNODE)
        return (record, node) if node in execlib.nodes(self.head) else None
    def choose(self, record, node):
        self.amiga.poke32(record + self.STRAPBOOTNODE, node)
        return
    def _block13(self):
        #1.3's strap holds the boot block's buffer in a4, and a Debug() made from the block left its return address on the stack.
        (amiga, block) = (self.amiga, self.amiga.getreg("a4"))
        image = amiga.readmem(block, self.BLOCKSIZE)
        if image[:3] != b"DOS" or not block <= amiga.peek32(amiga.getreg("sp")) < block + self.BLOCKSIZE:
            raise ValueError("a4 is not on a DOS boot block that this Debug() entry was made from.")
        return (block, image)
    def _planted(self, image):
        #Where a block already hands the strap our routine: the instruction's place and the routine's address.
        body = asmdata(self.AHEAD)[:-12]
        for at in range(0, len(image) - 5, 2):
            routine = struct.unpack_from(">I", image, at + 2)[0]
            if image[at:at + 2] == self.AHEADLOAD and any(lower <= routine < upper for (lower, upper) in self.readable) and self.amiga.readmem(routine, len(body)) == body:
                return (at, routine)
        return None
    def ahead(self, snip, node):
        #1.3: dos.library will boot this node. The routine's memory is never freed: it is run as the strap leaves.
        (amiga, execlib) = (self.amiga, self.execlib)
        (block, image) = self._block13()
        code = bytearray(asmdata(self.AHEAD))
        planted = self._planted(image)
        if planted is not None:
            amiga.poke32(planted[1] + len(code) - 8, node)
            return planted[1]
        if image.count(self.DOSLOAD) != 1:
            raise ValueError("the boot block does not take dos.library's rt_Init from its RomTag the way a DOS boot block does.")
        (slot, romtag) = ExecUtils(debugger=amiga, execlib=execlib).findresident("dos.library")
        struct.pack_into(">3I", code, len(code) - 12, self.base, node, amiga.peek32(romtag + execlib.rt_Init))
        routine = execlib.AllocMem(len(code), execlib.MEMF_PUBLIC)
        if not routine:
            raise MemoryError(f"AllocMem() refused {len(code)} bytes for the routine.")
        snip.verifiedwritemem(routine, bytes(code))
        snip.verifiedwritemem(block + image.find(self.DOSLOAD), self.AHEADLOAD + struct.pack(">I", routine))
        return routine
    def floppy13(self):
        #1.3: the boot block hands the strap dos.library again, and DF0 boots. Returns whether anything was planted.
        (block, image) = self._block13()
        planted = self._planted(image)
        if planted is not None:
            for (offset, byte) in enumerate(self.DOSLOAD):
                self.amiga.poke8(block + planted[0] + offset, byte)
        return planted is not None
    def floppynode(self, snip, unit):
        #1.3: a boot node for a floppy drive the list has none for, made as the strap makes DF0's. Returns the BootNode, or None where disk.resource has no 3.5 inch drive as that unit.
        (amiga, execlib) = (self.amiga, self.execlib)
        disk = next(node for (node, header) in execlib.nodeheaders(execlib.base + execlib.ResourceList) if execlib.nodeheaderwithname(header)[5] == b"disk.resource")
        if amiga.peek32(disk + self.dr_UnitID + 4 * unit) != self.DRT_AMIGA:
            return None
        packet = struct.pack(f">4I{len(self.FLOPPYENV)}I", snip.getaddrstr(f"DF{unit}"), snip.getaddrstr("trackdisk.device"), unit, 0, *self.FLOPPYENV)
        expansion = ExpansionLibrary(debugger=amiga, base=self.base, execlib=execlib)
        memory = execlib.AllocMem(len(packet), execlib.MEMF_PUBLIC)
        try:
            snip.verifiedwritemem(memory, packet)
            devnode = expansion.MakeDosNode(memory)
        finally:
            execlib.FreeMem(memory, len(packet))
        if not devnode or not expansion.AddDosNode(self.FLOPPYPRI, 0, devnode):
            raise MemoryError("MakeDosNode() or AddDosNode() failed, which only running out of memory does.")
        return next(node for (node, header) in execlib.nodeheaders(self.head) if amiga.peek32(node + ExpansionLibrary.bn_DeviceNode) == devnode)
    def silent(self):
        #Whether the initial shell's window waits for its first output. The strap clears the flag before it enters a boot block, so there it is the block's to set, and a 2.0+ Install's does.
        #With it clear, 3.2's system-startup opens the window by writing a newline to the console, which leaves the shell's input handle in write mode.
        #dos 47's first buffered read of that handle then drops the argument line RunCommand put there, so the startup-sequence's first ReadArgs command waits for the keyboard (47.96, 47.111; not 46.143 or before).
        return bool(self.amiga.peek8(self.base + ExpansionLibrary.eb_Flags) & ExpansionLibrary.EBF_SILENTSTART)
    def silentstart(self):
        self.amiga.poke8(self.base + ExpansionLibrary.eb_Flags, self.amiga.peek8(self.base + ExpansionLibrary.eb_Flags) | ExpansionLibrary.EBF_SILENTSTART)
        return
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
