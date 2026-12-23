class ReadBackError(IOError):
    pass
def reaches(mask, addr, size):
    #A DosEnvec-style mask: its clear high bits are memory the device cannot reach, its clear low bits the alignment it needs.
    low = (mask & -mask) - 1
    return not (addr & ~mask & 0xffffffff) and not ((addr + size - 1) & ~(mask | low) & 0xffffffff)
class BlockDevice(object):
    #A disk's blocks in Amiga memory, through a backend driver: any count and any byte offset, split into requests the backend takes. Moving data to or from the host is the caller's, explicitly.
    #A backend offers prepare(buffer), then blocksize, blocks, maxblocks, mask, gayle (whether the disk is on Gayle's IDE port or the A4000's, None when it cannot say), chs (the drive's own cylinders, heads and sectors, or None), fullsize (whether blocks is the disk's own end, not only what its driver reaches), readblocks(addr, count, block), writeblocks(addr, count, block) and flush(); it allocates nothing.
    def __init__(self, **kwargs):
        for key in ("backend", "snippets", "execlib", "scratch", "scratchsize"):
            if not key in kwargs:
                raise ValueError(f"BlockDevice needs {key}")
        self.backend = kwargs["backend"]
        self.snippets = kwargs["snippets"]
        self.execlib = kwargs["execlib"]
        (self.scratch, self.scratchsize) = (kwargs["scratch"], kwargs["scratchsize"])
        #While the drivers are young: PIO and DMA alike can end a transfer in a clean status with the data wrong.
        self.verify = kwargs.get("verify", True)
        #Reads the same way only when asked: each chunk read again into the scratch and compared with the first, for a second disk read and a compare a chunk.
        self.verifyreads = kwargs.get("verifyreads", False)
        #The block size is learnt by identifying the disk, which takes a buffer, so the scratch is held to the smallest block until then.
        self._checkscratch(512)
        if not self.execlib.TypeOfMem(self.scratch) or not self.execlib.TypeOfMem(self.scratch + self.scratchsize - 1):
            raise ValueError(f"the scratch buffer at {self.scratch:#x}, {self.scratchsize} bytes, is not memory exec knows")
        self.backend.prepare(self.scratch)
        self.blocksize = self.backend.blocksize
        self.blocks = self.backend.blocks
        self._checkscratch(self.blocksize)
        self.scratchblocks = self.scratchsize // self.blocksize
        return
    def reaches(self, addr, size):
        return reaches(self.backend.mask, addr, size)
    def _checkscratch(self, need):
        if self.scratchsize < need:
            raise ValueError(f"the scratch buffer has {self.scratchsize} bytes, less than one block of {need}")
        if not self.reaches(self.scratch, self.scratchsize):
            raise ValueError(f"the scratch buffer at {self.scratch:#x}, {self.scratchsize} bytes, is not memory the device reaches (mask {self.backend.mask:#010x})")
        return
    def _span(self, addr, count, block):
        if block < 0 or count < 0 or block + count > self.blocks:
            raise ValueError(f"blocks {block} to {block + count - 1} are not on the device's {self.blocks}")
        if count and not self.reaches(addr, count * self.blocksize):
            raise ValueError(f"the buffer at {addr:#x} is not memory the device reaches (mask {self.backend.mask:#010x})")
        return
    def readblocks(self, addr, count, block):
        self._span(addr, count, block)
        while count:
            n = min(count, self.backend.maxblocks)
            self.backend.readblocks(addr, n, block)
            if self.verifyreads:
                self._readagain(addr, n, block)
            (addr, count, block) = (addr + n * self.blocksize, count - n, block + n)
        return
    def writeblocks(self, addr, count, block):
        self._span(addr, count, block)
        while count:
            n = min(count, self.backend.maxblocks)
            self.backend.writeblocks(addr, n, block)
            if self.verify:
                self._readback(addr, n, block)
            (addr, count, block) = (addr + n * self.blocksize, count - n, block + n)
        self.backend.flush()
        return
    def _readback(self, addr, count, block):
        while count:
            n = min(count, self.scratchblocks)
            size = n * self.blocksize
            #What was written from the scratch buffer is kept by its CRC, as the read-back goes over it; anywhere else the two are compared directly.
            sent = self.snippets.amigakeysum(addr, size) if addr < self.scratch + self.scratchsize and self.scratch < addr + size else None
            self.backend.readblocks(self.scratch, n, block)
            if sent is None:
                differs = self.snippets.amigacompare(addr, self.scratch, size)
                if differs:
                    raise ReadBackError(f"{n} blocks written at {block} read back different, first in the longword at byte {differs - 4}")
            elif (got := self.snippets.amigakeysum(self.scratch, size)) != sent:
                raise ReadBackError(f"{n} blocks written at {block} read back different (CRC {got:#010x}, written {sent:#010x})")
            (addr, count, block) = (addr + size, count - n, block + n)
        return
    def _readagain(self, addr, count, block):
        while count:
            n = min(count, self.scratchblocks)
            size = n * self.blocksize
            #A first read in the scratch buffer is kept by its CRC, as the second goes over it; anywhere else the two are compared directly.
            first = self.snippets.amigakeysum(addr, size) if addr < self.scratch + self.scratchsize and self.scratch < addr + size else None
            self.backend.readblocks(self.scratch, n, block)
            if first is None:
                differs = self.snippets.amigacompare(addr, self.scratch, size)
                if differs:
                    raise ReadBackError(f"{n} blocks at {block} read twice differ, first in the longword at byte {differs - 4}")
            elif self.snippets.amigakeysum(self.scratch, size) != first:
                raise ReadBackError(f"{n} blocks at {block} read twice differ (CRC {first:#010x} the first time)")
            (addr, count, block) = (addr + size, count - n, block + n)
        return
    def _bytes(self, length, offset):
        if offset < 0 or length < 0 or offset + length > self.blocks * self.blocksize:
            raise ValueError(f"{length} bytes at {offset:#x} reach past the device's {self.blocks * self.blocksize:#x}")
        return
    def read(self, addr, length, offset):
        self._bytes(length, offset)
        while length:
            (block, skip) = divmod(offset, self.blocksize)
            if skip or length < self.blocksize:
                n = min(self.blocksize - skip, length)
                self.readblocks(self.scratch, 1, block)
                self.execlib.CopyMem(self.scratch + skip, addr, n)
            elif self.reaches(addr, (length // self.blocksize) * self.blocksize):
                n = (length // self.blocksize) * self.blocksize
                self.readblocks(addr, n // self.blocksize, block)
            else:
                n = min(length // self.blocksize, self.scratchblocks) * self.blocksize
                self.readblocks(self.scratch, n // self.blocksize, block)
                self.execlib.CopyMem(self.scratch, addr, n)
            (addr, length, offset) = (addr + n, length - n, offset + n)
        return
    def write(self, addr, length, offset):
        self._bytes(length, offset)
        while length:
            (block, skip) = divmod(offset, self.blocksize)
            if skip or length < self.blocksize:
                n = min(self.blocksize - skip, length)
                self.readblocks(self.scratch, 1, block)
                self.execlib.CopyMem(addr, self.scratch + skip, n)
                self.writeblocks(self.scratch, 1, block)
            elif self.reaches(addr, (length // self.blocksize) * self.blocksize):
                n = (length // self.blocksize) * self.blocksize
                self.writeblocks(addr, n // self.blocksize, block)
            else:
                n = min(length // self.blocksize, self.scratchblocks) * self.blocksize
                self.execlib.CopyMem(addr, self.scratch, n)
                self.writeblocks(self.scratch, n // self.blocksize, block)
            (addr, length, offset) = (addr + n, length - n, offset + n)
        return
