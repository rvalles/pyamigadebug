import struct
#The Rigid Disk Block and the blocks it links, after devices/hardblocks.h, read only: every fault found lands in problems and the parse goes on.
LOCATIONLIMIT = 16
END = 0xffffffff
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
class RigidDisk(object):
    def __init__(self, block, data):
        self.block = block
        (self.hostid, self.blockbytes, self.flags, self.badblocklist, self.partitionlist, self.filesyslist, self.driveinit) = struct.unpack_from(">7I", data, 12)
        (self.cylinders, self.sectors, self.heads, self.interleave, self.park) = struct.unpack_from(">5I", data, 64)
        (self.writeprecomp, self.reducedwrite, self.steprate) = struct.unpack_from(">3I", data, 96)
        (self.rdbblockslo, self.rdbblockshi, self.locylinder, self.hicylinder, self.cylblocks, self.autoparkseconds, self.highrdskblock) = struct.unpack_from(">7I", data, 128)
        (self.diskvendor, self.diskproduct, self.diskrevision, self.controllervendor, self.controllerproduct, self.controllerrevision) = (text(data[a:b]) for (a, b) in ((160, 168), (168, 184), (184, 188), (188, 196), (196, 212), (212, 216)))
        #3.2's hardblocks.h; zeros before it.
        self.driveinitname = text(data[216:256])
        return
class Partition(object):
    def __init__(self, block, data):
        self.block = block
        (self.next, self.flags) = struct.unpack_from(">2I", data, 16)
        self.devflags = struct.unpack_from(">I", data, 32)[0]
        self.name = data[37:37 + min(data[36], 31)].decode("latin-1")
        count = min(struct.unpack_from(">I", data, 128)[0] + 1, len(ENVEC))
        self.env = dict(zip(ENVEC, struct.unpack_from(f">{count}I", data, 128)))
        #On the device, in its blocks; None until RDB places it, and when it cannot.
        (self.first, self.count) = (None, None)
        return
    bootable = property(lambda self: bool(self.flags & 1))
    nomount = property(lambda self: bool(self.flags & 2))
class FileSystem(object):
    def __init__(self, block, data):
        self.block = block
        (self.next, self.flags) = struct.unpack_from(">2I", data, 16)
        (self.dostype, self.version, self.patchflags, self.type, self.task, self.lock, self.handler, self.stacksize, self.priority, self.startup, self.seglist, self.globalvec) = struct.unpack_from(">12I", data, 32)
        #3.2's hardblocks.h; zeros before it.
        self.name = text(data[172:256])
        (self.segblocks, self.segbytes) = (0, 0)
        return
