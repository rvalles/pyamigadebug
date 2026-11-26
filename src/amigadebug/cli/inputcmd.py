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
def _chain(buf, events):
    #ie_NextEvent is an absolute pointer, so a chain can only be built once the buffer it will live in is known.
    return b"".join(struct.pack(">IBBHHhhII", 0 if index == len(events) - 1 else buf + IE_SIZEOF * (index + 1), eventclass, 0, code, qualifier, x, y, 0, 0)
                    for (index, (eventclass, code, qualifier, x, y)) in enumerate(events))
def _sendevents(session, groups, dosutil, settle):
    #Each group is one DoIO, as (message, events); MEASURED, one DoIO delivers exactly ONE keypress however long its chain is, so a caller that wants several sends several groups.
    execlib = session.execlib
    size = IE_SIZEOF * max(len(events) for (_, events) in groups)
    #Pre-v36 these are hand-built out of AllocMem and AllocSignal, so both can fail, and a request built on a port that is not there is poked through address zero.
    if not (msgport := execlib.createmsgport()):
        raise SystemExit("createmsgport() failed.")
    try:
        if not (ioreq := execlib.createiorequest(msgport)):
            raise SystemExit("createiorequest() failed.")
        try:
            if err := execlib.OpenDevice(session.snip.getaddrstr("input.device"), 0, ioreq, 0):
                raise SystemExit(f"OpenDevice input.device failed: {err:#x}")
            try:
                if not (buf := execlib.AllocMem(size, execlib.MEMF_PUBLIC | execlib.MEMF_CLEAR)):
                    raise SystemExit(f"AllocMem({size}) failed.")
                try:
                    for (message, events) in groups:
                        session.snip.verifiedwritemem(buf, _chain(buf, events))
                        #Cleared by hand: a stale IOF_QUICK is what made trackdisk answer without doing the work, twice.
                        session.amiga.poke8(ioreq + io_Flags, 0)
                        session.amiga.poke32(ioreq + io_Data, buf)
                        session.amiga.poke32(ioreq + io_Length, IE_SIZEOF * len(events))
                        session.amiga.poke16(ioreq + io_Command, IND_WRITEEVENT)
                        if ioerr := execlib.DoIO(ioreq):
                            raise SystemExit(f"IND_WRITEEVENT failed with io_Error {ioerr}.")
                        if dosutil:
                            dosutil.doslib.Delay(settle)
                        print(message)
                finally:
                    #input.device destroys the events as it takes them, so the buffer is only ours again once DoIO has returned.
                    execlib.FreeMem(buf, size)
            finally:
                #Deleting a request the device still holds corrupts its device list.
                execlib.CloseDevice(ioreq)
        finally:
            execlib.deleteiorequest(ioreq)
    finally:
        execlib.deletemsgport(msgport)
    return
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
    #Down then up: a key that never comes up is one input.device starts auto-repeating.
    groups = [(f"typed {char!r}", [(IECLASS_RAWKEY, RAWKEY[char][0], RAWKEY[char][1], 0, 0),
                                   (IECLASS_RAWKEY, RAWKEY[char][0] | IECODE_UP_PREFIX, RAWKEY[char][1], 0, 0)])
              for char in text]
    session = opensession(args)
    #Only the settle needs dos.library, and with it a Process to call it from.
    (dosutil, dosbase) = _opendos(session) if args.settle else (None, None)
    try:
        _sendevents(session, groups, dosutil, args.settle)
    finally:
        if dosbase:
            session.execlib.CloseLibrary(dosbase)
        session.close()
    print(f"Typed {len(text)} keystroke{'' if len(text) == 1 else 's'}.")
    print(left(session), file=sys.stderr)
    return 0
