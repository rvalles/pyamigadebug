import re, struct
from .hunkfile import parse as hunks
#The Rigid Disk Block and the blocks it links, after devices/hardblocks.h: every fault found lands in problems and the parse goes on. A block keeps its bytes as read and gives every field of its structure as an attribute, so pack() changes what was changed and nothing else.
LOCATIONLIMIT = 16
END = 0xffffffff
IDENTS = (b"RDSK", b"PART", b"FSHD", b"LSEG", b"BADB")
#255 blocks. Past 256, Commodore's IDE scsi.device carries on from the address the drive reports, and a drive that leaves it at the command's start has the wrong blocks read or written with no error.
GAYLEMAXTRANSFER = 0x1fe00
#The least a new table keeps for itself: one of each 68k hard disk filesystem on Aminet in December 2026 takes 1.5 MB of it.
RESERVE = 2 << 20
ENVEC = ("TableSize", "SizeBlock", "SecOrg", "Surfaces", "SectorPerBlock", "BlocksPerTrack", "Reserved", "PreAlloc", "Interleave", "LowCyl", "HighCyl", "NumBuffers", "BufMemType", "MaxTransfer", "Mask", "BootPri", "DosType", "Baud", "Control", "BootBlocks")
RDSKFLAGS = ("last", "lastlun", "lasttid", "noreselect", "diskid", "ctrlrid", "synch")
def signed(value):
    return value - (1 << 32) if value & 0x80000000 else value
def text(raw):
    return raw.split(b"\0")[0].decode("latin-1").strip()
def size(blocks, blocksize):
    return f"{blocks * blocksize / (1 << 30):.2f} GiB" if blocks * blocksize >= 1 << 30 else f"{blocks * blocksize / (1 << 20):.1f} MiB"
def dostypename(value):
    return "".join(chr(b) if 32 <= b < 127 else f"\\{b}" for b in value.to_bytes(4, "big"))
def parsedostype(text):
    #A DosType as people write it: 0x444F5303, DOS\3, DOS3 (three letters and a version digit, as DOS3, PFS3 and SFS0 are meant), or four characters as they stand, such as CD01.
    (head, slash, tail) = text.partition("\\")
    if text.lower().startswith("0x"):
        value = int(text, 16)
    elif slash and len(head) == 3 and tail.isdigit() and int(tail) < 256:
        value = int.from_bytes(head.encode("latin-1"), "big") << 8 | int(tail)
    elif len(text) == 4 and text[:3].isalpha() and text[3].isdigit():
        value = int.from_bytes(text[:3].encode("latin-1"), "big") << 8 | int(text[3])
    elif len(text) == 4 and not slash:
        value = int.from_bytes(text.encode("latin-1"), "big")
    else:
        raise ValueError(f"{text!r} is no DosType: give 0x444F5303, DOS\\3, DOS3 or four characters")
    if not 0 <= value < 1 << 32:
        raise ValueError(f"{text!r} does not fit a DosType's four bytes")
    return value
def handlerversion(data):
    #A handler's (version, name) from its $VER: string, the version's major in the high word; (None, b"") without one.
    found = re.search(rb"\$VER: ([^ \0]+) (\d+)\.(\d+)", data)
    return (int(found.group(2)) << 16 | int(found.group(3)), found.group(1)[:84]) if found else (None, b"")
def flagbit(bit):
    #A PART flag as a property that reads and sets its bit.
    return property(lambda self: bool(self.flags & bit), lambda self, on: setattr(self, "flags", self.flags | bit if on else self.flags & ~bit & 0xffffffff))
def checked(data):
    #Whether the SummedLongs longs the block names sum to zero.
    longs = struct.unpack_from(">I", data, 4)[0]
    return 5 <= longs <= len(data) // 4 and not sum(struct.unpack_from(f">{longs}I", data)) & 0xffffffff
