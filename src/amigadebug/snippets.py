import collections
import sys
import struct
import threading
import time
import zlib
from .debugger import DebuggerLinkError
from . import blockpack
from . import lz4block
from . import zx0
from .callproxy import crctable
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
#Of its 76 entries, those a string or a tag list leaves to code and buffers, which every later session of the boot would allocate anew once they find no room.
DIRKEPT = 40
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
    #memsend and memrecv give a wait up by themselves after GAP flips of the beam's bit 7: 5.12s on PAL, less everywhere else. This long after the last byte sent, neither is still waiting for one.
    GIVENUP = 6.5
    #Having given up, each takes for its end character one that comes by itself, with QUIET flips of silence behind it, 0.1s on PAL, and drops a longer run; so that one is sent this long after the last thing sent or heard.
    QUIETWAIT = 1.0
    #The most one packed read or write moves: blockpack.o's and lz4pack.o's chunk, and hdunit's.
    CHUNK = 32768
    #What a 7 MHz 68000 takes a byte, in seconds: lz4pack.o's block, blockpack.o's pass alone, and the call proxy's sender of the escape form.
    (SLOWLZ4, SLOWPASS, SLOWSENDER) = (19e-6, 8e-6, 29e-6)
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
        #The keys of what only this session's transfers need, for disown().
        self.passing = set()
        self.reusing = False
        #The CRC routine its checks run, which the session picks by CPU.
        self.crcname = kwargs.get("crcname", "crc32.o")
        #lz4pack.o's step, which the session picks by CPU, and whether that CPU is a 68020 or later, which some snippets have a build of their own for.
        (self.packstep, self.cpu020) = (kwargs.get("packstep", 2), kwargs.get("cpu020", False))
        #How a packed read and a packed write go, by what each way has cost this session: the first of each is tried first. A read leans to LZ4, since it must choose before it has seen the chunk; a write has every way's stream in hand.
        self.writeways = blockpack.Chooser(("lz4", "deflate", "plain") + (("zx0",) if zx0.LIBRARY else ()))
        #How often each byte has come in this session's packed reads, for the escape form's escape; and whether the last of them was such a chunk.
        (self.seen, self.empty) = ([0] * 256, False)
        #The chunks salvador is packing ahead of their writes, each as (the chunk, the thread, where its stream lands); and what salvador's packing has taken, seconds a byte, and made, as a share of DEFLATE's stream.
        (self.ahead, self.zx0pace, self.zx0share) = ([], None, None)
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
        self.readways = self.readchoosers(("lz4", "raw", "rawesc", "plain", "esc"), self.readmembaudrate)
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
    def readchoosers(self, ways, baudrate):
        #A read's choosers among ways on a line of baudrate: one for the chunks that follow one whose units all filled or repeated and another for the rest: empty stretches come in runs, and cost each way something else altogether. The line is one, so both know its paces.
        #A 68000 or 68010 can be slower than the line, and every command is a session with no chunk to spend finding out: there a way never worked is weighed at what such a CPU takes, the escape form at what its sender falls behind the line by. The read where it lies goes first where the cruncher's work alone is over half the line's pace, except after an empty chunk, which packs to nothing.
        line = 10 / baudrate
        lag = max(0.0, self.SLOWSENDER - line)
        prior = None if self.cpu020 else {"lz4": self.SLOWLZ4, "plain": self.SLOWPASS, "esc": self.SLOWPASS + lag, "rawesc": lag}
        choosers = {empty: blockpack.Chooser(ways, lean="raw" if prior and not empty and self.SLOWLZ4 > line / 2 else "lz4", prior=prior) for empty in (False, True)}
        choosers[True].pace = choosers[False].pace
        return choosers
    def keysum(self, data):
        return self.crc.crc(data)
    def amigakeysum(self, addr, size):
        amigasum = self.amiga.callargs(addr=self.amigacrc, a0=addr, d0=size, result="d0")
        return amigasum
    def amigacompare(self, first, second, size):
        #0 when the two are equal, else the bytes up to and including the first longword that differs; size a multiple of 4.
        return self.amiga.callargs(addr=self.getaddrasm("compare.o"), a0=first, a1=second, d0=size, result="d0")
    def getaddr(self, data, keep=0, passing=False):
        keysum = self.keysum(data)
        key = str(keysum)
        if passing:
            self.passing.add(key)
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
        self._dirrecord(keysum, addr, len(data), keep)
        return addr
    def upload(self, data):
        addr = self.allocmem(len(data), 0)
        self.amiga.writemem(addr, data)
        self.execlib.ClearCacheU()
        return addr
    def _dirfind(self, port=None):
        #The name rides on FindPort's own call stack: no snippet exists yet to put it in Amiga memory, and allocating a place for it cost an AllocMem and a FreeMem, 3.6 s under ROM-Wack (#339).
        if port is None:
            #By reads first, which find a directory at the list's head: FindPort is a call through the debugger, 2120 bytes at 9600 baud under ROM-Wack.
            port = finddirectory(self.amiga, self.execlib) or self.execlib.FindPort(DIRPORTNAME)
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
            #Before memrecv's first call: what ran here last can still be in the instruction cache, and under a kick running in chip nothing evicts it.
            self.execlib.ClearCacheU()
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
    def _dirrecord(self, keysum, addr, size, keep=0):
        #The count is bumped LAST, so a session that dies between the two leaves an entry nothing counts rather than a claim on memory it never wrote.
        if self.dirport is None:
            return
        count = self.amiga.peek32(self.dirport + DIRHEADOFF + 4)
        if count >= (DIRBLOCKSIZE - DIRENTRYOFF) // DIRENTRYSIZE - keep:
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
    def getbuffer(self, name, size, passing=False):
        #Scratch memory kept in the directory as a snippet is, but found by its name and size, since its content changes with every use and is never checked.
        keysum = self.bufferkey(name, size)
        if passing:
            self.passing.add(str(keysum))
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
        addr = self.getaddr(strdata.encode("latin-1") + b"\0", DIRKEPT)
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
    def _answer(self, wanted, since, limit=None):
        #The first of wanted's characters to arrive before the snippet's own wait, counted from since, has surely run out, and when it came; None where none did. A limit is for a caller that waits on something else.
        #Polled, so that the port's timeout stays as it was set before the ping: changing it reconfigures the port, which loses what is arriving.
        while time.monotonic() < since + (self.GIVENUP if limit is None else limit):
            if not self.serial.in_waiting:
                time.sleep(0.001)
            elif (heard := self.serial.read(1)) and heard in wanted:
                return (heard, time.monotonic())
        return (None, time.monotonic())
    def _readmem(self, addr, size, escape=None):
        #(the bytes memsend.o sent, the CRC-32 it took of the memory as it sent them), the CRC None in a session with no CRC routine for it to take one through, the bytes None where what came was no stream of the escape form. escape: that byte the escape of the form asked for.
        ser = self.serial
        if self.debug:
            print(f"snip readmem: addr: {hex(addr)} size: {hex(size)}", file=sys.stderr)
        serper = self.readmemserper | (self.amiga.serper << 16)
        resting = ser.timeout
        table = self.amigacrc + crctable(self.crcname) if self.__dict__.get("amigacrc") else 0
        unpacker = blockpack.Unescaper(size, escape) if table and escape is not None else None
        (called, sent, started, astray, crc) = (False, time.monotonic(), False, False, None)
        try:
            self.amiga.callargs(addr=self.memsend, a0=addr, d0=size, d1=serper, a2=table, d2=0x100 | escape if unpacker else 0, wait=False)
            (called, sent) = (True, time.monotonic())
            ser.baudrate = self.readmembaudrate
            #Bound the read before the transfer starts: memsend blasts with no flow control, so a reconfigure once it is under way drops bytes off the end.
            self.amiga._settimeout(self.amiga.iotimeout)
            ser.write(b"S")
            ser.flush()
            sent = time.monotonic()
            behind = b""
            if unpacker:
                #The form's own length is not known until it ends, so what has arrived is taken whole: the stream's last bytes and the CRC's first in one read, as it may be.
                astray = True
                while unpacker.left:
                    more = self.amiga._read(max(1, unpacker.left // unpacker.MOST, min(ser.in_waiting, 65536)), "data", who="memsend")
                    started = True
                    behind = more[unpacker.feed(more):]
                if len(behind) > 4:
                    raise ValueError("bytes behind the stream and its CRC")
                data = bytes(unpacker.out)
            else:
                data = self.amiga._read(1, "data", who="memsend")
                started = True
                data += self.amiga._read(size - 1, "data", who="memsend")
            if table:
                crc = struct.unpack(">I", behind + self.amiga._read(4 - len(behind), "the CRC", who="memsend"))[0]
            astray = False
        except ValueError:
            #A byte damaged on the line made a count or an escape of something else.
            data = None
        finally:
            if called:
                #With nothing read the ping may not have arrived, and a memsend still waiting for it would take the end character for it and start sending.
                if not started:
                    time.sleep(max(0, sent + self.GIVENUP + self.QUIETWAIT - time.monotonic()))
                elif astray:
                    #A damaged stream in the escape form ends where nobody knows: memsend is left to finish it before the end character goes.
                    self._quiet(2 * size + 4)
                self.amiga._settimeout(resting)
                self._endsnippet()
        return (data, crc)
    def _quiet(self, most):
        #Until the line has said nothing for a twentieth of a second, or for as long as most bytes take at the read's rate and a second more; what comes is dropped.
        (until, last) = (time.monotonic() + 1.0 + 10 * most / self.readmembaudrate, time.monotonic())
        while time.monotonic() < min(until, last + 0.05):
            if self.serial.in_waiting:
                self.serial.read(self.serial.in_waiting)
                last = time.monotonic()
            else:
                time.sleep(0.005)
        return
    def readmem(self, addr, size, escape=None):
        if size == 0:
            return b''
        if size < self.readmem_threshold:
            return self.amiga._readmem(addr, size)
        for attempt in range(self.retries):
            (data, crc) = self._readmem(addr, size, escape)
            if data is not None and (crc is None or crc == self.keysum(data)):
                #What memsend.o's own CRC of these bytes stands for, a verified read needs no call of crc32.o's for.
                if crc is not None:
                    self.amiga.vouched = (addr, size)
                return data
            print(f"readmem {hex(addr)}+{hex(size)}: what arrived is not what memsend took the CRC of as it sent (attempt {attempt + 1} of {self.retries})", file=sys.stderr)
        raise DebuggerLinkError(f"memsend: {self.retries} reads of {hex(size)} bytes at {hex(addr)} arrived damaged, by the CRC it took of each as it sent.")
    def verifiedreadmem(self, addr, size, escape=None):
        #A mismatch or a stall is worth another go rather than an immediate failure, which is the whole point over bad wiring.
        #escape: that byte the escape of the form asked of the read, which only the snippets' own and the call proxy's know.
        for attempt in range(self.retries):
            try:
                #Set by a read whose own line took a CRC of the memory as it sent it, memsend.o's or the call proxy's frames: the second pass would vouch for nothing more.
                self.amiga.vouched = None
                data = self.amiga.readmem(addr, size) if escape is None else self.amiga.readmem(addr, size, escape)
                if self.amiga.vouched == (addr, size) or self.amigakeysum(addr, size) == self.keysum(data):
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
        resting = ser.timeout
        #ready is memrecv's answer to the ping, empty until it has been listened for to the end; final its answer for the data.
        (called, sent, ready, final, written) = (False, time.monotonic(), b"", None, False)
        try:
            self.amiga.callargs(addr=self.memrecv, a0=addr, d0=len(data), d1=serper, wait=False)
            (called, sent) = (True, time.monotonic())
            ser.baudrate = self.writemembaudrate
            self.amiga._settimeout(self.amiga.iotimeout)
            #One ping and never a second: memrecv answers S once ready to store, and where that S is only late a second ping is stored as data.
            ser.write(b"S")
            ser.flush()
            sent = time.monotonic()
            (ready, sent) = self._answer(b"ST", sent)
            if ready == b"S":
                try:
                    self.amiga._writeall(data)
                    written = True
                finally:
                    ser.flush()
                    sent = time.monotonic()
        finally:
            if called:
                #Nothing is ever fed to a memrecv short of its count: it answers T by itself. Whatever broke this off, the end character goes out once, and only when memrecv is waiting for it.
                if ready in (b"", b"S"):
                    (final, sent) = self._answer(b"AT", sent)
                elif ready == b"T":
                    final = ready
                if final != b"A":
                    time.sleep(max(0, sent + self.QUIETWAIT - time.monotonic()))
                self.amiga._settimeout(resting)
                self._endsnippet()
        if final != b"A":
            why = ("it waited for one of them past its limit, so the write did not land" if final else "neither its A nor its T was heard, so whether the write landed is not known") if written else ("they were not sent, memrecv having heard no ping or its S having been lost" if final else "they were not sent, nothing having answered the ping")
            raise DebuggerLinkError(f"memrecv {'answered T' if final else 'answered nothing'} for {hex(len(data))} bytes at {hex(addr)}: {why}. The snippet ended, so this is worth retrying.")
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
                #The call proxy's True: the bytes were checked, a frame's worth in WRITE8's frame and more by PUT where they landed.
                if self.amiga.writemem(addr, data) is True or self.amigakeysum(addr, len(data)) == self.keysum(data):
                    return
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"verifiedwritemem {hex(addr)}+{hex(len(data))}: {problem} (attempt {attempt + 1} of {self.retries})", file=sys.stderr)
        raise BufferError(f"CRC doesn't match after transfer, {self.retries} attempts writing {hex(len(data))} at {hex(addr)}.")
    def packedreadmem(self, addr, size, stream=None):
        #verifiedreadmem with the data packed by blockpack.o into stream, room for packedsize(size); the CRC is the whole data's, taken before packing, so it vouches for the packing too.
        #With no stream any stretch of memory is read, a chunk at a time through a buffer the session keeps: the byte before an even address and what is left under a unit at the end by verifiedreadmem, as all of it is where there is no memory for the buffer.
        #Five ways, the cheapest so far chosen. Three pack: fill and same alone ("plain"); lz4pack.o's block as well, from the first unit that neither fills nor repeats ("lz4"); or the plain way's stream sent in the escape form ("esc"), which costs the Amiga nothing where its CPU is faster than the line and too much where it is not.
        #Two make no call: verifiedreadmem's read of the memory where it lies, as it is ("raw") or in the escape form ("rawesc"). The send loop's CRC is then the one pass over the chunk, where blockpack.o's would be a second that a CPU slower than the line has no time for.
        #ByteRun1, which blockpack.o also knows, is asked for by no way, here or in a write: wherever it would pay, an LZ4 block pays more.
        if stream is None:
            head = addr & 1 if size else 0
            body = (size - head) // blockpack.UNIT * blockpack.UNIT
            try:
                stream = self.getbuffer("blockstream", blockpack.packedsize(self.CHUNK), True) if body else 0
            except BufferError:
                return self.verifiedreadmem(addr, size)
            data = self.verifiedreadmem(addr, head) if head else b""
            for at in range(0, body, self.CHUNK):
                data += self.packedreadmem(addr + head + at, min(self.CHUNK, body - at), stream)
            return data + (self.verifiedreadmem(addr + head + body, size - head - body) if size - head - body else b"")
        if not size or size % blockpack.UNIT:
            return self.verifiedreadmem(addr, size)
        units = size // blockpack.UNIT
        for attempt in range(self.retries):
            ways = self.readways[self.empty]
            way = ways.pick()
            #The escape form's escape: the byte this session's packed reads have brought least, so that few lone ones pay its extra byte.
            escape = self.seen.index(min(self.seen)) if way in ("esc", "rawesc") else None
            try:
                if way in ("raw", "rawesc"):
                    began = time.monotonic()
                    data = self.verifiedreadmem(addr, size, escape)
                    took = time.monotonic() - began
                    if escape is None:
                        ways.crossed(way, size, took)
                        ways.worked(way, size, 0.0)
                    else:
                        ways.lagged(way, size, blockpack.escaped(data, escape), took)
                else:
                    #Placed before the call is timed: the first use uploads the cruncher and allocates its slots.
                    try:
                        (packer, cruncher, slots) = (self.getaddrasm("blockpack.o"), self._build("lz4pack") if way == "lz4" else 0, self.getbuffer("lz4pack", 16384, True) if way == "lz4" else 0)
                    except BufferError:
                        #No memory for them: this session reads another way from here on.
                        for chooser in self.readways.values():
                            chooser.drop(way)
                        continue
                    #Where the call proxy carries the stream its frames vouch for it, so blockpack.o leaves out its own pass over the units: what goes unchecked then is the packer itself.
                    trust = getattr(self.amiga, "live", False)
                    began = time.monotonic()
                    length = self.amiga.callargs(addr=packer, a0=addr, d0=units, a1=stream, d2=2 if trust else 0, a2=self.amigacrc, a3=cruncher, a4=slots, d3=self.packstep, result="d0")
                    work = time.monotonic() - began
                    if length > blockpack.packedsize(size):
                        raise ValueError(f"blockpack.o answered a length of {length}")
                    #Nothing packed shorter than the units: they are read where they lie, against the CRC blockpack.o took of them.
                    crc = None if length else self.amiga.getreg("d1")
                    self.amiga.vouched = None
                    began = time.monotonic()
                    crossed = self.amiga.readmem(stream, length, escape) if length else self.amiga.readmem(addr, size, escape)
                    ways.crossed(way, len(crossed) if escape is None else blockpack.escaped(crossed, escape), time.monotonic() - began)
                    (crc, data) = blockpack.unpack(crossed, units) if length else (crc, crossed)
                    #A proxy that left between the call and the read vouched for nothing, so the units' CRC is taken after all.
                    if trust:
                        crc = self.keysum(data) if self.amiga.vouched == ((stream, length) if length else (addr, size)) else self.amigakeysum(addr, size)
                key = self.keysum(data)
                #A read of the memory where it lies was verifiedreadmem's to check.
                if way in ("raw", "rawesc") or crc == key:
                    #The plain way and the escape form make the same call.
                    for each in {"lz4": ("lz4",), "plain": ("plain", "esc"), "esc": ("plain", "esc")}.get(way, ()):
                        ways.worked(each, size, work)
                    #What a way leaves of a chunk is known from the chunk itself, whichever way it came: the plain way's stream, the escape form of that and of the memory, and the memory whole.
                    plain = blockpack.pack(data, key, rle=False)
                    ways.left("plain", size, len(plain or data))
                    for (byte, count) in collections.Counter(plain or data).items():
                        self.seen[byte] += count
                    escape = self.seen.index(min(self.seen))
                    ways.left("esc", size, blockpack.escaped(plain or data, escape))
                    ways.left("raw", size, size)
                    ways.left("rawesc", size, blockpack.escaped(data, escape))
                    #What lz4pack.o leaves is known where it was the way, and guessed elsewhere from what zlib's fastest level makes of the chunk: the lz4 way is then seen to pay again as soon as the data packs again.
                    ways.gauged("lz4", size, len(crossed) if way == "lz4" else None, len(zlib.compress(data, 1)))
                    self.empty = plain is not None and blockpack.RAW not in plain[4:4 + units]
                    return data
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            except ValueError as e:
                problem = f"a stream blockpack.o cannot have made: {e}"
            print(f"packedreadmem {hex(addr)}+{hex(size)}: {problem} (attempt {attempt + 1} of {self.retries})", file=sys.stderr)
        raise BufferError(f"CRC doesn't match after transfer, {self.retries} attempts reading {hex(size)} packed at {hex(addr)}.")
    #Each way a write can go: its unpacker that trusts whatever stream it is given, and its unpacker that no stream can lead outside it and the units, each with the name and size of the memory it takes in a3; None where a way has no such unpacker.
    UNPACKERS = {"plain": (None, ("blockunpack", None)), "lz4": (("lz4unpack_unsafe", None), ("lz4unpack", None)), "deflate": (("deflateunpack_unsafe", ("inflate", 2928)), ("deflateunpack", ("gunzip", 8452))), "zx0": (("zx0unpack_unsafe", None), ("zx0unpack", None))}
    #The snippets with a 68020's build beside their 68000's, NAME_020.o.
    BUILDS020 = frozenset(("deflateunpack", "zx0unpack", "lz4pack"))
    def _build(self, name):
        return self.getaddrasm(f"{name}_020.o" if self.cpu020 and name in self.BUILDS020 else f"{name}.o")
    def _packed(self, way, data):
        #data packed for the way's unpacker; None where that is no shorter than the data.
        if way == "lz4":
            packed = lz4block.pack(data)
            #lz4-68k checks nothing it is given, so the block is unpacked here before it goes.
            if lz4block.unpack(packed, len(data)) != data:
                raise RuntimeError("lz4block.pack made a block that does not unpack to its data")
        elif way == "zx0":
            packed = zx0.pack(data)
        else:
            #A gzip member, whose trailer deflateunpack.o holds the stream to: zlib's own ten bytes of header, with none of the optional fields.
            packer = zlib.compressobj(9, zlib.DEFLATED, 31)
            packed = packer.compress(data) + packer.flush()
        return packed if len(packed) < len(data) else None
    def _unpacker(self, way, checked):
        #(the way's unpacker to call, the memory for its a3): the trusting one where the line has vouched for the stream, else the one no stream can lead astray.
        (trusting, safe) = self.UNPACKERS[way]
        (name, room) = trusting if trusting and checked else safe
        return (self._build(name), self.getbuffer(*room, True) if room else 0)
    def packahead(self, data):
        #A chunk a coming packedwritemem will be given. salvador takes a quarter of a second over one, so where it is at hand and ZX0 is near the cheapest way it packs the chunk meanwhile, on a thread of its own: the library's call leaves Python free.
        if "zx0" not in self.writeways.ways or not data or len(data) % blockpack.UNIT or not self.writeways.near("zx0"):
            return
        landed = {}
        thread = threading.Thread(target=lambda: landed.update(packed=self._packed("zx0", data)), daemon=True)
        thread.start()
        #Two at most: the chunk being written now, packed while the one before it went, and this one.
        self.ahead = self.ahead[-1:] + [(data, thread, landed)]
        return
    def _zx0(self, data):
        #How a chunk's ZX0 stream is to be had, as (a call that gives it, whether that call returns at once): at once where salvador packed it ahead and has done; else after salvador, which is packing it still or has yet to start.
        for entry in self.ahead:
            if entry[0] == data:
                self.ahead.remove(entry)
                (chunk, thread, landed) = entry
                def packed():
                    thread.join()
                    #A thread that died of salvador's refusal left nothing: packed again here, the refusal is the caller's to see.
                    return landed["packed"] if "packed" in landed else self._packed("zx0", data)
                return (packed, not thread.is_alive())
        return (lambda: self._packed("zx0", data), False)
    def packedwritemem(self, addr, data, stream=None):
        #verifiedwritemem with the data packed here and unpacked on the Amiga from stream, room for packedsize(len(data)); the CRC is of the units as unpacked.
        #With no stream any stretch of memory is written, a chunk at a time through the buffer packedreadmem keeps: the byte before an even address and what is left under a unit at the end by verifiedwritemem, as all of it is where there is no memory for the buffer.
        #Units that all fill or repeat go as blockunpack.o's stream, which nothing unpacks faster. Any other chunk is packed every way, and goes the one that costs least by the sizes made and what each unpacker's call has cost so far: an LZ4 block, a DEFLATE stream, blockunpack.o's ("plain"), or a ZX0 stream where salvador is at hand.
        if stream is None:
            head = addr & 1 if data else 0
            body = (len(data) - head) // blockpack.UNIT * blockpack.UNIT
            try:
                stream = self.getbuffer("blockstream", blockpack.packedsize(self.CHUNK), True) if body else 0
            except BufferError:
                return self.verifiedwritemem(addr, data)
            if head:
                self.verifiedwritemem(addr, data[:head])
            for at in range(head, head + body, self.CHUNK):
                self.packedwritemem(addr + at, data[at:min(at + self.CHUNK, head + body)], stream)
            if len(data) - head - body:
                self.verifiedwritemem(addr + head + body, data[head + body:])
            return
        if not data or len(data) % blockpack.UNIT:
            return self.verifiedwritemem(addr, data)
        (size, units, crc) = (len(data), len(data) // blockpack.UNIT, self.keysum(data))
        streams = {"plain": blockpack.pack(data, crc, rle=False)}
        chosen = streams["plain"] is None or blockpack.RAW in streams["plain"][4:4 + units]
        way = "plain"
        if chosen:
            streams.update((each, self._packed(each, data)) for each in ("lz4", "deflate"))
            (sizes, waits) = ({each: len(packed or data) for (each, packed) in streams.items()}, {})
            if "zx0" in self.writeways.ways:
                (zx0stream, ready) = self._zx0(data)
                if ready:
                    streams["zx0"] = zx0stream()
                    sizes["zx0"] = len(streams["zx0"] or data)
                else:
                    #Not packed yet: its bytes guessed from DEFLATE's by their share so far, and salvador's time counted against it.
                    (sizes["zx0"], waits["zx0"]) = (min(size, (self.zx0share or 1.0) * sizes["deflate"]), (self.zx0pace or 0.0) * size)
            way = self.writeways.pick(sizes, size, waits)
            if way not in streams:
                #ZX0 chosen before salvador had done: waited for, which its place in the choice has paid for.
                began = time.monotonic()
                streams[way] = zx0stream()
                self.zx0pace = blockpack.Chooser._mean(self.zx0pace, (time.monotonic() - began) / size)
            if "zx0" in streams:
                self.zx0share = blockpack.Chooser._mean(self.zx0share, len(streams["zx0"] or data) / sizes["deflate"])
            for each in streams:
                self.writeways.left(each, size, len(streams[each] or data))
        packed = streams[way]
        for attempt in range(self.retries):
            try:
                began = time.monotonic()
                (where, sent) = (stream, packed) if packed else (addr, data)
                #Only the call proxy's True says the bytes were checked where they landed: a debugger's own write answers nothing, or SAD's the bytes it was given.
                checked = self.amiga.writemem(where, sent) is True
                self.writeways.crossed(way, len(packed or data), time.monotonic() - began)
                #Placed before the unpacking is timed: a first use uploads the unpacker and allocates its memory.
                try:
                    (unpacker, tables) = self._unpacker(way, checked) if packed else (0, 0)
                except BufferError:
                    #No memory for them: the chunk goes as it lies, and later ones another way.
                    self.writeways.drop(way)
                    packed = None
                    continue
                began = time.monotonic()
                #One CRC a transfer: a stream checked where it landed goes to the trusting unpacker, which then takes none (a2 0); one that was not, to the safe unpacker, whose CRC of the units it made is the check.
                if packed:
                    got = self.amiga.callargs(addr=unpacker, a0=stream, d1=len(packed), a1=addr, d0=units, a2=0 if checked else self.amigacrc, a3=tables, a4=self.amigacrc + crctable(self.crcname), result="d0")
                if checked or (got if packed else self.amigakeysum(addr, size)) == crc:
                    if chosen:
                        self.writeways.worked(way, size, time.monotonic() - began)
                    return
                problem = "CRC mismatch"
            except DebuggerLinkError as e:
                problem = str(e)
            print(f"packedwritemem {hex(addr)}+{hex(len(data))}: {problem} (attempt {attempt + 1} of {self.retries})", file=sys.stderr)
        raise BufferError(f"CRC doesn't match after transfer, {self.retries} attempts writing {hex(len(data))} packed at {hex(addr)}.")
    def disown(self):
        #What only the transfers needed, out of the directory: (address, size) of each block, for the caller to free. The code stays, as its upload is what takes the time.
        keys = self.passing & self.snips.keys()
        if keys and self.dirport is not None:
            count = self.amiga.peek32(self.dirport + DIRHEADOFF + 4)
            entries = list(struct.iter_unpack(">III", self.amiga._readmem(self.dirport + DIRENTRYOFF, count * DIRENTRYSIZE)))
            #Moved behind the rest and only then left out of the count, so that a session dying in between leaves no entry astray.
            entries.sort(key=lambda entry: str(entry[0]) in keys)
            self.amiga._writemem(self.dirport + DIRENTRYOFF, b"".join(struct.pack(">III", *entry) for entry in entries))
            self.amiga.poke32(self.dirport + DIRHEADOFF + 4, sum(str(entry[0]) not in keys for entry in entries))
        self.passing.clear()
        return [self.snips.pop(key) for key in keys]
    def freebuffers(self):
        for (addr, size) in self.disown():
            self.execlib.FreeMem(addr, size)
        return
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
