import sys
import functools, re, struct, time
from .executils import ExecUtils
from .expansionlibrary import ExpansionLibrary
from .snippets import DIRKEPT
def norequesters(fn):
    #A volume DOS believes in but cannot find puts up a modal requester, and nothing under the debugger can answer one, so the call never returns. -1 in pr_WindowPtr is AmigaDOS's own "do not ask, return the error".
    #Around the operation rather than each dos call, since two pokes cost a round trip apiece and a listing makes dozens of calls.
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        #Refused here rather than at the first dos call, because the poke below writes 184 bytes into ThisTask and a call task has only 110.
        self.doslib.requireprocess()
        process = self.amiga.peek32(self.execlib.base + self.execlib.CurTask)
        saved = self.amiga.peek32(process + self.doslib.pr_WindowPtr)
        self.amiga.poke32(process + self.doslib.pr_WindowPtr, 0xFFFFFFFF)
        try:
            return fn(self, *args, **kwargs)
        finally:
            #Put back what was there rather than cleared: the field belongs to whatever process the call borrowed.
            self.amiga.poke32(process + self.doslib.pr_WindowPtr, saved)
    return wrapper
def parsemountlist(text):
    #As 1.3's and 2.04's Mount read a MountList: NAME: then KEYWORD = value pairs split by newlines or semicolons, each entry ended by #, and C comments anywhere.
    #Answers (name as written, {keyword in lower case: value text}) in file order.
    tokens = [token for token in re.findall(r'/\*.*?\*/|"[^"]*"|[=;#]|[^\s=;#"]+', text, flags=re.S) if not token.startswith("/*")]
    (entries, name, fields, i) = ([], None, {}, 0)
    while i < len(tokens):
        token = tokens[i]
        if name is None:
            if token.endswith(":"):
                (name, fields) = (token[:-1], {})
        elif token == "#":
            entries.append((name, fields))
            name = None
        elif i + 2 < len(tokens) and tokens[i + 1] == "=":
            fields[token.lower()] = tokens[i + 2].strip('"')
            i += 2
        i += 1
    return entries
