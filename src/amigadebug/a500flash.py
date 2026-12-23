import sys
import struct
import time
from .romutils import RomUtils
#One boot-block family at every size: uniform 32 KWord sectors plus a 16K/4K/4K/8K group at one end.
#7 uniform sectors is 4 Mbit, 15 is 8 Mbit, 31 is 16 Mbit.
def topboot(uniform):
    return [0x8000] * uniform + [0x4000, 0x1000, 0x1000, 0x2000]
def bottomboot(uniform):
    return [0x2000, 0x1000, 0x1000, 0x4000] + [0x8000] * uniform
class A500Flash(object):
    #Mode I: real kickstart ROM at $F80000, flash bank0 at $E00000, bank1 at $F00000.
    #Mode II maps the die over the kickstart and leaves $F00000 unmapped, so Mode I addresses go nowhere.
    ROMWINDOW = 0xf80000
    #Flash bank1 in Mode I, unmapped in Mode II.
    #The kickstart window cannot tell the modes apart: Mode II write protects it, so autoselect reads as array data.
    MODEWINDOW = 0xf00000
    BANKS_MODEI = ((0xe00000, 0x00000), (0xf00000, 0x40000))
    BANKS_MODEII = ((0xf80000, 0x00000), (0xe00000, 0x40000))
    BANKS = BANKS_MODEI
    BANKWORDS = 0x40000
    #Floor for the derived block size: what the fixed default used to be, so a full machine is never worse off.
    MINBLOCK = 0x8000
    UNLOCK1 = 0x555
    UNLOCK2 = 0x2aa
    CMD_UNLOCK1 = 0xaaaa
    CMD_UNLOCK2 = 0x5555
    CMD_RESET = 0xf0f0
    CMD_ERASE = 0x8080
    CMD_ERASECHIP = 0x1010
    CMD_ERASESECTOR = 0x3030
    DQ7 = 0x80
    DQ5 = 0x20
    #DQ6 toggles on every read while an embedded operation runs, so it can never be compared.
    STATUSMASK = DQ7 | DQ5
    SECTORERASETIMEOUT = 30.0 #datasheet: 1s typ, 8s max
    CHIPERASETIMEOUT = 120.0 #datasheet: 19s typ under worst-case conditions
    PROGERRORS = {1: "DQ5 timeout", 2: "poll timeout", 3: "readback mismatch"}
    #(manufacturer<<16)|device, as the vendor tool combines them.
    #Codes and maps come from each part's datasheet: guessing an orientation mirrors the map and erases the wrong end.
    #SST numbers them the other way round to AMD and Macronix, 1601C being the bottom boot part.
    devices = {
        0x00c222d6: ("MX29F800CT", topboot(15)),
        0x000122d6: ("Am29F800BT", topboot(15)),
        0x00012258: ("Am29F800BB", bottomboot(15)),
        0x00bf234e: ("SST39VF1602C", topboot(31)),
        0x00bf234f: ("SST39VF1601C", bottomboot(31))
    }
    #A mask ROM ignores autoselect and returns array data, i.e. the kickstart header's first word.
    MASKROMWORDS = (RomUtils.ROMSIG256K >> 16, RomUtils.ROMSIG512K >> 16)
    def __init__(self, **kwargs):
        if (not "debugger" in kwargs) or (not "snippets" in kwargs) or (not "execlib" in kwargs):
            raise ValueError()
        self.amiga = kwargs["debugger"]
        self.snippets = kwargs["snippets"]
        self.execlib = kwargs["execlib"]
        self.debug = kwargs["debug"] if "debug" in kwargs else False
        self.allowmode2 = kwargs["allowmode2"] if "allowmode2" in kwargs else False
        #MEMF_CHIP puts the buffer where every access contends with DMA, which is what the vendor tool's eatfastmem trick achieves.
        self.memflags = kwargs["memflags"] if "memflags" in kwargs else 0
        self.mode = None
        self.flashid = self.snippets.getaddrasm("flashid.o")
        self.flashprog = self.snippets.getaddrasm("flashprog.o")
        self.flasherase = self.snippets.getaddrasm("flasherase.o")
        self.id = None
        self.name = None
        self.sectormap = None
        return
    def window(self, bank):
        return self.BANKS[bank][0]
    def _bankfor(self, chipoffset):
        for (window, base) in self.BANKS:
            if base <= chipoffset < (base + self.BANKWORDS):
                return (window, base)
        raise ValueError(f"Chip offset {hex(chipoffset)} is outside both windows.")
    def cpuaddr(self, chipoffset):
        (window, base) = self._bankfor(chipoffset)
        return window + (chipoffset - base) * 2
    def identify(self, window):
        value = self.amiga.callargs(addr=self.flashid, a0=window, result="d0")
        return (value >> 16, value & 0xFFFF)
    def probe(self, window):
        (mfr, dev) = self.identify(window)
        if self.debug:
            print(f"probe {hex(window)}: mfr {mfr:04x} dev {dev:04x}", file=sys.stderr)
        if mfr in self.MASKROMWORDS:
            return None
        return (mfr << 16) | dev
    def detect(self):
        #Only a real device answers autoselect with a known code: an unmapped window returns whatever was last prefetched.
        if self.probe(self.MODEWINDOW) in self.devices:
            self.mode = 1
            self.BANKS = self.BANKS_MODEI
        else:
            self.mode = 2
            self.BANKS = self.BANKS_MODEII
            #An erase or program stops the whole chip returning array data, so the CPU has to be fetching from elsewhere entirely: a soft-kicked machine running its kickstart from RAM.
            if not self.allowmode2:
                raise ValueError("The board is in Mode II, where bank0 is write protected and flashing it is impossible. Hold reset for 2.5 seconds to switch to Mode I, or pass --allow-mode2 to work on bank1 from a soft-kicked machine.")
        ids = []
        for bank in range(len(self.BANKS)):
            #Mode II's bank0 window is write protected, so it can be neither identified nor written.
            if self.mode == 2 and bank == 0:
                continue
            window = self.window(bank)
            flashid = self.probe(window)
            if flashid is None:
                raise ValueError(f"No flash at {hex(window)}: it reads as a mask ROM.")
            ids.append(flashid)
        if len(ids) > 1 and ids[0] != ids[1]:
            raise ValueError(f"Windows disagree on device: {ids[0]:08x} vs {ids[1]:08x}.")
        self.id = ids[0]
        if not self.id in self.devices:
            raise ValueError(f"Unsupported flash device {self.id:08x}. Add its code and sector map after checking the datasheet.")
        (self.name, self.sectormap) = self.devices[self.id]
        return self.id
    def addressablewords(self):
        return self.BANKWORDS * len(self.BANKS)
    def _checkaddressable(self):
        #Only one window layout is implemented, so a device of another size would be written through addresses reaching some other part of it.
        if sum(self.sectormap) != self.addressablewords():
            raise ValueError(f"{self.name} holds {sum(self.sectormap)*2//1024} KB, but the only window layout implemented reaches {self.addressablewords()*2//1024} KB. Identification works; erase and program do not, as this board's windows are unknown.")
        return
    def _checkwritable(self, chipoffset):
        self._checkaddressable()
        if self.mode == 2 and chipoffset < self.BANKWORDS:
            raise ValueError("Bank0 is the kickstart window in Mode II and the board write protects it: commands sent there are swallowed. Switch to Mode I to write bank0.")
        return
    def sectors(self, bank=None):
        allsectors = []
        offset = 0
        for size in self.sectormap:
            allsectors.append((offset, size))
            offset += size
        if bank is None:
            return allsectors
        base = bank * self.BANKWORDS
        selected = [(o, s) for (o, s) in allsectors if base <= o < (base + self.BANKWORDS)]
        if sum(s for (o, s) in selected) != self.BANKWORDS:
            raise ValueError(f"Bank {bank} does not fall on sector boundaries for {self.name}.")
        return selected
    def bankdata(self, data):
        banksize = self.BANKWORDS * 2
        if len(data) == banksize:
            return data
        if (len(data) * 2) == banksize:
            return data + data #a 256K kickstart appears mirrored across the 512K window
        raise ValueError(f"Image is {len(data)} bytes; a bank takes {banksize//1024} KB or {banksize//2048} KB.")
    def headernote(self, data):
        header = struct.unpack(">I", data[:4])[0]
        if not header in RomUtils.romsig:
            return f"header {header:08x} is not a kickstart signature"
        declared = RomUtils.romsig[header]
        if declared != len(data):
            return f"header {header:08x} declares {declared//1024} KB but the image is {len(data)//1024} KB"
        return None
    def reset(self, window):
        self.amiga.poke16(window, self.CMD_RESET)
        return
    def _status(self, cpuaddr):
        value = previous = self.amiga.peek16(cpuaddr) & self.STATUSMASK
        for i in range(4):
            value = self.amiga.peek16(cpuaddr) & self.STATUSMASK
            if value == previous:
                return value
            previous = value
        raise IOError(f"Status at {hex(cpuaddr)} will not settle.")
    def _pollerase(self, window, cpuaddr, timeout):
        deadline = time.monotonic() + timeout
        while True:
            status = self._status(cpuaddr)
            if status & self.DQ7:
                return
            if status & self.DQ5:
                if self._status(cpuaddr) & self.DQ7: #DQ7 can change together with DQ5
                    return
                self.reset(window)
                raise IOError(f"Erase at {hex(cpuaddr)} failed: DQ5 timeout.")
            if time.monotonic() > deadline:
                self.reset(window)
                raise IOError(f"Erase at {hex(cpuaddr)} did not finish within {timeout}s.")
    def erasesector(self, chipoffset, delay=0):
        self._checkwritable(chipoffset)
        (window, base) = self._bankfor(chipoffset)
        cpuaddr = self.cpuaddr(chipoffset)
        #The six command cycles run from a snippet: as host poke16 traffic they land milliseconds apart.
        #On a 68030 accelerator that made every sector above a window's low 128K silently refuse to erase.
        #Polling stays host side, since reads were never the problem.
        self.amiga.callargs(addr=self.flasherase, a0=window, a1=cpuaddr, d2=delay, d3=self.CMD_ERASESECTOR)
        self._pollerase(window, cpuaddr, self.SECTORERASETIMEOUT)
        return
    def erasebank(self, bank, delay=0):
        for (offset, size) in self.sectors(bank):
            start = time.monotonic()
            self.erasesector(offset, delay=delay)
            print(f"erased chip words {offset:05x}-{offset+size-1:05x} ({size*2//1024} KB) in {time.monotonic()-start:.1f}s", file=sys.stderr)
        return
    def erasechip(self, delay=0):
        #The board's write protect stops the CPU reaching bank0, not the chip's own device-wide erase, which in Mode II would wipe an unrewritable kickstart.
        self._checkaddressable()
        if self.mode == 2:
            raise ValueError("Chip erase wipes bank0 too, and bank0 cannot be reprogrammed in Mode II. Erase bank1 by sector, or switch to Mode I.")
        window = self.window(0)
        #Chip erase carries word $555 in the last cycle where sector erase carries the sector.
        self.amiga.callargs(addr=self.flasherase, a0=window, a1=window + self.UNLOCK1 * 2, d2=delay, d3=self.CMD_ERASECHIP)
        self._pollerase(window, window, self.CHIPERASETIMEOUT)
        return
    def blockfor(self, size):
        #One block programs 512 KB in 25s against 50s in sixteen, so buffer the whole image unless there is nowhere to put it.
        #Half the largest free block leaves as much room as it takes, and the floor keeps the old fixed default.
        largest = self.execlib.AvailMem(self.memflags | self.execlib.MEMF_LARGEST)
        return max(self.MINBLOCK, min(size, (largest // 2) & ~0xfff))
    def program(self, chipoffset, data, delay=0, blocksize=None):
        if len(data) % 2:
            raise ValueError("Image length must be a whole number of words.")
        self._checkwritable(chipoffset)
        (window, base) = self._bankfor(chipoffset)
        words = len(data) // 2
        if (chipoffset + words) > (base + self.BANKWORDS):
            raise ValueError("Range crosses a window boundary; the two windows are not contiguous in CPU space.")
        if blocksize is None:
            blocksize = self.blockfor(len(data))
            print(f"block size {blocksize:#x} from AvailMem", file=sys.stderr)
        if blocksize < 2 or blocksize % 2:
            raise ValueError(f"Block size {blocksize:#x} must be a whole number of words: a short block programs nothing and never advances.")
        buffer = self.execlib.AllocMem(blocksize, self.memflags)
        try:
            start = time.monotonic()
            done = 0
            while done < words:
                block = data[done * 2:done * 2 + blocksize]
                self.snippets.verifiedwritemem(buffer, block)
                status = self.amiga.callargs(addr=self.flashprog, a0=buffer, a1=self.cpuaddr(chipoffset + done), d0=len(block) // 2, d1=window, d2=delay, result="d0")
                if status:
                    failed = self.amiga.getreg("d1")
                    raise IOError(f"Programming failed at {hex(failed)}: {self.PROGERRORS.get(status, status)}.")
                done += len(block) // 2
                print(f"programmed {done*2//1024}/{words*2//1024} KB in {time.monotonic()-start:.1f}s", file=sys.stderr)
        finally:
            self.execlib.FreeMem(buffer, blocksize)
        return
    def crc(self, chipoffset, words):
        (window, base) = self._bankfor(chipoffset)
        if (chipoffset + words) > (base + self.BANKWORDS):
            raise ValueError("Range crosses a window boundary; the two windows are not contiguous in CPU space.")
        return self.snippets.amigakeysum(self.cpuaddr(chipoffset), words * 2)
    def bankcrc(self, bank):
        return self.crc(bank * self.BANKWORDS, self.BANKWORDS)
    def readback(self, chipoffset, words):
        (window, base) = self._bankfor(chipoffset)
        if (chipoffset + words) > (base + self.BANKWORDS):
            raise ValueError("Range crosses a window boundary; the two windows are not contiguous in CPU space.")
        return self.amiga.readmem(self.cpuaddr(chipoffset), words * 2)
