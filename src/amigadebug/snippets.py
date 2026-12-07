import sys
import struct
import time
from .debugger import DebuggerLinkError
from .crc import Crc
from .resources import asmdata
#A public port is exec's own registry of things meant to outlive whoever made them, and its list dies with a reboot, which is exactly when snippet addresses stop being valid.
#.2 for the head's pinned entries: a directory of the old layout, left by an older session in the same boot, is passed over rather than misread.
DIRPORTNAME = b"pyamigadebug.snippets.2\x00"
#Written into the block before the port is published and checked before one is adopted, so a foreign port under this name, or a block that has since been scribbled on, is refused rather than believed.
DIRMAGIC = 0x50414453
#Port struct, then the name it points at, then the head: magic, count and the pinned entries, read in one transfer. Entries are keysum, address, size.
#Pinned are the call proxy's code, its CRC and its workspace, so the proxy can start before the table is read and the table come through it (#339).
(DIRNAMEOFF, DIRHEADOFF, DIRPINOFF, DIRENTRYOFF, DIRENTRYSIZE) = (34, 64, 72, 108, 12)
DIRPINNED = 3
#The ports the ROMs, SetPatch and our shells add sit at 0 or below, so AddPort, which keeps exec's list in priority order, puts the directory's first, where finddirectory() looks.
DIRPRI = 1
DIRBLOCKSIZE = 1024
#Where the snippet transport starts beating AROS SAD's own memory commands, measured on a local port 2026-09-02.
#Both paths pay about 0.8s to start a snippet, so the crossover is wherever the debugger's own cost passes that: reads cost about 0.9ms per byte through RA and cross at ~930, writes about 15.7ms per byte through WL and cross at ~50.
(AROSSAD_READ_THRESHOLD, AROSSAD_WRITE_THRESHOLD) = (896, 48)
def finddirectory(amiga, execlib):
    #By reads alone, where FindPort is a call through the debugger: only the list's head is looked at, so a directory an earlier build made at priority 0 is not found this way.
    node = amiga.peek32(execlib.base + execlib.PortList)
    (succ, pred, kind, pri, name) = struct.unpack(">IIBbI", amiga.readmem(node, 14))
    if not succ or name != node + DIRNAMEOFF or amiga.readmem(name, len(DIRPORTNAME)) != DIRPORTNAME:
        return None
    return node