class DosUtils(object):
    #settle()'s pace: a fifth of a second of running between askings, ten seconds at most.
    SETTLETICKS = 10
    SETTLETRIES = 50
    #And a second between askings while a volume validates, for as long as it does.
    VALIDTICKS = 50
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        self.doslib = kwargs["doslib"]
        self.snip = kwargs["snippets"]
        #Relocating a hunk file never needed dos, so it lives in ExecUtils where a caller without dos can reach it too.
        self.executil = ExecUtils(debugger=self.amiga, execlib=self.execlib, snippets=self.snip)
        #xfer's size: a 64 KB chunk took 2.4s to move at serper 6, long enough for dos to stop the floppy between Writes, and through the call proxy a smaller one costs only a 5ms call more.
        self.bufsize = 0x1000
        return
    def _ioerr(self, what):
        #IoErr answers for the last dos call, so this is asked before any other is made.
        code = self.doslib.IoErr()
        words = self.doslib.ERRORWORDS.get(code)
        return f"{what}, IoErr {code}{f' ({words})' if words else ''}."
    @norequesters
    def readfile(self, filepath):
        bufaddr = self.execlib.AllocMem(self.bufsize, self.execlib.MEMF_PUBLIC)
        try:
            filepathaddr = self.snip.getaddrstr(filepath)
            fh = self.doslib.Open(filepathaddr, self.doslib.MODE_OLDFILE)
            if not fh:
                raise ValueError(self._ioerr(f"Open() refused {filepath}"))
            data = bytearray()
            try:
                while True:
                    actualLength = self.doslib.Read(fh, bufaddr, self.bufsize)
                    #Unsigned, so it passes the zero test below and asks the read for 4 GB.
                    if actualLength == self.doslib.IOERROR:
                        raise IOError(self._ioerr(f"Read() failed on {filepath}"))
                    if not actualLength:
                        break
                    data += self.snip.packedreadmem(bufaddr, actualLength)
                    if actualLength < self.bufsize:
                        break
            finally:
                self.doslib.Close(fh)
            #A read spins the drive too, and DOS only stops it while the machine runs, which a debugger entry ends for good.
            self.flush(filepath.split(":", 1)[0] + ":" if ":" in filepath else "SYS:")
        finally:
            self.execlib.FreeMem(bufaddr, self.bufsize)
        return bytes(data)
    @norequesters
    def writefile(self, filepath, data):
        bufsize = min(self.bufsize, len(data))
        #AllocMem(0) answers NULL, and Open and Close alone are what make the empty file.
        bufaddr = self.execlib.AllocMem(bufsize, self.execlib.MEMF_PUBLIC) if bufsize else 0
        try:
            filepathaddr = self.snip.getaddrstr(filepath)
            fh = self.doslib.Open(filepathaddr, self.doslib.MODE_NEWFILE)
            if not fh:
                raise ValueError(self._ioerr(f"Open() refused {filepath}"))
            try:
                for offset in range(0, len(data), bufsize or 1):
                    remaining = len(data) - offset
                    stepsize = min(remaining, bufsize)
                    print(f"transferring offset {hex(offset)} remaining {hex(remaining)}", file=sys.stderr)
                    self.snip.packedwritemem(bufaddr, data[offset:offset + stepsize])
                    returnedLength = self.doslib.Write(fh, bufaddr, stepsize)
                    #A short count truncates the upload silently, and the error value is unsigned.
                    if returnedLength != stepsize:
                        raise IOError(self._ioerr(f"Write() to {filepath} failed {hex(offset)} bytes in" if returnedLength == self.doslib.IOERROR else f"Write() to {filepath} took {hex(returnedLength)} of {hex(stepsize)} bytes, {hex(offset)} in"))
            finally:
                closed = self.doslib.Close(fh)
            #Buffered writes flush here, so a full disk reaches us nowhere else. Pre-V36 answers None, which is not DOSFALSE.
            if closed == self.doslib.DOSFALSE:
                raise IOError(self._ioerr(f"Close() failed on {filepath}, so it was not written in full"))
            #Close() empties dos's buffers into the handler, which is not the handler having written them out. A debugger entry stops the machine for good, so this is the last chance.
            self.flush(filepath.split(":", 1)[0] + ":" if ":" in filepath else "SYS:")
        finally:
            if bufaddr:
                self.execlib.FreeMem(bufaddr, bufsize)
        return
    @norequesters
    def deletefile(self, filepath):
        if not self.doslib.DeleteFile(self.snip.getaddrstr(filepath)):
            raise IOError(self._ioerr(f"DeleteFile() refused {filepath}"))
        #The freed blocks and the directory update sit in the handler's buffers, and a halted machine never writes them out by itself.
        self.flush(filepath.split(":", 1)[0] + ":" if ":" in filepath else "SYS:")
        return
    def loadhunk(self, data):
        #LoadSeg, but from a hunk file on THIS machine, so a program need not reach an Amiga disk first.
        return self.executil.loadsegment(data) >> 2
    @norequesters
    def launch(self, path, outpath, exitcode, stacksize=8192, priority=0, cli=False, args="", seglist=None, hostdata=None, asshell=False):
        #A resident command arrives as a seglist already: it is shared and usually in ROM, so this must neither load it nor let dos unload it afterwards.
        #asshell: the caller reads cli_Module at the exit and unloads what it names, as a shell does, so a program that zeroes it to stay resident is kept.
        ours = seglist is None
        if not ours and self.doslib.version < 37:
            raise ValueError("running a resident command needs a dos that takes NP_Seglist, which is v37 and up.")
        #The output has to be open before the child can be dispatched, or it prints into pr_COS zero. Nothing runs until the caller resumes, so there is no window here to lose.
        if ours:
            seglist = self.loadhunk(hostdata) if hostdata is not None else self.doslib.LoadSeg(self.snip.getaddrstr(path))
            if not seglist:
                raise IOError(f"LoadSeg() failed on {path}.")
        fh = self.doslib.Open(self.snip.getaddrstr(outpath), self.doslib.MODE_NEWFILE)
        if not fh:
            #Read before the next dos call replaces it.
            inuse = self.doslib.IoErr() == self.doslib.ERROR_OBJECT_IN_USE
            if ours:
                self.doslib.UnLoadSeg(seglist)
            raise IOError(f"Open() failed on {outpath}" + (", which is in use: a program an earlier run started may still be writing it, so name another file with --output." if inuse else "."))
        name = path.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        #The shell's own line, arguments then a newline: ReadArgs and every C startup look for that newline, and d0 counts it.
        line = args + "\n"
        try:
            #37, not 36: NP_Arguments is documented as broken in V36, so a 36.x dos takes the wrapper like 34 does.
            if self.doslib.version >= 37:
                #NP_FreeSeglist has dos unload the program itself, whatever it did to cli_Module, so it is left off where the caller judges that instead.
                judged = asshell and cli and ours
                return (self._newproc(name, seglist, fh, exitcode, stacksize, priority, cli, line, ours and not judged), fh, (seglist, 0, 0) if judged else None)
            leftovers = self._oldproc(name, seglist, fh, exitcode, stacksize, priority, cli, line)
        except BaseException:
            self.doslib.Close(fh)
            if ours:
                self.doslib.UnLoadSeg(seglist)
            raise
        return (leftovers[0], fh, leftovers[1:])
    def _newproc(self, name, seglist, fh, exitcode, stacksize, priority, cli, line, freeseglist=True):
        #NP_CloseOutput is LEFT AT ITS DEFAULT OF TRUE so the child flushes and closes in its own context: MEASURED, the exit hook runs while output is still buffered, and closing that handle from another process writes the buffer at a stale position and scrambles the file.
        #With arguments, NP_Arguments hands the line over in a0/d0 and stuffs it into pr_CIS's buffer for ReadArgs; the autodoc forbids it with a NULL input, so NP_Input is left unset and dos opens NIL:. Without arguments, an explicit NULL input as before, since a launched tool has no console and nothing should wait on one.
        inputtag = (self.doslib.NP_Arguments, self.snip.getaddrstr(line)) if line != "\n" else (self.doslib.NP_Input, 0)
        tags = ((self.doslib.NP_Seglist, seglist), (self.doslib.NP_FreeSeglist, self.doslib.DOSTRUE if freeseglist else self.doslib.DOSFALSE),
                (self.doslib.NP_Output, fh), inputtag,
                #-1 is what stops dos putting a requester up when something fails: a launched process has no console to put one on, and Intuition takes a deadend alert rather than returning.
                (self.doslib.NP_WindowPtr, 0xFFFFFFFF), (self.doslib.NP_ConsoleTask, 0),
                (self.doslib.NP_Cli, self.doslib.DOSTRUE if cli else self.doslib.DOSFALSE),
                (self.doslib.NP_ExitCode, exitcode), (self.doslib.NP_Name, self.snip.getaddrstr(name)),
                (self.doslib.NP_StackSize, stacksize), (self.doslib.NP_Priority, priority),
                (self.doslib.TAG_DONE, 0))
        packed = b"".join(struct.pack(">II", tag, value) for (tag, value) in tags)
        process = self.doslib.CreateNewProc(self.snip.getaddr(packed, DIRKEPT))
        if not process:
            raise IOError(f"CreateNewProc() refused to start {name}.")
        return process
    #Each gets a buffer of its own: 1.3's Prompt, CD and Execute copy into cli_Prompt, cli_SetName and cli_CommandFile where they stand.
    CLIBSTRSIZE = 256
    def _wrapperblock(self, base, name, seglist, fh, exitcode, stacksize, line, slot):
        #Seglist header, code, command line, then the CLI structure and the BSTRs it points at: one allocation, so reap() has one thing to give back.
        #Every offset is derived rather than fixed, since the block holds absolute pointers into itself and a change to the code's length would otherwise silently move what they name.
        #A BSTR is a length byte then the characters, addressed as a BPTR, so each one starts on a longword.
        linebytes = line.encode("latin-1") + b"\0"
        argsoff = 8 + len(self._wrappercode(0, seglist, exitcode, linebytes, slot))
        clioff = (argsoff + len(linebytes) + 3) & ~3
        (setnameoff, nameoff, promptoff, fileoff) = (clioff + 64 + n * self.CLIBSTRSIZE for n in range(4))
        block = bytearray(fileoff + self.CLIBSTRSIZE)
        #A seglist is a length, the next segment's BPTR and then the code, and the BPTR names the next-segment longword rather than the block.
        block[0:8] = struct.pack(">II", len(block), 0)
        block[8:argsoff] = self._wrappercode(base + argsoff, seglist, exitcode, linebytes, slot)
        block[argsoff:argsoff + len(linebytes)] = linebytes
        #struct CommandLineInterface in 1.3's own field order: Result2, SetName, CommandDir, ReturnCode, CommandName, FailLevel, Prompt, StandardInput, CurrentInput, CommandFile, Interactive, Background, CurrentOutput, DefaultStack, StandardOutput, Module.
        #Background rather than Interactive, since nothing is going to answer a prompt, and DefaultStack alone is counted in longwords.
        #Module names the program, as a shell's does while a command runs: a startup that detaches or stays resident takes its segments from there.
        block[clioff:setnameoff] = struct.pack(">16I", 0, (base + setnameoff) >> 2, 0, 0, (base + nameoff) >> 2, 10, (base + promptoff) >> 2,
                                               0, 0, (base + fileoff) >> 2, self.doslib.DOSFALSE, self.doslib.DOSTRUE,
                                               fh, stacksize // 4, fh, seglist)
        block[nameoff:nameoff + len(name) + 1] = bytes([len(name)]) + name.encode("latin-1")
        #The prompt 1.3's own CLIs start with, so a shell run in this one numbers its prompt as theirs do.
        block[promptoff:promptoff + 5] = b"\x04%N> "
        return (bytes(block), clioff)
    def _wrappercode(self, args, seglist, exitcode, linebytes, slot):
        #pr_ReturnAddr kept, then set just above the return address the jsr pushes, as the 1.3 CLI leaves it: a startup that exits through it (SetPatch 1.34's) otherwise pops this frame and takes our code for its data.
        #a0 and d0 are the shell's own entry convention, and a startup taking the CLI branch writes its terminator back over the newline, so that buffer has to be ours and writable.
        #The number goes back before the hook, which a detached child may never get past, as 34.5's own G_START gives its number back just before its teardown; the hook sees the d0 the program returned, as NP_ExitCode does, and the rts goes on into dos's teardown.
        returnaddr = self.doslib.pr_ReturnAddr
        return (struct.pack(">HHHHhHHhHHH", 0x2C78, 4, 0x93C9, 0x4EAE, self.execlib.LVOFindTask, 0x2440, 0x45EA, returnaddr, 0x2F12, 0x2F0A, 0x248F)
                + b"".join(struct.pack(">HI", op, value) for (op, value) in ((0x41F9, args), (0x203C, len(linebytes) - 1), (0x4EB9, (seglist << 2) + 4)))
                + struct.pack(">HH", 0x245F, 0x249F)
                + b"".join(struct.pack(">HI", op, value) for (op, value) in ([(0x42B9, slot)] if slot else []) + [(0x4EB9, exitcode)]) + b"\x4e\x75")
    def _oldproc(self, name, seglist, fh, exitcode, stacksize, priority, cli, line):
        #CreateProc has no exit hook and no way to hand the child a stream or a CLI, so the program is reached through a seglist of our own and the fields are poked once it exists. A running system could not poke them, the child being dispatchable the moment CreateProc returns; here nothing runs until the caller resumes.
        #The CLI number is chosen before the process exists, so a full table fails the launch instead of leaving a child that has none.
        (number, slot) = self._freecli() if cli else (0, 0)
        #Built once against a base of zero only to learn its size, since the allocation has to exist before the pointers into it can be resolved.
        (block, clioff) = self._wrapperblock(0, name, seglist, fh, exitcode, stacksize, line, slot)
        wrapper = self.execlib.AllocMem(len(block), self.execlib.MEMF_PUBLIC)
        if not wrapper:
            raise MemoryError(f"AllocMem() failed for the {len(block)}-byte launch wrapper.")
        try:
            (block, clioff) = self._wrapperblock(wrapper, name, seglist, fh, exitcode, stacksize, line, slot)
            self.snip.verifiedwritemem(wrapper, block)
            #The wrapper is the first code the new process runs.
            self.execlib.ClearCacheU()
            msgport = self.doslib.CreateProc(self.snip.getaddrstr(name), priority, (wrapper + 4) >> 2, stacksize)
            if not msgport:
                raise IOError(f"CreateProc() refused to start {name}.")
        except BaseException:
            self.execlib.FreeMem(wrapper, len(block))
            raise
        process = msgport - self.doslib.pr_MsgPort
        self.amiga.poke32(process + self.doslib.pr_CIS, 0)
        self.amiga.poke32(process + self.doslib.pr_COS, fh)
        self.amiga.poke32(process + self.doslib.pr_ConsoleTask, 0)
        #-1 for the reason NP_WindowPtr gets it above: no console, so a requester is a deadend alert.
        self.amiga.poke32(process + self.doslib.pr_WindowPtr, 0xFFFFFFFF)
        #Only when asked, matching NP_Cli rather than going further: a startup reads pr_CLI to decide it was not launched from Workbench, and MEASURED on 34.5 that test is a tst.l, never a dereference.
        if cli:
            self.amiga.poke32(process + self.doslib.pr_CLI, (wrapper + clioff) >> 2)
            self.amiga.poke32(process + self.doslib.pr_TaskNum, number)
            self.amiga.poke32(slot, msgport)
        return (process, seglist, wrapper, len(block))
    def _freecli(self):
        #The first free slot of the CLI table. It stays free until the caller fills it, since none of the calls in between waits and so no other task runs.
        root = self.amiga.peek32(self.doslib.base + self.doslib.dl_Root)
        table = self.amiga.peek32(root + self.doslib.rn_TaskArray) << 2
        size = self.amiga.peek32(table)
        for (number, port) in enumerate(struct.unpack(f">{size}I", self.amiga.readmem(table + 4, 4 * size)), 1):
            if not port:
                return (number, table + 4 * number)
        raise IOError(f"All {size} CLI numbers are taken.")
    def reap(self, leftovers, module=None):
        #Only once the child is gone: it returns THROUGH the wrapper, and the seglist is its own code.
        #module: cli_Module as the program left it, which a shell unloads, zero where it stays resident; without it the seglist goes.
        (seglist, wrapper, wrappersize) = leftovers
        if wrapper:
            self.execlib.FreeMem(wrapper, wrappersize)
        if (unload := seglist if module is None else module):
            self.doslib.UnLoadSeg(unload)
        return
    def sendpacket(self, replyport, handlerport, action, arg1, res2=False):
        #res2: (Res1, Res2) instead of Res1 alone.
        msg = self.execlib.AllocMem(68, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        pkt = msg+20
        self.amiga.poke32(msg+self.execlib.ln_Name, pkt)
        self.amiga.poke32(pkt+self.doslib.dp_Link, msg)
        self.amiga.poke32(pkt+self.doslib.dp_Port, replyport)
        self.amiga.poke32(pkt+self.doslib.dp_Type, action)
        self.amiga.poke32(pkt+self.doslib.dp_Arg1, arg1)
        self.execlib.PutMsg(handlerport, msg)
        self.execlib.WaitPort(replyport)
        self.execlib.GetMsg(replyport)
        (res1, error) = (self.amiga.peek32(pkt+self.doslib.dp_Res1), self.amiga.peek32(pkt+self.doslib.dp_Res2))
        self.execlib.FreeMem(msg, 68)
        return (res1, error) if res2 else res1
    @norequesters
    def deviceproc(self, name):
        #For a caller whose requesters are still on: DOS asks for a name it has no handler for as a volume to insert.
        return self.doslib.DeviceProc(self.snip.getaddrstr(name))
    def flush(self, filesystem, port=None, ask=False):
        #There is no dos.library veneer for this in any version, so the packet is the only route, and it is the same one on v33 as on v40 and AROS.
        #The reply is the handler saying it has finished: settlement cannot be observed from outside, since the motor is latched inside the drive and the CIA only reports the last commanded level.
        #ask: None instead of a flush on a validating volume, which holds the flush until it is done and can have nothing waiting to be written.
        if not self.execlib.is_process():
            print("flush skipped, as ThisTask is not a Process.", file=sys.stderr)
            return self.doslib.DOSFALSE
        handlerport = port or self.doslib.DeviceProc(self.snip.getaddrstr(filesystem))
        if not handlerport:
            print(f"DeviceProc failed for {filesystem}, so nothing was flushed.", file=sys.stderr)
            return self.doslib.DOSFALSE
        msgport = self.execlib.createmsgport()
        if not msgport:
            print("createmsgport() failed.", file=sys.stderr)
            return self.doslib.DOSFALSE
        info = self.execlib.AllocMem(self.doslib.id_sizeof, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR) if ask else 0
        try:
            if info and self.sendpacket(msgport, handlerport, self.doslib.ACTION_DISK_INFO, info >> 2) and self.amiga.peek32(info + self.doslib.id_DiskState) == self.doslib.ID_VALIDATING:
                return None
            return self.sendpacket(msgport, handlerport, self.doslib.ACTION_FLUSH, 0)
        finally:
            if info:
                self.execlib.FreeMem(info, self.doslib.id_sizeof)
            self.execlib.deletemsgport(msgport)
    @norequesters
    def inhibit(self, filesystem, flag):
        #Settled before an Inhibit too: a handler still reading a disk something else gave back would keep the old disk's books.
        if flag != self.doslib.DOSFALSE:
            self.settle(filesystem)
        filesystemaddr = self.snip.getaddrstr(filesystem)
        if self.execlib.version >= 36:
            success = self.doslib.Inhibit(filesystemaddr, flag)
        else:
            handlerport = self.doslib.DeviceProc(filesystemaddr)
            if not handlerport:
                print("DeviceProc failed.", file=sys.stderr)
                return self.doslib.DOSFALSE
            msgport = self.execlib.createmsgport()
            if not msgport:
                print("createmsgport() failed.", file=sys.stderr)
                return self.doslib.DOSFALSE
            print(f"msgport: {hex(msgport)}", file=sys.stderr)
            success = self.sendpacket(msgport, handlerport, self.doslib.ACTION_INHIBIT, flag)
            self.execlib.deletemsgport(msgport)
        #A release lets the handler validate and write again, and this is where that lands rather than in whatever stops the machine next.
        if flag == self.doslib.DOSFALSE and success:
            self.settle(filesystem)
            self.flush(filesystem)
        return success
    def settle(self, filesystem, port=None):
        #An Inhibit lifted is not a disk taken back: 1.3's handler reads the disk only after answering, saying BUSY meanwhile, and at a park the machine runs only inside a call that waits (MEASURED in fs-uae: an Open straight after failed with "not a DOS disk").
        #So the handler is asked between Delay()s until it stops saying BUSY; from 2.04 on the first answer ends it.
        handlerport = port or self.doslib.DeviceProc(self.snip.getaddrstr(filesystem))
        if not handlerport:
            return
        msgport = self.execlib.createmsgport()
        if not msgport:
            return
        info = self.execlib.AllocMem(self.doslib.id_sizeof, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        try:
            #id_DiskState, id_DiskType and id_VolumeNode in one read, as each read is a call.
            ask = lambda: struct.unpack_from(">8xI12xII", self.amiga.readmem(info, 32)) if self.sendpacket(msgport, handlerport, self.doslib.ACTION_DISK_INFO, info >> 2) else None
            answer = None
            for attempt in range(self.SETTLETRIES if info else 0):
                answer = ask()
                if answer is None or answer[1] != self.doslib.ID_BUSY:
                    break
                self.doslib.Delay(self.SETTLETICKS)
            #A validating volume holds a flush until it is done and answers Info with ID_VALIDATING, as 1.3's does for seconds after an Inhibit is lifted, so it is waited out, aloud.
            #Only a DOS disk validates: 3.2.2's handler answered ID_VALIDATING for ten minutes of a disk that is none, typed by its own first long.
            #And only a volume: 1.3's handler answers ID_VALIDATING for good of an FFS floppy, a DOS disk by its first long, and gives it no volume node.
            began = None
            while answer is not None and answer[0] == self.doslib.ID_VALIDATING and answer[1] >> 8 == self.doslib.ID_DOS_DISK >> 8 and answer[2]:
                if began is None:
                    began = time.monotonic()
                    print(f"{filesystem or 'A volume'} is validating; waiting for it to finish.", file=sys.stderr)
                self.doslib.Delay(self.VALIDTICKS)
                answer = ask()
            if began is not None:
                print(f"{filesystem or 'It'} finished validating after {time.monotonic() - began:.1f}s.", file=sys.stderr)
        finally:
            if info:
                self.execlib.FreeMem(info, self.doslib.id_sizeof)
            self.execlib.deletemsgport(msgport)
        return
    def inhibited(self, port):
        #Whether a handler says BUSY of its disk, as one inhibited does.
        (msgport, info) = (self.execlib.createmsgport(), self.execlib.AllocMem(self.doslib.id_sizeof, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR))
        self.sendpacket(msgport, port, self.doslib.ACTION_DISK_INFO, info >> 2)
        kind = self.amiga.peek32(info + self.doslib.id_DiskType)
        self.execlib.FreeMem(info, self.doslib.id_sizeof)
        self.execlib.deletemsgport(msgport)
        return kind == self.doslib.ID_BUSY
    def inhibitport(self, port, flag):
        #inhibit() by the handler's own port: while a lock keeps an inhibited filesystem's volume in DOS's list, a volume of the device's name answers for that name and the packet never reaches the handler. Returns Res1 and Res2.
        if flag != self.doslib.DOSFALSE:
            self.settle(None, port)
            #A filesystem with writes still in its buffers refuses an Inhibit (3.2.2's FFS with "in use", 1.3's with 31) until they are out, so it is told to write them now; 1.3's answers a flush FALSE and does it all the same.
            self.flush(None, port)
        msgport = self.execlib.createmsgport()
        if not msgport:
            return (self.doslib.DOSFALSE, 0)
        try:
            (success, error) = self.sendpacket(msgport, port, self.doslib.ACTION_INHIBIT, flag, res2=True)
        finally:
            self.execlib.deletemsgport(msgport)
        if flag == self.doslib.DOSFALSE and success:
            self.settle(None, port)
            self.flush(None, port)
        return (success, error)
    def bstr(self, bptr):
        #A BCPL string: a length byte at bptr<<2, then that many characters, and no terminator.
        if not bptr:
            return ""
        addr = bptr << 2
        length = self.amiga.peek8(addr)
        return self.amiga.readmem(addr + 1, length).decode("latin-1") if length else ""
    def cstr(self, addr, limit=64):
        if not addr:
            return ""
        return self.amiga.readmem(addr, limit).split(b"\0")[0].decode("latin-1")
    def _handlername(self, port):
        #dn_Task is the handler's MsgPort, and mp_SigTask is the Process behind it. A zero means the handler has never been started, which is what DeviceProc on that name would do.
        if not port:
            return ""
        task = self.amiga.peek32(port + self.execlib.mp_SigTask)
        return self.cstr(self.amiga.peek32(task + self.execlib.ln_Name)) if task else ""
    def _dosdetail(self, node, kind):
        #Whichever member of the union at offset 16 this node's type says is there: a handler or assign target as text, a volume's DateStamp as its three counts.
        if kind == self.doslib.DLT_DEVICE:
            return (self.bstr(self.amiga.peek32(node + self.doslib.dol_Handler)), None)
        if kind in (self.doslib.DLT_DIRECTORY, self.doslib.DLT_LATE, self.doslib.DLT_NONBINDING):
            return (self.cstr(self.amiga.peek32(node + self.doslib.dol_AssignName)), None)
        if kind == self.doslib.DLT_VOLUME:
            return ("", struct.unpack(">3l", self.amiga.readmem(node + self.doslib.dol_VolumeDate, 12)))
        return ("", None)
    def devicelist(self):
        #Peeks only, on purpose: this is the one listing that answers on a machine whose ThisTask is not a Process and so cannot call dos.library at all.
        amiga = self.amiga
        root = amiga.peek32(self.doslib.base + self.doslib.dl_Root)
        info = amiga.peek32(root + self.doslib.rn_Info) << 2
        node = amiga.peek32(info + self.doslib.di_DevInfo) << 2
        (entries, seen) = ([], set())
        while node and node not in seen:
            seen.add(node)
            kind = amiga.peek32(node + self.doslib.dol_Type)
            port = amiga.peek32(node + self.doslib.dol_Task)
            (detail, date) = self._dosdetail(node, kind)
            entries.append({
                "node": node,
                "type": kind,
                "name": self.bstr(amiga.peek32(node + self.doslib.dol_Name)),
                "task": port,
                "process": self._handlername(port),
                "lock": amiga.peek32(node + self.doslib.dol_Lock),
                "detail": detail,
                "date": date,
            })
            node = amiga.peek32(node + self.doslib.dol_Next) << 2
        #A list that points back into itself is memory damage, which is exactly the state this gets pointed at, so say so rather than walking it forever.
        return (entries, bool(node))
    def _assignlocks(self, entry):
        #Each directory's lock, its handler's port and its volume's node. The ones ADDed to it hang off dol_List as struct AssignList, al_Next and al_Lock, which 1.x does not have.
        (locks, more) = ([entry["lock"]], self.amiga.peek32(entry["node"] + self.doslib.dol_List) if self.doslib.version >= 36 else 0)
        while more:
            (more, lock) = struct.unpack(">2L", self.amiga.readmem(more, 8))
            locks.append(lock)
        return [(lock, *struct.unpack(">2L", self.amiga.readmem((lock << 2) + self.doslib.fl_Task, 8))) for lock in locks if lock]
    def _assignpath(self, name, lock, room):
        #None where DOS cannot say, as of a disk that is in no drive.
        if self.doslib.version >= 36:
            return self.cstr(room, self.doslib.FIB_SIZEOF) if self.doslib.NameFromLock(lock, room, self.doslib.FIB_SIZEOF) else None
        #1.x has no NameFromLock, so the path is climbed to, by a lock of our own, since nothing there holds the assign's while the machine runs.
        (lock, names) = (self.doslib.Lock(self.snip.getaddrstr(f"{name}:"), self.doslib.ACCESS_READ), [])
        while lock:
            names.append(self._fibentry(room)["name"] if self.doslib.Examine(lock, room) else None)
            parent = self.doslib.ParentDir(lock) if names[-1] else 0
            self.doslib.UnLock(lock)
            lock = parent
        return f"{names[-1]}:{'/'.join(reversed(names[:-1]))}" if names and names[-1] else None
    @norequesters
    def assignlist(self):
        #devicelist() with every plain assign's directories by name, under "targets".
        (doslib, flags) = (self.doslib, self.doslib.LDF_READ | self.doslib.LDF_ASSIGNS)
        room = self.execlib.AllocMem(doslib.FIB_SIZEOF, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        if not room:
            raise BufferError(f"could not allocate {doslib.FIB_SIZEOF} bytes for a FileInfoBlock.")
        try:
            #Held as C:Assign holds it, since naming a lock lets the machine run and dos frees an assign's locks with it.
            if doslib.version >= 36:
                doslib.LockDosList(flags)
            try:
                (entries, looped) = self.devicelist()
                volumes = {entry["node"]: entry["name"] for entry in entries if entry["type"] == doslib.DLT_VOLUME}
                #Every lock read before the first is named, for 1.x, where nothing holds the list.
                assigns = [(entry, self._assignlocks(entry)) for entry in entries if entry["type"] == doslib.DLT_DIRECTORY]
                for (entry, locks) in assigns:
                    #A lock of 0 is the boot volume's root.
                    entry["targets"] = [self._assignpath(entry["name"], lock, room) or f"{volumes.get(volume << 2, '?')}: (not mounted)" for (lock, _, volume) in locks] or ["SYS:"]
            finally:
                if doslib.version >= 36:
                    doslib.UnLockDosList(flags)
            #Naming one may start a floppy's motor, which its handler stops only while the machine runs.
            for port in {port for (_, locks) in assigns for (_, port, _) in locks}:
                self.flush(None, port, ask=True)
        finally:
            self.execlib.FreeMem(room, doslib.FIB_SIZEOF)
        return (entries, looped)
    def residentlist(self):
        #Peeks only, like devicelist(): the shell finds a command here before it looks at the path, and this
        #is the only way to see that from outside, since nothing answers a "list them all" call.
        amiga = self.amiga
        root = amiga.peek32(self.doslib.base + self.doslib.dl_Root)
        info = amiga.peek32(root + self.doslib.rn_Info) << 2
        node = amiga.peek32(info + self.doslib.di_NetHand) << 2
        (entries, seen) = ([], set())
        while node and node not in seen:
            seen.add(node)
            #One read a node rather than a peek a field, which is what makes this bearable on a slow link.
            head = amiga.readmem(node, self.doslib.seg_Name + 32)
            (nxt, uc, seg) = struct.unpack_from(">3L", head, self.doslib.seg_Next)
            length = head[self.doslib.seg_Name]
            name = head[self.doslib.seg_Name + 1:self.doslib.seg_Name + 1 + length].decode("latin-1") if 1 <= length <= 30 else ""
            entries.append({"node": node, "uc": uc, "seg": seg, "name": name})
            node = nxt << 2
        return (entries, bool(node))
    def findresident(self, name):
        #Walked rather than asked through FindSegment: a walk is one round trip a node where a library call
        #is one whole call, and on a distant link that is seconds against tens of seconds.
        for entry in self.residentlist()[0]:
            if entry["name"].lower() == name.lower():
                return entry
        return None
    def addresident(self, path, name=None, force=False):
        #The pure bit is the file's own claim to be re-entrant, and making a non-re-entrant command resident
        #is how a system corrupts itself on its second invocation, so it is checked before anything is loaded.
        #force SKIPS the Examine rather than ignoring its answer: it is five library calls, which is nothing
        #at home and the better part of a minute over a distant link, and the answer is not used once the gate is gone.
        #None therefore means unchecked, which is not the same as checked and found pure, and the caller says so.
        #AddSegment is dos 36; 1.3's jump table ends at Execute (-222), so on 1.3 the call would run off it rather than refuse.
        if self.doslib.version < 36:
            raise ValueError(f"dos v{self.doslib.version} has no AddSegment; make it resident with the Amiga's own C:Resident.")
        pure = None
        if not force:
            (itself, _) = self.listdir(path)
            pure = bool(itself["protection"] & self.doslib.FIBF_PURE)
            if not pure:
                raise ValueError(f"{path} is not marked pure, so making it resident would break on its second use; pass --force to do it anyway.")
        name = name or path.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        seglist = self.doslib.LoadSeg(self.snip.getaddrstr(path))
        if not seglist:
            raise IOError(f"LoadSeg() failed on {path}.")
        if not self.doslib.AddSegment(self.snip.getaddrstr(name), seglist, 0):
            self.doslib.UnLoadSeg(seglist)
            raise IOError(f"AddSegment() refused {name}.")
        return (name, seglist, pure)
    #1.3 has none of dos's assign calls, and builds these nodes with BCPL's getvec: upb+1 longs after a longword holding the whole allocation's size.
    #MEASURED 2026-09-25: C:Assign's node is getvec(10), 48 with its header, and 2.x's AllocVec lays out the same, so either side frees the other's.
    def _getvec(self, upb):
        size = (upb + 2) * 4
        block = self.execlib.AllocMem(size, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        self.amiga.poke32(block, size)
        return block + 4
    def _freevec(self, vec):
        self.execlib.FreeMem(vec - 4, self.amiga.peek32(vec - 4))
    def _findentry(self, name, kinds=None):
        #The first node of that name, of one of those types if given, with the longword naming it so it can be unlinked, and its type. DOS compares names without regard to case.
        root = self.amiga.peek32(self.doslib.base + self.doslib.dl_Root)
        link = (self.amiga.peek32(root + self.doslib.rn_Info) << 2) + self.doslib.di_DevInfo
        node = self.amiga.peek32(link) << 2
        while node:
            if self.bstr(self.amiga.peek32(node + self.doslib.dol_Name)).lower() == name.lower():
                kind = self.amiga.peek32(node + self.doslib.dol_Type)
                if kinds is None or kind in kinds:
                    return (node, link, kind)
            link = node + self.doslib.dol_Next
            node = self.amiga.peek32(link) << 2
        return None
    def _findassign(self, name):
        found = self._findentry(name)
        if found and found[2] not in (self.doslib.DLT_DIRECTORY, self.doslib.DLT_LATE, self.doslib.DLT_NONBINDING):
            raise ValueError(f"{name}: is a {self.doslib.DEVICETYPES.get(found[2], found[2])}, not an assign.")
        return found[:2] if found else None
    def _lock(self, path):
        lock = self.doslib.Lock(self.snip.getaddrstr(path), self.doslib.ACCESS_READ)
        if not lock:
            raise FileNotFoundError(f"could not lock {path}.")
        return lock
    @norequesters
    def assign(self, name, target, kind="directory"):
        #kind is directory, late, path or add, which are Assign's own plain, DEFER, PATH and ADD.
        name = name.rstrip(":")
        if self.doslib.version >= 36:
            if kind in ("late", "path"):
                call = self.doslib.AssignLate if kind == "late" else self.doslib.AssignPath
                if not call(self.snip.getaddrstr(name), self.snip.getaddrstr(target)):
                    raise IOError(f"dos refused to assign {name}: to {target}, IoErr {self.doslib.IoErr()}.")
                return
            lock = self._lock(target)
            #ADD on a name nobody assigned makes it, as C:Assign's does.
            adding = kind == "add" and self._findentry(name, (self.doslib.DLT_DIRECTORY, self.doslib.DLT_LATE, self.doslib.DLT_NONBINDING))
            call = self.doslib.AssignAdd if adding else self.doslib.AssignLock
            if not call(self.snip.getaddrstr(name), lock):
                self.doslib.UnLock(lock)
                raise IOError(f"dos refused to add {target} to {name}:." if adding else f"dos refused to assign {name}: to {target}, IoErr {self.doslib.IoErr()}.")
            return
        if kind != "directory":
            raise ValueError(f"dos v{self.doslib.version} has directory assigns only; LATE, PATH and ADD came with dos 36.")
        lock = self._lock(target)
        task = self.amiga.peek32((lock << 2) + self.doslib.fl_Task)
        #Found after the Lock, which is a packet the rest of the machine runs during, and nothing below is a call, so the list cannot change under the pokes.
        found = self._findassign(name)
        if found:
            #Replaced where it stands, as 1.3's own Assign does to a name already assigned.
            (node, _) = found
            old = self.amiga.peek32(node + self.doslib.dol_Lock)
            self.amiga.poke32(node + self.doslib.dol_Task, task)
            self.amiga.poke32(node + self.doslib.dol_Lock, lock)
            if old:
                self.doslib.UnLock(old)
            return
        bstr = bytes([len(name)]) + name.encode("latin-1")
        namevec = self._getvec(len(bstr) // 4)
        node = self._getvec(10)
        self.snip.verifiedwritemem(namevec, bstr)
        root = self.amiga.peek32(self.doslib.base + self.doslib.dl_Root)
        head = (self.amiga.peek32(root + self.doslib.rn_Info) << 2) + self.doslib.di_DevInfo
        self.snip.verifiedwritemem(node, struct.pack(">IIII", self.amiga.peek32(head), self.doslib.DLT_DIRECTORY, task, lock))
        self.amiga.poke32(node + self.doslib.dol_Name, namevec >> 2)
        #Linked last, at the head as C:Assign links, so nothing can reach the node before it is whole.
        self.amiga.poke32(head, node >> 2)
    @norequesters
    def unassign(self, name, target=None):
        #With a target, only that directory comes out of a multi-directory assign, which is dos 36's RemAssignList and has no 1.3 form.
        name = name.rstrip(":")
        found = self._findassign(name)
        if not found:
            raise FileNotFoundError(f"{name}: is not assigned.")
        if self.doslib.version >= 36:
            if target is None:
                ok = self.doslib.AssignLock(self.snip.getaddrstr(name), 0)
            else:
                lock = self._lock(target)
                ok = self.doslib.RemAssignList(self.snip.getaddrstr(name), lock)
                self.doslib.UnLock(lock)
            if not ok:
                raise IOError(f"dos refused to remove {name}:{f' {target}' if target else ''}, IoErr {self.doslib.IoErr()}.")
            return
        if target is not None:
            raise ValueError(f"dos v{self.doslib.version} has no multi-directory assigns to take one directory out of.")
        (node, link) = found
        #Unlinked before anything is given back, so nothing reaches a node that is being freed.
        self.amiga.poke32(link, self.amiga.peek32(node + self.doslib.dol_Next))
        lock = self.amiga.peek32(node + self.doslib.dol_Lock)
        if lock:
            self.doslib.UnLock(lock)
        namebptr = self.amiga.peek32(node + self.doslib.dol_Name)
        if namebptr:
            self._freevec(namebptr << 2)
        self._freevec(node)
    #A MountList keyword's DosEnvec slot, and what both ROMs' own Mount fill in for a keyword an entry leaves out, MEASURED 2026-09-25. 17 and 18 are 2.x's Baud and Control, which 1.3's filesystem never reads.
    ENVECSLOTS = {"surfaces": 3, "blockspertrack": 5, "reserved": 6, "interleave": 8, "lowcyl": 9, "highcyl": 10, "buffers": 11, "bufmemtype": 12, "maxtransfer": 13, "mask": 14, "bootpri": 15, "dostype": 16, "baud": 17}
    ENVECDEFAULTS = (18, 128, 0, 0, 1, 0, 2, 0, 0, 0, 0, 5, 3, 0x7FFFFFFF, 0xFFFFFFFE, 0, 0x444F5300, 1200, 0)
    NODEKEYWORDS = ("device", "unit", "flags", "handler", "filesystem", "stacksize", "priority", "globvec", "mount")
    @norequesters
    def mount(self, name, entry):
        #entry is a parsemountlist() entry's keywords. A Device entry is a filesystem, built by MakeDosNode as an autoboot driver builds one; a Handler entry has no exec device to name, so its node is built here.
        #Upper case, as every ROM's C:Mount names the node; bytes.upper() folds ASCII only, as 1.3's and 2.04's do.
        name = name.rstrip(":").encode("latin-1").upper().decode("latin-1")
        if self._findentry(name, (self.doslib.DLT_DEVICE, self.doslib.DLT_DIRECTORY, self.doslib.DLT_LATE, self.doslib.DLT_NONBINDING)):
            raise ValueError(f"{name}: is already in DOS's list.")
        unknown = sorted(set(entry) - set(self.ENVECSLOTS) - set(self.NODEKEYWORDS))
        if unknown:
            raise ValueError(f"{name}:'s entry has {', '.join(unknown)}, which this does not handle.")
        if "device" not in entry and "handler" not in entry:
            raise ValueError(f"{name}:'s entry names neither a Device nor a Handler.")
        #What C:Mount gives such a node's GlobVec is unmeasured, so it is refused rather than guessed.
        if "device" in entry and "handler" in entry:
            raise ValueError(f"{name}:'s entry names both a Device and a Handler, which this does not handle.")
        missing = [key for key in ("surfaces", "blockspertrack", "lowcyl", "highcyl") if key not in entry] if "device" in entry else []
        if missing:
            raise ValueError(f"{name}:'s entry has no {', '.join(missing)}, which a filesystem cannot do without.")
        def number(key, default=0):
            text = entry.get(key)
            return default if text is None else int(text, 16) if text.lower().startswith("0x") else int(text)
        def bstrvec(text):
            bstr = bytes([len(text)]) + text.encode("latin-1")
            vec = self._getvec(len(bstr) // 4)
            self.snip.verifiedwritemem(vec, bstr)
            return vec >> 2
        #Loaded first, so a failure leaves nothing behind to give back.
        seglist = 0
        if "filesystem" in entry:
            seglist = self.doslib.LoadSeg(self.snip.getaddrstr(entry["filesystem"]))
            if not seglist:
                raise IOError(f"LoadSeg() failed on {entry['filesystem']}.")
        base = self.execlib.OldOpenLibrary(self.snip.getaddrstr("expansion.library"))
        expansion = ExpansionLibrary(debugger=self.amiga, base=base, execlib=self.execlib)
        try:
            if "device" in entry:
                envec = list(self.ENVECDEFAULTS)
                for (key, slot) in self.ENVECSLOTS.items():
                    envec[slot] = number(key, envec[slot]) & 0xFFFFFFFF
                #Mount leaves a missing Unit at -2, which no device opens, so this takes 0 instead.
                packet = struct.pack(f">4I{len(envec)}I", self.snip.getaddrstr(name), self.snip.getaddrstr(entry["device"]), number("unit"), number("flags"), *envec)
                block = self.execlib.AllocMem(len(packet), self.execlib.MEMF_PUBLIC)
                try:
                    self.snip.verifiedwritemem(block, packet)
                    node = expansion.MakeDosNode(block)
                finally:
                    self.execlib.FreeMem(block, len(packet))
                if not node:
                    if seglist:
                        self.doslib.UnLoadSeg(seglist)
                    raise IOError("MakeDosNode() failed, which only running out of memory does.")
            else:
                node = self._getvec(10)
                self.amiga.poke32(node + self.doslib.dol_Name, bstrvec(name))
                self.amiga.poke32(node + self.doslib.dol_Handler, bstrvec(entry["handler"]))
                #C:Mount's defaults for a handler, MEASURED on both ROMs: a BCPL handler that names no GlobVec shares dos's own, as a BPTR.
                self.amiga.poke32(node + self.doslib.dn_StackSize, 600)
                self.amiga.poke32(node + self.doslib.dn_Priority, 10)
                self.amiga.poke32(node + self.doslib.dn_GlobalVec, self.amiga.peek32(self.doslib.base + self.doslib.dl_GV) >> 2)
            if seglist:
                self.amiga.poke32(node + self.doslib.dn_SegList, seglist)
            for (key, field) in (("stacksize", self.doslib.dn_StackSize), ("priority", self.doslib.dn_Priority), ("globvec", self.doslib.dn_GlobalVec)):
                if key in entry:
                    self.amiga.poke32(node + field, number(key) & 0xFFFFFFFF)
            if not expansion.AddDosNode(number("bootpri"), expansion.ADNF_STARTPROC if number("mount") else 0, node):
                raise IOError("AddDosNode() failed, which only a missing dos.library does.")
        finally:
            self.execlib.CloseLibrary(base)
        return node
    def _fibentry(self, fib):
        #The whole block in one read rather than a peek per field, which is six round trips an entry otherwise.
        block = self.snip.verifiedreadmem(fib, self.doslib.FIB_SIZEOF)
        (kind,) = struct.unpack_from(">l", block, self.doslib.fib_DirEntryType)
        (protection, size) = (struct.unpack_from(">L", block, self.doslib.fib_Protection)[0], struct.unpack_from(">L", block, self.doslib.fib_Size)[0])
        (days, minute, tick) = struct.unpack_from(">3l", block, self.doslib.fib_Date)
        name = block[self.doslib.fib_FileName:self.doslib.fib_Protection].split(b"\0")[0].decode("latin-1")
        comment = block[self.doslib.fib_Comment:self.doslib.fib_Reserved].split(b"\0")[0].decode("latin-1")
        return {"name": name, "type": kind, "protection": protection, "size": size, "days": days, "minute": minute, "tick": tick, "comment": comment}
    @norequesters
    def listdir(self, path):
        #Examine fills the block for the lock itself, ExNext walks what is under it; there is no packet that answers a whole listing.
        #Answers the locked object and its entries, so a lock on a plain file comes back as itself with nothing under it.
        fib = self.execlib.AllocMem(self.doslib.FIB_SIZEOF, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        if not fib:
            raise BufferError(f"could not allocate {self.doslib.FIB_SIZEOF} bytes for a FileInfoBlock.")
        try:
            lock = self.doslib.Lock(self.snip.getaddrstr(path), self.doslib.ACCESS_READ)
            if not lock:
                raise FileNotFoundError(f"could not lock {path}.")
            try:
                if not self.doslib.Examine(lock, fib):
                    raise IOError(f"Examine() failed on {path}.")
                itself = self._fibentry(fib)
                if itself["type"] <= 0:
                    return (itself, [])
                entries = []
                while self.doslib.ExNext(lock, fib):
                    entries.append(self._fibentry(fib))
                #Running out is the only benign way to end, so anything else means the listing is short and printing it whole would be a lie.
                if (err := self.doslib.IoErr()) != self.doslib.ERROR_NO_MORE_ENTRIES:
                    raise IOError(f"ExNext() stopped after {len(entries)} entries with IoErr {err}.")
                return (itself, entries)
            finally:
                self.doslib.UnLock(lock)
                #In the finally, not after it: every answer here returns from inside the try, and the drive spun either way.
                self.flush(path.split(":", 1)[0] + ":" if ":" in path else "SYS:")
        finally:
            self.execlib.FreeMem(fib, self.doslib.FIB_SIZEOF)
