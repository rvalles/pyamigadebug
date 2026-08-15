from .execlibrary import ExecLibrary
class RomUtils(object):
    ROMSIG512K = 0x11144ef9
    ROMSIG256K = 0x11114ef9
    romsig = {
        0x11114ef9: 256*1024,
        0x11144ef9: 512*1024
    }
    #A 1MB ROM is not contiguous: the base kickstart sits at $F80000, the extended ROM at $E00000.
    EXTROMADDR = 0xe00000
    EXTROMSIZE = 512*1024
    def __init__(self, **kwargs):
        amiga = kwargs["debugger"]
        self.amiga = amiga
        romaddr = 0xf80000
        romhdr = amiga.peek32(romaddr)
        romver = amiga.peek16(romaddr+12)
        romrev = amiga.peek16(romaddr+14)
        print(f"addr: {hex(romaddr)}, romhdr: {hex(romhdr)}, version: {romver}.{romrev}")
        if (not romhdr in self.romsig) or (self.romsig[romhdr] == 256*1024):
            romaddr = 0xfc0000
            romhdr = amiga.peek32(romaddr)
            romver = amiga.peek16(romaddr+12)
            romrev = amiga.peek16(romaddr+14)
            print(f"addr: {hex(romaddr)}, romhdr: {hex(romhdr)}, version: {romver}.{romrev}")
        romsize = self.romsig[romhdr]
        print(f"size: {hex(romsize)}")
        if (romaddr + romsize) > 0x1000000:
            raise ValueError("ROM continues past 24bit address space?!")
        self.ver = romver
        self.rev = romrev
        self.addr = romaddr
        self.size = romsize
        if "extrom" in kwargs:
            self.extrom = kwargs["extrom"]
            print(f"extended rom forced to {self.extrom}")
        else:
            self.extrom = self.detectextrom()
        #Capitoline and the emulators lay a 1MB image out extended first, base kickstart second.
        self.ranges = [(self.EXTROMADDR, self.EXTROMSIZE)] if self.extrom else []
        self.ranges.append((self.addr, self.size))
        self.total = sum(size for (addr, size) in self.ranges)
        print(f"ranges: {[(hex(a), hex(s)) for (a, s) in self.ranges]}, total: {hex(self.total)}")
        return
    def detectextrom(self):
        #A ROM image merely visible in a window is not an extended ROM -- on a machine with an
        #A500Flash board, $E00000 is a flash bank and carries whatever was last flashed there.
        #Only exec having taken resident modules from that range shows the system truly uses it.
        header = self.amiga.peek32(self.EXTROMADDR)
        execbase = self.amiga.peek32(0x4)
        resmodules = self.amiga.peek32(execbase + ExecLibrary.ResModules)
        found = 0
        while resmodules:
            curmod = self.amiga.peek32(resmodules)
            if not curmod:
                break
            if curmod & 0x80000000: #entry points at a continuation array rather than a resident
                resmodules = curmod & 0x7fffffff
                continue
            if self.EXTROMADDR <= curmod < (self.EXTROMADDR + self.EXTROMSIZE):
                found += 1
            resmodules += 4
        print(f"extended rom probe at {hex(self.EXTROMADDR)}: header {hex(header)}, residents in range: {found}")
        return found > 0
    def getaddr(self):
        return self.addr
    def getsize(self):
        return self.total
    def getranges(self):
        return self.ranges
    def hasextrom(self):
        return self.extrom
    def getversion(self):
        return self.ver
    def getrevision(self):
        return self.rev
