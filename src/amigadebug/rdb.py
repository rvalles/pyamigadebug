import struct, sys
from .debugger import DebuggerCallError
from .doslibrary import DosLibrary
from .dosutils import DosUtils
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
    bootable = property(lambda self: bool(self.flags & 1))
    nomount = property(lambda self: bool(self.flags & 2))
class FileSystem(Block):
    IDENT = b"FSHD"
    #filesysname is 47.1's hardblocks.h; reserved longs before it.
    FIELDS = Block.FIELDS + (("next", 16, "I"), ("flags", 20, "I"), ("reserved1", 24, "2I"), ("dostype", 32, "I"), ("version", 36, "I"), ("patchflags", 40, "I"), ("type", 44, "I"), ("task", 48, "I"), ("lock", 52, "I"), ("handler", 56, "I"), ("stacksize", 60, "I"), ("priority", 64, "I"), ("startup", 68, "I"), ("seglist", 72, "I"), ("globalvec", 76, "I"), ("reserved2", 80, "23I"), ("filesysname", 172, "84s"))
    def __init__(self, block, data):
        Block.__init__(self, block, data)
        self.segments = []
        return
    segblocks = property(lambda self: len(self.segments))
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
            return
        self.rdsk = self.inuse[found] = RigidDisk(found, readblock(found))
        for part in self._chain(self.rdsk.partitionlist, Partition):
            self.partitions.append(part)
        for fs in self._chain(self.rdsk.filesyslist, FileSystem):
            self.filesystems.append(fs)
            fs.segments = list(self._chain(fs.seglist, LoadSeg, f"filesystem {dostypename(fs.dostype)}'s LSEG"))
        self.badblockblocks = list(self._chain(self.rdsk.badblocklist, BadBlocks))
        if self.rdsk.driveinit != END:
            self.driveinit = list(self._chain(self.rdsk.driveinit, LoadSeg, "drive init LSEG"))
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
        (self.partitions, self.filesystems, self.badblockblocks, self.driveinit, self.problems, self.warnings) = ([], [], [], None, [], [])
        r = self.rdsk = RigidDisk.new(block, self.blocksize, 7)
        self.inuse = {block: r}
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
        #Out of the list; its PART block and the partition's own blocks stay as they lie.
        at = self.partitions.index(part)
        if at:
            self.partitions[at - 1].next = part.next
        else:
            self.rdsk.partitionlist = part.next
        del self.partitions[at]
        del self.inuse[part.block]
        return
    def addfilesystem(self, dostype, version, data, filesysname=b"", patchflags=0x190, stacksize=2048, priority=0, globalvec=0xffffffff):
        #An FSHD at the list's end with the hunk file data in LSEGs behind it; version is the major in the high word. The other values are what 3.2's Prod_Prep gives a filesystem.
        if any(fs.dostype == dostype for fs in self.filesystems):
            raise ValueError(f"the table has a filesystem for {dostypename(dostype)}: remove it first")
        if len(data) % 4 or len(filesysname) > 84:
            raise ValueError(f"a filesystem is whole longs, and its name 84 bytes at most: {len(data)} and {len(filesysname)} bytes")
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
        #Out of the list, its LSEGs with it where no other list holds them; the blocks stay as they lie.
        at = self.filesystems.index(fs)
        if at:
            self.filesystems[at - 1].next = fs.next
        else:
            self.rdsk.filesyslist = fs.next
        del self.filesystems[at]
        kept = {id(seg) for other in self.filesystems for seg in other.segments} | {id(seg) for seg in self.driveinit or []}
        for block in [fs] + [seg for seg in fs.segments if id(seg) not in kept]:
            del self.inuse[block.block]
        return
    def changes(self):
        #(block, bytes) for each block in use that the device does not hold as it now packs, in the order to write them: every block after the ones it points at, the RDSK last, so the disk never holds a list that leads to a block not yet written.
        order = [self.rdsk]
        for fs in self.filesystems:
            order += [fs] + fs.segments
        order += self.partitions + self.badblockblocks + (self.driveinit or [])
        (out, seen) = ([], set())
        for block in reversed(order):
            if block.block not in seen and (data := block.pack()) != self.read(block.block):
                out.append((block.block, data))
            seen.add(block.block)
        return out
    def planned(self):
        #changes() in words, a line a block, for whoever is asked before they are written.
        out = []
        for (block, data) in self.changes():
            was = self.read(block)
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
            out.append(f"filesystem {dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff} (FSHD at block {fs.block})" + (f" {text(fs.filesysname)!r}" if text(fs.filesysname) else "") + f": {fs.segblocks} LSEG blocks, {fs.segbytes} bytes; StackSize {fs.stacksize}, Priority {signed(fs.priority)}, GlobalVec {signed(fs.globalvec)}, PatchFlags {fs.patchflags:#x}")
        if self.driveinit:
            out.append(f"drive init code: {len(self.driveinit)} LSEG blocks, {sum(len(seg.loaddata) for seg in self.driveinit)} bytes")
        if self.badblocks:
            out.append(f"bad blocks remapped: {len(self.badblocks)}: " + ", ".join(f"{bad} to {good}" for (bad, good) in self.badblocks))
        out += [f"WARNING: {warning}" for warning in self.warnings] + [f"PROBLEM: {problem}" for problem in self.problems]
        return out
