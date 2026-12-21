import sys
import codecs
import struct
from ..intuition import HIRES, LACE, Intuition
from ._common import left, opensession
from .files import _opendos
#Feeds input.device the events keyboard.device and gameport.device would have fed it, which is where the real ones enter too, so everything below runs for real: the input handler chain, intuition, console.device and the console handler, which then satisfies its own pending ACTION_READ and replies its own packet with its own bookkeeping.
#That is the point, since reaching into a blocked program's DosPacket instead duplicates a reply the handler still owes, it having the packet queued, and a non-positive dp_Res1 sends a program down its error path, which for zshell is DisplayAlert's recoverable alert, waiting on a mouse button nobody driving this remotely can press.
(IECLASS_RAWKEY, IECLASS_RAWMOUSE, IECLASS_POINTERPOS, IECLASS_NEWPOINTERPOS, IESUBCLASS_PIXEL) = (1, 2, 4, 0x13, 1)
(IECODE_UP_PREFIX, IECODE_NOBUTTON) = (0x80, 0xFF)
(IEQUALIFIER_LSHIFT, IEQUALIFIER_CONTROL, IEQUALIFIER_RELATIVEMOUSE) = (0x0001, 0x0008, 0x8000)
#Each button's code, and the qualifier bit that says it is held.
BUTTONS = {"left": (0x68, 0x4000), "right": (0x69, 0x2000), "middle": (0x6A, 0x1000)}
#The event, then room for the IEPointerPixel a NEWPOINTERPOS one points at.
(IE_SIZEOF, IEPP_SIZEOF) = (22, 8)
(IND_WRITEEVENT, IND_ADDEVENT, LVOPeekQualifier) = (11, 24, -42)
(io_Device, io_Command, io_Flags, io_Length, io_Data) = (0x14, 0x1C, 0x1E, 0x24, 0x28)
(ib_MouseY, ib_Seconds) = (68, 72)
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
    keys.set_defaults(run=runkeys)
    pointer = sub.add_parser("pointer", help="Say where the mouse pointer is, in the pixels of the screen it is on, which are a screenshot's, or of --screen.")
    pointer.set_defaults(run=runpointer)
    move = sub.add_parser("move", help="Put the mouse pointer on a pixel of the front screen, or of --screen, in a screenshot's coordinates.")
    move.add_argument("x", type=int)
    move.add_argument("y", type=int)
    move.set_defaults(run=runmove)
    click = sub.add_parser("click", help="Click a mouse button where the pointer is, or with --at where it is put first.")
    click.add_argument("button", nargs="?", choices=sorted(BUTTONS), default="left", help="Defaults to left.")
    click.add_argument("--double", action="store_true", help="Click twice, close enough together for Workbench and Intuition to take it as a double-click.")
    press = sub.add_parser("press", help="Press a mouse button and leave it held, as for a drag or a screen's menus, until a release.")
    release = sub.add_parser("release", help="Let go of a mouse button a press left held.")
    for (verb, run) in ((press, runpress), (release, runrelease)):
        verb.add_argument("button", choices=sorted(BUTTONS))
        verb.set_defaults(run=run)
    click.set_defaults(run=runclick)
    for verb in (click, press, release):
        verb.add_argument("--at", type=int, nargs=2, metavar=("X", "Y"), help="Put the pointer on this pixel first.")
    drag = sub.add_parser("drag", help="Press a button on the first point, move through the others with it held, and let go on the last: a window by its bar, or a menu, its title and then its item, with the right button.")
    drag.add_argument("points", type=int, nargs="+", metavar="X Y", help="Pixels, two numbers each, at least two points.")
    drag.add_argument("--button", choices=sorted(BUTTONS), default="left", help="Defaults to left.")
    drag.set_defaults(run=rundrag)
    for verb in (pointer, move, click, press, release, drag):
        verb.add_argument("--screen", help="Count pixels on this screen instead of the front one, which reaches a screen behind where it shows, as one dragged down shows those behind it: its number in screen list, 0 being the front one, or a piece of its title.")
    for verb in (keys, move, click, press, release, drag):
        verb.add_argument("--settle", type=int, default=25, metavar="TICKS", help="Ticks of Delay() after each step, at 50 per second, to let the machine act on it. The Amiga only runs while a call of ours is in flight, so without this what was sent goes unread. 0 skips it, and dos.library with it. Defaults to 25.")
    return parser
