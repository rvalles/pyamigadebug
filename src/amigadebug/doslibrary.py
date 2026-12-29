from .library import Library
from .debugger import DebuggerCallError
class DosLibrary(Library):
    LVOOpen = -30
    LVOClose = -36
    LVORead = -42
    LVOWrite = -48
    LVODeleteFile = -72
    LVODelay = -198
    LVOLock = -84
    LVOUnLock = -90
    LVOIoErr = -132
    #From amitools' own dos_lib.fd rather than memory: two guesses at these landed on NewLoadSeg and ParsePattern.
    LVOFindCliProc = -546
    LVOAddSegment = -774
    LVOFindSegment = -780
    LVOExamine = -102
    LVOExNext = -108
    LVOInfo = -114
    LVOCreateProc = -138
    LVOLoadSeg = -150
    LVOUnLoadSeg = -156
    LVODeviceProc = -174
    LVOParentDir = -210
    #v36+
    LVONameFromLock = -402
    LVOCreateNewProc = -498
    LVOSystemTagList = -606
    LVOAssignLock = -612
    LVOAssignLate = -618
    LVOAssignPath = -624
    LVOAssignAdd = -630
    LVORemAssignList = -636
    LVOLockDosList = -654
    LVOUnLockDosList = -660
    LVOFormat = -714
    LVOInhibit = -726
    #A leading * is a comment in an FD and not an entry; counting two of them as entries shifts every later LVO by 12.
    LVOSetVar = -900
    LVOGetVar = -906
    LVODeleteVar = -912
    LVOFindVar = -918
    #struct Process, past the embedded Task. CreateProc answers pr_MsgPort, so the Process itself is that less pr_MsgPort.
    pr_MsgPort = 92
    pr_SegList = 128
    pr_TaskNum = 140
    pr_CIS = 156
    pr_COS = 160
    pr_ConsoleTask = 164
    pr_CLI = 172
    pr_ReturnAddr = 176
    pr_WindowPtr = 184
    #struct CommandLineInterface, which pr_CLI is a BPTR to. Same on every version: 1.3 through 3.2.
    cli_Result2 = 0
    cli_SetName = 4
    cli_CommandDir = 8
    cli_ReturnCode = 12
    cli_CommandName = 16
    cli_FailLevel = 20
    cli_Prompt = 24
    cli_StandardInput = 28
    cli_CurrentInput = 32
    cli_CommandFile = 36
    cli_Interactive = 40
    cli_Background = 44
    cli_CurrentOutput = 48
    cli_DefaultStack = 52
    cli_StandardOutput = 56
    cli_Module = 60
    #CreateNewProc tags. NP_Dummy is TAG_USER + 1000, and every tag below is an offset from it.
    TAG_DONE = 0
    NP_Seglist = 0x800003E9
    NP_FreeSeglist = 0x800003EA
    NP_Input = 0x800003EC
    NP_CloseInput = 0x800003EE
    NP_CloseOutput = 0x800003EF
    NP_Output = 0x800003ED
    NP_StackSize = 0x800003F3
    NP_Name = 0x800003F4
    NP_Priority = 0x800003F5
    NP_ConsoleTask = 0x800003F6
    NP_Cli = 0x800003FA
    NP_Arguments = 0x800003FD
    NP_WindowPtr = 0x800003F7
    NP_ExitCode = 0x80000400
    #System() tags, SYS_Dummy being TAG_USER + 32. A shell named by SYS_CustomShell is looked up on the resident list, which is how a shell of ours gets started without replacing the ROM's.
    SYS_Input = 0x80000021
    SYS_Output = 0x80000022
    SYS_Asynch = 0x80000023
    SYS_UserShell = 0x80000024
    SYS_CustomShell = 0x80000025
    #insanity
    DOSTRUE = 0xFFFFFFFF #aka -1
    DOSFALSE = 0
    #Read() and Write() answer this on failure. It arrives out of a longword register, so it is unsigned.
    IOERROR = 0xFFFFFFFF
    #lock accessModes
    SHARED_LOCK = -2
    ACCESS_READ = -2
    EXCLUSIVE_LOCK = -1
    ACCESS_WRITE = -1
    #local variable types, the low byte of a GetVar/SetVar flags word. An alias is a variable of a different type, which is why Alias shares its ROM segment with Set.
    LV_VAR = 0
    LV_ALIAS = 1
    LVF_IGNORE = 0x80
    #GetVar/SetVar/DeleteVar flags, or'ed over the type
    GVF_GLOBAL_ONLY = 0x100
    GVF_LOCAL_ONLY = 0x200
    GVF_BINARY_VAR = 0x400
    GVF_DONT_NULL_TERM = 0x800
    #V39+ only, and V37 ignores it silently rather than failing: makes SetVar write ENVARC: as well as ENV:.
    GVF_SAVE_VAR = 0x1000
    #file modes
    MODE_READWRITE = 1004 #old file, shared lock, creates
    MODE_OLDFILE = 1005 #old file, opens at start
    MODE_NEWFILE = 1006 #overwrites if exists
    #dos packet
    dp_Link = 0 #exec message
    dp_Port = 4 #reply msgport
    dp_Type = 8 #ACTION_whatever
    dp_Res1 = 12 #typically return value
    dp_Res2 = 16 #typically IoErr
    dp_Arg1 = 20
    dp_Arg2 = 24
    dp_Arg3 = 28
    dp_Arg4 = 32
    dp_Arg5 = 36
    dp_Arg6 = 40
    dp_Arg7 = 44
    #dos packet types
    ACTION_DISK_INFO = 25
    ACTION_FLUSH = 27
    ACTION_INHIBIT = 31
    ACTION_DISK_TYPE = 32
    ACTION_DISK_CHANGE = 33
    #DosInfo's device list: RootNode at dl_Root, DosInfo at rn_Info, and the DeviceNode chain at di_DevInfo.
    #dl_Root is a plain pointer and NOT a BPTR, unlike everything inside RootNode; read as one it lands on zeroed memory.
    dl_Root = 34
    #The BCPL global vector dos shares, a plain pointer too. MEASURED equal to the boot CLI's pr_GlobVec on 34.5 and 37.175.
    dl_GV = 38
    #A BPTR to the CLI table: [0] is its length and [n] the MsgPort, not the Process, of CLI number n. MEASURED on 34.5.
    rn_TaskArray = 0
    rn_Info = 24
    di_DevInfo = 4
    #The bits a user's break sets, from dos/dos.h: SIGBREAKB_CTRL_C..F are 12 to 15. C stops the running command, D aborts a script, which is what a Ctrl-D at the keyboard does to a startup-sequence.
    SIGBREAKF_CTRL_C = 1 << 12
    SIGBREAKF_CTRL_D = 1 << 13
    SIGBREAKF_CTRL_E = 1 << 14
    SIGBREAKF_CTRL_F = 1 << 15
    #DosInfo's resident-command list, at +16 on 1.x and 2.x alike, which dosextens calls di_NetHand -- a misnomer, since the list has nothing to do with networking (Thomas Richter, ShellInternals 2.0, section I).
    #MEASURED at +16 on exec 37.132 by testing every longword of DosInfo against the shape of a Segment, and on dos 34, where +0, the slot 1.x was thought to use, reads zero with two residents installed.
    di_NetHand = 16
    #struct Segment. seg_Name is a BSTR inline at the end, not a pointer to one.
    seg_Next = 0
    seg_UC = 4
    seg_Seg = 8
    seg_Name = 12
    #seg_UC is a use count, except for these. INTERNAL is a ROM command the shell itself put there, such as Run or Set; the shell SKIPS the SYSTEM ones when searching for a command, and DISABLED is excluded too.
    CMD_SYSTEM = 0xFFFFFFFF
    CMD_INTERNAL = 0xFFFFFFFE
    CMD_DISABLED = 0xFFFFFC19
    SEGTYPES = {CMD_SYSTEM: "system", CMD_INTERNAL: "internal", CMD_DISABLED: "disabled"}
    #A command may only be made resident if it is re-entrant, which is what the pure bit claims. Active high, unlike rwed.
    FIBF_PURE = 1 << 5
    #DosList. dol_Next and dol_Name are BPTRs; dol_Task and dol_Lock are not.
    dol_Next = 0
    dol_Type = 4
    dol_Task = 8
    dol_Lock = 12
    #Offset 16 is a union, and dol_Type is what says which member is there: reading the wrong one prints memory as a string.
    dol_Handler = 16 #BSTR, devices only
    dol_AssignName = 16 #C string, the assign's target, on all three kinds of assign
    dol_VolumeDate = 16 #DateStamp, volumes only
    dol_Name = 40
    #An assign made with ADD: the extra locks hang off dol_List, which shares +20 with dol_StackSize.
    dol_List = 20
    #struct FileLock, which a lock BPTR names. fl_Task is the port of the handler that owns it, and a 1.3 assign's dol_Task is that same port.
    fl_Task = 12
    fl_Volume = 16
    #DeviceNode, the DLT_DEVICE shape of the same node; its dn_Handler is dol_Handler. dn_Startup is a BPTR to a FileSysStartupMsg for a filesystem, and whatever the MountList's Startup says for a handler.
    dn_StackSize = 20
    dn_Priority = 24
    dn_Startup = 28
    dn_SegList = 32
    dn_GlobalVec = 36
    DLT_DEVICE = 0
    DLT_DIRECTORY = 1
    DLT_VOLUME = 2
    DLT_LATE = 3
    DLT_NONBINDING = 4
    DEVICETYPES = {0: "device", 1: "assign", 2: "volume", 3: "late", 4: "nonbinding"}
    LDF_READ = 1 << 0
    LDF_ASSIGNS = 1 << 4
    #What ExNext answers IoErr with once a directory is exhausted, as opposed to having failed part way.
    ERROR_NO_MORE_ENTRIES = 232
    #What Open answers IoErr with for a file another handle holds exclusively.
    ERROR_OBJECT_IN_USE = 202
    #Our own words for the IoErr numbers a file call meets, each written from its meaning.
    ERRORWORDS = {103: "out of memory", 202: "in use", 203: "exists already", 204: "no such directory", 205: "not found", 210: "bad name", 212: "wrong kind of object", 213: "disk not validated", 214: "disk write protected",
                  216: "directory not empty", 218: "not mounted", 221: "disk full", 222: "delete protected", 223: "write protected", 224: "read protected", 225: "not a DOS disk", 226: "no disk"}
    #FileInfoBlock, 260 bytes.
    FIB_SIZEOF = 260
    fib_DiskKey = 0
    fib_DirEntryType = 4 #0 file 1+ dir.
    fib_FileName = 8
    fib_Protection = 116
    fib_EntryType = 120
    fib_Size = 124
    fib_NumBlocks = 128
    fib_Date = 132 #DateStamp
    fib_Comment = 144
    fib_Reserved = 224
    #InfoData, 36 bytes.
    id_NumSoftErrors = 0
    id_UnitNumber = 4
    id_DiskState = 8
    id_NumBlocks = 12
    id_NumBlocksUsed = 16
    id_BytesPerBlock = 20
    id_DiskType = 24
    id_VolumeNode = 28
    id_InUse = 32
    #disk states
    ID_WRITE_PROTECTED = 80
    ID_VALIDATING = 81
    ID_VALIDATED = 82 #write enabled, too
    #id_DiskType of a handler without its disk yet: inhibited, or still reading it after the Inhibit was lifted.
    ID_BUSY = 0x42555359
    ID_DOS_DISK = 0x444F5300
    id_sizeof = 36
    def __init__(self, debugger, base, execlib):
        if not base:
            raise ValueError()
        self.base = base
        self.amiga = debugger
        self.execlib = execlib
        (self.isprocess, self.processcheckedfor) = (None, None)
        fullversion = self.amiga.peek32(self.base + self.lib_Version)
        self.version = fullversion >> 16
        self.revision = fullversion & 0xFFFF
        return
    def requireprocess(self):
        #Every entry point here works through the current process, reaching for pr_MsgPort and friends, so a plain task takes an address error and gurus the machine. Lock() and Delay() both hung the rig this way before it was checked.
        #Keyed on the call task's victim, since ThisTask changes exactly when one is installed or released; the answer costs two round trips and every dos call would otherwise pay it.
        victim = self.execlib.calltaskvictim
        if self.isprocess is None or victim != self.processcheckedfor:
            (self.isprocess, self.processcheckedfor) = (self.execlib.is_process(), victim)
        if not self.isprocess:
            #Two different states, and the way out of each is different, so they get different messages.
            if victim:
                raise DebuggerCallError(f"dos.library: this session installed a call task at a supervisor entry, so ThisTask is a 110-byte Task and dos would use its name string as a message port. Re-enter in user mode, where calls borrow the interrupted Process at {hex(victim)} instead.")
            raise DebuggerCallError("dos.library: ThisTask is not a Process, so calling it would guru the machine. Break in from running program code rather than from exec's idle loop or a plain task.")
        return
    def libcall(self, **kwargs):
        self.requireprocess()
        kwargs["base"] = self.base
        return self.amiga.libcall(**kwargs)
    def Open(self, name, accessMode):
        fd = self.libcall(lvo=self.LVOOpen, d1=name, d2=accessMode, result="d0")
        return fd
    def Close(self, fd):
        success = self.libcall(lvo=self.LVOClose, d1=fd, result="d0")
        if self.version < 36:
            return None
        return success
    def Read(self, fd, buf, size):
        actualLength = self.libcall(lvo=self.LVORead, d1=fd, d2=buf, d3=size, result="d0")
        return actualLength
    def Write(self, fd, buf, size):
        returnedLength = self.libcall(lvo=self.LVOWrite, d1=fd, d2=buf, d3=size, result="d0")
        return returnedLength
    def System(self, command, tags):
        #Synchronous unless the tags say otherwise, so the answer IS the shell's return code and the machine runs only while the call is in flight.
        return self.libcall(lvo=self.LVOSystemTagList, d1=command, d2=tags, result="d0")
    def Delay(self, ticks):
        #uint32 ticks, 50 ticks per second.
        self.libcall(lvo=self.LVODelay, d1=ticks)
        return
    def Lock(self, name, accessMode):
        lock = self.libcall(lvo=self.LVOLock, d1=name, d2=accessMode, result="d0")
        return lock
    def UnLock(self, lock):
        self.libcall(lvo=self.LVOUnLock, d1=lock)
        return
    def FindCliProc(self, num):
        return self.libcall(lvo=self.LVOFindCliProc, d1=num, result="d0")
    def AddSegment(self, name, seg, type):
        return self.libcall(lvo=self.LVOAddSegment, d1=name, d2=seg, d3=type, result="d0")
    #All five take the name without its colon. A lock handed to AssignLock or AssignAdd is dos's once the call succeeds, and still the caller's when it fails.
    def AssignLock(self, name, lock):
        return self.libcall(lvo=self.LVOAssignLock, d1=name, d2=lock, result="d0")
    def AssignLate(self, name, path):
        return self.libcall(lvo=self.LVOAssignLate, d1=name, d2=path, result="d0")
    def AssignPath(self, name, path):
        return self.libcall(lvo=self.LVOAssignPath, d1=name, d2=path, result="d0")
    def AssignAdd(self, name, lock):
        return self.libcall(lvo=self.LVOAssignAdd, d1=name, d2=lock, result="d0")
    #Unlocks the entry's own lock, not the one passed in, which stays the caller's to give back.
    def RemAssignList(self, name, lock):
        return self.libcall(lvo=self.LVORemAssignList, d1=name, d2=lock, result="d0")
    def LockDosList(self, flags):
        return self.libcall(lvo=self.LVOLockDosList, d1=flags, result="d0")
    def UnLockDosList(self, flags):
        self.libcall(lvo=self.LVOUnLockDosList, d1=flags)
        return
    def NameFromLock(self, lock, buffer, size):
        return self.libcall(lvo=self.LVONameFromLock, d1=lock, d2=buffer, d3=size, result="d0")
    #0 at the root, as well as on an error.
    def ParentDir(self, lock):
        return self.libcall(lvo=self.LVOParentDir, d1=lock, result="d0")
    def SetVar(self, name, buffer, size, flags):
        return self.libcall(lvo=self.LVOSetVar, d1=name, d2=buffer, d3=size, d4=flags, result="d0")
    #Neither GVF_LOCAL_ONLY nor GVF_GLOBAL_ONLY reads a local first and an ENV: file second, which is the order the shell's Get takes.
    def GetVar(self, name, buffer, size, flags):
        return self.libcall(lvo=self.LVOGetVar, d1=name, d2=buffer, d3=size, d4=flags, result="d0")
    def DeleteVar(self, name, flags):
        return self.libcall(lvo=self.LVODeleteVar, d1=name, d2=flags, result="d0")
    #Answers the LocalVar itself rather than a value, so a caller reads lv_Node.ln_Type to tell an alias from a variable.
    def FindVar(self, name, type):
        return self.libcall(lvo=self.LVOFindVar, d1=name, d2=type, result="d0")
    def IoErr(self):
        return self.libcall(lvo=self.LVOIoErr, result="d0")
    def Examine(self, lock, FileInfoBlock):
        success = self.libcall(lvo=self.LVOExamine, d1=lock, d2=FileInfoBlock, result="d0")
        return success
    def ExNext(self, lock, FileInfoBlock):
        success = self.libcall(lvo=self.LVOExNext, d1=lock, d2=FileInfoBlock, result="d0")
        return success
    def Info(self, lock, InfoData):
        success = self.libcall(lvo=self.LVOInfo, d1=lock, d2=InfoData, result="d0")
        return success
    def LoadSeg(self, name):
        #Answers a BPTR, which is what CreateProc wants back unshifted, so it is passed straight through rather than converted.
        seglist = self.libcall(lvo=self.LVOLoadSeg, d1=name, result="d0")
        return seglist
    def UnLoadSeg(self, seglist):
        self.libcall(lvo=self.LVOUnLoadSeg, d1=seglist)
        return
    def CreateProc(self, name, pri, seglist, stacksize):
        #Answers the new Process's MsgPort, not the Process itself. It runs on past the session that started it, because its code is dos's to free rather than the snippet allocator's.
        msgport = self.libcall(lvo=self.LVOCreateProc, d1=name, d2=pri, d3=seglist, d4=stacksize, result="d0")
        return msgport
    def CreateNewProc(self, tags):
        #Answers the Process itself, where CreateProc answers its MsgPort.
        process = self.libcall(lvo=self.LVOCreateNewProc, d1=tags, result="d0")
        return process
    def DeleteFile(self, name):
        success = self.libcall(lvo=self.LVODeleteFile, d1=name, result="d0")
        return success
    def DeviceProc(self, name):
        process = self.libcall(lvo=self.LVODeviceProc, d1=name, result="d0")
        return process
    def Inhibit(self, filesystem, flag):
        success = self.libcall(lvo=self.LVOInhibit, d1=filesystem, d2=flag, result="d0")
        return success
    def Format(self, filesystem, volumename, dostype):
        #V36's took the volume name as it stands where a BSTR was wanted, so 37 is the first that formats (its autodoc).
        return self.libcall(lvo=self.LVOFormat, d1=filesystem, d2=volumename, d3=dostype, result="d0")