class RDB(object):
    def __init__(self, readblock, blocks, blocksize=512):
        #readblock(n) gives device block n's bytes; blocks is the device's size, past which no pointer is followed.
        (self.read, self.blocks, self.blocksize, self.problems) = (readblock, blocks, blocksize, [])
        (self.rdsk, self.partitions, self.filesystems, self.badblocks, self.driveinit) = (None, [], [], [], None)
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
        self.rdsk = RigidDisk(found, readblock(found))
        if self.rdsk.blockbytes != blocksize:
            self.problems.append(f"the RDSK says {self.rdsk.blockbytes}-byte blocks, the device has {blocksize}")
        for (block, data) in self._chain(self.rdsk.partitionlist, b"PART"):
            self.partitions.append(Partition(block, data))
            self._place(self.partitions[-1])
        for (block, data) in self._chain(self.rdsk.filesyslist, b"FSHD"):
            self.filesystems.append(FileSystem(block, data))
            fs = self.filesystems[-1]
            for (_, seg) in self._chain(fs.seglist, b"LSEG", f"filesystem {dostypename(fs.dostype)}'s LSEG"):
                (fs.segblocks, fs.segbytes) = (fs.segblocks + 1, fs.segbytes + (struct.unpack_from(">I", seg, 4)[0] - 5) * 4)
        for (block, data) in self._chain(self.rdsk.badblocklist, b"BADB"):
            pairs = (struct.unpack_from(">I", data, 4)[0] - 6) // 2
            self.badblocks += list(zip(*[iter(struct.unpack_from(f">{2 * max(pairs, 0)}I", data, 24))] * 2))
        if self.rdsk.driveinit != END:
            self.driveinit = [0, 0]
            for (_, seg) in self._chain(self.rdsk.driveinit, b"LSEG", "drive init LSEG"):
                self.driveinit = [self.driveinit[0] + 1, self.driveinit[1] + (struct.unpack_from(">I", seg, 4)[0] - 5) * 4]
        placed = sorted((p for p in self.partitions if p.count), key=lambda p: p.first)
        for (a, b) in zip(placed, placed[1:]):
            if b.first < a.first + a.count:
                self.problems.append(f"partitions {a.name} and {b.name} overlap")
        if placed and placed[0].first <= self.rdsk.rdbblockshi:
            self.problems.append(f"partition {placed[0].name} starts at block {placed[0].first}, inside the RDB's blocks {self.rdsk.rdbblockslo} to {self.rdsk.rdbblockshi}")
        return
    def _chain(self, head, ident, label=None):
        #(block, data) along one linked list; a block of another kind, a pointer off the device or back into the list ends it.
        seen = set()
        while head != END:
            what = f"{label or ident.decode()} at block {head}"
            if head in seen or head >= self.blocks:
                self.problems.append(f"{what}: {'the list loops back here' if head in seen else 'past the device end'}")
                return
            seen.add(head)
            data = self.read(head)
            if data[:4] != ident:
                self.problems.append(f"{what}: found {data[:4]!r} instead")
                return
            if not checked(data):
                self.problems.append(f"{what}: checksum fails")
            if not self.rdsk.rdbblockslo <= head <= self.rdsk.rdbblockshi:
                self.problems.append(f"{what}: outside the RDB's blocks {self.rdsk.rdbblockslo} to {self.rdsk.rdbblockshi}")
            yield (head, data)
            head = struct.unpack_from(">I", data, 16)[0]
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
        out = [f"RDSK at block {r.block}: {r.blockbytes}-byte blocks, {r.cylinders} cylinders x {r.heads} heads x {r.sectors} sectors (CylBlocks {r.cylblocks}), RDB blocks {r.rdbblockslo} to {r.rdbblockshi}, partitionable cylinders {r.locylinder} to {r.hicylinder}, flags {r.flags:#x} ({flags})", f"  disk {r.diskvendor!r} {r.diskproduct!r} {r.diskrevision!r}, controller {r.controllervendor!r} {r.controllerproduct!r} {r.controllerrevision!r}" + (f", drive init {r.driveinitname!r}" if r.driveinitname else "")]
        for p in self.partitions:
            env = p.env
            where = f"blocks {p.first} to {p.first + p.count - 1} ({p.count} blocks, {size(p.count, self.blocksize)})" if p.count else "not placed"
            more = ", ".join(f"{name} {env[name]:#x}" if name in ("MaxTransfer", "Mask") else f"{name} {signed(env[name]) if name == 'BootPri' else env[name]}" for name in ("NumBuffers", "BufMemType", "MaxTransfer", "Mask", "BootPri", "Reserved", "PreAlloc", "SectorPerBlock", "BootBlocks") if name in env)
            out.append(f"partition {p.name} (PART at block {p.block}): {dostypename(env['DosType']) if 'DosType' in env else 'no DosType'}, {where}, cylinders {env.get('LowCyl')} to {env.get('HighCyl')} of {env.get('Surfaces')} x {env.get('BlocksPerTrack')} x {env.get('SizeBlock', 0) * 4} bytes{', bootable' if p.bootable else ''}{', not mounted' if p.nomount else ''}; {more}; DevFlags {p.devflags:#x}")
        for fs in self.filesystems:
            out.append(f"filesystem {dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff} (FSHD at block {fs.block})" + (f" {fs.name!r}" if fs.name else "") + f": {fs.segblocks} LSEG blocks, {fs.segbytes} bytes; StackSize {fs.stacksize}, Priority {signed(fs.priority)}, GlobalVec {signed(fs.globalvec)}, PatchFlags {fs.patchflags:#x}")
        if self.driveinit and self.driveinit[0]:
            out.append(f"drive init code: {self.driveinit[0]} LSEG blocks, {self.driveinit[1]} bytes")
        if self.badblocks:
            out.append(f"bad blocks remapped: {len(self.badblocks)}: " + ", ".join(f"{bad} to {good}" for (bad, good) in self.badblocks))
        out += [f"PROBLEM: {problem}" for problem in self.problems]
        return out
class BlockReader(object):
    #A readblock for RDB through a BlockDevice: run blocks at a time into the caller's Amiga buffer, fetched to the host, the last run kept.
    def __init__(self, bd, snippets, buffer, run):
        (self.bd, self.snippets, self.buffer, self.run) = (bd, snippets, buffer, run)
        (self.first, self.data) = (0, b"")
        return
    def __call__(self, block):
        size = self.bd.blocksize
        if not self.first <= block < self.first + len(self.data) // size:
            count = min(self.run, self.bd.blocks - block)
            self.bd.read(self.buffer, count * size, block * size)
            (self.first, self.data) = (block, self.snippets.verifiedreadmem(self.buffer, count * size))
        return self.data[(block - self.first) * size:(block - self.first + 1) * size]