class InputStream(object):
    #input.device opened once for a verb's events. Each goes in its own IND_WRITEEVENT, which takes the first event of a chain and no other, whatever 1.3's autodoc said.
    def __init__(self, session, settle):
        (self.session, self.execlib, self.amiga, self.settle) = (session, session.execlib, session.amiga, settle)
        (self.msgport, self.ioreq, self.opened, self.buf, self.dosbase, self.dosutil, self.intuition) = (None, None, False, None, None, None, None)
        try:
            #1.3's input.device answers no event at the boot block's park, IECLASS_NULL included, and DoIO never returns; 40.63 answers there.
            if self.execlib.version < 36 and not self.execlib.is_process():
                raise SystemExit("ThisTask is not a Process, and there 1.3's input.device answers no event, which would leave the machine waiting; boot on, and break in from running program code instead.")
            #Only the settle needs dos.library, and with it a Process to call it from.
            if settle:
                (self.dosutil, self.dosbase) = _opendos(session)
            self.intuition = Intuition(session)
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
            self.device = self.amiga.peek32(ioreq + io_Device)
            if not (buf := self.execlib.AllocMem(IE_SIZEOF + IEPP_SIZEOF, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)):
                raise SystemExit(f"AllocMem({IE_SIZEOF + IEPP_SIZEOF}) failed.")
            self.buf = buf
            self.stamp = 0
        except BaseException:
            self.close()
            raise
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.close()
    def write(self, eventclass, code, qualifier, x=0, y=0, subclass=0, pixel=None, settle=None, command=IND_WRITEEVENT):
        #input.device stamps each event itself from 36 on; before, Intuition takes the sender's stamp, so ours run on from its latest, 20 ms apart, and a double-click's are close together.
        (seconds, micros) = struct.unpack(">II", self.amiga.readmem(self.intuition.base + ib_Seconds, 8))
        self.stamp = max(self.stamp, seconds * 1000000 + micros) + 20000
        position = struct.pack(">I", self.buf + IE_SIZEOF) if pixel else struct.pack(">hh", x, y)
        event = struct.pack(">IBBHH", 0, eventclass, subclass, code, qualifier) + position + struct.pack(">II", *divmod(self.stamp, 1000000))
        self.session.snip.verifiedwritemem(self.buf, event + (struct.pack(">Ihh", *pixel) if pixel else b""))
        #Cleared by hand: a stale IOF_QUICK is what made trackdisk answer without doing the work, twice.
        self.amiga.poke8(self.ioreq + io_Flags, 0)
        self.amiga.poke32(self.ioreq + io_Data, self.buf)
        self.amiga.poke32(self.ioreq + io_Length, IE_SIZEOF)
        self.amiga.poke16(self.ioreq + io_Command, command)
        if ioerr := self.execlib.DoIO(self.ioreq):
            raise SystemExit(f"{'IND_ADDEVENT' if command == IND_ADDEVENT else 'IND_WRITEEVENT'} failed with io_Error {ioerr}.")
        ticks = self.settle if settle is None else settle
        if self.dosutil and ticks:
            self.dosutil.doslib.Delay(ticks)
    def close(self):
        #input.device destroys an event as it takes it, so the buffer is only ours again once DoIO has returned.
        if self.buf:
            self.execlib.FreeMem(self.buf, IE_SIZEOF + IEPP_SIZEOF)
        #Deleting a request the device still holds corrupts its device list.
        if self.opened:
            self.execlib.CloseDevice(self.ioreq)
        if self.ioreq:
            self.execlib.deleteiorequest(self.ioreq)
        if self.msgport:
            self.execlib.deletemsgport(self.msgport)
        if self.intuition:
            self.intuition.close()
        if self.dosbase:
            self.execlib.CloseLibrary(self.dosbase)
        (self.buf, self.opened, self.ioreq, self.msgport, self.intuition, self.dosbase) = (None, False, None, None, None, None)