class BlockReader(object):
    #A readblock for RDB through a BlockDevice: run blocks at a time into the caller's Amiga buffer, fetched to the host, the last run kept. Runs start at multiples of run, so a list walked backwards stays in one.
    def __init__(self, bd, snippets, buffer, run):
        (self.bd, self.snippets, self.buffer, self.run, self.gayle, self.chs, self.fullsize) = (bd, snippets, buffer, run, bd.backend.gayle, bd.backend.chs, bd.backend.fullsize)
        self.forget()
        return
    def forget(self):
        (self.first, self.data) = (0, b"")
        return
    def __call__(self, block):
        size = self.bd.blocksize
        if not self.first <= block < self.first + len(self.data) // size:
            first = block - block % self.run
            count = min(self.run, self.bd.blocks - first)
            self.bd.read(self.buffer, count * size, first * size)
            (self.first, self.data) = (first, self.snippets.verifiedreadmem(self.buffer, count * size))
        return self.data[(block - self.first) * size:(block - self.first + 1) * size]
class Mounted(object):
    #DOS's devices on one disk while dos.library runs, for whatever moves blocks under them: found by their startup messages, and inhibited meanwhile.
    def __init__(self, snippets, execlib, dosdevice):
        #dosdevice: (exec device name, unit) as DOS's mounts of the disk name it, which is what tells them from another disk's.
        (self.snippets, self.execlib, self.dosdevice, self.dosutil, self.inhibited, self.ports) = (snippets, execlib, dosdevice, None, [], {})
        return
    def _opendos(self, what):
        (snip, execlib) = (self.snippets, self.execlib)
        #Not open before the strap has started DOS, as at a bootblock's Debug(): nothing is mounted then.
        dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
        if not dosbase:
            return False
        doslib = DosLibrary(debugger=snip.amiga, base=dosbase, execlib=execlib)
        self.dosutil = DosUtils(debugger=snip.amiga, execlib=execlib, doslib=doslib, snippets=snip)
        if self.dosdevice is None:
            raise ValueError(f"dos.library is running: dosdevice=(exec device, unit) must say how DOS's mounts name this disk, for those on {what} to be inhibited")
        return True
    def _mounts(self):
        #(name, unit, first byte, end byte) of each of DOS's devices on this disk's exec device, any unit of it. By their startup messages, not by a PART's name: a second DH0 is mounted under another.
        (amiga, doslib, found) = (self.dosutil.amiga, self.dosutil.doslib, [])
        for entry in self.dosutil.devicelist()[0]:
            if entry["type"] != doslib.DLT_DEVICE:
                continue
            #A handler's Startup may be a number or a string instead, so only a BPTR into memory exec knows is followed.
            fssm = self._bptr(amiga.peek32(entry["node"] + doslib.dn_Startup))
            if not fssm:
                continue
            (unit, device, environ) = struct.unpack(">3I", amiga.readmem(fssm, 12))
            if not self._bptr(device) or not self._bptr(environ) or self.dosutil.bstr(device).rstrip("\0") != self.dosdevice[0]:
                continue
            env = struct.unpack(">11I", amiga.readmem(environ << 2, 44))
            cylinder = env[3] * env[5] * env[1] * 4
            if env[0] >= 10:
                found.append((entry["name"], unit, env[9] * cylinder, (env[10] + 1) * cylinder))
        return found
    def _bptr(self, value):
        return value << 2 if 0 < value < 1 << 30 and self.execlib.TypeOfMem(value << 2) else 0
    def _inhibit(self, names, what):
        if names and not self.execlib.is_process():
            raise DebuggerCallError(f"DOS has {', '.join(names)} mounted on {what}, and only a Process can inhibit a filesystem: refused, as moving blocks under a running one is not safe")
        doslib = self.dosutil.doslib
        for name in names:
            #By the device's own handler port, never its name: see DosUtils.inhibitport().
            if not (port := self._port(name)):
                #A device whose handler will not start has no filesystem to stop, as a partition under a DosType nothing serves. Said aloud all the same.
                print(f"NOTE: DOS's {name}:, mounted on {what}, has no filesystem running and none would start for it, so there is nothing to inhibit.", file=sys.stderr)
                continue
            (answer, error) = self.dosutil.inhibitport(port, doslib.DOSTRUE)
            if not answer:
                raise IOError(f"DOS's {name}:, mounted on {what}, would not be inhibited: error {error}" + (f" ({doslib.ERRORWORDS[error]})" if error in doslib.ERRORWORDS else ""))
            self.inhibited.append(name)
            self.ports[name] = port
        return
    def _port(self, name):
        #The handler's port from DOS's entry for the device; a handler not running yet is started by DeviceProc, as an Inhibit by name would start it.
        found = lambda: next((entry["task"] for entry in self.dosutil.devicelist()[0] if entry["type"] == self.dosutil.doslib.DLT_DEVICE and entry["name"] == name), 0)
        if not found():
            self.dosutil.doslib.DeviceProc(self.snippets.getaddrstr(f"{name}:"))
        return found()
    def _release(self):
        #Lifts the Inhibits by the ports they went to, each filesystem reading its disk again; wanted whatever became of the rest.
        while self.inhibited:
            name = self.inhibited.pop()
            (answer, error) = self.dosutil.inhibitport(self.ports.pop(name), self.dosutil.doslib.DOSFALSE)
            if not answer:
                words = self.dosutil.doslib.ERRORWORDS.get(error)
                print(f"WARNING: DOS's {name}: did not take back its Inhibit (error {error}{f', {words}' if words else ''}): its filesystem stays stopped.", file=sys.stderr)
        if self.dosutil:
            self.execlib.CloseLibrary(self.dosutil.doslib.base)
            self.dosutil = None
        return
