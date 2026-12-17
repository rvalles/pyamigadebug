import sys
import math
import random
import struct
import time
from .library import Library
from .resources import asmdata
from .serialrate import NTSCCLOCK, PALCLOCK
#VPOSR bit 0 is V8, set only on lines 256 and up: 56 of PAL's 312 lines against 6 of NTSC's 262.
VPOSR = 0xdff004
PALV8 = 56 / 312
NTSCV8 = 6 / 262
#A scanline is 227 colour clocks on both standards, so the horizontal rate follows the crystal.
COLOURCLOCKSPERLINE = 227
(CIABTODHI, CIABTODMID, CIABTODLOW) = (0xbfda00, 0xbfd900, 0xbfd800)
#movec cacr,d0 / ori.w #$0808,d0 / movec d0,cacr / rte: CI and CD, as 2.04's own exec clears a 68020's or 68030's caches.
CACHECLEAR = bytes.fromhex("4e7a0002004008084e7b00024e73")
class ExecLibrary(Library):
    LVOSupervisor = -30
    LVOInitCode = -72
    LVOFindResident = -96
    LVOInitResident = -102
    LVODebug = -114
    LVODisable = -120
    LVOEnable = -126
    LVOForbid = -132
    LVOPermit = -138
    LVOAllocMem = -198
    LVOAllocAbs = -204
    LVOFindTask = -294
    LVOAddMemList = -618
    LVOCopyMem = -624
    LVOFreeMem = -210
    LVOAvailMem = -216
    LVOTypeOfMem = -534
    LVOSignal = -324
    LVOAllocSignal = -330
    LVOFreeSignal = -336
    LVOAddPort = -354
    LVORemPort = -360
    LVOPutMsg = -366
    LVOGetMsg = -372
    LVOReplyMsg = -378
    LVOWaitPort = -384
    LVOFindPort = -390
    LVOOldOpenLibrary = -408
    LVOOpenResource = -498
    LVOCloseLibrary = -414
    LVOOpenDevice = -444
    LVOCloseDevice = -450
    LVODoIO = -456
    LVOWaitIO = -474
    LVOOpenLibrary = -552
    #v36+
    LVOCacheClearU = -636
    LVOCacheClearE = -642
    LVOCreateIORequest = -654
    LVODeleteIORequest = -660
    LVOCreateMsgPort = -666
    LVODeleteMsgPort = -672
    #static vars
    SoftVer = 34
    LowMemChkSum = 36
    ChkBase = 38
    ColdCapture = 42
    CoolCapture = 46
    WarmCapture = 50
    SysStkUpper = 54
    SysStkLower = 58
    MaxLocMem = 62
    DebugEntry = 66
    DebugData = 70
    AlertData = 74
    MaxExtMem = 78
    ChkSum = 82
    #interrupts
    IntVects = 84 #IntVector IntVects[16];
    #dynamic vars
    CurTask = 276
    IdleCount = 280
    DispCount = 284
    Quantum = 288
    Elapsed = 290
    SysFlags = 292
    IDNestCnt = 294
    TDNestCnt = 295
    AttnFlags = 296
    AFF_68010 = 1 << 0
    AFF_68020 = 1 << 1
    AFF_68030 = 1 << 2
    AFF_68040 = 1 << 3
    AFF_68881 = 1 << 4
    AFF_68882 = 1 << 5
    AFF_FPU40 = 1 << 6
    AFF_68060 = 1 << 7
    AttnResched = 298
    ResModules = 300
    TaskTrapCode = 304
    TaskExceptCode = 308
    TaskExitCode = 312
    TaskSigAlloc = 316
    TaskTrapAlloc = 320
    #system lists
    MemList = 322
    ResourceList = 336
    DeviceList = 350
    IntrList = 364
    LibList = 378
    PortList = 392
    TaskReady = 406
    TaskWait = 420
    #globals
    VBlankFrequency = 530
    PowerSupplyFrequency = 531
    KickMemPtr = 546
    KickTagPtr = 550
    KickCheckSum =  554
    #globals v36+
    ex_Pad0 = 558
    ex_LaunchPoint = 560
    ex_RamLibPrivate = 564
    ex_EClockFrequency = 568
    #mem flags
    MEMF_PUBLIC = 1 << 0 #won't be unmapped.
    MEMF_CHIP = 1 << 1
    MEMF_FAST = 1 << 2
    MEMF_LOCAL = 1 << 8 #v36+ won't go away on reset.
    MEMF_24BITDMA = 1 << 9
    MEMF_KICK = 1 << 10
    MEMF_CLEAR = 1 << 16
    MEMF_LARGEST = 1 << 17
    MEMF_REVERSE = 1 << 18 #v36+ from top of pool.
    MEMF_TOTAL = 1 << 19
    MEMF_NO_EXPUNGE = 1 << 31
    #task
    tc_State = 15
    tc_IDNestCnt = 16
    tc_TDNestCnt = 17
    tc_SigAlloc = 18
    tc_SigWait = 22
    tc_SPReg = 54
    tc_SPLower = 58
    tc_SPUpper = 62
    tc_MemEntry = 74
    tc_sizeof = 92
    TS_INVALID = 0
    TS_ADDED = 1
    TS_RUN = 2
    TS_READY = 3
    TS_WAIT = 4
    TS_EXCEPT = 5
    TS_REMOVED = 6
    CALLTASKNAME = b"pyamigadebug call\x00"
    CALLTASKSIZE = tc_sizeof + len(CALLTASKNAME)
    #msgport
    mp_Node = 0
    mp_Flags = 14
    mp_SigBit = 15
    mp_SigTask = 16
    mp_MsgList = 20
    mp_sizeof = 34
    #message
    mn_ReplyPort = 14
    mn_Length = 18
    #memheader, past the Node it starts with
    mh_Attributes = 14
    mh_First = 16
    mh_Lower = 20
    mh_Upper = 24
    mh_Free = 28
    #memchunk, the free list's own node: where the next free run starts, and how long this one is
    mc_Next = 0
    mc_Bytes = 4
    #signal
    PA_SIGNAL = 0
    PA_SOFTINT = 1
    PA_IGNORE = 2
    PF_ACTION = 3
    #RomTag
    RTC_MATCHWORD = 0x4AFC
    rt_MatchWord = 0
    rt_MatchTag = 2
    rt_EndSkip = 6
    rt_Flags = 10
    rt_Version = 11
    rt_Type = 12
    rt_Pri = 13
    rt_Name = 14
    rt_IdString = 18
    rt_Init = 22
    rt_sizeof = 26
    def __init__(self, debugger):
        self.amiga = debugger
        self.base = self.amiga.peek32(0x4)
        fullversion = self.amiga.peek32(self.base + self.lib_Version)
        self.version = fullversion >> 16
        self.revision = fullversion & 0xFF
        self.sessiondisabled = False
        self._loopentry = None
        #Whose context the call task displaced, so questions about the interrupted code are not answered from our own TCB.
        self.calltaskvictim = None
        return
    def libcall(self, **kwargs):
        kwargs["base"] = self.base
        return self.amiga.libcall(**kwargs)
    def AllocMem(self, size, flags):
        addr = self.libcall(lvo=self.LVOAllocMem, d0=size, d1=flags, result="d0")
        if not addr:
            print("PANIC: AllocMem failed.", file=sys.stderr)
            raise BufferError()
        return addr
    def AllocAbs(self, size, location):
        #Answers zero rather than a substitute when the address is not free, so the caller compares against what it asked for.
        addr = self.libcall(lvo=self.LVOAllocAbs, d0=size, a1=location, result="d0")
        return addr
    def AddMemList(self, size, attributes, pri, base, name):
        #Builds the MemHeader at base itself, so the usable memory starts one struct further on: a node whose mh_Lower reads $200020 was added with a base of $200000.
        self.libcall(lvo=self.LVOAddMemList, d0=size, d1=attributes, d2=pri, a0=base, a1=name)
        return
    def FreeMem(self, addr, size):
        self.libcall(lvo=self.LVOFreeMem, a1=addr, d0=size)
        return
    def AvailMem(self, flags):
        result = self.libcall(lvo=self.LVOAvailMem, d1=flags, result="d0")
        return result
    def TypeOfMem(self, address):
        return self.libcall(lvo=self.LVOTypeOfMem, a1=address, result="d0")
    def CopyMem(self, source, dest, size):
        self.libcall(lvo=self.LVOCopyMem, a0=source, a1=dest, d0=size)
        return
    def sessiondisable(self):
        #A whole GUI session runs disabled for wire reliability, so the release has to be idempotent: an atexit covers the paths that never reach a menu, and the menu paths must not enable twice.
        #exec/ables.i's DISABLE, Disable()'s own body in every ROM, as the debugger's writes: the call was 1.7s of a ROM-Wack session (#339).
        self.amiga.disableinterrupts()
        self._nest(1)
        self.sessiondisabled = True
        return
    def sessionenable(self):
        if not self.sessiondisabled:
            return
        self.sessiondisabled = False
        #ENABLE likewise: INTEN comes back only when the count drops below zero.
        if self._nest(-1) < 0:
            self.amiga.enableinterrupts()
        return
    def _nest(self, step):
        #IDNestCnt shares its word with TDNestCnt, which goes back as read: ROM-Wack writes whole words anyway.
        word = self.amiga.peek16(self.base + self.IDNestCnt)
        count = ((word >> 8) + step) & 0xFF
        self.amiga.poke16(self.base + self.IDNestCnt, count << 8 | word & 0xFF)
        return count - 0x100 if count & 0x80 else count
    def Disable(self):
        self.libcall(lvo=self.LVODisable)
        return
    def Enable(self):
        self.libcall(lvo=self.LVOEnable)
        return
    def Forbid(self):
        self.libcall(lvo=self.LVOForbid)
        return
    def Permit(self):
        self.libcall(lvo=self.LVOPermit)
        return
    def DoIO(self, ioreqaddr):
        ioerr = self.libcall(lvo=self.LVODoIO, a1=ioreqaddr, result="d0")
        return ioerr & 0xFF
    def WaitIO(self, ioreqaddr):
        ioerr = self.libcall(lvo=self.LVOWaitIO, a1=ioreqaddr, result="d0")
        return ioerr & 0xFF
    def OpenLibrary(self, name, version):
        libbase = self.libcall(lvo=self.LVOOpenLibrary, a1=name, d0=version, result="d0")
        return libbase
    def OldOpenLibrary(self, name):
        libbase = self.libcall(lvo=self.LVOOldOpenLibrary, a1=name, result="d0")
        return libbase
    def CloseLibrary(self, base):
        self.libcall(lvo=self.LVOCloseLibrary, a1=base)
        return
    def OpenResource(self, name):
        return self.libcall(lvo=self.LVOOpenResource, a1=name, result="d0")
    def CreateMsgPort(self):
        msgport = self.libcall(lvo=self.LVOCreateMsgPort, result="d0")
        return msgport
    def DeleteMsgPort(self, msgport):
        self.libcall(lvo=self.LVODeleteMsgPort, a0=msgport)
        return
    def CreateIORequest(self, ioreplyport, size):
        ioreq = self.libcall(lvo=self.LVOCreateIORequest, a0=ioreplyport, d0=size, result="d0")
        return ioreq
    def DeleteIORequest(self, ioreq):
        self.libcall(lvo=self.LVODeleteIORequest, a0=ioreq)
        return
    def OpenDevice(self, devname, unitnumber, ioreq, flags):
        err = self.libcall(lvo=self.LVOOpenDevice, a0=devname, d0=unitnumber, a1=ioreq, d1=flags, result="d0")
        return err
    def CloseDevice(self, ioreq):
        self.libcall(lvo=self.LVOCloseDevice, a1=ioreq)
        return
    def Signal(self, task, signals):
        self.libcall(lvo=self.LVOSignal, a1=task, d0=signals)
        return
    def AllocSignal(self, signalnum):
        signalnum = self.libcall(lvo=self.LVOAllocSignal, d0=signalnum, result="d0")
        return signalnum
    def FreeSignal(self, signalnum):
        self.libcall(lvo=self.LVOFreeSignal, d0=signalnum)
        return
    def FindResident(self, name):
        resident = self.libcall(lvo=self.LVOFindResident, a1=name, result="d0")
        return resident
    def InitResident(self, resident, segList):
        res = self.libcall(lvo=self.LVOInitResident, a1=resident, d1=segList, result="d0")
        return res
    def AddPort(self, port):
        self.libcall(lvo=self.LVOAddPort, a1=port)
        return
    def RemPort(self, port):
        self.libcall(lvo=self.LVORemPort, a1=port)
        return
    def FindPort(self, name):
        #A name given as bytes rides with the call itself, for a caller with no memory of its own on the Amiga yet.
        if isinstance(name, bytes):
            return self.libcall(lvo=self.LVOFindPort, carry={"a1": name}, result="d0")
        port = self.libcall(lvo=self.LVOFindPort, a1=name, result="d0")
        return port
    def PutMsg(self, port, message):
        self.libcall(lvo=self.LVOPutMsg, a0=port, a1=message)
        return
    def GetMsg(self, port):
        message = self.libcall(lvo=self.LVOGetMsg, a0=port, result="d0")
        return message
    def WaitPort(self, port):
        message = self.libcall(lvo=self.LVOWaitPort, a0=port, result="d0")
        return message
    def ClearCacheU(self):
        #A 68000 or 68010 has no cache, and asking exec anyway costs a whole call.
        if not self.amiga.peek16(self.base + self.AttnFlags) & self.AFF_68020:
            return
        if self.version >= 37:
            self.libcall(lvo=self.LVOCacheClearU)
            return
        #Below 37 there is no call, yet 1.3's own CPU test turns the instruction cache on and nothing ever clears it.
        #The bottom of the system stack, which nothing reaches at an entry.
        addr = self.amiga.peek32(self.base + self.SysStkLower)
        #The debugger's own reads and writes, never the snippet transport's, whose uploads are what call this.
        if self.amiga._readmem(addr, len(CACHECLEAR)) != CACHECLEAR:
            self.amiga._writemem(addr, CACHECLEAR)
            if self.amiga._readmem(addr, len(CACHECLEAR)) != CACHECLEAR:
                raise BufferError(f"The cache-clearing routine did not land intact at {addr:#x}; refusing to run it in supervisor mode.")
        self.libcall(lvo=self.LVOSupervisor, a5=addr)
        return
    def createcalltask(self, tcb, stacklower, stackupper):
        #Exec saves the running context into ThisTask's TCB on every switch, so a call long enough to be preempted leaves the interrupted task pointing into our call stack. A TCB of our own takes that save instead.
        #Never AddTask()ed: a task parked on a wait list cannot also be the running one, and a call that blocks would have Wait() enqueue it twice.
        #Written into caller-reserved memory rather than AllocMem()ed, since the one call that would take is itself preemptable, and a capture there dooms the interrupted task before there is anywhere else for the save to land.
        victim = self.amiga.peek32(self.base + self.CurTask)
        if stacklower <= (spreg := self.amiga.peek32(victim + self.tc_SPReg)) < stackupper:
            print(f"WARNING: the interrupted task at {hex(victim)} was already captured at {hex(spreg)} before this session, which a call task cannot undo.", file=sys.stderr)
        image = bytearray(self.CALLTASKSIZE)
        image[self.tc_sizeof:] = self.CALLTASKNAME
        image[self.ln_Type] = self.NT_TASK
        #The interrupted task's own priority, so a call that blocks is rescheduled exactly as the code it displaced would have been.
        image[self.ln_Pri] = self.amiga.peek8(victim + self.ln_Pri)
        image[self.tc_State] = self.TS_RUN
        #exec swaps the global nest counts through the TCB on every switch, and a cleared pair would dispatch us as if Disable()d.
        (image[self.tc_IDNestCnt], image[self.tc_TDNestCnt]) = (0xFF, 0xFF)
        struct.pack_into(">I", image, self.ln_Name, tcb + self.tc_sizeof)
        #Whatever the interrupted task holds, so a port created during the session cannot be handed a signal bit that is already in use.
        struct.pack_into(">I", image, self.tc_SigAlloc, self.amiga.peek32(victim + self.tc_SigAlloc))
        struct.pack_into(">I", image, self.tc_SPLower, stacklower)
        struct.pack_into(">I", image, self.tc_SPUpper, stackupper)
        #An all-zero tc_MemEntry is not an empty List, and RemTask would walk it.
        struct.pack_into(">I", image, self.tc_MemEntry + self.lh_Head, tcb + self.tc_MemEntry + self.lh_Tail)
        struct.pack_into(">I", image, self.tc_MemEntry + self.lh_TailPred, tcb + self.tc_MemEntry + self.lh_Head)
        self.amiga.writemem(tcb, bytes(image))
        #Naming ourselves leaves exec free to dispatch the interrupted task, which an NMI stopped inside Wait() often enough, from a frame it never saved.
        #Clearing its wait mask defers that: signals pile up in tc_SigRecvd, and the mask goes back before the resumed context finishes the Wait() it was stopped in.
        sigwait = self.amiga.peek32(victim + self.tc_SigWait)
        self.amiga.poke32(victim + self.tc_SigWait, 0)
        self.amiga.poke32(self.base + self.CurTask, tcb)
        self.calltaskvictim = victim
        return (tcb, victim, sigwait)
    def releasecalltask(self, tcb, victim, sigwait):
        if (state := self.amiga.peek8(tcb + self.tc_State)) != self.TS_RUN:
            #Nothing to free, since the TCB lives in the call stack, but exec still holding it means the machine is not ours to hand back.
            print(f"WARNING: exec still holds the call task at {hex(tcb)} in state {state}.", file=sys.stderr)
        self.amiga.poke32(victim + self.tc_SigWait, sigwait)
        self.amiga.poke32(self.base + self.CurTask, victim)
        self.calltaskvictim = None
        return
    def createmsgport(self):
        if self.version >= 36:
            msgport = self.CreateMsgPort()
        else:
            msgport = self.AllocMem(self.mp_sizeof, self.MEMF_CLEAR|self.MEMF_PUBLIC)
            msgportsig = self.AllocSignal(-1)
            #AllocSignal answers 0 to 31 or -1, and result="d0" hands back the whole longword.
            if msgportsig > 31:
                self.FreeMem(msgport, self.mp_sizeof)
                return None
            #fill node
            self.amiga.poke8(msgport+self.ln_Type, self.NT_MSGPORT)
            #ln_Pri is ok at 0, ln_Name is ok at NULL, so no need to fill any more.
            #fill msgport
            self.amiga.poke8(msgport+self.mp_SigBit, msgportsig)
            self.amiga.poke8(msgport+self.mp_Flags, self.PA_SIGNAL)
            self.amiga.poke32(msgport+self.mp_SigTask, self.amiga.peek32(self.base + 276))
            #message list node head
            self.amiga.poke8(msgport+self.mp_MsgList+self.lh_Type, self.NT_MESSAGE)
            self.amiga.poke32(msgport+self.mp_MsgList+self.lh_Head, msgport+self.mp_MsgList+self.lh_Tail)
            self.amiga.poke32(msgport+self.mp_MsgList+self.lh_TailPred, msgport+self.mp_MsgList+self.lh_Head)
        return msgport
    def createiorequest(self, msgport):
        if self.version >= 36:
            ioaddr = self.CreateIORequest(msgport, 0x30)
        else:
            ioaddr = self.AllocMem(0x30, self.MEMF_CLEAR|self.MEMF_PUBLIC)
            self.amiga.poke8(ioaddr+self.ln_Type, self.NT_MESSAGE)
            self.amiga.poke16(ioaddr+self.mn_Length, 0x30) #mn_Length
            self.amiga.poke32(ioaddr+self.mn_ReplyPort, msgport) #io_Message
        return ioaddr
    def deletemsgport(self, msgport):
        if self.version >= 36:
            self.DeleteMsgPort(msgport)
        else:
            msgportsig = self.amiga.peek8(msgport+self.mp_SigBit)
            self.FreeSignal(msgportsig)
            self.FreeMem(msgport, self.mp_sizeof)
        return
    def deleteiorequest(self, ioaddr):
        if self.version >= 36:
            self.DeleteIORequest(ioaddr)
        else:
            self.FreeMem(ioaddr, 0x30)
        return
    def execchksum(self, data):
        cksum = 0
        mask = (1<<16)-1
        for i in struct.unpack('>24H', data):
            cksum += i
            if cksum > mask:
                cksum &= mask
        cksum = (~cksum) & mask
        return cksum
    def sysvarschksum(self):
        #Workaround for kickstart <36 rebuilding exec if chip ram higher than 512K exists.
        if self.version < 36:
            if self.amiga.peek32(self.base+self.CoolCapture):
                if self.amiga.peek32(self.base+self.MaxLocMem) > 0x80000:
                    self.amiga.poke32(self.base+self.MaxLocMem, 0x80000)
        sysvars = self.amiga.readmem(self.base+self.SoftVer, 48)
        self.amiga.poke16(self.base+self.ChkSum, self.execchksum(sysvars))
        return
    def invalidatesysvars(self):
        #A boot reuses ExecBase only when the stored checksum still matches what it covers, so leaving one that cannot match is what forces a rebuild from scratch, and with it the loss of CoolCapture and everything else living there.
        #asm/exe/hardreset.S does the same by writing inside the checksummed region without recomputing, which relies on the values it writes differing from what is already there. Writing a checksum that is wrong by construction does not.
        sysvars = self.amiga.readmem(self.base + self.SoftVer, 48)
        self.amiga.poke16(self.base + self.ChkSum, self.execchksum(sysvars) ^ 0xFFFF)
        return
    def cputype(self):
        attnflags = self.amiga.peek16(self.base + self.AttnFlags)
        for (bit, name) in ((self.AFF_68060, "68060"), (self.AFF_68040, "68040"), (self.AFF_68030, "68030"), (self.AFF_68020, "68020"), (self.AFF_68010, "68010")):
            if attnflags & bit:
                return name
        return "68000"
    def fputype(self):
        attnflags = self.amiga.peek16(self.base + self.AttnFlags)
        for (bit, name) in ((self.AFF_68882, "68882"), (self.AFF_68881, "68881"), (self.AFF_FPU40, "integrated (040/060)")):
            if attnflags & bit:
                return name
        return None
    def is_process(self):
        #ThisTask, because that is what dos reads: pr_MsgPort is a MsgPort EMBEDDED at offset 92, so dos uses ThisTask+92 as the reply port itself rather than following a pointer.
        #A call task standing in ThisTask's place is therefore the answer even though it is not what was interrupted: it is 110 bytes, so that port straddles its name string and runs off its end, and PutMsg would link a packet into "pyamigadebug call" and Signal whatever follows. MEASURED, #129.
        curtask = self.amiga.peek32(self.base + self.CurTask)
        if not curtask:
            #An NMI taken in exec's idle loop lands with no current task at all, and reading ln_Type off address zero would answer from the vector table.
            return False
        tasktype = self.amiga.peek8(curtask + self.ln_Type)
        return tasktype == self.NT_PROCESS
    def beamis50hz(self, odds=99, maxsamples=150):
        #Answers the display mode, not the crystal: a PAL machine toggled to 60Hz looks like NTSC here.
        #V8 alone: ROM-Wack prints between the two words of a long, so a line number spans two moments.
        #Sequential, so an obvious machine stops early instead of paying the worst case.
        setweight = math.log(PALV8 / NTSCV8)
        clearweight = math.log((1 - PALV8) / (1 - NTSCV8))
        bound = math.log(odds)
        weight = 0.0
        for taken in range(1, maxsamples + 1):
            weight += setweight if (self.amiga.peek16(VPOSR) & 1) else clearweight
            if abs(weight) >= bound:
                return (weight > 0, taken)
            #Jittered, so the sampling period cannot lock to one phase of the frame.
            time.sleep(random.uniform(0, 0.012))
        return (None, maxsamples)
    def _readtodb(self):
        #The high byte latches all three and the low byte releases it, so this is one instant.
        hi = self.amiga.peek8(CIABTODHI)
        mid = self.amiga.peek8(CIABTODMID)
        low = self.amiga.peek8(CIABTODLOW)
        return (hi << 16) | (mid << 8) | low
    def hsyncispal(self, seconds=15.0):
        #CIA-B's TOD counts horizontal syncs, so its rate is the crystal over 227: 15625Hz PAL, 15769Hz NTSC.
        #Bounded by when the host thinks each read landed, so the interval must dwarf half a round trip.
        before = time.time()
        first = self._readtodb()
        start = (before + time.time()) / 2
        time.sleep(seconds)
        before = time.time()
        second = self._readtodb()
        rate = ((second - first) & 0xffffff) / (((before + time.time()) / 2) - start)
        pal = abs(rate - PALCLOCK / COLOURCLOCKSPERLINE) < abs(rate - NTSCCLOCK / COLOURCLOCKSPERLINE)
        return (pal, rate)
    def beamtop(self):
        #From memory of its own: the snippets' serial rate waits on is_pal, so they do not exist yet.
        code = asmdata("beamtop.o")
        addr = self.AllocMem(len(code), self.MEMF_PUBLIC)
        try:
            self.amiga.writemem(addr, code)
            if self.amiga.readmem(addr, len(code)) != code:
                raise BufferError(f"The beam-reading routine did not land intact at {addr:#x}; refusing to run it.")
            self.ClearCacheU()
            return self.amiga.callargs(addr=addr, result="d0")
        finally:
            self.FreeMem(addr, len(code))
    def is_pal(self, quiet=False):
        if self.version >= 36:
            eclockfreq = self.amiga.peek32(self.base+self.ex_EClockFrequency)
            if not quiet:
                print(f"EClockFreq: {eclockfreq}", file=sys.stderr)
            #timer.device fills this in during the resident walk, so an entry taken before that reads zero, and zero is below the threshold: answering from it would call every machine PAL. Fall through to Agnus's ID instead.
            if eclockfreq:
                return eclockfreq < 712644
        #Agnus's ID, not VBlankFrequency, which a 50/60Hz switch rewrites and 1.3's beam test can tear to 60: a nonzero ID sets $1000 for an NTSC crystal, and no switch changes it.
        vposr = self.amiga.peek16(VPOSR)
        if not quiet:
            print(f"VPOSR: {vposr:#06x}", file=sys.stderr)
        if vposr & 0x7f00:
            return not (vposr & 0x1000)
        #$00 is PAL's 8367 or 8371, but also NTSC's thin 8361, against the HRM's $10, so VBlankFrequency and the measurements below decide.
        vblankfreq = self.amiga.peek8(self.base+self.VBlankFrequency)
        if not quiet:
            print(f"VBlankFreq: {vblankfreq}", file=sys.stderr)
        #Trusted though 1.3's beam test can tear a PAL boot to 60: checking would cost seconds on every session start under ROM-Wack.
        if vblankfreq in (50, 60):
            return vblankfreq == 50
        #1.0 and 1.1 never set the field, so the frame is read there; from 1.2 only an entry before graphics' init lacks it, and the line rate answers that without running code.
        if self.version < 33:
            top = self.beamtop()
            if not quiet:
                print(f"BeamTop: {top}", file=sys.stderr)
            if top:
                return top > 262
        (pal, rate) = self.hsyncispal()
        if not quiet:
            print(f"exec does not answer the video standard here; hsync at {rate:.0f}Hz means a {'PAL' if pal else 'NTSC'} colour clock.", file=sys.stderr)
        return pal
    def enterdebugloop(self, quiet=False):
        if self.amiga.debugger != "SAD":
            print("debugloop: Debugger isn't SAD.", file=sys.stderr)
            return
        loopcode = asmdata("debugloop.o")
        debugloopsize = len(loopcode)
        debugloopaddr = self.AllocMem(debugloopsize, self.MEMF_LOCAL)
        self.amiga.writemem(debugloopaddr, loopcode)
        if not quiet:
            print(f"debugloop enter addr: {hex(debugloopaddr)}", file=sys.stderr)
        oldpc = self.amiga.getreg("pc")
        oldsp = self.amiga.getreg("sp")
        self.amiga.poke32(debugloopaddr+debugloopsize-8, oldpc)
        self.amiga.poke32(debugloopaddr+debugloopsize-12, oldsp)
        if not quiet:
            print(f"Saved sp: {hex(oldsp)}, pc: {hex(oldpc)}.", file=sys.stderr)
        #go(), not resume(): the machine is being redirected into the loop, not handed back to the context resume() restores.
        #waitstop() rather than sync(), so the snapshot becomes the loop's own Debug() entry. That is right while parked: the loop IS the resume point, which is what makes a SAD timeout re-enter instead of running away, and it is what exitdebugloop finds the loop by.
        #The registers to hand back at the end are a separate thing, and the only copy of them, so keep it. _snapshot() rebuilds the dict rather than mutating it, so holding the old one is enough.
        self._loopentry = self.amiga.context
        self.amiga.go(debugloopaddr)
        self.amiga.waitstop()
        return
    def exitdebugloop(self, quiet=False):
        if self.amiga.debugger != "SAD":
            print("debugloop: Debugger isn't SAD.", file=sys.stderr)
            return
        debugloopsize = len(asmdata("debugloop.o"))
        #The snapshot's pc rather than the frame's: a call broken off mid-flight leaves the frame on its pad.
        debugloopaddr = self.amiga.context["pc"]-8
        if not quiet:
            print(f"debugloop leave addr: {hex(debugloopaddr)}", file=sys.stderr)
        sig = self.amiga.peek32(debugloopaddr+debugloopsize-4)
        if sig != 0xDEB10070:
            print(f"debugloop bad signature: {hex(sig)}. Restore failed.", file=sys.stderr)
            return
        oldpc = self.amiga.peek32(debugloopaddr+debugloopsize-8)
        oldsp = self.amiga.peek32(debugloopaddr+debugloopsize-12)
        if not quiet:
            print(f"Restored sp: {hex(oldsp)}, pc: {hex(oldpc)}.", file=sys.stderr)
        self.FreeMem(debugloopaddr, debugloopsize)
        self.amiga.setreg("pc", oldpc)
        self.amiga.setreg("sp", oldsp)
        #Back to the context the loop was entered from, registers included: everything called while parked left its own behind, and oldpc/oldsp are that context's anyway.
        if self._loopentry is not None:
            self.amiga.context = self._loopentry
            self._loopentry = None
        return