class Pointer(object):
    #The pointer in a screen's pixels, which Intuition keeps in every screen's MouseX and MouseY: the front screen's, or the one named.
    def __init__(self, stream, screen=None):
        (self.stream, self.amiga, self.intuition, self.name) = (stream, stream.amiga, stream.intuition, screen)
        self.inputversion = self.amiga.peek16(stream.device + 20)
        #A button an earlier press left held is in input.device's own state where IND_ADDEVENT put it there, from 47.
        self.held = self.amiga.libcall(base=stream.device, lvo=LVOPeekQualifier, result="d0") & sum(bit for (_, bit) in BUTTONS.values()) if self.inputversion >= 36 else 0
        #1.3 recomputes the screens' MouseX and MouseY at a pointer event and not when a screen moves, and places the pointer from them: a motionless event first, but only with a screen to place it on, as at a boot block's park, which has none, 1.3's input.device answers no event at all.
        if self.intuition.version < 36 and self.intuition.screens():
            stream.write(IECLASS_RAWMOUSE, IECODE_NOBUTTON, IEQUALIFIER_RELATIVEMOUSE, settle=0)
    def screen(self):
        return self.intuition.find(self.name)
    def where(self, screen=None):
        screen = screen or self.screen()
        return (screen.mousex, screen.mousey, screen.title)
    def move(self, x, y, settle=None):
        screen = self.screen()
        if self.intuition.version >= 36:
            self.stream.write(IECLASS_NEWPOINTERPOS, IECODE_NOBUTTON, self.held, subclass=IESUBCLASS_PIXEL, pixel=(screen.address, x, y), settle=settle)
        else:
            #1.3 places the pointer in IntuitionBase's units, hires pixels across and interlaced lines down from Intuition's View; the screen's own MouseX and MouseY say where its origin lies in them.
            (iy, ix) = struct.unpack(">hh", self.amiga.readmem(self.intuition.base + ib_MouseY, 4))
            (ix, iy) = (ix + (x - screen.mousex) * (1 if screen.modes & HIRES else 2), iy + (y - screen.mousey) * (1 if screen.modes & LACE else 2))
            self.stream.write(IECLASS_POINTERPOS, IECODE_NOBUTTON, self.held, ix, iy, settle=settle)
    def button(self, name, down, settle=None):
        (code, bit) = BUTTONS[name]
        self.held = self.held | bit if down else self.held & ~bit
        #From 47 IND_ADDEVENT keeps input.device's own state in step, which 3.2's Workbench reads before it drags an icon; IND_WRITEEVENT leaves it as the hardware has it.
        self.stream.write(IECLASS_RAWMOUSE, code if down else code | IECODE_UP_PREFIX, self.held | IEQUALIFIER_RELATIVEMOUSE, settle=settle, command=IND_ADDEVENT if self.inputversion >= 47 else IND_WRITEEVENT)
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
def _mouse(args, steps):
    #Opens what the mouse verbs share, runs their steps on the Pointer, and says where the pointer ended up, read back rather than assumed: on the screen named, or else on the front one, or for pointer the one it is over.
    session = opensession(args)
    try:
        with InputStream(session, getattr(args, "settle", 0)) as stream:
            pointer = Pointer(stream, args.screen)
            for line in steps(pointer) or ():
                print(line)
            (x, y, title) = pointer.where(stream.intuition.under() if args.screen is None and args.run is runpointer else None)
    except LookupError as error:
        raise SystemExit(str(error)) from None
    finally:
        session.close()
    print(f"pointer at {x},{y} on \"{title}\"")
    print(left(session), file=sys.stderr)
    return 0
def runpointer(args):
    return _mouse(args, lambda pointer: None)
def runmove(args):
    return _mouse(args, lambda pointer: pointer.move(args.x, args.y))
def runclick(args):
    def steps(pointer):
        if args.at:
            pointer.move(*args.at)
        #A double-click's four events go a tick apart, well inside any double-click time; the settle follows the last.
        for index in range(4 if args.double else 2):
            pointer.button(args.button, index % 2 == 0, settle=None if index == (3 if args.double else 1) else 1)
        return [f"{'double-clicked' if args.double else 'clicked'} {args.button}"]
    return _mouse(args, steps)
def runpress(args):
    def steps(pointer):
        if args.at:
            pointer.move(*args.at)
        pointer.button(args.button, True)
    return _mouse(args, steps)
def runrelease(args):
    def steps(pointer):
        #The button is held, which is what the move's qualifier should say, as it would during a real drag.
        pointer.held |= BUTTONS[args.button][1]
        if args.at:
            pointer.move(*args.at)
        pointer.button(args.button, False)
    return _mouse(args, steps)
def rundrag(args):
    if len(args.points) < 4 or len(args.points) % 2:
        raise SystemExit("drag takes at least two points, each an X and a Y.")
    points = list(zip(args.points[::2], args.points[1::2]))
    def steps(pointer):
        pointer.move(*points[0])
        pointer.button(args.button, True)
        for point in points[1:]:
            pointer.move(*point)
        pointer.button(args.button, False)
        return [f"dragged {args.button} through " + " ".join(f"{x},{y}" for (x, y) in points)]
    return _mouse(args, steps)
