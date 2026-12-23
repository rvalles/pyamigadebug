import struct
from . import hunkfile
#tc_State by value, for the printer; ExecLibrary carries the TS_* constants code tests against.
TASKSTATES = ("INVALID", "ADDED", "RUN", "READY", "WAIT", "EXCEPT", "REMOVED")
#The window every kickstart sizes slow RAM in: 34.5, 37.175 and 40.63 all take a 1792K bank whole, to $DC0000, where a 1.5M one stops at $D80000.
SLOWRAM = (0x00C00000, 0x00DC0000)
class ExecUtils(object):
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        #Only loadsegment wants it, and most callers have no transport to give, so it is optional here rather than required.
        self.snip = kwargs.get("snippets")
        return
    def loadsegment(self, data):
        #LoadSeg's work without LoadSeg, and without dos at all: parse and relocate a hunk executable on THIS machine and write it into Amiga memory shaped exactly as a seglist.
        #The allocation size at +0, a null next-segment BPTR at +4, code from +8, which is what UnLoadSeg and NP_FreeSeglist expect to be handed back.
        #Answers the address of that null longword; dosutils.loadhunk shifts it into the BPTR LoadSeg answers.
        if self.snip is None:
            raise ValueError("relocating a segment needs the snippet transport, because the write has to be verified: code written wrong does not fail here, it crashes when run.")
        hunks = hunkfile.parse(data)
        #One block for every hunk, so one that asks for chip memory takes the others there with it.
        chip = self.execlib.MEMF_CHIP if any(flags & hunkfile.MEMF_CHIP for flags in hunkfile.memflags(data)) else 0
        size = len(hunkfile.flatten(hunks, 0)[0]) + 8
        block = self.execlib.AllocMem(size, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR | chip)
        if not block:
            raise MemoryError(f"AllocMem() refused {size} bytes for the segment.")
        (flat, addresses) = hunkfile.flatten(hunks, block + 8)
        self.snip.packedwritemem(block, struct.pack(">II", size, 0) + flat)
        self.execlib.ClearCacheU()
        return block + 4
    def resarray(self, table):
        #Bit 31 set marks a LINK to another longword array rather than a RomTag, which is how a tag list grows without moving. Documented in the 1.3 autodocs under SumKickData, and what our own KickTag array uses, so a reader that skips it walks off into $80xxxxxx.
        #The links are yielded too, since SumKickData sums them as read. This is the raw view; anything that pokes a slot wants romtags().
        while (entry := self.amiga.peek32(table)):
            yield (table, entry)
            table = (entry & 0x7FFFFFFF) if entry & 0x80000000 else table + 4
    def romtags(self, table):
        for (slot, entry) in self.resarray(table):
            if not entry & 0x80000000:
                yield (slot, entry)
    def resmodules(self):
        return self.amiga.peek32(self.execlib.base + self.execlib.ResModules)
    def resident(self, romtag):
        #One read from rt_EndSkip to the tag's end: a peek per field is an exchange each under ROM-Wack.
        (endskip, flags, version, kind, pri, name, idstring, init) = struct.unpack(">IBBBbIII", self.amiga.readmem(romtag + self.execlib.rt_EndSkip, 20))
        return {"addr": romtag,
                "name": self.amiga.readstr(name),
                "flags": flags,
                "version": version,
                "type": kind,
                "pri": pri,
                "init": init,
                "idstring": self.amiga.readstr(idstring) if idstring else None,
                "endskip": endskip}
    def residents(self):
        for (slot, romtag) in self.romtags(self.resmodules()):
            #Pairs rather than a ** merge, for the same portability reason as RomWack's REGINDEX.
            yield dict([("slot", slot)] + list(self.resident(romtag).items()))
    def findresident(self, name):
        wanted = name.encode("ascii")
        for (slot, romtag) in self.romtags(self.resmodules()):
            if self.amiga.readstr(self.amiga.peek32(romtag + self.execlib.rt_Name)) == wanted:
                return (slot, romtag)
        raise LookupError(f"no resident named {name} in the table at {self.resmodules():#x}.")
    def replaceresident(self, name, romtag):
        (slot, old) = self.findresident(name)
        self.amiga.poke32(slot, romtag)
        return old
    def removeresident(self, name):
        (slot, romtag) = self.findresident(name)
        #Each following longword is pulled down one slot until the one pulled is the terminator or a link, since either ends this physical segment and the slot it came from is never read again.
        while True:
            entry = self.amiga.peek32(slot + 4)
            self.amiga.poke32(slot, entry)
            if not entry or entry & 0x80000000:
                return romtag
            slot += 4
    def printresidentlist(self):
        print(f"ResModules: {self.resmodules():#x}")
        for res in self.residents():
            idstring = None if res["idstring"] is None else res["idstring"].decode("latin-1").rstrip()
            print(f"addr {res['addr']:#x}, name: {res['name'].decode('latin-1').rstrip()}, flags: {res['flags']:#b}, version: {res['version']}, type: {res['type']}, pri: {res['pri']}, init: {res['init']:#x}, IdString: {idstring}, endskip: {res['endskip']:#x}")
        return
    def task(self, addr, header, state):
        (lnsucc, lnpred, lntype, lnpri, lnnameptr, lnname) = self.execlib.nodeheaderwithname(header)
        return {"addr": addr, "state": state, "type": lntype, "pri": lnpri, "name": lnname, "tcstate": self.amiga.peek8(addr + self.execlib.tc_State)}
    def tasks(self):
        #The interrupted task rather than ThisTask, which under a session is our own call task. An idle-loop entry has either no current task or a stale one still sitting on TaskWait, which is what the tc_State column is for.
        running = self.execlib.calltaskvictim or self.amiga.peek32(self.execlib.base + self.execlib.CurTask)
        if running:
            yield self.task(running, self.amiga.readmem(running, 14), "Run")
        for (state, offset) in (("Ready", self.execlib.TaskReady), ("Wait", self.execlib.TaskWait)):
            for (addr, header) in self.execlib.nodeheaders(self.execlib.base + offset):
                yield self.task(addr, header, state)
    def printtasklist(self):
        for task in self.tasks():
            tasktype = "Pr" if task["type"] == self.execlib.NT_PROCESS else "Ta"
            tcstate = TASKSTATES[task["tcstate"]] if task["tcstate"] < len(TASKSTATES) else str(task["tcstate"])
            print(f"{task['addr']:0>8x} {task['pri']:3d} {task['state']:5s} {tcstate:7s} {tasktype} {task['name'].decode('latin-1')}")
        return
    def memheaders(self):
        (heads, node) = ([], self.amiga.peek32(self.execlib.base + self.execlib.MemList))
        while (succ := self.amiga.peek32(node)):
            name = self.amiga.peek32(node + self.execlib.ln_Name)
            heads.append({"node": node, "attributes": self.amiga.peek16(node + self.execlib.mh_Attributes),
                          "lower": self.amiga.peek32(node + self.execlib.mh_Lower),
                          "upper": self.amiga.peek32(node + self.execlib.mh_Upper),
                          "free": self.amiga.peek32(node + self.execlib.mh_Free),
                          #Signed: it is what keeps fast ahead of chip in the allocation order.
                          "pri": self.amiga.speek8(node + self.execlib.ln_Pri),
                          "name": self.amiga.readstr(name) if name else None})
            heads[-1]["type"] = self.memtype(heads[-1])
            node = succ
        return heads
    def memtype(self, head):
        #From the memory list alone, never from AttnFlags: a region above the 24-bit space is addressable because something put it there, and the 68012, FPGA cores and PiStorm-class implementations all reach one without being a 68020.
        if head["attributes"] & self.execlib.MEMF_CHIP:
            return "chip"
        if head["lower"] >= 0x1000000:
            return "fast32"
        return "slow" if SLOWRAM[0] <= head["lower"] < SLOWRAM[1] else "fast"
    def printmemheaders(self):
        for head in self.memheaders():
            name = "" if head["name"] is None else head["name"].decode("latin-1")
            print(f"{head['lower']:#010x}..{head['upper']:#010x} {head['type']:6s} pri {head['pri']:4d} attributes {head['attributes']:#06x} free {head['free']:#010x} {name}")
        return
    def availdump(self):
        print(f"Memory Total: {self.execlib.AvailMem(0):#x} Chip: {self.execlib.AvailMem(self.execlib.MEMF_CHIP):#x} Largest: {self.execlib.AvailMem(self.execlib.MEMF_LARGEST):#x} LargestChip: {self.execlib.AvailMem(self.execlib.MEMF_LARGEST | self.execlib.MEMF_CHIP):#x}")
        return
