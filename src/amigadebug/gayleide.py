import struct
from collections import namedtuple
from .blockdevice import BlockDevice
ATAResult = namedtuple("ATAResult", "step status error sector cylinder device count moved")
class ATAError(IOError):
    pass
def atastring(words, first, last):
    return b"".join(struct.pack(">H", word) for word in words[first:last + 1]).decode("latin-1").strip()
class GayleIDE(object):
    #The A600 and A1200's Gayle, and the TF534's copy of it: the task file at $DA0000 with its registers 4 bytes apart, device control at $DA3018.
    TASKFILE = 0xda0000
    DEVCTL = 0xda3018
    #The data port hands over ATA's words with their bytes exchanged: sectors arrive as stored and IDENTIFY's words need swapping back. Measured on the TF534; fs-uae's Gayle does the same.
    WORDS = "<"
    (NODATA, PIOIN, PIOOUT, RESET, SELECT) = range(5)
    ERROR_ABRT = 0x04
    #In ticks of about 10ms (the beam reaching line 0 or 256): ATA allows a command 30s and a reset 31s.
    TICKS = 3000
    RESETTICKS = 3100
    STEPS = {1: "busy before the device could be selected", 2: "busy after selecting the device", 3: "no data request or no completion", 4: "the device reported an error", 5: "busy after the last sector written"}
    #The cylinder registers after a reset, or after an ATAPI device refuses IDENTIFY DEVICE.
    SIGNATURES = {0x0000: "ata", 0xeb14: "atapi"}
    def __init__(self, **kwargs):
        if not "debugger" in kwargs or not "snippets" in kwargs:
            raise ValueError()
        self.amiga = kwargs["debugger"]
        self.snippets = kwargs["snippets"]
        self.taskfile = kwargs.get("taskfile", self.TASKFILE)
        self.devctl = kwargs.get("devctl", self.DEVCTL)
        self.buffersize = kwargs.get("buffersize", 0x8000)
        self.code = self.snippets.getaddrasm("ataio.o")
        return
    def getbuffer(self, name="ataio"):
        return self.snippets.getbuffer(name, self.buffersize)
    def command(self, device, command, protocol, count=0, lba=0, features=0, lba48=False, sectors=0, buffer=0, ticks=None):
        #lba is the sector, cylinder low and cylinder high registers from the low byte up, then for a 48-bit command their HOB bytes; device carries the rest of a 28-bit address.
        step = self.amiga.callargs(addr=self.code, a0=self.taskfile, a1=buffer, a2=self.devctl, d0=command | protocol << 8 | (0x10000 if lba48 else 0), d1=device, d2=lba & 0xffffffff, d3=(count & 0xffff) | (lba >> 32 & 0xffff) << 16, d4=features & 0xffff, d5=sectors, d6=ticks or self.TICKS, result="d0")
        (errorstatus, regs, count, moved) = (self.amiga.getreg(reg) for reg in ("d1", "d2", "d3", "d5"))
        return ATAResult(step, errorstatus & 0xff, errorstatus >> 8 & 0xff, regs & 0xff, regs >> 8 & 0xffff, regs >> 24 & 0xff, count & 0xff, moved)
    def check(self, result, what):
        if result.step:
            raise ATAError(f"{what}: {self.STEPS[result.step]} (status {result.status:#04x}, error {result.error:#04x})")
        return result
    def reset(self):
        #SRST reaches both devices; each one's signature is read with it selected and holds only until its next command.
        return [self.check(self.command(0xa0, 0, self.RESET, ticks=self.RESETTICKS), "software reset"), self.command(0xb0, 0, self.SELECT)]
    def identify(self, unit, command=0xec):
        result = self.command(0xa0 | unit << 4, command, self.PIOIN, sectors=1, buffer=self.getbuffer())
        if result.step:
            return (result, None)
        return (result, list(struct.unpack(f"{self.WORDS}256H", self.snippets.verifiedreadmem(self.getbuffer(), 512))))
    def probe(self, unit):
        #An ATAPI device refuses IDENTIFY DEVICE, leaving its signature, and answers IDENTIFY PACKET DEVICE instead.
        (result, words) = self.identify(unit)
        if words:
            return ("ata", words)
        if result.step == 4 and self.SIGNATURES.get(result.cylinder) == "atapi":
            return ("atapi", self.identify(unit, 0xa1)[1])
        return (None, None)
    def device(self, unit):
        (kind, words) = self.probe(unit)
        if kind == "atapi":
            raise ATAError(f"unit {unit} is an ATAPI device{' (' + atastring(words, 27, 46) + ')' if words else ''}, which is not supported")
        if kind != "ata":
            raise ATAError(f"no ATA device answers as unit {unit}")
        return ATADevice(self, unit, words)
