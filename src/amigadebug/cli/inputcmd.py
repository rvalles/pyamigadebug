import sys
import codecs
import struct
from ._common import left, opensession
from .files import _opendos
#Feeds input.device the events keyboard.device would have fed it, which is where the real ones enter too, so everything below runs for real: the input handler chain, intuition, console.device and the console handler, which then satisfies its own pending ACTION_READ and replies its own packet with its own bookkeeping.
#That is the point, since reaching into a blocked program's DosPacket instead duplicates a reply the handler still owes, it having the packet queued, and a non-positive dp_Res1 sends a program down its error path, which for zshell is DisplayAlert's recoverable alert, waiting on a mouse button nobody driving this remotely can press.
(IECLASS_RAWKEY, IECODE_UP_PREFIX, IEQUALIFIER_LSHIFT, IEQUALIFIER_CONTROL, IE_SIZEOF) = (1, 0x80, 0x0001, 0x0008, 22)
IND_WRITEEVENT = 11
(io_Command, io_Flags, io_Length, io_Data) = (0x1C, 0x1E, 0x24, 0x28)
#The US layout, which is what a boot with no keymap loaded uses.
ROWS = ((0x00, "`1234567890-=\\", "~!@#$%^&*()_+|"), (0x10, "qwertyuiop[]", "QWERTYUIOP{}"),
        (0x20, "asdfghjkl;'", 'ASDFGHJKL:"'), (0x31, "zxcvbnm,./", "ZXCVBNM<>?"))
RAWKEY = {" ": (0x40, 0), "\b": (0x41, 0), "\t": (0x42, 0), "\n": (0x44, 0), "\r": (0x44, 0), "\x1b": (0x45, 0), "\x7f": (0x46, 0)}
for (first, plain, shifted) in ROWS:
    for (index, char) in enumerate(plain):
        RAWKEY[char] = (first + index, 0)
    for (index, char) in enumerate(shifted):
        RAWKEY[char] = (first + index, IEQUALIFIER_LSHIFT)
#setdefault, so the three control codes that are really their own keys keep those: backspace, tab and return.
for (index, char) in enumerate("abcdefghijklmnopqrstuvwxyz"):
    RAWKEY.setdefault(chr(index + 1), (RAWKEY[char][0], IEQUALIFIER_CONTROL))
def register(subparsers):
    parser = subparsers.add_parser("input", help="Drive the Amiga's own input stream, as its keyboard and mouse do.")
    sub = parser.add_subparsers(dest="inputcommand", required=True)
    keys = sub.add_parser("keys", help="Type on the Amiga's keyboard. Reaches a program blocked on console input, which a break cannot when the program clears the break signals itself.")
    keys.add_argument("text", help=r"What to type. Python escapes are honoured, so '\n' is Return, '\t' Tab, '\b' Backspace and '\x03' Ctrl-C. Keys are the US layout, which is what a boot with no keymap loaded uses.")
    keys.add_argument("--settle", type=int, default=25, metavar="TICKS", help="Ticks of Delay() after each keystroke, at 50 per second, to let the machine act on it. The Amiga only runs while a call of ours is in flight, so without this the keys go unread. 0 skips it, and dos.library with it. Defaults to 25.")
    keys.set_defaults(run=runkeys)
    return parser
class InputStream(object):
    #input.device opened once for a verb's events. Each goes in its own IND_WRITEEVENT, which takes the first event of a chain and no other, whatever 1.3's autodoc said.
    def __init__(self, session, settle):
        (self.session, self.execlib, self.amiga, self.settle) = (session, session.execlib, session.amiga, settle)
        (self.msgport, self.ioreq, self.opened, self.buf, self.dosbase, self.dosutil) = (None, None, False, None, None, None)
        try:
            #Only the settle needs dos.library, and with it a Process to call it from.
            if settle:
                (self.dosutil, self.dosbase) = _opendos(session)
            #Pre-v36 these are hand-built out of AllocMem and AllocSignal, so both can fail, and a request built on a port that is not there is poked through address zero.
            if not (msgport := self.execlib.createmsgport()):
                raise SystemExit("createmsgport() failed.")
            self.msgport = msgport
            if not (ioreq := self.execlib.createiorequest(msgport)):
                raise SystemExit("createiorequest() failed.")
            self.ioreq = ioreq
            if err := self.execlib.OpenDevice(session.snip.getaddrstr("input.device"), 0, ioreq, 0):
                raise SystemExit(f"OpenDevice input.device failed: {err:#x}")
            self.opened = True
            if not (buf := self.execlib.AllocMem(IE_SIZEOF, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)):
                raise SystemExit(f"AllocMem({IE_SIZEOF}) failed.")
            self.buf = buf
        except BaseException:
            self.close()
            raise
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.close()
    def write(self, eventclass, code, qualifier, settle=None):
        self.session.snip.verifiedwritemem(self.buf, struct.pack(">IBBHHhhII", 0, eventclass, 0, code, qualifier, 0, 0, 0, 0))
        #Cleared by hand: a stale IOF_QUICK is what made trackdisk answer without doing the work, twice.
        self.amiga.poke8(self.ioreq + io_Flags, 0)
        self.amiga.poke32(self.ioreq + io_Data, self.buf)
        self.amiga.poke32(self.ioreq + io_Length, IE_SIZEOF)
        self.amiga.poke16(self.ioreq + io_Command, IND_WRITEEVENT)
        if ioerr := self.execlib.DoIO(self.ioreq):
            raise SystemExit(f"IND_WRITEEVENT failed with io_Error {ioerr}.")
        ticks = self.settle if settle is None else settle
        if self.dosutil and ticks:
            self.dosutil.doslib.Delay(ticks)
    def close(self):
        #input.device destroys an event as it takes it, so the buffer is only ours again once DoIO has returned.
        if self.buf:
            self.execlib.FreeMem(self.buf, IE_SIZEOF)
        #Deleting a request the device still holds corrupts its device list.
        if self.opened:
            self.execlib.CloseDevice(self.ioreq)
        if self.ioreq:
            self.execlib.deleteiorequest(self.ioreq)
        if self.msgport:
            self.execlib.deletemsgport(self.msgport)
        if self.dosbase:
            self.execlib.CloseLibrary(self.dosbase)
        (self.buf, self.opened, self.ioreq, self.msgport, self.dosbase) = (None, False, None, None, None)
def _name(char):
    (code, qualifier) = RAWKEY[char]
    return f"{code:02x}" + ("+shift" if qualifier & IEQUALIFIER_LSHIFT else "+ctrl" if qualifier & IEQUALIFIER_CONTROL else "")
def runkeys(args):
    text = codecs.decode(args.text, "unicode_escape")
    if unknown := sorted({char for char in text if char not in RAWKEY}):
        raise SystemExit(f"no US-layout key for {''.join(unknown)!r}.")
    if not text:
        raise SystemExit("nothing to type.")
    print(f"{text!r} -> " + " ".join(_name(char) for char in text))
    session = opensession(args)
    try:
        with InputStream(session, args.settle) as stream:
            for char in text:
                (code, qualifier) = RAWKEY[char]
                stream.write(IECLASS_RAWKEY, code, qualifier, settle=0)
                stream.write(IECLASS_RAWKEY, code | IECODE_UP_PREFIX, qualifier)
                print(f"typed {char!r}")
    finally:
        session.close()
    print(f"Typed {len(text)} keystroke{'' if len(text) == 1 else 's'}.")
    print(left(session), file=sys.stderr)
    return 0
