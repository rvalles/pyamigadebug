from .library import Library
class ExpansionLibrary(Library):
    LVOMakeDosNode = -144
    LVOAddDosNode = -150
    #Start the handler at once rather than at the first reference, which is what a MountList's Mount = 1 asks for.
    ADNF_STARTPROC = 1
    def __init__(self, debugger, base, execlib):
        if not base:
            raise ValueError()
        self.base = base
        self.amiga = debugger
        self.execlib = execlib
        fullversion = self.amiga.peek32(self.base + self.lib_Version)
        self.version = fullversion >> 16
        self.revision = fullversion & 0xFF
        return
    def libcall(self, **kwargs):
        kwargs["base"] = self.base
        return self.amiga.libcall(**kwargs)
    #Both are in expansion.library from V33, so 1.3 mounts through the same two calls as 2.x. The packet is the dos and exec names as C strings, the unit, the OpenDevice flags, then the DosEnvec from its TableSize on.
    def MakeDosNode(self, parmpacket):
        return self.libcall(lvo=self.LVOMakeDosNode, a0=parmpacket, result="d0")
    #Links the node at the head of the device list under Forbid, and a node naming no handler, seglist or task gets rn_FileHandlerSegment, the ROM's file system. bootpri matters only before dos is up.
    def AddDosNode(self, bootpri, flags, devicenode):
        return self.libcall(lvo=self.LVOAddDosNode, d0=bootpri & 0xFFFFFFFF, d1=flags, a0=devicenode, result="d0")
