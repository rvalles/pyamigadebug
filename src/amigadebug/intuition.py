#Intuition's screens as a session sees them: front to back from IntuitionBase, named by number or by title, reordered and moved through Intuition's own calls.
import struct
(ib_ActiveScreen, ib_FirstScreen) = (56, 60)
(sc_LeftEdge, sc_Title, sc_DefaultTitle, sc_ViewPort, sc_RastPort) = (8, 22, 26, 44, 84)
(vp_Modes, rp_BitMap, bm_Depth) = (32, 4, 5)
(LACE, SUPERHIRES, EXTRA_HALFBRITE, DUALPF, HAM, HIRES) = (0x4, 0x20, 0x80, 0x400, 0x800, 0x8000)
(LVOMoveScreen, LVOScreenToBack, LVOScreenToFront) = (-162, -246, -252)
class Screen(object):
    def __init__(self, number, address, head, titles, depth):
        (self.number, self.address, self.titles, self.depth) = (number, address, titles, depth)
        self.title = next((title for title in titles if title), "")
        (self.left, self.top, self.width, self.height, self.mousey, self.mousex) = struct.unpack_from(">hhhhhh", head, sc_LeftEdge)
        self.modes = struct.unpack_from(">H", head, sc_ViewPort + vp_Modes)[0]
    def mode(self):
        words = ["superhires" if self.modes & SUPERHIRES else "hires" if self.modes & HIRES else "lores"] + ["interlaced"] * bool(self.modes & LACE)
        return " ".join(words + ["HAM"] * bool(self.modes & HAM) + ["EHB"] * bool(self.modes & EXTRA_HALFBRITE) + ["dual playfield"] * bool(self.modes & DUALPF))
    def describe(self):
        return f"{self.number} \"{self.title}\" at {self.left},{self.top}, {self.width}x{self.height}, {self.depth} planes, {self.mode()}"
class Intuition(object):
    def __init__(self, session):
        (self.amiga, self.execlib) = (session.amiga, session.execlib)
        self.base = self.execlib.OldOpenLibrary(session.snip.getaddrstr("intuition.library"))
        self.version = self.amiga.peek16(self.base + 20)
    def close(self):
        self.execlib.CloseLibrary(self.base)
    def screens(self):
        (found, address) = ([], self.amiga.peek32(self.base + ib_FirstScreen))
        while address:
            head = self.amiga.readmem(address, sc_RastPort + rp_BitMap + 4)
            #A screen's Title follows its active window, the Workbench's a copyright line or a memory count, so the DefaultTitle it was opened with names it where it has one.
            (title, default) = struct.unpack_from(">II", head, sc_Title)
            titles = tuple(self.amiga.readstr(at).decode("latin-1") if at else "" for at in (default, title))
            depth = self.amiga.peek8(struct.unpack_from(">I", head, sc_RastPort + rp_BitMap)[0] + bm_Depth)
            found.append(Screen(len(found), address, head, titles, depth))
            address = struct.unpack_from(">I", head)[0]
        return found
    def find(self, name=None):
        #A number counts from the front, as screen list prints them; anything else is a piece of either title, which must pick out one screen.
        screens = self.screens()
        if not screens:
            raise LookupError("Intuition has no screens open.")
        if name is None:
            return screens[0]
        if name.isdigit():
            if int(name) < len(screens):
                return screens[int(name)]
            raise LookupError(f"there is no screen {name}: Intuition has {len(screens)}, numbered from 0 at the front.")
        matches = [screen for screen in screens if any(name.lower() in title.lower() for title in screen.titles)]
        if len(matches) != 1:
            raise LookupError(f"{'no' if not matches else len(matches)} screens' titles have {name!r} in them; by number: " + "; ".join(f"{screen.number} \"{screen.title}\"" for screen in screens))
        return matches[0]
    def under(self):
        #A screen behind shows only above the ones in front of it, so the pointer is on the first, front to back, whose top it is not above.
        screens = self.screens()
        return next((screen for screen in screens if screen.mousey >= 0), screens[0]) if screens else None
    def active(self):
        return self.amiga.peek32(self.base + ib_ActiveScreen)
    def tofront(self, screen):
        self.amiga.libcall(base=self.base, lvo=LVOScreenToFront, a0=screen.address)
    def toback(self, screen):
        self.amiga.libcall(base=self.base, lvo=LVOScreenToBack, a0=screen.address)
    def move(self, screen, dx, dy):
        self.amiga.libcall(base=self.base, lvo=LVOMoveScreen, a0=screen.address, d0=dx & 0xFFFFFFFF, d1=dy & 0xFFFFFFFF)