class Block(object):
    #FIELDS is the structure as (attribute, offset, struct format): a count makes a tuple, and s is the field's own bytes, padding and all. The identifier and the checksum are pack()'s to write.
    FIELDS = (("summedlongs", 4, "I"), ("hostid", 12, "I"))
    def __init__(self, block, data):
        (self.block, self.raw) = (block, bytes(data))
        for (name, offset, form) in self.FIELDS:
            value = struct.unpack_from(">" + form, self.raw, offset)
            setattr(self, name, value[0] if len(value) == 1 else value)
        return
    def pack(self):
        #The block as its attributes now have it. With nothing changed it is the block as read, a failing checksum included; with anything changed it gets a checksum that holds.
        data = bytearray(self.raw)
        data[:4] = self.IDENT
        for (name, offset, form) in self.FIELDS:
            value = getattr(self, name)
            if form[-1] == "s" and len(value) != int(form[:-1]):
                raise ValueError(f"{self.IDENT.decode()} at block {self.block}: {name} takes {form[:-1]} bytes, not {len(value)}")
            struct.pack_into(">" + form, data, offset, *(value if isinstance(value, (tuple, list)) else (value,)))
        self._packmore(data)
        if data == self.raw:
            return self.raw
        if not 5 <= self.summedlongs <= len(data) // 4:
            raise ValueError(f"{self.IDENT.decode()} at block {self.block}: SummedLongs {self.summedlongs} does not fit a block of {len(data)} bytes")
        data[8:12] = bytes(4)
        struct.pack_into(">I", data, 8, -sum(struct.unpack_from(f">{self.summedlongs}I", data)) & 0xffffffff)
        return bytes(data)
    def _packmore(self, data):
        return
    @classmethod
    def new(cls, block, size, hostid):
        #A block for a place that holds none of the table's yet: zeros around what its maker then sets.
        made = cls(block, bytes(size))
        (made.summedlongs, made.hostid) = (64, hostid)
        return made
class RigidDisk(Block):
    IDENT = b"RDSK"
    #driveinitname is 47.1's hardblocks.h; reserved longs before it.
    FIELDS = Block.FIELDS + (("blockbytes", 16, "I"), ("flags", 20, "I"), ("badblocklist", 24, "I"), ("partitionlist", 28, "I"), ("filesyslist", 32, "I"), ("driveinit", 36, "I"), ("reserved1", 40, "6I"), ("cylinders", 64, "I"), ("sectors", 68, "I"), ("heads", 72, "I"), ("interleave", 76, "I"), ("park", 80, "I"), ("reserved2", 84, "3I"), ("writeprecomp", 96, "I"), ("reducedwrite", 100, "I"), ("steprate", 104, "I"), ("reserved3", 108, "5I"), ("rdbblockslo", 128, "I"), ("rdbblockshi", 132, "I"), ("locylinder", 136, "I"), ("hicylinder", 140, "I"), ("cylblocks", 144, "I"), ("autoparkseconds", 148, "I"), ("highrdskblock", 152, "I"), ("reserved4", 156, "I"), ("diskvendor", 160, "8s"), ("diskproduct", 168, "16s"), ("diskrevision", 184, "4s"), ("controllervendor", 188, "8s"), ("controllerproduct", 196, "16s"), ("controllerrevision", 212, "4s"), ("driveinitname", 216, "40s"))
class Partition(Block):
    IDENT = b"PART"
    FIELDS = Block.FIELDS + (("next", 16, "I"), ("flags", 20, "I"), ("reserved1", 24, "2I"), ("devflags", 32, "I"), ("drivename", 36, "32s"), ("reserved2", 68, "15I"))
    def __init__(self, block, data):
        Block.__init__(self, block, data)
        longs = struct.unpack_from(">32I", self.raw, 128)
        named = min(longs[0] + 1, len(ENVEC))
        #The vector is as long as its own TableSize says, 11 longs under 1.3; ereserved is every long behind it to the structure's end, wherever a header draws that line.
        (self.env, self.ereserved) = (dict(zip(ENVEC, longs[:named])), longs[named:])
        #On the device, in its blocks; None until RDB places it, and when it cannot.
        (self.first, self.count) = (None, None)
        return
    def _packmore(self, data):
        names = ENVEC[:len(self.env)]
        if set(self.env) != set(names) or len(names) + len(self.ereserved) < 32:
            raise ValueError(f"PART at block {self.block}: its environment vector must run from TableSize on without a gap, and with ereserved fill 32 longs")
        struct.pack_into(">32I", data, 128, *[self.env[name] for name in names], *self.ereserved[len(names) + len(self.ereserved) - 32:])
        return
    def _name(self):
        return self.drivename[1:1 + min(self.drivename[0], 31)].decode("latin-1")
    def _rename(self, name):
        if not 0 < len(name) < 32:
            raise ValueError(f"a partition's name has 1 to 31 characters, not {len(name)}")
        self.drivename = bytes([len(name)]) + name.encode("latin-1").ljust(31, b"\0")
        return
    #drivename is a BSTR in 32 bytes, and what follows the name inside it stays as found until the name is set.
    name = property(_name, _rename)
    bootable = flagbit(1)
    nomount = flagbit(2)
    def setenv(self, name, value):
        #A vector value set; one past TableSize grows the vector to it, taking the longs already lying behind it, which are its storage.
        at = ENVEC.index(name)
        if name not in self.env:
            grow = at + 1 - len(self.env)
            if grow > len(self.ereserved):
                raise ValueError(f"PART at block {self.block}: {name} lies past the 32 longs a vector has")
            self.env.update(zip(ENVEC[len(self.env):at + 1], self.ereserved[:grow]))
            (self.ereserved, self.env["TableSize"]) = (self.ereserved[grow:], at)
        self.env[name] = value & 0xffffffff
        return
