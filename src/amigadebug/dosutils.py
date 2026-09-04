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
