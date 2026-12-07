import sys
import struct
from .executils import ExecUtils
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
        self.executil = ExecUtils(debugger=amiga, execlib=kwargs["execlib"])
        romaddr = 0xf80000
        romhdr = amiga.peek32(romaddr)
        romver = amiga.peek16(romaddr+12)
        romrev = amiga.peek16(romaddr+14)
        print(f"addr: {hex(romaddr)}, romhdr: {hex(romhdr)}, version: {romver}.{romrev}", file=sys.stderr)
        if (not romhdr in self.romsig) or (self.romsig[romhdr] == 256*1024):
            romaddr = 0xfc0000
            romhdr = amiga.peek32(romaddr)
            romver = amiga.peek16(romaddr+12)
            romrev = amiga.peek16(romaddr+14)
            print(f"addr: {hex(romaddr)}, romhdr: {hex(romhdr)}, version: {romver}.{romrev}", file=sys.stderr)
        romsize = self.romsig[romhdr]
        print(f"size: {hex(romsize)}", file=sys.stderr)
        if (romaddr + romsize) > 0x1000000:
            raise ValueError("ROM continues past 24bit address space?!")
        self.ver = romver
        self.rev = romrev
        self.addr = romaddr
        self.size = romsize
        if "extrom" in kwargs:
            self.extrom = kwargs["extrom"]
            print(f"extended rom forced to {self.extrom}", file=sys.stderr)
        else:
            self.extrom = self.detectextrom()
        #Capitoline and the emulators lay a 1MB image out extended first, base kickstart second.
        self.ranges = [(self.EXTROMADDR, self.EXTROMSIZE)] if self.extrom else []
        self.ranges.append((self.addr, self.size))
        self.total = sum(size for (addr, size) in self.ranges)
        print(f"ranges: {[(hex(a), hex(s)) for (a, s) in self.ranges]}, total: {hex(self.total)}", file=sys.stderr)
        return
    def detectextrom(self):
        #A ROM image merely visible in a window is not an extended ROM -- on a machine with an
        #A500Flash board, $E00000 is a flash bank and carries whatever was last flashed there.
        #Only exec having taken resident modules from that range shows the system truly uses it.
        header = self.amiga.peek32(self.EXTROMADDR)
        found = sum(1 for (slot, romtag) in self.executil.romtags(self.executil.resmodules()) if self.EXTROMADDR <= romtag < self.EXTROMADDR + self.EXTROMSIZE)
        print(f"extended rom probe at {hex(self.EXTROMADDR)}: header {hex(header)}, residents in range: {found}", file=sys.stderr)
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
RTC_MATCHWORD = b"\x4a\xfc"
BASEROMADDR = 0xf80000
#Every Amiga ROM image ends with the words $0019 to $001F, the autovector numbers of interrupt levels 1 to 7, which no other byte order of the file keeps.
AUTOVECTORS = bytes.fromhex("0019001a001b001c001d001e001f")
def swab(data):
    out = bytearray(len(data))
    (out[0::2], out[1::2]) = (data[1::2], data[0::2])
    return bytes(out)
def wordswap(data):
    out = bytearray(len(data))
    (out[0::4], out[1::4], out[2::4], out[3::4]) = (data[2::4], data[3::4], data[0::4], data[1::4])
    return bytes(out)
#The orders a ROM file comes in, and what puts each back; both swaps are their own inverse.
BYTEORDERS = (("in the Amiga's byte order", None), ("byte-swapped (swabbed), as a 16-bit EPROM programmer takes it", swab), ("word-swapped, the two words of every longword exchanged", wordswap))
def residents(image, base):
    #Every RomTag in an image placed at base: RTC_MATCHWORD and an rt_MatchTag naming its own address.
    (found, at) = ([], image.find(RTC_MATCHWORD))
    while 0 <= at < len(image) - 26:
        if not at % 2 and struct.unpack(">I", image[at + 2:at + 6])[0] == base + at:
            found.append(base + at)
        at = image.find(RTC_MATCHWORD, at + 1)
    return found
def romname(rom):
    (sig, ver, rev) = struct.unpack(">I8xHH", rom[:16])
    return f"version {ver}.{rev}" if sig in RomUtils.romsig else f"not a kickstart, header {sig:08x}"
#How a file in Cloanto's encrypted format starts, the ROM after it XORed with a rom.key file's bytes; UAE knows the format by the same eleven.
KEYEDROM = b"AMIROMTYPE1"
def refusekeyed(data):
    if data.startswith(KEYEDROM):
        raise ValueError("Cloanto encrypted ROM: AMIROMTYPE1 file only an emulator reads, with its rom.key, deliberate to prevent rom burning (Cloanto FAQ).")
def readrom(data):
    #Answers the file in the Amiga's byte order, a 1 MB one extended ROM first as emulators and Capitoline lay it out, and a sentence on what was found and done.
    refusekeyed(data)
    roms = lambda image: [image[:RomUtils.EXTROMSIZE], image[RomUtils.EXTROMSIZE:]] if len(image) == 2 * RomUtils.EXTROMSIZE else [image]
    #swab takes whole words and wordswap whole longwords, and every ROM is a whole number of longwords, so no other size is a ROM in any order.
    if len(data) % 4:
        raise ValueError(f"{len(data)} bytes is an odd size for a ROM image, which is always a whole number of longwords: this file is no ROM in any byte order.")
    for (order, undo) in BYTEORDERS:
        image = undo(data) if undo else data
        if all(part[:2] in (b"\x11\x11", b"\x11\x14") and part.endswith(AUTOVECTORS) for part in roms(image)):
            break
    else:
        return (data, f"not recognised as a ROM image in any byte order, as it starts {data[:4].hex()} and does not end with the words $0019 to $001F: taken as it is")
    done = "put back in the Amiga's byte order" if undo else "used as it is"
    if len(image) != 2 * RomUtils.EXTROMSIZE:
        return (image, f"a {len(image) // 1024}K ROM, {romname(image)}, {order}: {done}")
    (first, second) = roms(image)
    #Which ROM is which, by the address its RomTags were linked for.
    if residents(first, RomUtils.EXTROMADDR) or residents(second, BASEROMADDR):
        return (image, f"a 1 MB ROM in the emulators' layout, the extended ROM for $E00000 ({romname(first)}) first and the kickstart ROM for $F80000 ({romname(second)}) second, {order}: {done}")
    if residents(first, BASEROMADDR) or residents(second, RomUtils.EXTROMADDR):
        return (second + first, f"a 1 MB ROM with the kickstart ROM for $F80000 ({romname(first)}) first and the extended ROM for $E00000 ({romname(second)}) second, the reverse of the emulators' layout, {order}: {done}, and the two exchanged into that layout")
    return (image, f"a 1 MB ROM whose RomTags name neither $E00000 nor $F80000 ({romname(first)}, then {romname(second)}), {order}: {done}, and taken as the emulators lay it out, extended ROM first")
