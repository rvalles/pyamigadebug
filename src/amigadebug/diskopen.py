#A disk on the Amiga opened for the host: the OS's driver by its own commands or HD_SCSICMD, or Gayle's port by ours; its RDB; a partition or the whole disk exported, DOS kept off it.
from .blockdevice import BlockDevice
from .gayleide import GayleIDE
from .rdb import RDB, BlockReader, DiskDevice, PartitionDevice, Port, size
from .scsidevice import SCSIDevice
#Each buffer: the scratch BlockDevice needs, and the one data passes through to and from the host.
BUFFERSIZE = 64 * 512
#The SCSICmd, its command block and its sense data, for the HD_SCSICMD route.
CMDBUFFERSIZE = 128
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