class AmigaSnippets(object):
    #What makes up memrecv's count where the data cannot. Past the count it reaches the debugger: a NUL there crashes a ROM-Wack in ROM and DEL breaks into one that is printing, while ^X it drops as it prints and knows at its prompt as our sync's own byte (#80, #386).
    FILLER = b"\x18"
    def __init__(self, **kwargs):
        if not "allocmem" in kwargs or not "debugger" in kwargs:
            raise ValueError()
        self.allocmem = kwargs["allocmem"]
        self.amiga = kwargs["debugger"]
        self.debug = False
        if "debug" in kwargs:
            self.debug = kwargs["debug"]
        self.serial = False
        if "serial" in kwargs:
            self.serial = kwargs["serial"]
        #Matches FloppyFrame.disk2adfmaxretries: a bad dongle usually gets the same transfer through on the next attempt.
        self.retries = kwargs["retries"] if "retries" in kwargs else 5
        self.snips = {}
        self.reusing = False
        #The CRC routine its checks run, which the session picks by CPU.
        self.crcname = kwargs.get("crcname", "crc32.o")
        self.crc = Crc(model="CRC-32/ISO-HDLC", reciprocal=True)
        self.verifyupload = False
        self.verifyuse = False
        self.execlib = False
        if "execlib" in kwargs:
            self.execlib = kwargs["execlib"]
        if "serper" in kwargs:
            self.serper = kwargs["serper"]
        else:
            self.serper = 29
        if "baudrate" in kwargs:
            self.baudrate = kwargs["baudrate"]
        else:
            self.baudrate = 115200
        #read/write mem can have separate speeds.
        if "readmemserper" in kwargs:
            self.readmemserper = kwargs["readmemserper"]
        else:
            self.readmemserper = self.serper
        if "readmembaudrate" in kwargs:
            self.readmembaudrate = kwargs["readmembaudrate"]
        else:
            self.readmembaudrate = self.baudrate
        if "writememserper" in kwargs:
            self.writememserper = kwargs["writememserper"]
        else:
            self.writememserper = self.serper
        if "writemembaudrate" in kwargs:
            self.writemembaudrate = kwargs["writemembaudrate"]
        else:
            self.writemembaudrate = self.baudrate
        #requisites for readwritemem.
        if self.serial and self.execlib:
            readwritemem = True
        else:
            readwritemem = False
        if "readwritemem" in kwargs:
            readwritemem = kwargs["readwritemem"]
        if readwritemem and (not self.serial or not self.execlib):
            raise ValueError("readwritemem snippets require a serial port.")
        needcrc = False
        if "verifyupload" in kwargs:
            if kwargs["verifyupload"]:
                needcrc = True
        if "verifyuse" in kwargs:
            if kwargs["verifyuse"]:
                needcrc = True
        #Adopted before anything is uploaded, so the first getaddr already finds whatever a previous session left behind.
        self.dirport = None
        self.dirstale = False
        self.pinned = []
        if self.execlib:
            (self.dirport, count) = self._dirfind(kwargs.get("dirport"))
            #Session's hook on the head just read: it starts the call proxy from the pinned entries, before the table it would otherwise wait on, or refuses a woken one they do not name, before anything is written through it.
            if kwargs.get("early"):
                kwargs["early"](self)
            if self.dirport is not None:
                found = self._dirread(self.dirport, count)
                self.reusing = True if found else False
                if self.debug:
                    print(f"snip: reusing {found} snippets from the directory at {hex(self.dirport)}", file=sys.stderr)
            elif not self.dirstale:
                self._coldplace((["memrecv.o"] if readwritemem else []) + ([self.crcname] if needcrc else []) + (["memsend.o"] if readwritemem else []) + ["debug.o"], kwargs.get("place", ()), kwargs.get("verifyupload", False), kwargs.get("launch"))
        if readwritemem:
            if self.amiga.debugger == "RomWack":
                self.readmem_threshold = 321
                self.writemem_threshold = 137
            elif self.amiga.debugger == "SAD":
                self.readmem_threshold = 138
                self.writemem_threshold = 146
            elif self.amiga.debugger == "AROSSAD":
                #Its link already runs at 115200 and reads in bulk, so only a write is cheap to beat: one costs a round trip per character of the command.
                self.readmem_threshold = AROSSAD_READ_THRESHOLD
                self.writemem_threshold = AROSSAD_WRITE_THRESHOLD
            else:
                self.readmem_threshold = 128
                self.writemem_threshold = 128
            self.memrecv = self.getaddrasm("memrecv.o")
            self.amiga.writemem = self.writemem
        if needcrc:
            self.amigacrc = self.getaddrasm(self.crcname)
        if "verifyupload" in kwargs:
            self.verifyupload = kwargs["verifyupload"]
        if "verifyuse" in kwargs:
            self.verifyuse = kwargs["verifyuse"]
        #After the CRC snippet, so its upload is checked: a bad memsend would hand back wrong reads unnoticed.
        if readwritemem:
            self.memsend = self.getaddrasm("memsend.o")
            #self.memsend = self.getaddrasm("memsend_bne.o")
            self.amiga.readmem = self.readmem
        self.amiga.execdebug = self.getaddrasm("debug.o")
        if not kwargs.get("quiet"):
            print(f"snip execdebug @ {hex(self.amiga.execdebug)}", file=sys.stderr)
        return
    def keysum(self, data):
        return self.crc.crc(data)
    def amigakeysum(self, addr, size):
        amigasum = self.amiga.callargs(addr=self.amigacrc, a0=addr, d0=size, result="d0")
        return amigasum
    def getaddr(self, data):
        keysum = self.keysum(data)
        key = str(keysum)
        if key in self.snips:
            (addr, allocsize) = self.snips[key]
        else:
            addr = None
        if addr and allocsize != len(data):
            #A CRC-32 is a key, not a length, and these sizes can come from another session's directory.
            raise BufferError(f"snippet crc {keysum:#x} is recorded as {allocsize} bytes at {addr:#x} but this payload is {len(data)}; the key does not identify it.")
        if addr and self.verifyuse:
            if self.amigakeysum(addr, len(data)) != keysum:
                print("Snippet exists, but Amiga crc does not match. Reuploading to new allocation.", file=sys.stderr)
                #freeall() frees whatever self.snips holds, so overwriting the key would hand this block to nobody.
                self.execlib.FreeMem(addr, allocsize)
                del self.snips[key]
                addr = None
            else:
                if self.debug:
                    print("Snippet exists, Amiga crc verified.", file=sys.stderr)
        if addr:
            return addr
        addr = self.upload(data)
        if self.verifyupload:
            amigasum = self.amigakeysum(addr, len(data))
            if amigasum != keysum:
                #Nothing records this block yet, so it is lost for the session if it does not go back here.
                self.execlib.FreeMem(addr, len(data))
                raise BufferError(f"snippet upload verify failed: host crc {keysum:#x}, Amiga {amigasum:#x}, {len(data)} bytes at {addr:#x}.")
            if self.debug:
                print("Upload verified.", file=sys.stderr)
        self.snips[key] = (addr, len(data))
        self._dirrecord(keysum, addr, len(data))
        return addr
    def upload(self, data):
        addr = self.allocmem(len(data), 0)
        self.amiga.writemem(addr, data)
        self.execlib.ClearCacheU()
        return addr
    def _dirfind(self, port=None):
        #The name rides on FindPort's own call stack: no snippet exists yet to put it in Amiga memory, and allocating a place for it cost an AllocMem and a FreeMem, 3.6 s under ROM-Wack (#339).
        if port is None:
            port = self.execlib.FindPort(DIRPORTNAME)
        if not port:
            return (None, 0)
        head = self.amiga._readmem(port + DIRHEADOFF, DIRENTRYOFF - DIRHEADOFF)
        (magic, count) = struct.unpack_from(">II", head)
        if magic != DIRMAGIC:
            #Publishing a second port under this name would shadow the bad one forever, since AddPort appends and FindPort answers with the first match, so every later session would miss and allocate again. Going without a directory costs only the reuse.
            print(f"NOTE: snip: the port at {hex(port)} is not a snippet directory, so snippets will not be reused.", file=sys.stderr)
            self.dirstale = True
            return (None, 0)
        self.pinned = [struct.unpack_from(">III", head, DIRPINOFF - DIRHEADOFF + n * DIRENTRYSIZE) for n in range(DIRPINNED)]
        return (port, count)
    def _dirread(self, port, count):
        #One transfer for the whole table rather than a round trip per entry, with the count from the head read just before it, so a torn write cannot be believed.
        if not 0 <= count <= (DIRBLOCKSIZE - DIRENTRYOFF) // DIRENTRYSIZE:
            return 0
        table = self.amiga._readmem(port + DIRENTRYOFF, count * DIRENTRYSIZE)
        for entry in range(count):
            (keysum, addr, size) = struct.unpack_from(">III", table, entry * DIRENTRYSIZE)
            self.snips[str(keysum)] = (addr, size)
        return count
    def _coldplace(self, names, place, verify, launch):
        #A boot's first session places everything in one block, with one AllocMem, one transfer and one CRC: piece by piece each cost a debugger call of its own, seconds apiece under ROM-Wack.
        #place is what the caller will ask for next, as bytes for a snippet and (name, size) for a buffer. Each piece is recorded on its own, and exec takes back any part of a block.
        code = list(dict.fromkeys([asmdata(name) for name in names] + [piece for piece in place if isinstance(piece, bytes)]))
        buffers = [piece for piece in place if not isinstance(piece, bytes)]
        slot = lambda size: (size + 7) & ~7
        sizes = [len(data) for data in code] + [DIRBLOCKSIZE] + [size for (name, size) in buffers]
        #To the last piece's own end, so the FreeMem that gives the pieces back as one run names the size this asks for, as MungWall checks.
        total = sum(slot(size) for size in sizes[:-1]) + sizes[-1]
        #Cleared for the padding between pieces, which the CRC covers, and for the directory's block past its entries.
        base = self.allocmem(total, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        if not base:
            raise BufferError(f"no {total} bytes of memory for the snippets")
        (entries, addr) = ([], base)
        for data in code:
            entries.append((self.keysum(data), addr, len(data)))
            addr += slot(len(data))
        (block, addr) = (addr, addr + DIRBLOCKSIZE)
        for (name, size) in buffers:
            entries.append((self.bufferkey(name, size), addr, size))
            addr += slot(size)
        port = bytearray(DIRENTRYOFF)
        port[self.execlib.ln_Type] = self.execlib.NT_MSGPORT
        port[self.execlib.ln_Pri] = DIRPRI
        struct.pack_into(">I", port, self.execlib.ln_Name, block + DIRNAMEOFF)
        #PA_IGNORE wants no signal and no task, which is what makes this safe to leave behind: nothing will ever be sent to it.
        port[self.execlib.mp_Flags] = self.execlib.PA_IGNORE
        struct.pack_into(">I", port, self.execlib.mp_MsgList + self.execlib.lh_Head, block + self.execlib.mp_MsgList + self.execlib.lh_Tail)
        struct.pack_into(">I", port, self.execlib.mp_MsgList + self.execlib.lh_TailPred, block + self.execlib.mp_MsgList + self.execlib.lh_Head)
        port[self.execlib.mp_MsgList + self.execlib.lh_Type] = self.execlib.NT_MESSAGE
        port[DIRNAMEOFF:DIRNAMEOFF + len(DIRPORTNAME)] = DIRPORTNAME
        struct.pack_into(">II", port, DIRHEADOFF, DIRMAGIC, len(entries))
        image = b"".join(data.ljust(slot(len(data)), b"\0") for data in code) + bytes(port) + b"".join(struct.pack(">III", *entry) for entry in entries)
        if names[:1] == ["memrecv.o"]:
            #By the debugger's own writes, as nothing faster exists until it is in; the rest then goes through it in one transfer.
            self.amiga._writemem(base, code[0])
            self.memrecv = base
            self._writemem(base + slot(len(code[0])), image[slot(len(code[0])):])
        else:
            self.amiga.writemem(base, image)
        self.execlib.ClearCacheU()
        if verify:
            self.amigacrc = dict((key, at) for (key, at, size) in entries)[self.keysum(asmdata(self.crcname))]
            amigasum = self.amigakeysum(base, len(image))
            if amigasum != self.keysum(image):
                self.execlib.FreeMem(base, total)
                raise BufferError(f"snippet upload verify failed: host crc {self.keysum(image):#x}, Amiga {amigasum:#x}, {len(image)} bytes at {base:#x}.")
        for (key, at, size) in entries:
            self.snips[str(key)] = (at, size)
        self.dirport = block
        #The caller's call proxy starts here, from pieces just checked, so AddPort goes through it in milliseconds.
        if launch:
            launch(self)
        #Published last, whole and checked, so nothing can find a half-made one.
        self.execlib.AddPort(block)
        return
    def _dirrecord(self, keysum, addr, size):
        #The count is bumped LAST, so a session that dies between the two leaves an entry nothing counts rather than a claim on memory it never wrote.
        if self.dirport is None:
            return
        count = self.amiga.peek32(self.dirport + DIRHEADOFF + 4)
        if count >= (DIRBLOCKSIZE - DIRENTRYOFF) // DIRENTRYSIZE:
            return
        self.amiga._writemem(self.dirport + DIRENTRYOFF + count * DIRENTRYSIZE, struct.pack(">III", keysum, addr, size))
        self.amiga.poke32(self.dirport + DIRHEADOFF + 4, count + 1)
        return
    def bufferkey(self, name, size):
        return self.keysum(f"{name}:{size}".encode("ascii"))
    def pin(self, entries):
        #Rewritten whole each time, so entries for a rebuilt snippet replace those of the stale one.
        if self.dirport is None:
            return
        self.amiga._writemem(self.dirport + DIRPINOFF, b"".join(struct.pack(">III", *entry) for entry in entries))
        self.pinned = list(entries)
        return
    def getbuffer(self, name, size):
        #Scratch memory kept in the directory as a snippet is, but found by its name and size, since its content changes with every use and is never checked.
        keysum = self.bufferkey(name, size)
        if str(keysum) in self.snips:
            return self.snips[str(keysum)][0]
        addr = self.allocmem(size, 0)
        if not addr:
            raise BufferError(f"no {size} bytes of memory for {name}")
        self.snips[str(keysum)] = (addr, size)
        self._dirrecord(keysum, addr, size)
        return addr
    def getaddrasm(self, name):
        addr = self.getaddr(asmdata(name))
        if self.debug:
            print(f'snip getaddrasm() @ {hex(addr)} name: {name}', file=sys.stderr)
        return addr
    def getaddrfile(self, path):
        with open(path, "rb") as f:
            data = f.read()
        addr = self.getaddr(data)
        if self.debug:
            print(f'snip getaddrfile() @ {hex(addr)} path: {path}', file=sys.stderr)
        return addr
    def getaddrstr(self, strdata):
        bdata = strdata.encode("ascii") + b"\0"
        addr = self.getaddr(bdata)
        if self.debug:
            if len(strdata) < 40:
                print(f'snip getaddrstr() @ {hex(addr)} len {len(strdata)} str {strdata}.', file=sys.stderr)
            else:
                print(f'snip getaddrstr() @ {hex(addr)} len {len(strdata)}.', file=sys.stderr)
        return addr
    def _endsnippet(self):
        #memsend and memrecv both end waiting for one more character, so F finishes either, and the port must be back at the debugger's rate or the session is unreachable.
        self.serial.baudrate = self.amiga.baudrate
        self.serial.write(b"F")
        self.serial.flush()
        self.amiga.endcall()
        return
    def _readmem(self, addr, size):
        ser = self.serial
        if self.debug:
            print(f"snip readmem: addr: {hex(addr)} size: {hex(size)}", file=sys.stderr)
        serper = self.readmemserper | (self.amiga.serper << 16)
        self.amiga.callargs(addr=self.memsend, a0=addr, d0=size, d1=serper, wait=False)
        resting = ser.timeout
        try:
            ser.baudrate = self.readmembaudrate
            #Bound the read before the transfer starts: memsend blasts with no flow control, so a reconfigure once it is under way drops bytes off the end.
            self.amiga._settimeout(self.amiga.iotimeout)
            ser.write(b"S")
            ser.flush()
            data = self.amiga._read(size, "data", who="memsend")
        finally:
            self.amiga._settimeout(resting)
            self._endsnippet()
        return data
    def readmem(self, addr, size):
        if size == 0:
            return b''
        if size < self.readmem_threshold:
            return self.amiga._readmem(addr, size)
        return self._readmem(addr, size)
    def verifiedreadmem(self, addr, size):
        #A mismatch or a stall is worth another go rather than an immediate failure, which is the whole point over bad wiring.
        for attempt in range(self.retries):
            try:
                data = self.amiga.readmem(addr, size)
                if self.amigakeysum(addr, size) == self.keysum(data):
                    return data
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"verifiedreadmem {hex(addr)}+{hex(size)}: {problem} (attempt {attempt + 1} of {self.retries})", file=sys.stderr)
        raise BufferError(f"CRC doesn't match after transfer, {self.retries} attempts reading {hex(size)} at {hex(addr)}.")
    def _writemem(self, addr, data):
        ser = self.serial
        if self.debug:
            print(f"snip writemem: addr: {hex(addr)} size: {hex(len(data))}", file=sys.stderr)
        serper = self.writememserper | (self.amiga.serper << 16)
        self.amiga.callargs(addr=self.memrecv, a0=addr, d0=len(data), d1=serper, wait=False)
        resting = ser.timeout
        ended = False
        #Both recoveries below can still end in memrecv's A with the data landed one byte off, so either makes the write suspect until the Amiga's CRC clears it.
        suspect = False
        try:
            ser.baudrate = self.writemembaudrate
            self.amiga._settimeout(self.amiga.iotimeout)
            #memrecv answers S once ready to store. A lost prompt means it is still waiting, but a late or garbled one means it took the first S and stores the next as data.
            for attempt in range(self.retries):
                ser.write(b"S")
                ser.flush()
                try:
                    self.amiga._readuntil(b'S', "ready", who="memrecv")
                    suspect = attempt > 0
                    break
                except DebuggerLinkError:
                    continue
            else:
                raise DebuggerLinkError(f"memrecv never answered S in {self.retries} tries.")
            self.amiga._writeall(data)
            #memrecv answers A once its count reaches zero and only then restores SERPER, so a lost byte leaves it mid-loop with the Amiga still at the transfer rate.
            #Feeding it another whole length gets it out: it stops storing at zero, so an overfeed cannot run past the buffer we are about to rewrite. What it stored is the data one place early with a filler byte last.
            for attempt in range(self.retries):
                try:
                    self.amiga._readuntil(b'A', "acknowledge", who="memrecv")
                    break
                except DebuggerLinkError:
                    suspect = True
                    self.amiga._writeall(self.FILLER * len(data))
            else:
                #A memrecv past its count is at the debugger's own rate, waiting for exactly the byte _endsnippet sends.
                try:
                    self._endsnippet()
                    ended = True
                except Exception:
                    self.amiga.strandedsnippet = True
                    raise DebuggerLinkError(f"memrecv did not acknowledge {hex(len(data))} bytes at {hex(addr)} after {self.retries} refills and would not end. The machine is stuck inside the snippet and needs a reboot.")
                raise DebuggerLinkError(f"memrecv never acknowledged {hex(len(data))} bytes at {hex(addr)}, so the write did not land. The snippet ended, so this is worth retrying rather than a reboot.")
        except KeyboardInterrupt:
            #Broken off, memrecv is short of its count and only the host feeds it; what it stored is nobody's any more. In pieces, its A listened for before each, so that as little as can be passes the count (#386).
            piece = self.FILLER * 64
            for fed in range(0, len(data) + len(piece), len(piece)):
                ser.flush()
                until = time.monotonic() + len(piece) * 10 / ser.baudrate + 0.03
                while not ser.in_waiting and time.monotonic() < until:
                    time.sleep(0.005)
                heard = b""
                while ser.in_waiting:
                    heard += ser.read(ser.in_waiting)
                if b"A" in heard or fed >= len(data):
                    break
                self.amiga._writeall(piece)
            raise
        finally:
            self.amiga._settimeout(resting)
            #Leaving the port at the transfer rate is deliberate once stuck: that is what the Amiga still listens at, and endcall() would raise over the real error.
            if not self.amiga.strandedsnippet and not ended:
                self._endsnippet()
        if suspect:
            #Only on these paths, as it costs a call: a500flash programs its buffer and gdbserver answers OK without reading back. Without the CRC snippet nothing can tell, so the write fails rather than upload one mid-recovery.
            if not hasattr(self, "amigacrc") or self.amigakeysum(addr, len(data)) != self.keysum(data):
                raise DebuggerLinkError(f"memrecv needed a second S or a refill, and the {hex(len(data))} bytes at {hex(addr)} cannot be shown to have landed as sent: that is the data one byte off. The snippet ended, so this is worth retrying.")
            print(f"NOTE: memrecv needed a second S or a refill for {hex(len(data))} bytes at {hex(addr)}; the Amiga's CRC says they landed as sent.", file=sys.stderr)
        return
    def writemem(self, addr, data):
        size = len(data)
        if size == 0:
            return
        if size < self.writemem_threshold:
            return self.amiga._writemem(addr, data)
        return self._writemem(addr, data)
    def verifiedwritemem(self, addr, data):
        for attempt in range(self.retries):
            try:
                self.amiga.writemem(addr, data)
                if self.amigakeysum(addr, len(data)) == self.keysum(data):
                    return
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"verifiedwritemem {hex(addr)}+{hex(len(data))}: {problem} (attempt {attempt + 1} of {self.retries})", file=sys.stderr)
        raise BufferError(f"CRC doesn't match after transfer, {self.retries} attempts writing {hex(len(data))} at {hex(addr)}.")
    def freeall(self):
        self.amiga.execdebug = self.amiga.peek32(0x4) - 114
        #Unbind before freeing, or the FreeMem calls themselves route through memsend and memrecv while those are being released.
        self.amiga.readmem = self.amiga._readmem
        self.amiga.writemem = self.amiga._writemem
        blocks = list(self.snips.values())
        self.snips.clear()
        if self.dirport is not None:
            #Unpublished before it is freed, or FindPort hands the next session a block that exec has taken back.
            self.execlib.RemPort(self.dirport)
            blocks.append((self.dirport, DIRBLOCKSIZE))
            self.dirport = None
        #Neighbours go back in one FreeMem, so the block a boot's first session placed costs one debugger call to free and not one a piece.
        #A run ends on its last piece's own size: a piece alone, and that block whole, are then freed by the size they were allocated with, which MungWall holds a FreeMem to.
        runs = []
        for (addr, size) in sorted(blocks):
            if runs and runs[-1][0] + ((runs[-1][1] + 7) & ~7) == addr:
                runs[-1][1] = addr + size - runs[-1][0]
            else:
                runs.append([addr, size])
        for (addr, size) in runs:
            self.execlib.FreeMem(addr, size)
        return
