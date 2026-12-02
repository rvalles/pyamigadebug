class BlockDevice(object):
    #Byte offsets and lengths, as scsi.device's CMD_READ and CMD_WRITE take them, over a device that moves only whole blocks: a subclass sets blocksize and blocks and provides readblocks() and writeblocks().
    blocksize = 512
    blocks = 0
    def readblocks(self, block, count):
        raise NotImplementedError()
    def writeblocks(self, block, data):
        raise NotImplementedError()
    def _span(self, offset, length):
        if offset < 0 or length < 0 or offset + length > self.blocks * self.blocksize:
            raise ValueError(f"{length} bytes at {offset:#x} reach past the device's {self.blocks * self.blocksize:#x}")
        first = offset // self.blocksize
        return (first, (offset + length + self.blocksize - 1) // self.blocksize - first)
    def read(self, offset, length):
        if not length:
            return b""
        (first, count) = self._span(offset, length)
        skip = offset - first * self.blocksize
        return self.readblocks(first, count)[skip:skip + length]
    def write(self, offset, data):
        if not data:
            return
        (first, count) = self._span(offset, len(data))
        skip = offset - first * self.blocksize
        tail = count * self.blocksize - skip - len(data)
        #Only the partial blocks at either end are read back, each once even when they are the same block.
        head = self.readblocks(first, 1) if skip else b""
        last = self.readblocks(first + count - 1, 1) if tail and (count > 1 or not skip) else head
        self.writeblocks(first, head[:skip] + bytes(data) + last[self.blocksize - tail:] if tail else head[:skip] + bytes(data))
        return
