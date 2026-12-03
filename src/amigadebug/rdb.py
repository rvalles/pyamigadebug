import struct, sys
from .debugger import DebuggerCallError
from .doslibrary import DosLibrary
from .dosutils import DosUtils
#The Rigid Disk Block and the blocks it links, after devices/hardblocks.h: every fault found lands in problems and the parse goes on. A block keeps its bytes as read and gives every field of its structure as an attribute, so pack() changes what was changed and nothing else.
LOCATIONLIMIT = 16
END = 0xffffffff
#255 blocks. Past 256, Commodore's IDE scsi.device carries on from the address the drive reports, and a drive that leaves it at the command's start has the wrong blocks read or written with no error.
GAYLEMAXTRANSFER = 0x1fe00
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
    def __init__(self, readblock, blocks, blocksize=512, gayle=None):
        #readblock(n) gives device block n's bytes; blocks is the device's size, past which no pointer is followed.
        (self.read, self.blocks, self.blocksize, self.problems, self.warnings) = (readblock, blocks, blocksize, [], [])
        #Whether the disk is on Gayle's IDE port or the A4000's, where a MaxTransfer above GAYLEMAXTRANSFER is a fault and elsewhere a warning; None asks readblock, which knows when it is a BlockReader.
        self.gayle = getattr(readblock, "gayle", None) if gayle is None else gayle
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
        if self.rdsk.blockbytes != blocksize:
            self.problems.append(f"the RDSK says {self.rdsk.blockbytes}-byte blocks, the device has {blocksize}")
        for part in self._chain(self.rdsk.partitionlist, Partition):
            self.partitions.append(part)
            self._place(part)
        for fs in self._chain(self.rdsk.filesyslist, FileSystem):
            self.filesystems.append(fs)
            fs.segments = list(self._chain(fs.seglist, LoadSeg, f"filesystem {dostypename(fs.dostype)}'s LSEG"))
        self.badblockblocks = list(self._chain(self.rdsk.badblocklist, BadBlocks))
        if self.rdsk.driveinit != END:
            self.driveinit = list(self._chain(self.rdsk.driveinit, LoadSeg, "drive init LSEG"))
        placed = sorted((p for p in self.partitions if p.count), key=lambda p: p.first)
        for (a, b) in zip(placed, placed[1:]):
            if b.first < a.first + a.count:
                self.problems.append(f"partitions {a.name} and {b.name} overlap")
        if placed and placed[0].first <= self.rdsk.rdbblockshi:
            self.problems.append(f"partition {placed[0].name} starts at block {placed[0].first}, inside the RDB's blocks {self.rdsk.rdbblockslo} to {self.rdsk.rdbblockshi}")
        for part in self.partitions:
            if part.env.get("MaxTransfer", 0) > GAYLEMAXTRANSFER:
                (self.problems if self.gayle else self.warnings).append(f"partition {part.name}: MaxTransfer {part.env['MaxTransfer']:#x} is above {GAYLEMAXTRANSFER:#x}: asked for more than 256 blocks at once, Commodore's IDE scsi.device (Kickstart 2.05 to 3.1 on an A600, A1200 or A4000) moves the wrong blocks on a drive that does not update its address registers, and reports no error" + ("; this disk is on such a port" if self.gayle else ""))
        return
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
    def _place(self, part):
        env = part.env
        if "HighCyl" not in env:
            self.problems.append(f"partition {part.name}: its environment vector stops before HighCyl")
            return
        #SectorPerBlock groups sectors into filesystem blocks and leaves the cylinder's size alone.
        cylbytes = env["Surfaces"] * env["BlocksPerTrack"] * env["SizeBlock"] * 4
        (start, end) = (env["LowCyl"] * cylbytes, (env["HighCyl"] + 1) * cylbytes)
        if not cylbytes or end <= start or start % self.blocksize or end % self.blocksize:
            self.problems.append(f"partition {part.name}: cylinders {env['LowCyl']} to {env['HighCyl']} of {cylbytes} bytes do not make whole device blocks")
            return
        (part.first, part.count) = (start // self.blocksize, (end - start) // self.blocksize)
        if part.first + part.count > self.blocks:
            self.problems.append(f"partition {part.name}: ends at block {part.first + part.count - 1}, past the device's {self.blocks}")
        return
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
    #A readblock for RDB through a BlockDevice: run blocks at a time into the caller's Amiga buffer, fetched to the host, the last run kept.
    def __init__(self, bd, snippets, buffer, run):
        (self.bd, self.snippets, self.buffer, self.run, self.gayle) = (bd, snippets, buffer, run, bd.backend.gayle)
        (self.first, self.data) = (0, b"")
        return
    def __call__(self, block):
        size = self.bd.blocksize
        if not self.first <= block < self.first + len(self.data) // size:
            count = min(self.run, self.bd.blocks - block)
            self.bd.read(self.buffer, count * size, block * size)
            (self.first, self.data) = (block, self.snippets.verifiedreadmem(self.buffer, count * size))
        return self.data[(block - self.first) * size:(block - self.first + 1) * size]
class PartitionDevice(object):
    #One partition as a BlockDevice backend over its disk's own: block n is the disk's first + n, as the filesystem on it numbers them, in requests the PART and the driver both allow. While dos.library runs, every DOS device mounted on those blocks is inhibited from prepare() to close().
    def __init__(self, **kwargs):
        for key in ("disk", "partition"):
            if not key in kwargs:
                raise ValueError(f"PartitionDevice needs {key}")
        (self.disk, self.partition) = (kwargs["disk"], kwargs["partition"])
        #(exec device name, unit) as DOS's mounts of this disk name it, which is what tells them from another disk's.
        self.dosdevice = kwargs.get("dosdevice")
        (part, inner) = (self.partition, self.disk.backend)
        if part.count is None or part.first + part.count > self.disk.blocks:
            raise ValueError(f"partition {part.name} has no place on the device's {self.disk.blocks} blocks")
        (self.first, self.blocks, self.blocksize, self.gayle) = (part.first, part.count, self.disk.blocksize, inner.gayle)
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
        (self.dosutil, self.inhibited) = (None, [])
        return
    def _complain(self, what):
        self.complaints.append(f"partition {self.partition.name}'s PART has {what}")
        print(f"WARNING: {self.complaints[-1]}.", file=sys.stderr)
        return
    def prepare(self, buffer):
        (snip, execlib) = (self.disk.snippets, self.disk.execlib)
        #Not open before the strap has started DOS, as at a bootblock's Debug(): nothing is mounted then.
        dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
        if not dosbase:
            return
        doslib = DosLibrary(debugger=snip.amiga, base=dosbase, execlib=execlib)
        self.dosutil = DosUtils(debugger=snip.amiga, execlib=execlib, doslib=doslib, snippets=snip)
        if self.dosdevice is None:
            raise ValueError("dos.library is running: dosdevice=(exec device, unit) must say how DOS's mounts name this disk, for those on the partition to be inhibited")
        mounted = self._mounted()
        if mounted and not execlib.is_process():
            raise DebuggerCallError(f"DOS has {', '.join(mounted)} mounted on partition {self.partition.name}, and only a Process can inhibit a filesystem: refused, as moving blocks under a running one is not safe")
        for name in mounted:
            if not self.dosutil.inhibit(f"{name}:", doslib.DOSTRUE):
                raise IOError(f"DOS's {name}:, mounted on partition {self.partition.name}, would not be inhibited")
            self.inhibited.append(name)
        return
    def _mounted(self):
        #The names of DOS's devices on this disk whose cylinders overlap the partition's blocks. By their startup messages, not by the PART's name: a second DH0 is mounted under another.
        (amiga, doslib) = (self.dosutil.amiga, self.dosutil.doslib)
        (start, end, names) = (self.first * self.blocksize, (self.first + self.blocks) * self.blocksize, [])
        for entry in self.dosutil.devicelist()[0]:
            if entry["type"] != doslib.DLT_DEVICE:
                continue
            #A handler's Startup may be a number or a string instead, so only a BPTR into memory exec knows is followed.
            fssm = self._bptr(amiga.peek32(entry["node"] + doslib.dn_Startup))
            if not fssm:
                continue
            (unit, device, environ) = struct.unpack(">3I", amiga.readmem(fssm, 12))
            if unit != self.dosdevice[1] or not self._bptr(device) or not self._bptr(environ) or self.dosutil.bstr(device).rstrip("\0") != self.dosdevice[0]:
                continue
            env = struct.unpack(">11I", amiga.readmem(environ << 2, 44))
            cylinder = env[3] * env[5] * env[1] * 4
            if env[0] >= 10 and env[9] * cylinder < end and start < (env[10] + 1) * cylinder:
                names.append(entry["name"])
        return names
    def _bptr(self, value):
        return value << 2 if 0 < value < 1 << 30 and self.disk.execlib.TypeOfMem(value << 2) else 0
    def close(self):
        #Lifts the Inhibits, each filesystem reading its disk again; wanted whatever became of prepare().
        while self.inhibited:
            self.dosutil.inhibit(f"{self.inhibited.pop()}:", self.dosutil.doslib.DOSFALSE)
        if self.dosutil:
            self.disk.execlib.CloseLibrary(self.dosutil.doslib.base)
            self.dosutil = None
        return
    def readblocks(self, addr, count, block):
        return self.disk.backend.readblocks(addr, count, self.first + block)
    def writeblocks(self, addr, count, block):
        return self.disk.backend.writeblocks(addr, count, self.first + block)
    def flush(self):
        return self.disk.backend.flush()
