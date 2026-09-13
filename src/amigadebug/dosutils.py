import struct
class DosUtils(object):
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        self.doslib = kwargs["doslib"]
        self.snip = kwargs["snippets"]
        self.bufsize = 0x10000
        return
    def readfile(self, filepath):
        bufaddr = self.execlib.AllocMem(self.bufsize, self.execlib.MEMF_PUBLIC)
        try:
            filepathaddr = self.snip.getaddrstr(filepath)
            fh = self.doslib.Open(filepathaddr, self.doslib.MODE_OLDFILE)
            if not fh:
                raise ValueError()
            data = bytearray()
            try:
                while True:
                    actualLength = self.doslib.Read(fh, bufaddr, self.bufsize)
                    #Unsigned, so it passes the zero test below and asks verifiedreadmem for 4 GB.
                    if actualLength == self.doslib.IOERROR:
                        raise IOError(f"Read() failed on {filepath}.")
                    if not actualLength:
                        break
                    data += self.snip.verifiedreadmem(bufaddr, actualLength)
                    if actualLength < self.bufsize:
                        break
            finally:
                self.doslib.Close(fh)
        finally:
            self.execlib.FreeMem(bufaddr, self.bufsize)
        return bytes(data)
    def writefile(self, filepath, data):
        bufsize = min(self.bufsize, len(data))
        #AllocMem(0) answers NULL, and Open and Close alone are what make the empty file.
        bufaddr = self.execlib.AllocMem(bufsize, self.execlib.MEMF_PUBLIC) if bufsize else 0
        try:
            filepathaddr = self.snip.getaddrstr(filepath)
            fh = self.doslib.Open(filepathaddr, self.doslib.MODE_NEWFILE)
            if not fh:
                raise ValueError()
            try:
                for offset in range(0, len(data), bufsize or 1):
                    remaining = len(data) - offset
                    stepsize = min(remaining, bufsize)
                    print(f"transferring offset {hex(offset)} remaining {hex(remaining)}")
                    self.snip.verifiedwritemem(bufaddr, data[offset:offset + stepsize])
                    returnedLength = self.doslib.Write(fh, bufaddr, stepsize)
                    #A short count truncates the upload silently, and the error value is unsigned.
                    if returnedLength != stepsize:
                        raise IOError(f"Write() to {filepath} took {hex(returnedLength)} of {hex(stepsize)} bytes.")
            finally:
                closed = self.doslib.Close(fh)
            #Buffered writes flush here, so a full disk reaches us nowhere else. Pre-V36 answers None, which is not DOSFALSE.
            if closed == self.doslib.DOSFALSE:
                raise IOError(f"Close() failed on {filepath}, so it was not written in full.")
            #Close() empties dos's buffers into the handler, which is not the handler having written them out. A debugger entry stops the machine for good, so this is the last chance.
            self.flush(filepath.split(":", 1)[0] + ":" if ":" in filepath else "SYS:")
        finally:
            if bufaddr:
                self.execlib.FreeMem(bufaddr, bufsize)
        return
    def launch(self, path, outpath, exitcode, stacksize=8192, priority=0, cli=False, args=""):
        #The output has to be open before the child can be dispatched, or it prints into pr_COS zero. Nothing runs until the caller resumes, so there is no window here to lose.
        seglist = self.doslib.LoadSeg(self.snip.getaddrstr(path))
        if not seglist:
            raise IOError(f"LoadSeg() failed on {path}.")
        fh = self.doslib.Open(self.snip.getaddrstr(outpath), self.doslib.MODE_NEWFILE)
        if not fh:
            self.doslib.UnLoadSeg(seglist)
            raise IOError(f"Open() failed on {outpath}.")
        name = path.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        #The shell's own line, arguments then a newline: ReadArgs and every C startup look for that newline, and d0 counts it.
        line = args + "\n"
        try:
            #37, not 36: NP_Arguments is documented as broken in V36, so a 36.x dos takes the wrapper like 34 does.
            if self.doslib.version >= 37:
                #NP_FreeSeglist has dos unload the program itself, so this path leaves nothing for reap().
                return (self._newproc(name, seglist, fh, exitcode, stacksize, priority, cli, line), fh, None)
            leftovers = self._oldproc(name, seglist, fh, exitcode, stacksize, priority, cli, line)
        except BaseException:
            self.doslib.Close(fh)
            self.doslib.UnLoadSeg(seglist)
            raise
        return (leftovers[0], fh, leftovers[1:])
    def _newproc(self, name, seglist, fh, exitcode, stacksize, priority, cli, line):
        #NP_CloseOutput is LEFT AT ITS DEFAULT OF TRUE so the child flushes and closes in its own context: MEASURED, the exit hook runs while output is still buffered, and closing that handle from another process writes the buffer at a stale position and scrambles the file.
        #With arguments, NP_Arguments hands the line over in a0/d0 and stuffs it into pr_CIS's buffer for ReadArgs; the autodoc forbids it with a NULL input, so NP_Input is left unset and dos opens NIL:. Without arguments, an explicit NULL input as before, since a launched tool has no console and nothing should wait on one.
        inputtag = (self.doslib.NP_Arguments, self.snip.getaddrstr(line)) if line != "\n" else (self.doslib.NP_Input, 0)
        tags = ((self.doslib.NP_Seglist, seglist), (self.doslib.NP_FreeSeglist, self.doslib.DOSTRUE),
                (self.doslib.NP_Output, fh), inputtag,
                #-1 is what stops dos putting a requester up when something fails: a launched process has no console to put one on, and Intuition takes a deadend alert rather than returning.
                (self.doslib.NP_WindowPtr, 0xFFFFFFFF), (self.doslib.NP_ConsoleTask, 0),
                (self.doslib.NP_Cli, self.doslib.DOSTRUE if cli else self.doslib.DOSFALSE),
                (self.doslib.NP_ExitCode, exitcode), (self.doslib.NP_Name, self.snip.getaddrstr(name)),
                (self.doslib.NP_StackSize, stacksize), (self.doslib.NP_Priority, priority),
                (self.doslib.TAG_DONE, 0))
        packed = b"".join(struct.pack(">II", tag, value) for (tag, value) in tags)
        process = self.doslib.CreateNewProc(self.snip.getaddr(packed))
        if not process:
            raise IOError(f"CreateNewProc() refused to start {name}.")
        return process
    #lea line.l,a0 / move.l #len,d0 / jsr program.l / jsr hook.l / rts.
    WRAPCODE = ">HIHIHIHIH"
    def _wrapperblock(self, base, name, seglist, fh, exitcode, stacksize, line):
        #Seglist header, code, command line, then the CLI structure and the BSTRs it points at: one allocation, so reap() has one thing to give back.
        #Every offset is derived rather than fixed, since the block holds absolute pointers into itself and a change to the code's length would otherwise silently move what they name.
        #A BSTR is a length byte then the characters, addressed as a BPTR, so each one starts on a longword.
        namebstr = bytes([len(name)]) + name.encode("ascii")
        linebytes = line.encode("ascii") + b"\0"
        argsoff = 8 + struct.calcsize(self.WRAPCODE)
        clioff = (argsoff + len(linebytes) + 3) & ~3
        nameoff = clioff + 64
        emptyoff = nameoff + ((len(namebstr) + 3) & ~3)
        block = bytearray(emptyoff + 4)
        #A seglist is a length, the next segment's BPTR and then the code, and the BPTR names the next-segment longword rather than the block.
        block[0:8] = struct.pack(">II", len(block), 0)
        #a0 and d0 are the shell's own entry convention, and a startup taking the CLI branch writes its terminator back over the newline, so that buffer has to be ours and writable.
        #The hook sees the d0 the program returned, exactly as NP_ExitCode does, and the rts goes on into dos's own teardown.
        block[8:argsoff] = struct.pack(self.WRAPCODE, 0x41F9, base + argsoff, 0x203C, len(linebytes) - 1,
                                       0x4EB9, (seglist << 2) + 4, 0x4EB9, exitcode, 0x4E75)
        block[argsoff:argsoff + len(linebytes)] = linebytes
        #struct CommandLineInterface in 1.3's own field order: Result2, SetName, CommandDir, ReturnCode, CommandName, FailLevel, Prompt, StandardInput, CurrentInput, CommandFile, Interactive, Background, CurrentOutput, DefaultStack, StandardOutput, Module.
        #Background rather than Interactive, since nothing is going to answer a prompt, and DefaultStack alone is counted in longwords.
        empty = (base + emptyoff) >> 2
        block[clioff:nameoff] = struct.pack(">16I", 0, empty, 0, 0, (base + nameoff) >> 2, 10, empty,
                                            0, 0, empty, self.doslib.DOSFALSE, self.doslib.DOSTRUE,
                                            fh, stacksize // 4, fh, 0)
        block[nameoff:nameoff + len(namebstr)] = namebstr
        return (bytes(block), clioff)
    def _oldproc(self, name, seglist, fh, exitcode, stacksize, priority, cli, line):
        #CreateProc has no exit hook and no way to hand the child a stream or a CLI, so the program is reached through a seglist of our own and the fields are poked once it exists. A running system could not poke them, the child being dispatchable the moment CreateProc returns; here nothing runs until the caller resumes.
        #Built once against a base of zero only to learn its size, since the allocation has to exist before the pointers into it can be resolved.
        (block, clioff) = self._wrapperblock(0, name, seglist, fh, exitcode, stacksize, line)
        wrapper = self.execlib.AllocMem(len(block), self.execlib.MEMF_PUBLIC)
        if not wrapper:
            raise MemoryError(f"AllocMem() failed for the {len(block)}-byte launch wrapper.")
        try:
            (block, clioff) = self._wrapperblock(wrapper, name, seglist, fh, exitcode, stacksize, line)
            self.snip.verifiedwritemem(wrapper, block)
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
        return (process, seglist, wrapper, len(block))
    def reap(self, leftovers):
        #Only once the child is gone: it returns THROUGH the wrapper, and the seglist is its own code.
        (seglist, wrapper, wrappersize) = leftovers
        self.execlib.FreeMem(wrapper, wrappersize)
        self.doslib.UnLoadSeg(seglist)
        return
    def sendpacket(self, replyport, handlerport, action, arg1):
        msg = self.execlib.AllocMem(68, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        pkt = msg+20
        self.amiga.poke32(msg+self.execlib.ln_Name, pkt)
        self.amiga.poke32(pkt+self.doslib.dp_Link, msg)
        self.amiga.poke32(pkt+self.doslib.dp_Port, replyport)
        self.amiga.poke32(pkt+self.doslib.dp_Type, action)
        self.amiga.poke32(pkt+self.doslib.dp_Arg1, arg1)
        print(f"PutMsg handler {hex(handlerport)} msg {hex(msg)}")
        self.execlib.PutMsg(handlerport, msg)
        self.execlib.WaitPort(replyport)
        self.execlib.GetMsg(replyport)
        res1 = self.amiga.peek32(pkt+self.doslib.dp_Res1)
        self.execlib.FreeMem(msg, 68)
        return res1
    def flush(self, filesystem):
        #There is no dos.library veneer for this in any version, so the packet is the only route, and it is the same one on v33 as on v40 and AROS.
        #The reply is the handler saying it has finished: settlement cannot be observed from outside, since the motor is latched inside the drive and the CIA only reports the last commanded level.
        if not self.execlib.is_process():
            print("flush skipped, as current task is not a process.")
            return self.doslib.DOSFALSE
        handlerport = self.doslib.DeviceProc(self.snip.getaddrstr(filesystem))
        if not handlerport:
            print(f"DeviceProc failed for {filesystem}, so nothing was flushed.")
            return self.doslib.DOSFALSE
        msgport = self.execlib.createmsgport()
        if not msgport:
            print("createmsgport() failed.")
            return self.doslib.DOSFALSE
        try:
            return self.sendpacket(msgport, handlerport, self.doslib.ACTION_FLUSH, 0)
        finally:
            self.execlib.deletemsgport(msgport)
    def inhibit(self, filesystem, flag):
        #Both branches end in a packet, and a packet is replied to a Process's own port.
        if not self.execlib.is_process():
            print("DOSInhibit skipped, as current task is not a process.")
            return self.doslib.DOSFALSE
        filesystemaddr = self.snip.getaddrstr(filesystem)
        if self.execlib.version >= 36:
            success = self.doslib.Inhibit(filesystemaddr, flag)
        else:
            handlerport = self.doslib.DeviceProc(filesystemaddr)
            if not handlerport:
                print("DeviceProc failed.")
                return self.doslib.DOSFALSE
            msgport = self.execlib.createmsgport()
            if not msgport:
                print("createmsgport() failed.")
                return self.doslib.DOSFALSE
            print(f"msgport: {hex(msgport)}")
            success = self.sendpacket(msgport, handlerport, self.doslib.ACTION_INHIBIT, flag)
            self.execlib.deletemsgport(msgport)
        #A release lets the handler validate and write again, and this is where that lands rather than in whatever stops the machine next.
        if flag == self.doslib.DOSFALSE and success:
            self.flush(filesystem)
        return success
