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
class ExecLibrary(Library):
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
    LVOFreeMem = -210
    LVOAvailMem = -216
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
    LVOCloseLibrary = -414
    LVOOpenDevice = -444
    LVOCloseDevice = -450
    LVODoIO = -456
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
    TS_RUN = 2
    TS_WAIT = 4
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
            print("PANIC: AllocMem failed.")
            raise BufferError()
        return addr
    def FreeMem(self, addr, size):
        self.libcall(lvo=self.LVOFreeMem, a1=addr, d0=size)
        return
    def AvailMem(self, flags):
        result = self.libcall(lvo=self.LVOAvailMem, d1=flags, result="d0")
        return result
    def sessiondisable(self):
        #A whole GUI session runs disabled for wire reliability, so the release has to be idempotent: an atexit covers the paths that never reach a menu, and the menu paths must not enable twice.
        self.Disable()
        self.sessiondisabled = True
        return
    def sessionenable(self):
        if not self.sessiondisabled:
            return
        self.sessiondisabled = False
        self.Enable()
        return
    def sessionforget(self):
        #For the exits that reboot: the Disable() dies with the ExecBase, and Enable() into a resetting machine only stalls the link.
        self.sessiondisabled = False
        return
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
    def OpenLibrary(self, name, version):
        libbase = self.libcall(lvo=self.LVOOpenLibrary, a1=name, d0=version, result="d0")
        return libbase
    def OldOpenLibrary(self, name):
        libbase = self.libcall(lvo=self.LVOOldOpenLibrary, a1=name, result="d0")
        return libbase
    def CloseLibrary(self, base):
        self.libcall(lvo=self.LVOCloseLibrary, a1=base)
        return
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
        self.libcall(lvo=self.LVOCacheClearU)
        return
    def availdump(self):
        print(f'Memory Total: {hex(self.AvailMem(0))} Chip: {hex(self.AvailMem(self.MEMF_CHIP))} Largest: {hex(self.AvailMem(self.MEMF_LARGEST))} LargestChip: {hex(self.AvailMem(self.MEMF_LARGEST|self.MEMF_CHIP))}')
        return
    def createcalltask(self, tcb, stacklower, stackupper):
        #Exec saves the running context into ThisTask's TCB on every switch, so a call long enough to be preempted leaves the interrupted task pointing into our call stack. A TCB of our own takes that save instead.
        #Never AddTask()ed: a task parked on a wait list cannot also be the running one, and a call that blocks would have Wait() enqueue it twice.
        #Written into caller-reserved memory rather than AllocMem()ed, since the one call that would take is itself preemptable, and a capture there dooms the interrupted task before there is anywhere else for the save to land.
        victim = self.amiga.peek32(self.base + self.CurTask)
        if stacklower <= (spreg := self.amiga.peek32(victim + self.tc_SPReg)) < stackupper:
            print(f"WARNING: the interrupted task at {hex(victim)} was already captured at {hex(spreg)} before this session, which a call task cannot undo.")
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
            print(f"WARNING: exec still holds the call task at {hex(tcb)} in state {state}.")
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
        #asm/hardreset.S does the same by writing inside the checksummed region without recomputing, which relies on the values it writes differing from what is already there. Writing a checksum that is wrong by construction does not.
        sysvars = self.amiga.readmem(self.base + self.SoftVer, 48)
        self.amiga.poke16(self.base + self.ChkSum, self.execchksum(sysvars) ^ 0xFFFF)
        return
    def printtasklist(self):
        tasks = []
        curtask = self.amiga.peek32(self.base + self.CurTask)
        tasks.append((curtask, *self.nodeheaderwithname(self.amiga.readmem(curtask, 14)), 'Run'))
        lh = self.base + self.TaskReady
        for (taskaddr, nodeheader) in self.nodeheaders(lh):
            tasks.append((taskaddr, *self.nodeheaderwithname(nodeheader), 'Ready'))
        lh = self.base + self.TaskWait
        for (taskaddr, nodeheader) in self.nodeheaders(lh):
            tasks.append((taskaddr, *self.nodeheaderwithname(nodeheader), 'Wait'))
        for (taskaddr, lnsucc, lnpred, lntype, lnpri, lnnameptr, lnname, taskstate) in tasks:
            tasktype = "Pr" if lntype == 13 else "Ta"
            print(f'{taskaddr:0>8x} {lnpri:3d} {taskstate:5s} {tasktype} {lnname.decode("ascii")}')
        return
    def printresidentlist(self):
        resmodules = self.amiga.peek32(self.base + self.ResModules)
        print(f"ResModules: {hex(resmodules)}")
        curmod = self.amiga.peek32(resmodules)
        while curmod:
            nameptr = self.amiga.peek32(curmod+self.rt_Name)
            name = self.amiga.readstr(nameptr)
            flags = self.amiga.peek8(curmod+self.rt_Flags)
            version = self.amiga.peek8(curmod+self.rt_Version)
            restype = self.amiga.peek8(curmod+self.rt_Type)
            pri = self.amiga.speek8(curmod+self.rt_Pri)
            endskip = self.amiga.peek32(curmod+self.rt_EndSkip)
            init = self.amiga.peek32(curmod+self.rt_Init)
            idstring = self.amiga.peek32(curmod+self.rt_IdString)
            if idstring != 0:
                idstring = self.amiga.readstr(idstring)
            print(f"addr {hex(curmod)}, name: {name}, flags: {bin(flags)}, version: {version}, type: {restype}, pri: {pri}, init: {hex(init)}, IdString: {idstring}, endskip: {hex(endskip)}")
            resmodules += 4
            curmod = self.amiga.peek32(resmodules)
        return
    def replaceresidentbyname(self, resname, resaddr):
        resname = resname.encode("ascii")
        resmodules = self.amiga.peek32(self.base + self.ResModules)
        print(f"ResModules: {hex(resmodules)}")
        curmod = self.amiga.peek32(resmodules)
        found = False
        while curmod:
            nameptr = self.amiga.peek32(curmod+self.rt_Name)
            name = self.amiga.readstr(nameptr)
            flags = self.amiga.peek8(curmod+self.rt_Flags)
            version = self.amiga.peek8(curmod+self.rt_Version)
            pri = self.amiga.speek8(curmod+self.rt_Pri)
            print(f"addr {hex(curmod)} name: {name} flags: {bin(flags)} version: {version} pri: {pri}")
            if name == resname:
                found = True
                self.amiga.poke32(resmodules, resaddr)
                print(f"Replaced resident {resname} with resident @ {hex(resaddr)}.")
                break
            resmodules += 4
            curmod = self.amiga.peek32(resmodules)
        if not found:
            print(f"replaceresidentbyname Error: could not find resident {resname}.")
        return
    def removeresidentstrap(self):
        resmodules = self.amiga.peek32(self.base + self.ResModules)
        print(f"ResModules: {hex(resmodules)}")
        curmod = self.amiga.peek32(resmodules)
        if not curmod:
            print("Resident table is empty. This shouldn't be the case at CoolCapture or later.")
            raise BufferError()
        print("Removing last resident (lowest priority) in the table.")
        while curmod:
            resmodules += 4
            curmod = self.amiga.peek32(resmodules)
        curmod = self.amiga.poke32(resmodules-4, 0)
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
        #The interrupted code, not ThisTask: once a call task exists it IS ThisTask, and it is built as an NT_TASK, so asking exec would answer about us and never about what was interrupted.
        curtask = self.calltaskvictim if self.calltaskvictim else self.amiga.peek32(self.base + self.CurTask)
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
    def is_pal(self):
        if self.version >= 36:
            eclockfreq = self.amiga.peek32(self.base+self.ex_EClockFrequency)
            print(f"EClockFreq: {eclockfreq}")
            #timer.device fills this in during the resident walk, so an entry taken before that reads zero, and zero is below the threshold: answering from it would call every machine PAL. Fall through to the fields and the measurements instead.
            if eclockfreq:
                return eclockfreq < 712644
        vblankfreq = self.amiga.peek8(self.base+self.VBlankFrequency)
        print(f"VBlankFreq: {vblankfreq}")
        if vblankfreq in (50, 60):
            return vblankfreq == 50
        #Nothing in exec answers here, either because this kickstart predates the fields or because it has not filled them in yet, and answering NTSC would be a guess dressed as fact.
        (fiftyhz, taken) = self.beamis50hz()
        if fiftyhz:
            #More than 256 lines needs the slower crystal, so this settles it.
            print(f"exec does not answer the video standard here; {taken} beam samples show a 50Hz frame, so a PAL colour clock.")
            return True
        #60Hz is either a real NTSC machine or a PAL one toggled to it, and only the line rate separates them.
        why = "the beam was inconclusive" if fiftyhz is None else f"{taken} beam samples show a 60Hz frame"
        (pal, rate) = self.hsyncispal()
        print(f"exec does not answer the video standard here; {why}, and hsync at {rate:.0f}Hz means a {'PAL' if pal else 'NTSC'} colour clock.")
        return pal
    def enterdebugloop(self):
        if self.amiga.debugger != "SAD":
            print("debugloop: Debugger isn't SAD.")
            return
        loopcode = asmdata("debugloop.o")
        debugloopsize = len(loopcode)
        debugloopaddr = self.AllocMem(debugloopsize, self.MEMF_LOCAL)
        self.amiga.writemem(debugloopaddr, loopcode)
        print(f"debugloop enter addr: {hex(debugloopaddr)}")
        oldpc = self.amiga.getreg("pc")
        oldsp = self.amiga.getreg("sp")
        self.amiga.poke32(debugloopaddr+debugloopsize-8, oldpc)
        self.amiga.poke32(debugloopaddr+debugloopsize-12, oldsp)
        print(f"Saved sp: {hex(oldsp)}, pc: {hex(oldpc)}.")
        #go(), not resume(): the machine is being redirected into the loop, not handed back to the context resume() restores.
        #waitstop() rather than sync(), so the snapshot becomes the loop's own Debug() entry. That is right while parked: the loop IS the resume point, which is what makes a SAD timeout re-enter instead of running away, and it is what exitdebugloop finds the loop by.
        #The registers to hand back at the end are a separate thing, and the only copy of them, so keep it. _snapshot() rebuilds the dict rather than mutating it, so holding the old one is enough.
        self._loopentry = self.amiga.context
        self.amiga.go(debugloopaddr)
        self.amiga.waitstop()
        return
    def exitdebugloop(self):
        if self.amiga.debugger != "SAD":
            print("debugloop: Debugger isn't SAD.")
            return
        debugloopsize = len(asmdata("debugloop.o"))
        debugloopaddr = self.amiga.getreg("pc")-8
        print(f"debugloop leave addr: {hex(debugloopaddr)}")
        sig = self.amiga.peek32(debugloopaddr+debugloopsize-4)
        if sig != 0xDEB10070:
            print(f"debugloop bad signature: {hex(sig)}. Restore failed.")
            return
        oldpc = self.amiga.peek32(debugloopaddr+debugloopsize-8)
        oldsp = self.amiga.peek32(debugloopaddr+debugloopsize-12)
        print(f"Restored sp: {hex(oldsp)}, pc: {hex(oldpc)}.")
        self.FreeMem(debugloopaddr, debugloopsize)
        self.amiga.setreg("pc", oldpc)
        self.amiga.setreg("sp", oldsp)
        #Back to the context the loop was entered from, registers included: everything called while parked left its own behind, and oldpc/oldsp are that context's anyway.
        if self._loopentry is not None:
            self.amiga.context = self._loopentry
            self._loopentry = None
        return
