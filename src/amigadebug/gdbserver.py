import sys
import binascii
import socket
from .debugentry import entryvbr
#gdb's m68k core feature, in the order and under the names m68k_gdbarch_init validates: a6 is fp, a7 is sp, and the SR is ps. Without one gdb assumes its default m68k layout, 29 registers ending in an 68881's, none of which either ROM debugger can read.
TARGETXML = """<?xml version="1.0"?>
<!DOCTYPE target SYSTEM "gdb-target.dtd">
<target>
<architecture>m68k</architecture>
<feature name="org.gnu.gdb.m68k.core">
<reg name="d0" bitsize="32"/>
<reg name="d1" bitsize="32"/>
<reg name="d2" bitsize="32"/>
<reg name="d3" bitsize="32"/>
<reg name="d4" bitsize="32"/>
<reg name="d5" bitsize="32"/>
<reg name="d6" bitsize="32"/>
<reg name="d7" bitsize="32"/>
<reg name="a0" bitsize="32" type="data_ptr"/>
<reg name="a1" bitsize="32" type="data_ptr"/>
<reg name="a2" bitsize="32" type="data_ptr"/>
<reg name="a3" bitsize="32" type="data_ptr"/>
<reg name="a4" bitsize="32" type="data_ptr"/>
<reg name="a5" bitsize="32" type="data_ptr"/>
<reg name="fp" bitsize="32" type="data_ptr"/>
<reg name="sp" bitsize="32" type="data_ptr"/>
<reg name="ps" bitsize="32"/>
<reg name="pc" bitsize="32" type="code_ptr"/>
</feature>
</target>
"""
class GDBServer(object):
    #The remote serial protocol over TCP, backed by whatever the kickstart's own debugger can do. No agent on the Amiga, and no snippets: the machine has to run normally between stops, which rules out the session-long Disable() the snippet transport is bootstrapped behind.
    REGNAMES = [f"d{i}" for i in range(8)] + [f"a{i}" for i in range(7)] + ["sp", "sr", "pc"]
    PACKETSIZE = 4096
    #How long a continue waits for the machine before looking at the socket again.
    POLLSLICE = 0.25
    #How long gdb may sit idle before SAD is reminded someone is still here.
    KEEPALIVE = 5.0
    SIGINT = 2
    SIGILL = 4
    SIGTRAP = 5
    SIGFPE = 8
    SIGBUS = 10
    SIGSEGV = 11
    #RomWack reports the entry cause as the exception vector number, so this is the 68000's table. Vectors 32 to 47 are the TRAPs, deliberate by definition.
    ROMWACKSIGNALS = {0: SIGTRAP, 2: SIGBUS, 3: SIGBUS, 4: SIGILL, 5: SIGFPE, 6: SIGFPE, 7: SIGFPE, 8: SIGILL, 9: SIGTRAP, 10: SIGILL, 11: SIGILL, 0x1F: SIGINT}
    #SAD reports which of its three entry stubs ran and nothing about the exception itself, so one crash cannot be told from another.
    SADSIGNALS = {0x21: SIGSEGV, 0x3F: SIGTRAP, 0xBF: SIGINT}
    def __init__(self, debugger, debug=False):
        self.amiga = debugger
        self.debug = debug
        self.conn = None
        self.inbuf = bytearray()
        self.lastsent = b''
        self.done = False
        self.running = False
        self.firstcont = True
        self.laststop = None
        #The PC a Debug() entry left, which is the one address it is not safe to step from. Compared against rather than cleared on a write, since setting the PC back to it is as hazardous as never having moved.
        self.debugpc = self.amiga.context["pc"] if self._entrywasdebug() else None
        return
    def serve(self, host, port):
        slot = entryvbr(self.amiga) + 0x7C
        vector = self.amiga.peek32(slot)
        print(f"level-7 (NMI) vector at {slot:#x}: {vector:#x}; breaking in while the machine runs needs this pointing at a debugger entry.", file=sys.stderr)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            sock.listen(1)
            #gdb takes the architecture from the target description but not a byte order, and keeps whatever the last gdbarch had, which on an x86 host is little endian. Loading an m68k file fixes it too; saying so outright is cheaper than the confusion.
            print(f"gdbserver on {host}:{port}, attach with: gdb -ex 'set endian big' -ex 'target remote {host}:{port}'", file=sys.stderr)
            #Waiting for gdb is silence like any other, and a minute of it resumes a parked SAD.
            sock.settimeout(self.KEEPALIVE)
            while True:
                try:
                    (conn, addr) = sock.accept()
                except socket.timeout:
                    self._keepalive()
                    continue
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                print(f"gdb connected from {addr[0]}:{addr[1]}.", file=sys.stderr)
                self.conn = conn
                self.inbuf = bytearray()
                self.firstcont = True
                #A fresh gdb set none of the breakpoints the last one did, so the stop it is told about is the entry cause, not the last session's swbreak.
                self.laststop = None
                try:
                    self._session()
                except ConnectionError as error:
                    print(f"gdb gone: {error}", file=sys.stderr)
                finally:
                    conn.close()
                    self.conn = None
                    self._cleanup()
        return
    def _cleanup(self):
        if self.running:
            print("WARNING: gdb left with the Amiga running, so its breakpoints are still armed and nothing can be taken back out until it stops.", file=sys.stderr)
            return
        if self.amiga.breakpoints:
            print(f"Clearing {len(self.amiga.breakpoints)} breakpoint(s) gdb left behind.", file=sys.stderr)
            self.amiga.clearallbreaks()
        return
    def _session(self):
        self.done = False
        while not self.done:
            packet = self._readpacket()
            if packet == b'\x03':
                #An interrupt with the machine already stopped: gdb only wants telling where it is.
                self._sendpacket(self._stopreply())
                continue
            if self.debug:
                print(f"gdb -> {packet[:64]!r}", file=sys.stderr)
            reply = self._dispatch(packet)
            if reply is not None:
                self._sendpacket(reply)
        return
    def _fill(self, timeout):
        self.conn.settimeout(timeout)
        try:
            data = self.conn.recv(self.PACKETSIZE)
        except (socket.timeout, BlockingIOError):
            return False
        finally:
            self.conn.settimeout(None)
        if not data:
            raise ConnectionError("gdb closed the connection.")
        self.inbuf += data
        return True
    def _keepalive(self):
        #A parked SAD gives up after ten unanswered banners, about a minute, and resumes the machine; any valid command resets that counter. RomWack has no expiry.
        #A byte of the ExecBase pointer rather than SAD's own NOP, which 40.63 acknowledges with nothing at all.
        #Not while the machine runs: nothing is parked to answer, and an O packet sent mid-continue waits for its ack here too.
        if not self.running and self.amiga.debugger == "SAD":
            self.amiga.peek8(4)
        return
    def _readbyte(self):
        while not self.inbuf:
            if not self._fill(self.KEEPALIVE):
                self._keepalive()
        c = bytes(self.inbuf[0:1])
        del self.inbuf[0:1]
        return c
    def _readpacket(self):
        while True:
            c = self._readbyte()
            if c == b'\x03':
                return c
            if c == b'-':
                self.conn.sendall(self.lastsent)
                continue
            if c != b'$':
                continue
            payload = bytearray()
            #Binary payloads have $, # and } escaped by gdb, so scanning for the terminator cannot land inside one.
            while (c := self._readbyte()) != b'#':
                payload += c
            if int(self._readbyte() + self._readbyte(), 16) != (sum(payload) & 0xFF):
                self.conn.sendall(b'-')
                continue
            self.conn.sendall(b'+')
            return bytes(payload)
    def _sendpacket(self, payload):
        if isinstance(payload, str):
            payload = payload.encode("ascii")
        packet = b'$' + payload + b'#' + f"{sum(payload) & 0xFF:02x}".encode("ascii")
        self.lastsent = packet
        self.conn.sendall(packet)
        if self.debug:
            print(f"gdb <- {payload[:64]!r}", file=sys.stderr)
        while True:
            c = self._readbyte()
            if c == b'+':
                return
            if c == b'-':
                self.conn.sendall(packet)
                continue
            #Anything else is the next command, or an interrupt, and belongs back in the stream.
            self.inbuf[0:0] = c
            return
    def _console(self, text):
        return b'O' + binascii.hexlify(text.encode("ascii", "replace"))
    def _dispatch(self, packet):
        kind = packet[0:1]
        rest = packet[1:]
        if kind == b'?':
            return self._stopreply()
        if kind == b'g':
            return self._readregs()
        if kind == b'G':
            return self._writeregs(rest)
        if kind == b'p':
            return self._readreg(rest)
        if kind == b'P':
            return self._writereg(rest)
        if kind == b'm':
            return self._readmem(rest)
        if kind in (b'M', b'X'):
            return self._writemem(rest, kind == b'M')
        if kind == b'c':
            return self._continue(rest)
        if kind == b's':
            return self._step(rest)
        if kind in (b'Z', b'z'):
            return self._breakpoint(rest, kind == b'Z')
        if kind in (b'H', b'T'):
            return b'OK'
        if kind == b'D':
            self.done = True
            return b'OK'
        if kind == b'k':
            self.done = True
            return None
        if packet.startswith(b'vCont'):
            return self._vcont(packet)
        if kind in (b'q', b'Q'):
            return self._query(packet)
        return b''
    def _query(self, packet):
        if packet.startswith(b'qSupported'):
            return f"PacketSize={self.PACKETSIZE:x};qXfer:features:read+;swbreak+".encode("ascii")
        if packet.startswith(b'qXfer:features:read:'):
            return self._features(packet[len(b'qXfer:features:read:'):])
        if packet.startswith(b'qRcmd,'):
            return self._monitor(binascii.unhexlify(packet[len(b'qRcmd,'):]).decode("ascii", "replace").strip())
        if packet == b'qAttached':
            return b'1'
        if packet == b'qC':
            return b'QC1'
        if packet == b'qfThreadInfo':
            return b'm1'
        if packet == b'qsThreadInfo':
            return b'l'
        return b''
    def _features(self, rest):
        (annex, spec) = rest.split(b':', 1)
        if annex != b'target.xml':
            return b'E00'
        (offset, length) = [int(field, 16) for field in spec.split(b',')]
        data = TARGETXML.encode("ascii")
        chunk = data[offset:offset + length]
        return (b'l' if offset + len(chunk) >= len(data) else b'm') + chunk
    def _monitor(self, command):
        if command != "state":
            self._sendpacket(self._console(f"no such monitor command: {command}\nonly 'monitor state' exists.\n"))
            return b'OK'
        #Where ssp, vbr, task and the entry cause surface: gdb has no register for any of them.
        for (name, value) in self.amiga.getmachinestate().items():
            if isinstance(value, list):
                self._sendpacket(self._console(f"{name}: {' '.join(f'{item:08x}' for item in value)}\n"))
            else:
                self._sendpacket(self._console(f"{name}: {value:#x}\n"))
        return b'OK'
    def _regvalues(self):
        ctx = self.amiga.context
        return list(ctx["d"]) + list(ctx["a"]) + [ctx["usp"], ctx["sr"], ctx["pc"]]
    def _setregvalue(self, num, value):
        #Both places: setreg() writes the frame the machine will resume from, and the snapshot is what a later restorecontext() would put back over it.
        ctx = self.amiga.context
        if num < 8:
            ctx["d"][num] = value
        elif num < 15:
            ctx["a"][num - 8] = value
        elif num == 15:
            ctx["usp"] = value
        elif num == 16:
            value &= 0xFFFF
            ctx["sr"] = value
        else:
            ctx["pc"] = value
        self.amiga.setreg(self.REGNAMES[num], value)
        return
    def _readregs(self):
        return b''.join(f"{value & 0xFFFFFFFF:08x}".encode("ascii") for value in self._regvalues())
    def _writeregs(self, data):
        if len(data) < len(self.REGNAMES) * 8:
            return b'E01'
        values = [int(data[i:i + 8], 16) for i in range(0, len(self.REGNAMES) * 8, 8)]
        ctx = self.amiga.context
        ctx["d"] = values[0:8]
        ctx["a"] = values[8:15]
        ctx["usp"] = values[15]
        ctx["sr"] = values[16] & 0xFFFF
        ctx["pc"] = values[17]
        #One write of the whole frame rather than eighteen round trips.
        self.amiga.restorecontext()
        return b'OK'
    def _readreg(self, rest):
        num = int(rest, 16)
        if not 0 <= num < len(self.REGNAMES):
            return b'E01'
        return f"{self._regvalues()[num] & 0xFFFFFFFF:08x}".encode("ascii")
    def _writereg(self, rest):
        (num, value) = rest.split(b'=')
        num = int(num, 16)
        if not 0 <= num < len(self.REGNAMES):
            return b'E01'
        self._setregvalue(num, int(value, 16))
        return b'OK'
    def _readmem(self, rest):
        (addr, size) = [int(field, 16) for field in rest.split(b',')]
        if not size:
            return b''
        return binascii.hexlify(self.amiga.readmem(addr, size))
    def _unescape(self, data):
        out = bytearray()
        escaped = False
        for byte in data:
            if escaped:
                out.append(byte ^ 0x20)
                escaped = False
            elif byte == 0x7D:
                escaped = True
            else:
                out.append(byte)
        return bytes(out)
    def _writemem(self, rest, ishex):
        (spec, data) = rest.split(b':', 1)
        (addr, size) = [int(field, 16) for field in spec.split(b',')]
        data = binascii.unhexlify(data) if ishex else self._unescape(data)
        if not size:
            #gdb probes for X support with a zero-length write.
            return b'OK'
        if len(data) != size:
            return b'E01'
        self.amiga.writemem(addr, data)
        return b'OK'
    def _breakpoint(self, rest, insert):
        fields = rest.split(b';')[0].split(b',')
        if fields[0] != b'0':
            #Software breakpoints only; neither debugger has watchpoints or hardware ones.
            return b''
        addr = int(fields[1], 16)
        try:
            if insert:
                self.amiga.setbreak(addr)
            else:
                self.amiga.clearbreak(addr)
        except (ValueError, RuntimeError) as error:
            return f"E.{error}".encode("ascii", "replace")
        return b'OK'
    def _vcont(self, packet):
        if packet == b'vCont?':
            return b'vCont;c;C;s;S'
        for action in packet.split(b';')[1:]:
            verb = action.split(b':')[0][0:1]
            if verb in (b'c', b'C'):
                return self._continue(b'')
            if verb in (b's', b'S'):
                return self._step(b'')
        return b''
    def _refusestop(self, text):
        #Never an E reply to a resume packet: gdb reads that as a protocol failure and spins re-reading the status, pinning both ends at 100% CPU.
        #The signal is deliberately not SIGTRAP, which also ends whatever stepping range gdb was in the middle of, so one refusal cannot become a loop of them.
        self._sendpacket(self._console(text))
        return self._stopreply(signal=self.SIGINT)
    def _runrefusal(self):
        if self.amiga.strandedpad:
            return self._refusestop("Refusing to run: a previous session left a call unfinished, so the interrupted context is gone and resuming would run what the call left in the frame. Reboot the Amiga.\n")
        return None
    def _step(self, rest):
        if refusal := self._runrefusal():
            return refusal
        if self.amiga.context["pc"] == self.debugpc:
            #docs/romwack.txt: the PC a Debug() entry leaves is inside the ROM debugger's own exit path, so stepping there single-steps the debugger with the debugger, and the machine does not come back.
            return self._refusestop("Refusing to step from a Debug() entry: the PC is inside the ROM debugger's own exit path, and stepping it single-steps the debugger with the debugger. Get onto code you own first, with set $pc.\n")
        if rest:
            self._setregvalue(len(self.REGNAMES) - 1, int(rest, 16))
        return self._stopreply(self.amiga.step())
    def _continue(self, rest):
        if refusal := self._runrefusal():
            return refusal
        if rest:
            self._setregvalue(len(self.REGNAMES) - 1, int(rest, 16))
        if self.firstcont:
            #cont() deliberately does not restore the context the way resume() does, so without this a session entered by RomWack DEL break-in re-enters immediately and forever, a frame deeper each time.
            self.amiga._resumefixups()
            self.amiga.restorecontext()
            self.firstcont = False
        self.amiga.startcont()
        self.running = True
        while True:
            try:
                stop = self.amiga.waitstop(self.POLLSLICE)
            except TimeoutError:
                if self._interrupted():
                    self._sendpacket(self._console("Nothing on this side can stop a running Amiga: the ROM debugger only answers once the machine is back in it. Assert level 7 (NMI) at the machine to break in.\n"))
                continue
            break
        #Cleared only on the way out of a real stop: gdb hanging up mid-continue leaves the machine running, and the disconnect handler has to know that rather than talk to it.
        self.running = False
        return self._stopreply(stop)
    def _interrupted(self):
        #While the machine runs gdb sends nothing but the interrupt byte, since it is waiting for the stop reply before anything else.
        if not self._fill(0):
            return False
        if b'\x03' not in self.inbuf:
            return False
        self.inbuf = bytearray(self.inbuf.replace(b'\x03', b''))
        return True
    def _causesignal(self, cause):
        if self.amiga.debugger == "SAD":
            return self.SADSIGNALS.get(cause, self.SIGSEGV)
        if 32 <= cause <= 47:
            return self.SIGTRAP
        return self.ROMWACKSIGNALS.get(cause, self.SIGSEGV)
    def _signal(self):
        if self.laststop is None:
            #Nothing has called _stopped() yet, so the entry cause the attach found is all there is.
            return self._causesignal(self.amiga.context["xcpt"])
        if self.laststop["reason"] == "exception":
            return self._causesignal(self.laststop["cause"])
        return self.SIGTRAP
    def _stopreply(self, stop=None, signal=None):
        if stop is not None:
            self.laststop = stop
            self.debugpc = stop["pc"] if stop["reason"] == "debug" else None
        ctx = self.amiga.context
        reply = f"T{(self._signal() if signal is None else signal):02x}0e:{ctx['a'][6]:08x};0f:{ctx['usp']:08x};11:{ctx['pc']:08x};thread:1;"
        if signal is None and self.laststop is not None and self.laststop["reason"] == "breakpoint":
            #Negotiated as swbreak+, so gdb takes the PC as already sitting on the breakpoint rather than two bytes past it, which is what our layer guarantees on both debuggers.
            reply += "swbreak:;"
        return reply.encode("ascii")
    def _entrywasdebug(self):
        if self.amiga.debugger == "SAD":
            return self.amiga.entry == "Debug()"
        return self.amiga.context["xcpt"] == 0