class FileSystem(Block):
    IDENT = b"FSHD"
    #filesysname is 47.1's hardblocks.h; reserved longs before it.
    FIELDS = Block.FIELDS + (("next", 16, "I"), ("flags", 20, "I"), ("reserved1", 24, "2I"), ("dostype", 32, "I"), ("version", 36, "I"), ("patchflags", 40, "I"), ("type", 44, "I"), ("task", 48, "I"), ("lock", 52, "I"), ("handler", 56, "I"), ("stacksize", 60, "I"), ("priority", 64, "I"), ("startup", 68, "I"), ("seglist", 72, "I"), ("globalvec", 76, "I"), ("reserved2", 80, "23I"), ("filesysname", 172, "84s"))
    def __init__(self, block, data):
        Block.__init__(self, block, data)
        self.segments = []
        return
    segblocks = property(lambda self: len(self.segments))
    def code(self):
        #The handler's hunk file, as its LSEGs hold it.
        return b"".join(seg.loaddata for seg in self.segments)
    segbytes = property(lambda self: sum(len(seg.loaddata) for seg in self.segments))
class LoadSeg(Block):
    IDENT = b"LSEG"
    FIELDS = Block.FIELDS + (("next", 16, "I"),)
    def __init__(self, block, data):
        Block.__init__(self, block, data)
        self._loaddata = self.raw[20:max(self.summedlongs * 4, 20)]
        return
    def _load(self, data):
        if len(data) % 4 or 20 + len(data) > len(self.raw):
            raise ValueError(f"LSEG at block {self.block}: {len(data)} bytes of load data are not whole longs that fit behind the block's header")
        (self._loaddata, self.summedlongs) = (bytes(data), 5 + len(data) // 4)
        return
    #What SummedLongs covers behind the header; setting it sets SummedLongs to match.
    loaddata = property(lambda self: self._loaddata, _load)
    def _packmore(self, data):
        data[20:20 + len(self._loaddata)] = self._loaddata
        return
class BadBlocks(Block):
    IDENT = b"BADB"
    FIELDS = Block.FIELDS + (("next", 16, "I"), ("reserved", 20, "I"))
    def __init__(self, block, data):
        Block.__init__(self, block, data)
        count = max(min(self.summedlongs, len(self.raw) // 4) - 6, 0) // 2
        self._pairs = tuple(zip(*[iter(struct.unpack_from(f">{2 * count}I", self.raw, 24))] * 2))
        return
    def _remap(self, pairs):
        if 24 + 8 * len(pairs) > len(self.raw):
            raise ValueError(f"BADB at block {self.block}: {len(pairs)} pairs do not fit the block")
        (self._pairs, self.summedlongs) = (tuple(tuple(pair) for pair in pairs), 6 + 2 * len(pairs))
        return
    #(bad block, its replacement), as many as SummedLongs covers; setting them sets SummedLongs to match.
    pairs = property(lambda self: self._pairs, _remap)
    def _packmore(self, data):
        struct.pack_into(f">{2 * len(self._pairs)}I", data, 24, *(long for pair in self._pairs for long in pair))
        return
class RDB(object):
    def __init__(self, readblock, blocks, blocksize=512, gayle=None, chs=None, fullsize=None):
        #readblock(n) gives device block n's bytes; blocks is the device's size, past which no pointer is followed.
        (self.read, self.blocks, self.blocksize, self.problems, self.warnings) = (readblock, blocks, blocksize, [], [])
        #Whether the disk is on Gayle's IDE port or the A4000's, where a MaxTransfer above GAYLEMAXTRANSFER is a fault and elsewhere a warning; None asks readblock, which knows when it is a BlockReader.
        self.gayle = getattr(readblock, "gayle", None) if gayle is None else gayle
        #The drive's own (cylinders, heads, sectors) where it has said, as IDENTIFY does: create() takes its heads and sectors. None asks readblock likewise.
        self.chs = getattr(readblock, "chs", None) if chs is None else chs
        #Whether blocks is the disk's own end; where it is only what a driver reaches, a partition past it is a warning and an edit may go up to the RDSK's cylinders. None asks readblock, a plain function meaning yes.
        self.fullsize = getattr(readblock, "fullsize", True) if fullsize is None else fullsize
        (self.rdsk, self.partitions, self.filesystems, self.badblockblocks, self.driveinit) = (None, [], [], [], None)
        #Every block the lists reach, by its number: what an edit may rewrite, and what it must not take for free.
        self.inuse = {}
        #Blocks an edit took out of every list, cleared once nothing on the disk leads to them.
        self.freed = set()
        found = None
        for n in range(min(LOCATIONLIMIT, blocks)):
            data = readblock(n)
            if data[:4] != b"RDSK":
                continue
            if checked(data):
                found = n
                break
            self.problems.append(f"block {n}: an RDSK whose checksum fails, which the OS passes over")
            found = n if found is None else found
        if found is None:
            self.problems.append(f"no RDSK in blocks 0 to {min(LOCATIONLIMIT, blocks) - 1}")
            self.faults = list(self.problems)
            return
        self.rdsk = self.inuse[found] = RigidDisk(found, readblock(found))
        for part in self._chain(self.rdsk.partitionlist, Partition):
            self.partitions.append(part)
        for fs in self._chain(self.rdsk.filesyslist, FileSystem):
            self.filesystems.append(fs)
            fs.segments = list(self._chain(fs.seglist, LoadSeg, f"handler {dostypename(fs.dostype)}'s LSEG"))
        self.badblockblocks = list(self._chain(self.rdsk.badblocklist, BadBlocks))
        if self.rdsk.driveinit != END:
            self.driveinit = list(self._chain(self.rdsk.driveinit, LoadSeg, "drive init LSEG"))
        #What reading found stays apart from check()'s, which an edit changes: a write is refused for either.
        self.faults = list(self.problems)
        (found, self.warnings) = self.check()
        self.problems += found
        return
    def check(self):
        #(problems, warnings) of the table as it stands now, apart from what reading it found; it also places every partition. An edited table is written only with no problem here.
        (problems, warnings) = ([], [])
        if not self.rdsk:
            return (problems, warnings)
        if self.rdsk.blockbytes != self.blocksize:
            problems.append(f"the RDSK says {self.rdsk.blockbytes}-byte blocks, the device has {self.blocksize}")
        (cylinder, end) = (self.rdsk.cylblocks, (self.rdsk.hicylinder + 1) * self.rdsk.cylblocks)
        if cylinder and end > self.blocks:
            warnings.append(f"the RDSK's cylinders run to block {end - 1}, past the {'disk' if self.fullsize else 'driver'}'s last, {self.blocks - 1}")
        elif cylinder and self.blocks - end >= cylinder:
            warnings.append(f"the RDSK's cylinders end at block {end - 1}, leaving {self.blocks - end} of the disk's {self.blocks} blocks outside them")
        for part in self.partitions:
            self._place(part, problems, warnings)
        placed = sorted((p for p in self.partitions if p.count), key=lambda p: p.first)
        for (a, b) in zip(placed, placed[1:]):
            if b.first < a.first + a.count:
                problems.append(f"partitions {a.name} and {b.name} overlap")
        if placed and placed[0].first <= self.rdsk.rdbblockshi:
            problems.append(f"partition {placed[0].name} starts at block {placed[0].first}, inside the RDB's blocks {self.rdsk.rdbblockslo} to {self.rdsk.rdbblockshi}")
        chsblocks = self.chs[0] * self.chs[1] * self.chs[2] if self.chs else None
        for part in self.partitions:
            if part.count and (part.first + part.count) * self.blocksize > 1 << 32:
                warnings.append(f"partition {part.name}: ends at block {part.first + part.count - 1}, past 4 GiB, out of the standard 32-bit commands' reach: it needs a filesystem using TD64, NSD or SCSI commands, and a driver that takes them")
            #The strap reads boot blocks by a 32-bit byte offset, whatever the driver takes.
            if part.count and part.env.get("BootBlocks") and part.first * self.blocksize >= 1 << 32:
                warnings.append(f"partition {part.name}: BootBlocks is {part.env['BootBlocks']} and the partition starts at block {part.first}, past 4 GiB, where Kickstart 2.04 to 3.2.2 read no boot block: block {(part.first * self.blocksize & 0xFFFFFFFF) // self.blocksize} is read instead, so the partition's own never run" + (", and it is passed over at boot unless that block passes for a boot block" if part.bootable else ""))
            if part.count and chsblocks and part.first + part.count > chsblocks:
                warnings.append(f"partition {part.name}: ends at block {part.first + part.count - 1}, past the drive's CHS size of {chsblocks} blocks, the most Commodore's IDE scsi.device (Kickstart 2.05 to 3.1) reaches on it")
            if part.env.get("MaxTransfer", 0) > GAYLEMAXTRANSFER:
                (problems if self.gayle else warnings).append(f"partition {part.name}: MaxTransfer {part.env['MaxTransfer']:#x} is above {GAYLEMAXTRANSFER:#x}: asked for more than 256 blocks at once, Commodore's IDE scsi.device (Kickstart 2.05 to 3.1 on an A600, A1200 or A4000) moves the wrong blocks on a drive that does not update its address registers, and reports no error" + ("; this disk is on such a port" if self.gayle else ""))
        return (problems, warnings)
    badblocks = property(lambda self: [pair for block in self.badblockblocks for pair in block.pairs])
    def _chain(self, head, kind, label=None):
        #The blocks along one linked list, a block two lists reach being one object; a block of another kind, a pointer off the device or back into the list ends it.
        seen = set()
        while head != END:
            what = f"{label or kind.IDENT.decode()} at block {head}"
            if head in seen or head >= self.blocks:
                self.problems.append(f"{what}: {'the list loops back here' if head in seen else 'past the device end'}")
                return
            seen.add(head)
            if not isinstance(self.inuse.get(head), kind):
                data = self.read(head)
                if data[:4] != kind.IDENT:
                    self.problems.append(f"{what}: found {data[:4]!r} instead")
                    return
                if not checked(data):
                    self.problems.append(f"{what}: checksum fails")
                if not self.rdsk.rdbblockslo <= head <= self.rdsk.rdbblockshi:
                    self.problems.append(f"{what}: outside the RDB's blocks {self.rdsk.rdbblockslo} to {self.rdsk.rdbblockshi}")
                self.inuse[head] = kind(head, data)
            yield self.inuse[head]
            head = self.inuse[head].next
        return
    def _place(self, part, problems, warnings=None):
        (env, part.first, part.count) = (part.env, None, None)
        if "HighCyl" not in env:
            problems.append(f"partition {part.name}: its environment vector stops before HighCyl")
            return
        #SectorPerBlock groups sectors into filesystem blocks and leaves the cylinder's size alone.
        cylbytes = env["Surfaces"] * env["BlocksPerTrack"] * env["SizeBlock"] * 4
        (start, end) = (env["LowCyl"] * cylbytes, (env["HighCyl"] + 1) * cylbytes)
        if not cylbytes or end <= start or start % self.blocksize or end % self.blocksize:
            problems.append(f"partition {part.name}: cylinders {env['LowCyl']} to {env['HighCyl']} of {cylbytes} bytes do not make whole device blocks")
            return
        (part.first, part.count) = (start // self.blocksize, (end - start) // self.blocksize)
        if part.first + part.count > self.blocks and self.fullsize:
            problems.append(f"partition {part.name}: ends at block {part.first + part.count - 1}, past the device's {self.blocks}")
        elif part.first + part.count > self.blocks and warnings is not None:
            warnings.append(f"partition {part.name}: ends at block {part.first + part.count - 1}, past the {self.blocks} blocks the driver gives, which may be only what it reaches (Commodore's IDE scsi.device gives the CHS size)")
        return
    def create(self, heads=None, sectors=None, reserved=None, flags=2, replace=False):
        #A table with nothing in it, for a disk that has none: cylinders of heads x sectors blocks over the whole disk, the first reserved of them the table's own, its filesystems' blocks included; not given, the fewest that hold RESERVE bytes, and never fewer than the 2 HDToolBox and Prod_Prep keep. Without heads and sectors the drive's own are taken, as HDToolBox writes them, the cylinders counted from the disk's size and not the drive's CHS; refused where the drive has given none. flags' default says only that the unit has no further LUN. replace takes the place of a table that is there, whose other blocks stay where they lie.
        if self.rdsk and not replace:
            raise ValueError(f"the disk has an RDSK at block {self.rdsk.block}: replace=True puts a new table in its place")
        if heads is None or sectors is None:
            if not self.chs:
                raise ValueError("the drive has given no geometry of its own: heads and sectors must be given")
            (heads, sectors) = self.chs[1:]
        cylinder = heads * sectors
        if reserved is None:
            reserved = max(2, -(-RESERVE // (max(cylinder, 1) * self.blocksize)))
        if cylinder <= 0 or reserved < 1 or self.blocks // cylinder <= reserved:
            raise ValueError(f"{self.blocks} blocks do not hold {reserved} reserved cylinders of {heads} x {sectors} blocks and one more")
        block = self.rdsk.block if self.rdsk else 0
        if not self.rdsk and not replace and any(self.read(0)):
            raise ValueError("block 0 holds something that is no RDSK: replace=True writes over it")
        (self.partitions, self.filesystems, self.badblockblocks, self.driveinit, self.problems, self.warnings, self.faults) = ([], [], [], None, [], [], [])
        r = self.rdsk = RigidDisk.new(block, self.blocksize, 7)
        (self.inuse, self.freed) = ({block: r}, set())
        (r.blockbytes, r.flags, r.badblocklist, r.partitionlist, r.filesyslist, r.driveinit, r.reserved1) = (self.blocksize, flags, END, END, END, END, (END,) * 6)
        (r.cylinders, r.sectors, r.heads, r.interleave, r.steprate, r.cylblocks) = (self.blocks // cylinder, sectors, heads, 1, 3, cylinder)
        (r.park, r.writeprecomp, r.reducedwrite) = (r.cylinders,) * 3
        (r.rdbblockslo, r.rdbblockshi, r.locylinder, r.hicylinder, r.highrdskblock) = (0, reserved * cylinder - 1, reserved, r.cylinders - 1, block)
        return r
    def _free(self, count):
        #count blocks for new entries: above the RDSK, within the table's own range and below every partition, in no list, and holding zeros or a block some table left behind. Anything else lying there is somebody's, and stays.
        limit = min([self.rdsk.rdbblockshi + 1, self.blocks] + [part.first for part in self.partitions if part.count])
        found = []
        for n in range(self.rdsk.block + 1, limit):
            if n not in self.inuse and (not any(data := self.read(n)) or data[:4] in IDENTS):
                found.append(n)
                if len(found) == count:
                    self.rdsk.highrdskblock = max(self.rdsk.highrdskblock, n)
                    return found
        raise ValueError(f"blocks {self.rdsk.block + 1} to {limit - 1} have {len(found)} free for the table, and {count} are wanted")
    def _fits(self, name, first, count, cylinder, but=None):
        #Refuses a partition's name or place: a name taken, blocks that are not whole cylinders, lie outside the cylinders the RDSK gives to partitions, or are another partition's.
        if not 0 < len(name) < 32 or ":" in name or "/" in name or any(part.name.lower() == name.lower() for part in self.partitions if part is not but):
            raise ValueError(f"the name {name!r} is taken, has no character or more than 31, or holds a : or a /")
        (low, high) = (self.rdsk.locylinder * self.rdsk.cylblocks, (self.rdsk.hicylinder + 1) * self.rdsk.cylblocks)
        high = min(high, self.blocks) if self.fullsize else high
        if cylinder <= 0 or count <= 0 or first % cylinder or count % cylinder:
            raise ValueError(f"blocks {first} to {first + count - 1} are not whole cylinders of {cylinder} blocks")
        if first < low or first + count > high:
            raise ValueError(f"blocks {first} to {first + count - 1} are outside {low} to {high - 1}, which the RDSK gives to partitions")
        for part in self.partitions:
            if part is not but and part.count and first < part.first + part.count and part.first < first + count:
                raise ValueError(f"blocks {first} to {first + count - 1} run into partition {part.name}, at {part.first} to {part.first + part.count - 1}")
        return
    def addpartition(self, name, first, count, dostype, bootable=False, **env):
        #A PART at the list's end for device blocks first to first + count - 1, in the RDSK's cylinders, its vector through DosType as HDToolBox 3.2.2 fills one and MaxTransfer at what Gayle's IDE needs; env sets other values by ENVEC's names.
        r = self.rdsk
        self._fits(name, first, count, r.heads * r.sectors)
        values = dict(TableSize=16, SizeBlock=self.blocksize // 4, SecOrg=0, Surfaces=r.heads, SectorPerBlock=1, BlocksPerTrack=r.sectors, Reserved=2, PreAlloc=0, Interleave=0, LowCyl=first // (r.heads * r.sectors), HighCyl=(first + count) // (r.heads * r.sectors) - 1, NumBuffers=30, BufMemType=1, MaxTransfer=GAYLEMAXTRANSFER, Mask=0x7ffffffe, BootPri=0, DosType=dostype, Baud=0, Control=0, BootBlocks=0)
        if set(env) - set(ENVEC):
            raise ValueError(f"no such environment values: {', '.join(sorted(set(env) - set(ENVEC)))}")
        values.update(env)
        values["TableSize"] = max([values["TableSize"]] + [ENVEC.index(key) for key in env])
        part = Partition.new(self._free(1)[0], self.blocksize, r.hostid)
        (part.next, part.flags, part.name) = (END, 1 if bootable else 0, name)
        part.env = {key: values[key] & 0xffffffff for key in ENVEC[:values["TableSize"] + 1]}
        part.ereserved = (0,) * (32 - len(part.env))
        if self.partitions:
            self.partitions[-1].next = part.block
        else:
            r.partitionlist = part.block
        self.partitions.append(part)
        self.inuse[part.block] = part
        self._place(part, [])
        return part
    def movepartition(self, part, first, count):
        #The partition's place in the table and nothing else: no block of it is read, moved or written.
        env = part.env
        cylinder = env.get("Surfaces", 0) * env.get("BlocksPerTrack", 0) * env.get("SizeBlock", 0) * 4 // self.blocksize
        self._fits(part.name, first, count, cylinder, part)
        (env["LowCyl"], env["HighCyl"]) = (first // cylinder, (first + count) // cylinder - 1)
        self._place(part, [])
        return
    def removepartition(self, part):
        #Out of the list, its PART block to be cleared, and HighRDSKBlock lowered where that block was it; the partition's own blocks stay as they lie.
        at = self.partitions.index(part)
        if at:
            self.partitions[at - 1].next = part.next
        else:
            self.rdsk.partitionlist = part.next
        del self.partitions[at]
        del self.inuse[part.block]
        self.freed.add(part.block)
        if self.rdsk.highrdskblock == part.block:
            self.rdsk.highrdskblock = max(self.inuse)
        return
    def addfilesystem(self, dostype, version, data, filesysname=b"", patchflags=0x190, stacksize=2048, priority=0, globalvec=0xffffffff):
        #An FSHD at the list's end with the hunk file data in LSEGs behind it; version is the major in the high word. The other values are what 3.2's Prod_Prep gives a filesystem.
        if any(fs.dostype == dostype for fs in self.filesystems):
            raise ValueError(f"the table has a handler for {dostypename(dostype)}: remove it first")
        if len(data) % 4 or len(filesysname) > 84:
            raise ValueError(f"a handler is whole longs, and its name 84 bytes at most: {len(data)} and {len(filesysname)} bytes")
        hunks(data)
        room = self.blocksize - 20
        blocks = self._free(1 + -(-len(data) // room))
        fs = FileSystem.new(blocks[0], self.blocksize, self.rdsk.hostid)
        (fs.next, fs.dostype, fs.version, fs.patchflags, fs.stacksize, fs.priority, fs.seglist, fs.globalvec, fs.filesysname) = (END, dostype, version, patchflags, stacksize, priority & 0xffffffff, blocks[1], globalvec, filesysname.ljust(84, b"\0"))
        for (n, block) in enumerate(blocks[1:]):
            seg = LoadSeg.new(block, self.blocksize, self.rdsk.hostid)
            (seg.next, seg.loaddata) = (blocks[n + 2] if n + 2 < len(blocks) else END, data[n * room:(n + 1) * room])
            fs.segments.append(seg)
        if self.filesystems:
            self.filesystems[-1].next = fs.block
        else:
            self.rdsk.filesyslist = fs.block
        self.filesystems.append(fs)
        self.inuse.update({block.block: block for block in [fs] + fs.segments})
        return fs
    def removefilesystem(self, fs):
        #Out of the list, its LSEGs with it where no other list holds them, those blocks to be cleared, and HighRDSKBlock lowered where one of them was it.
        at = self.filesystems.index(fs)
        if at:
            self.filesystems[at - 1].next = fs.next
        else:
            self.rdsk.filesyslist = fs.next
        del self.filesystems[at]
        kept = {id(seg) for other in self.filesystems for seg in other.segments} | {id(seg) for seg in self.driveinit or []}
        gone = [block.block for block in [fs] + [seg for seg in fs.segments if id(seg) not in kept]]
        for n in gone:
            del self.inuse[n]
        self.freed.update(gone)
        if self.rdsk.highrdskblock in gone:
            self.rdsk.highrdskblock = max(self.inuse)
        return
    def free(self):
        #(first, last) cylinder pairs, in the RDSK's cylinders, that no partition touches within those it lets partitions have; past a disk's own end there are none, past what a driver only reaches there may be.
        r = self.rdsk
        last = r.hicylinder if not self.fullsize else min(r.hicylinder, self.blocks // r.cylblocks - 1)
        taken = sorted((part.first // r.cylblocks, (part.first + part.count - 1) // r.cylblocks) for part in self.partitions if part.count)
        (out, at) = ([], r.locylinder)
        for (low, high) in taken + [(last + 1, last + 1)]:
            if low > at:
                out.append((at, min(low - 1, last)))
            at = max(at, high + 1)
        return [(low, high) for (low, high) in out if low <= high]
    def allot(self, size=None, cylinders=None):
        #Where a new partition goes, as (first block, count), in whole cylinders of the RDSK: cylinders (low, high) exactly; else the first free stretch that holds size bytes, rounded down to whole cylinders; else the largest free stretch.
        cylblocks = self.rdsk.cylblocks
        if cylinders:
            return (cylinders[0] * cylblocks, (cylinders[1] - cylinders[0] + 1) * cylblocks)
        gaps = self.free()
        if not gaps:
            raise ValueError("no cylinder is free")
        if size is None:
            (low, high) = max(gaps, key=lambda gap: gap[1] - gap[0])
            return (low * cylblocks, (high - low + 1) * cylblocks)
        count = size // (cylblocks * self.blocksize)
        if count < 1:
            raise ValueError(f"{size} bytes are less than one cylinder of {cylblocks * self.blocksize}")
        for (low, high) in gaps:
            if high - low + 1 >= count:
                return (low * cylblocks, count * cylblocks)
        raise ValueError(f"no free stretch holds {count} cylinders; the free ones: " + ", ".join(f"{low} to {high}" for (low, high) in gaps))
    def changes(self):
        #(block, bytes) for each block in use that the device does not hold as it now packs, in the order to write them: every block after the ones it points at, the RDSK last, so the disk never holds a list that leads to a block not yet written; then zeros over each block an edit freed, which by then nothing leads to.
        order = [self.rdsk]
        for fs in self.filesystems:
            order += [fs] + fs.segments
        order += self.partitions + self.badblockblocks + (self.driveinit or [])
        (out, seen) = ([], set())
        for block in reversed(order):
            if block.block not in seen and (data := block.pack()) != self.read(block.block):
                out.append((block.block, data))
            seen.add(block.block)
        empty = bytes(self.blocksize)
        return out + [(n, empty) for n in sorted(self.freed - set(self.inuse)) if self.read(n) != empty]
    def planned(self):
        #changes() in words, a line a block, for whoever is asked before they are written.
        out = []
        for (block, data) in self.changes():
            was = self.read(block)
            if not any(data):
                out.append(f"block {block}: cleared, a {was[:4].decode('latin-1')} the table no longer reaches")
                continue
            out.append(f"block {block}: {data[:4].decode()}, " + ("changed" if was[:4] == data[:4] else "new, in an empty block" if not any(was) else f"new, over {'a block some table left behind' if was[:4] in IDENTS else 'other data'}"))
        return out
    def lines(self):
        if not self.rdsk:
            return [f"no RDB: {'; '.join(self.problems)}"]
        r = self.rdsk
        flags = ", ".join(name for (bit, name) in enumerate(RDSKFLAGS) if r.flags >> bit & 1)
        out = [f"RDSK at block {r.block}: {r.blockbytes}-byte blocks, {r.cylinders} cylinders x {r.heads} heads x {r.sectors} sectors (CylBlocks {r.cylblocks}), RDB blocks {r.rdbblockslo} to {r.rdbblockshi}, partitionable cylinders {r.locylinder} to {r.hicylinder}, flags {r.flags:#x} ({flags})", f"  disk {text(r.diskvendor)!r} {text(r.diskproduct)!r} {text(r.diskrevision)!r}, controller {text(r.controllervendor)!r} {text(r.controllerproduct)!r} {text(r.controllerrevision)!r}" + (f", drive init {text(r.driveinitname)!r}" if text(r.driveinitname) else "")]
        for p in self.partitions:
            env = p.env
            where = f"blocks {p.first} to {p.first + p.count - 1} ({p.count} blocks, {size(p.count, self.blocksize)})" if p.count else "not placed"
            more = ", ".join(f"{name} {env[name]:#x}" if name in ("MaxTransfer", "Mask") else f"{name} {signed(env[name]) if name == 'BootPri' else env[name]}" for name in ("NumBuffers", "BufMemType", "MaxTransfer", "Mask", "BootPri", "Reserved", "PreAlloc", "SectorPerBlock", "BootBlocks") if name in env)
            out.append(f"partition {p.name} (PART at block {p.block}): {dostypename(env['DosType']) if 'DosType' in env else 'no DosType'}, {where}, cylinders {env.get('LowCyl')} to {env.get('HighCyl')} of {env.get('Surfaces')} x {env.get('BlocksPerTrack')} x {env.get('SizeBlock', 0) * 4} bytes{', bootable' if p.bootable else ''}{', not mounted' if p.nomount else ''}; {more}; DevFlags {p.devflags:#x}")
        for fs in self.filesystems:
            out.append(f"handler {dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff} (FSHD at block {fs.block})" + (f" {text(fs.filesysname)!r}" if text(fs.filesysname) else "") + f": {fs.segblocks} LSEG blocks, {fs.segbytes} bytes; StackSize {fs.stacksize}, Priority {signed(fs.priority)}, GlobalVec {signed(fs.globalvec)}, PatchFlags {fs.patchflags:#x}")
        if self.driveinit:
            out.append(f"drive init code: {len(self.driveinit)} LSEG blocks, {sum(len(seg.loaddata) for seg in self.driveinit)} bytes")
        if self.badblocks:
            out.append(f"bad blocks remapped: {len(self.badblocks)}: " + ", ".join(f"{bad} to {good}" for (bad, good) in self.badblocks))
        #As the table stands now, edits included: what reading found, then check()'s word on it.
        (problems, warnings) = self.check()
        out += [f"WARNING: {warning}" for warning in warnings] + [f"PROBLEM: {problem}" for problem in self.faults + problems]
        return out
