from .library import Library
class ExpansionLibrary(Library):
    LVOFindConfigDev = -72
    LVOMakeDosNode = -144
    LVOAddDosNode = -150
    #Start the handler at once rather than at the first reference, which is what a MountList's Mount = 1 asks for.
    ADNF_STARTPROC = 1
    #struct ExpansionBase's Flags, and the bit a 2.0+ Install boot block sets there: the initial shell's window waits for its first output.
    eb_Flags = 34
    EBF_SILENTSTART = 0x40
    #Its MountList, the one list its include publishes, and struct BootNode's device node past its Node and flags.
    MountList = 74
    bn_DeviceNode = 16
    #struct ConfigDev, past its embedded Node. cd_Rom is an ExpansionRom by value, not a pointer, so its fields are read at these offsets directly.
    cd_Flags = 14
    cd_Rom = 16
    cd_BoardAddr = 32
    cd_BoardSize = 36
    cd_SlotAddr = 40
    cd_SlotSize = 42
    cd_Driver = 44
    cd_NextCD = 48
    #struct ExpansionRom, relative to cd_Rom. These are the DECODED values expansion.library recorded at configuration time, so the one's complement every autoconfig field but er_Type arrives in has already been undone.
    er_Type = 0
    er_Product = 1
    er_Flags = 2
    er_Manufacturer = 4
    er_SerialNumber = 6
    er_InitDiagVec = 10
    #What FindConfigDev takes to mean "any", which is how the list is walked from one end.
    ANY = -1
    def __init__(self, debugger, base, execlib):
        if not base:
            raise ValueError()
        self.base = base
        self.amiga = debugger
        self.execlib = execlib
        fullversion = self.amiga.peek32(self.base + self.lib_Version)
        self.version = fullversion >> 16
        self.revision = fullversion & 0xFFFF
        return
    def libcall(self, **kwargs):
        kwargs["base"] = self.base
        return self.amiga.libcall(**kwargs)
    def FindConfigDev(self, oldconfigdev, manufacturer, product):
        return self.libcall(lvo=self.LVOFindConfigDev, a0=oldconfigdev, d0=manufacturer, d1=product, result="d0")
    #Both are in expansion.library from V33, so 1.3 mounts through the same two calls as 2.x. The packet is the dos and exec names as C strings, the unit, the OpenDevice flags, then the DosEnvec from its TableSize on.
    def MakeDosNode(self, parmpacket):
        return self.libcall(lvo=self.LVOMakeDosNode, a0=parmpacket, result="d0")
    #Links the node at the head of the device list under Forbid, and a node naming no handler, seglist or task gets rn_FileHandlerSegment, the ROM's file system. bootpri matters only before dos is up.
    def AddDosNode(self, bootpri, flags, devicenode):
        return self.libcall(lvo=self.LVOAddDosNode, d0=bootpri & 0xFFFFFFFF, d1=flags, a0=devicenode, result="d0")
    def configdev(self, addr):
        rom = addr + self.cd_Rom
        return {"node": addr, "flags": self.amiga.peek8(addr + self.cd_Flags),
                "type": self.amiga.peek8(rom + self.er_Type),
                "product": self.amiga.peek8(rom + self.er_Product),
                "manufacturer": self.amiga.peek16(rom + self.er_Manufacturer),
                "serial": self.amiga.peek32(rom + self.er_SerialNumber),
                "base": self.amiga.peek32(addr + self.cd_BoardAddr),
                "size": self.amiga.peek32(addr + self.cd_BoardSize),
                "slot": self.amiga.peek16(addr + self.cd_SlotAddr),
                "slots": self.amiga.peek16(addr + self.cd_SlotSize)}
    def configdevs(self, limit=32):
        #FindConfigDev walked with its own answer, which is the documented enumeration and is in every kickstart from 1.3. The list head lives in ExpansionBase at an offset the includes do not publish, so walking it directly would be guesswork that happens to work.
        #Bounded because a damaged list that pointed back at itself would otherwise call for ever, and a machine with 32 boards is not one of ours.
        (boards, previous) = ([], 0)
        while len(boards) < limit and (addr := self.FindConfigDev(previous, self.ANY, self.ANY)):
            boards.append(self.configdev(addr))
            previous = addr
        return boards
