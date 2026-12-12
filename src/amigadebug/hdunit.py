#A hard disk on the running Amiga for the host: the OS's driver by its own commands or HD_SCSICMD, or Gayle's port by ours; its RDB read and written; a partition or the whole disk exported, DOS kept off it.
import struct, sys
from .blockdevice import BlockDevice
from .debugger import DebuggerCallError
from .doslibrary import DosLibrary
from .dosutils import DosUtils
from .gayleide import GayleIDE
from .rdb import RDB, size
from .scsidevice import SCSIDevice
#Each buffer: the scratch BlockDevice needs, and the one data passes through to and from the host.
BUFFERSIZE = 64 * 512
#The SCSICmd, its command block and its sense data, for the HD_SCSICMD route.
CMDBUFFERSIZE = 128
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
class Disk(object):
    def __init__(self, session, device="scsi.device", unit=0, gayle=False, route="device", mode64=None, verifyreads=False):
        (self.amiga, self.execlib, self.snip) = (session.amiga, session.execlib, session.snip)
        (self.device, self.unit, self.gayle, self.route, self.verifyreads) = (device, unit, gayle, route, verifyreads)
        (self.buffers, self.port, self.io, self.opened, self.table, self.hold) = ([], None, None, False, None, None)
        try:
            (self.scratch, self.data) = (self._alloc(BUFFERSIZE), self._alloc(BUFFERSIZE))
            if gayle:
                #Our own driver shares Gayle's port with the OS's: DOS's devices through that one, on either unit, are inhibited before our first command and until close().
                self.hold = Port(self.snip, self.execlib, (device, unit))
                self.hold.hold()
                backend = GayleIDE(debugger=self.amiga, snippets=self.snip).device(unit)
            else:
                self.port = self.execlib.createmsgport()
                self.io = self.execlib.createiorequest(self.port)
                if err := self.execlib.OpenDevice(self.snip.getaddrstr(device), unit, self.io, 0):
                    raise IOError(f"{device} unit {unit} did not open: error {err}")
                self.opened = True
                backend = SCSIDevice(debugger=self.amiga, execlib=self.execlib, ioreqaddr=self.io, route=route, cmdbuffer=self._alloc(CMDBUFFERSIZE) if route == "scsi" else None, mode64=mode64)
            self.bd = BlockDevice(backend=backend, snippets=self.snip, execlib=self.execlib, scratch=self.scratch, scratchsize=BUFFERSIZE, verifyreads=verifyreads)
        except BaseException:
            self.close()
            raise
        return
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.close()
        return False
    def _alloc(self, length):
        addr = self.execlib.AllocMem(length, self.execlib.MEMF_PUBLIC)
        if not addr:
            raise MemoryError(f"no {length} bytes on the Amiga for a buffer")
        self.buffers.append((addr, length))
        return addr
    def describe(self):
        (bd, backend) = (self.bd, self.bd.backend)
        extent = f"{bd.blocks} blocks of {bd.blocksize} bytes ({size(bd.blocks, bd.blocksize)})"
        if self.gayle:
            return f"Gayle's IDE port, unit {self.unit}: {backend.model}, {extent}, through our own driver" + (f", DOS's {', '.join(name + ':' for name in self.hold.inhibited)} inhibited meanwhile" if self.hold.inhibited else "")
        library = self.amiga.peek32(self.io + 0x14)
        version = f"{self.amiga.peek16(library + 20)}.{self.amiga.peek16(library + 22)}"
        if self.route == "scsi":
            how = "HD_SCSICMD's READ(10) and WRITE(10)"
        else:
            how = {"td64": "its own commands, TD64 past 4 GB", "nsd": "its own commands, NSD past 4 GB", False: "its own commands, with neither TD64 nor NSD, so within the first 4 GB", None: "its own commands, the disk being within 4 GB"}[backend.can64]
        reach = "" if backend.fullsize else ", as far as the driver says it reaches"
        return f"{self.device} {version} unit {self.unit}: {extent}{reach}, through {how}"
    def rdb(self):
        if self.table is None:
            self.table = RDB(BlockReader(self.bd, self.snip, self.data, BUFFERSIZE // self.bd.blocksize), self.bd.blocks, self.bd.blocksize)
        return self.table
    def export(self, partition=None, whole=False):
        #DOS's mounts of this disk are found by the exec device and unit they name: the OS driver's, also where ours drives Gayle's port; at a park there are none.
        dosdevice = (self.device, self.unit)
        if whole:
            (name, inner) = ("disk", DiskDevice(disk=self.bd, dosdevice=dosdevice, held=self.gayle))
            first = 0
        else:
            table = self.rdb()
            found = [p for p in table.partitions if p.name.lower() == partition.lower()]
            if not found:
                raise IOError(f"the RDB has no partition {partition}: it has {', '.join(p.name for p in table.partitions) or 'none'}" + ("" if table.rdsk else f" ({'; '.join(table.problems)})"))
            inner = PartitionDevice(disk=self.bd, partition=found[0], dosdevice=dosdevice, held=self.gayle)
            (name, first) = (found[0].name, inner.first)
        end = (first + inner.blocks) * self.bd.blocksize
        #The driver's own commands carry a 32-bit byte offset: past 4 GB only TD64 or NSD reach, and SCSIDevice would refuse there only once asked.
        if not self.gayle and self.route == "device" and end > 1 << 32 and not self.bd.backend.can64:
            reach = f"the disk is {end:#x} bytes long" if whole else f"{name} ends {end:#x} bytes into the disk"
            raise IOError(f"{reach}, past 4 GB, and {self.device} has neither TD64 nor NSD to reach that: --route scsi reaches it through HD_SCSICMD")
        try:
            bd = BlockDevice(backend=inner, snippets=self.snip, execlib=self.execlib, scratch=self.scratch, scratchsize=BUFFERSIZE, verifyreads=self.verifyreads)
        except BaseException:
            inner.close()
            raise
        return Export(inner, bd, name, self.snip, self.data, BUFFERSIZE)
    def close(self):
        if self.opened:
            self.execlib.CloseDevice(self.io)
            self.opened = False
        if self.io:
            self.execlib.deleteiorequest(self.io)
            self.io = None
        if self.port:
            self.execlib.deletemsgport(self.port)
            self.port = None
        while self.buffers:
            (addr, length) = self.buffers.pop()
            self.execlib.FreeMem(addr, length)
        if self.hold:
            self.hold.close()
            self.hold = None
        return
class Export(object):
    #One partition or the whole disk for the host: any byte range read or written through the data buffer a chunk at a time, DOS kept off it until close().
    def __init__(self, inner, bd, name, snippets, buffer, buffersize):
        (self.inner, self.bd, self.name, self.snip, self.buffer, self.buffersize) = (inner, bd, name, snippets, buffer, buffersize)
        self.size = bd.blocks * bd.blocksize
        self.inhibited = list(inner.inhibited)
        return
    def read(self, offset, length):
        out = bytearray()
        while length:
            n = min(length, self.buffersize)
            self.bd.read(self.buffer, n, offset)
            out += self.snip.verifiedreadmem(self.buffer, n)
            (offset, length) = (offset + n, length - n)
        return bytes(out)
    def write(self, offset, data):
        for at in range(0, len(data), self.buffersize):
            chunk = data[at:at + self.buffersize]
            self.snip.verifiedwritemem(self.buffer, chunk)
            self.bd.write(self.buffer, len(chunk), offset + at)
        return
    def flush(self):
        self.bd.backend.flush()
        return
    def close(self):
        self.inner.close()
        return