class ATADevice(BlockDevice):
    def __init__(self, ide, unit, words):
        self.ide = ide
        self.unit = unit
        self.words = words
        self.model = atastring(words, 27, 46)
        self.serial = atastring(words, 10, 19)
        self.firmware = atastring(words, 23, 26)
        self.lba = bool(words[49] & 0x200)
        #Words 83 and 86 count only when bits 15-14 of words 83 and 87 read 01; before ATA-3 they were reserved.
        supported = words[83] if words[83] & 0xc000 == 0x4000 else 0
        enabled = words[86] if words[87] & 0xc000 == 0x4000 else 0
        self.lba48 = bool(supported & enabled & 0x400)
        #The translation in effect is what CHS addresses mean, and INITIALIZE DEVICE PARAMETERS may have changed it since power-on.
        self.geometry = (words[54], words[55], words[56]) if words[53] & 1 else (words[1], words[3], words[6])
        self.chsblocks = self.geometry[0] * self.geometry[1] * self.geometry[2]
        #A device past 2^28 blocks reports $0FFFFFFF here, so LBA28 stops one short of 2^28.
        self.lba28blocks = words[60] | words[61] << 16
        self.lba48blocks = words[100] | words[101] << 16 | words[102] << 32 | words[103] << 48
        self.blocks = self.lba48blocks if self.lba48 else self.lba28blocks if self.lba else self.chsblocks
        self.flushcommand = 0xea if self.lba48 and supported & 0x2000 else 0xe7 if supported & 0x1000 else None
        #None picks per request: LBA28 where it reaches, LBA48 past it, CHS on a device without LBA; "chs", "lba28" or "lba48" forces one.
        self.addressing = None
        #PIO carries no CRC, so a corrupted word or a wrong address still ends in a clean status: each chunk written is read back into a second buffer and its CRC, taken on the Amiga, compared with the data's.
        self.verify = True
        return
    def _addressing(self, block, count):
        last = block + count - 1
        mode = self.addressing or ("lba28" if self.lba and last < self.lba28blocks else "lba48" if self.lba48 else "chs" if not self.lba else None)
        if last < self.blocks and (mode == "chs" and last < self.chsblocks or mode == "lba28" and self.lba and last < self.lba28blocks or mode == "lba48" and self.lba48):
            return mode
        raise ATAError(f"unit {self.unit}: blocks {block} to {last} cannot be reached by {mode or 'any addressing it has'}")
    def _io(self, block, count, write, buffer):
        mode = self._addressing(block, count)
        if mode == "chs":
            (cylinders, heads, sectors) = self.geometry
            (cylinder, track) = divmod(block, heads * sectors)
            (head, sector) = divmod(track, sectors)
            (device, lba) = (0xa0 | self.unit << 4 | head, sector + 1 | cylinder << 8)
        elif mode == "lba28":
            (device, lba) = (0xe0 | self.unit << 4 | block >> 24, block & 0xffffff)
        else:
            (device, lba) = (0xe0 | self.unit << 4, block)
        lba48 = mode == "lba48"
        command = (0x34 if lba48 else 0x30) if write else (0x24 if lba48 else 0x20)
        result = self.ide.command(device, command, GayleIDE.PIOOUT if write else GayleIDE.PIOIN, count=count, lba=lba, lba48=lba48, sectors=count, buffer=buffer)
        self.ide.check(result, f"unit {self.unit}: {'writing' if write else 'reading'} {count} blocks at {block} by {mode}")
        return
    def _chunk(self, count):
        return min(count, self.ide.buffersize // self.blocksize, 256)
    def readblocks(self, block, count):
        data = []
        while count:
            n = self._chunk(count)
            self._io(block, n, False, self.ide.getbuffer())
            data.append(self.ide.snippets.verifiedreadmem(self.ide.getbuffer(), n * self.blocksize))
            (block, count) = (block + n, count - n)
        return b"".join(data)
    def writeblocks(self, block, data):
        if len(data) % self.blocksize:
            raise ValueError(f"{len(data)} bytes are not whole blocks of {self.blocksize}")
        step = self._chunk(len(data) // self.blocksize) * self.blocksize
        snippets = self.ide.snippets
        for at in range(0, len(data), step):
            (piece, first) = (data[at:at + step], block + at // self.blocksize)
            snippets.verifiedwritemem(self.ide.getbuffer(), piece)
            self._io(first, len(piece) // self.blocksize, True, self.ide.getbuffer())
            if self.verify:
                self._io(first, len(piece) // self.blocksize, False, self.ide.getbuffer("ataio-verify"))
                (got, sent) = (snippets.amigakeysum(self.ide.getbuffer("ataio-verify"), len(piece)), snippets.keysum(piece))
                if got != sent:
                    raise ATAError(f"unit {self.unit}: {len(piece) // self.blocksize} blocks written at {first} read back different (CRC {got:#010x}, sent {sent:#010x})")
        self.flush()
        return
    def flush(self):
        if self.flushcommand:
            self.ide.check(self.ide.command(0xa0 | self.unit << 4, self.flushcommand, GayleIDE.NODATA), f"unit {self.unit}: flushing its write cache")
        return