class Port(Mounted):
    #Every one of DOS's devices on an exec device, either unit, inhibited from hold() to close(): before our own driver's first command on a port the OS's shares, which may have stopped mid-request.
    def hold(self):
        if self._opendos("the port"):
            self._inhibit([name for (name, unit, low, high) in self._mounts()], "the port")
        return
    def close(self):
        self._release()
        return
class PartitionDevice(Mounted):
    #One partition as a BlockDevice backend over its disk's own: block n is the disk's first + n, as the filesystem on it numbers them, in requests the PART and the driver both allow. While dos.library runs, every DOS device mounted on those blocks is inhibited from prepare() to close(); not with held, which says a Port holds them already.
    def __init__(self, **kwargs):
        for key in ("disk", "partition"):
            if not key in kwargs:
                raise ValueError(f"PartitionDevice needs {key}")
        (self.disk, self.held) = (kwargs["disk"], kwargs.get("held", False))
        Mounted.__init__(self, self.disk.snippets, self.disk.execlib, kwargs.get("dosdevice"))
        self.partition = kwargs["partition"]
        (part, inner) = (self.partition, self.disk.backend)
        if part.count is None or part.first + part.count > self.disk.blocks:
            raise ValueError(f"partition {part.name} has no place on the device's {self.disk.blocks} blocks")
        (self.first, self.blocks, self.blocksize, self.gayle, self.chs, self.fullsize) = (part.first, part.count, self.disk.blocksize, inner.gayle, inner.chs, True)
        self.fsblocksize = part.env["SizeBlock"] * 4 * part.env["SectorPerBlock"]
        (self.maxblocks, self.mask, self.complaints) = (inner.maxblocks, inner.mask, [])
        #A zero counts as not set: AmigaOS's filesystems read one literally, a block a request for MaxTransfer and no caller's buffer for Mask.
        if "MaxTransfer" in part.env:
            if part.env["MaxTransfer"] // self.blocksize:
                self.maxblocks = min(self.maxblocks, part.env["MaxTransfer"] // self.blocksize)
            else:
                self._complain(f"MaxTransfer {part.env['MaxTransfer']}, less than one block: taken as not set, so the driver's own {self.maxblocks} blocks a request")
        if "Mask" in part.env:
            if part.env["Mask"]:
                self.mask &= part.env["Mask"]
            else:
                self._complain(f"Mask 0: taken as not set, so the driver's own {self.mask:#010x}")
        return
    def _complain(self, what):
        self.complaints.append(f"partition {self.partition.name}'s PART has {what}")
        print(f"WARNING: {self.complaints[-1]}.", file=sys.stderr)
        return
    def prepare(self, buffer):
        what = f"partition {self.partition.name}"
        if not self.held and self._opendos("the partition"):
            (start, end) = (self.first * self.blocksize, (self.first + self.blocks) * self.blocksize)
            self._inhibit([name for (name, unit, low, high) in self._mounts() if unit == self.dosdevice[1] and low < end and start < high], what)
        return
    def close(self):
        self._release()
        return
    def readblocks(self, addr, count, block):
        return self.disk.backend.readblocks(addr, count, self.first + block)
    def writeblocks(self, addr, count, block):
        return self.disk.backend.writeblocks(addr, count, self.first + block)
    def flush(self):
        return self.disk.backend.flush()
class DiskDevice(Mounted):
    #The whole disk as a backend over its own BlockDevice: while dos.library runs, every DOS device mounted on its unit is inhibited from prepare() to close(); not with held, which says a Port holds them already.
    def __init__(self, **kwargs):
        if not "disk" in kwargs:
            raise ValueError("DiskDevice needs disk")
        (self.disk, self.held) = (kwargs["disk"], kwargs.get("held", False))
        Mounted.__init__(self, self.disk.snippets, self.disk.execlib, kwargs.get("dosdevice"))
        inner = self.disk.backend
        (self.blocks, self.blocksize, self.gayle, self.chs, self.fullsize, self.maxblocks, self.mask) = (self.disk.blocks, self.disk.blocksize, inner.gayle, inner.chs, inner.fullsize, inner.maxblocks, inner.mask)
        return
    def prepare(self, buffer):
        if not self.held and self._opendos("the disk"):
            self._inhibit([name for (name, unit, low, high) in self._mounts() if unit == self.dosdevice[1]], "the disk")
        return
    def close(self):
        self._release()
        return
    def readblocks(self, addr, count, block):
        return self.disk.backend.readblocks(addr, count, block)
    def writeblocks(self, addr, count, block):
        return self.disk.backend.writeblocks(addr, count, block)
    def flush(self):
        return self.disk.backend.flush()
def _put(reader, plan, extents, dosdevice):
    #Writes plan's (block, bytes) in order through reader's disk, each read back. While dos.library runs, DOS's devices on the disk are inhibited for it, and one whose blocks are not among extents, the partitions the disk is about to have, is a refusal: its filesystem would go on writing where the table no longer puts it.
    (bd, dos) = (reader.bd, Mounted(reader.bd.snippets, reader.bd.execlib, dosdevice))
    try:
        if dos._opendos("the disk"):
            #Our own driver beside a running one shares the port with it, the other unit's requests included.
            direct = not hasattr(bd.backend, "ioreqaddr")
            mounts = [mount for mount in dos._mounts() if direct or mount[1] == dosdevice[1]]
            stranded = [name for (name, unit, low, high) in mounts if unit == dosdevice[1] and (low, high) not in extents]
            if stranded:
                raise ValueError(f"DOS has {', '.join(stranded)} mounted on blocks the table to be written gives to no partition as they are: write it before DOS has started, or with them unmounted")
            dos._inhibit([mount[0] for mount in mounts], "the disk")
        for (block, data) in plan:
            reader.snippets.verifiedwritemem(reader.buffer, data)
            bd.writeblocks(reader.buffer, 1, block)
    finally:
        dos._release()
        reader.forget()
    return [block for (block, data) in plan]
def commit(table, backup, dosdevice=None, force=False):
    #An edited table onto the disk it was read from through a BlockReader. Refused with a problem in it, unless force has it written all the same. Before any write the disk's blocks from 0 to the last one either table uses go to the host file backup, which restore() puts back. Returns the blocks written.
    (problems, warnings) = table.check()
    if problems and not force:
        raise ValueError("a table with these in it is not written without force: " + "; ".join(problems))
    for problem in problems:
        print(f"WARNING: forced, the table is written with this in it: {problem}.", file=sys.stderr)
    (reader, size) = (table.read, table.blocksize)
    reader.forget()
    plan = table.changes()
    if not plan:
        return []
    before = RDB(reader, table.blocks, size)
    top = max(list(before.inuse) + list(table.inuse) + [table.rdsk.highrdskblock])
    with open(backup, "wb") as saved:
        saved.write(b"".join(reader(n) for n in range(top + 1)))
    written = _put(reader, plan, {(part.first * size, (part.first + part.count) * size) for part in table.partitions if part.count}, dosdevice)
    left = [block for (block, data) in table.changes()]
    if left:
        raise IOError(f"written, and blocks {left} do not read back as the table has them")
    return written
def restore(reader, backup, dosdevice=None):
    #A commit's backup back onto the disk: each block the disk holds otherwise, the highest first so the RDSK comes last. Returns them.
    (size, image) = (reader.bd.blocksize, open(backup, "rb").read())
    reader.forget()
    old = RDB(lambda n: image[n * size:(n + 1) * size].ljust(size, b"\0"), reader.bd.blocks, size)
    plan = [(n, image[n * size:(n + 1) * size]) for n in reversed(range(len(image) // size)) if reader(n) != image[n * size:(n + 1) * size]]
    return _put(reader, plan, {(part.first * size, (part.first + part.count) * size) for part in old.partitions if part.count}, dosdevice)
