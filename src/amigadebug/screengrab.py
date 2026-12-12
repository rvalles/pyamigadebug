#Intuition's front screen read out of memory, its bitmap's planes and the palette its ColorMap holds, since the colour registers cannot be read back.
import struct
import zlib
#As the NDK lays them out, the same from 1.3 to 3.2.
ib_FirstScreen = 60
(sc_Width, sc_Height, sc_Title, sc_ViewPort) = (12, 14, 22, 44)
(vp_ColorMap, vp_Modes, vp_RasInfo) = (4, 32, 36)
(LACE, SUPERHIRES, EXTRA_HALFBRITE, DUALPF, HAM, HIRES) = (0x4, 0x20, 0x80, 0x400, 0x800, 0x8000)
#A ColorMap of type 2, graphics 39's on, keeps each gun's low four bits apart, which only AA shows; graphics 39 on sets AA_MLISA whenever Denise is a Lisa, AA on or not.
(COLORMAP_TYPE_V39, gb_ChipRevBits0, GFXF_AA_LISA, GFXF_AA_MLISA) = (2, 236, 8, 16)
#A plane's byte as the eight pixels it holds, a byte of 0 or 1 each.
SPREAD = [bytes(byte >> bit & 1 for bit in range(7, -1, -1)) for byte in range(256)]
class Screenshot(object):
    def __init__(self, title, width, height, depth, modes, palette, lisa, pixels):
        (self.title, self.width, self.height, self.depth, self.modes, self.palette, self.lisa, self.pixels) = (title, width, height, depth, modes, palette, lisa, pixels)
    def describe(self):
        mode = ["superhires" if self.modes & SUPERHIRES else "hires" if self.modes & HIRES else "lores"] + ["interlaced"] * bool(self.modes & LACE)
        mode += [f"HAM{8 if self.depth > 6 else 6}"] * bool(self.modes & HAM) + ["EHB"] * bool(self.modes & EXTRA_HALFBRITE)
        return f"\"{self.title}\", {self.width}x{self.height}, {self.depth} planes, {' '.join(mode)}"
    def _ham(self, row):
        #The control is the bitmap's top two planes in HAM8 too, though the chip set takes HAM8's from its own bottom two: graphics hands it the planes rotated. HAM6's four data bits make a whole gun, HAM8's six a gun's top six.
        bits = 6 if self.depth > 6 else 4
        (r, g, b) = self.palette[0]
        out = bytearray()
        for pixel in row:
            (control, value) = (pixel >> bits, pixel & (1 << bits) - 1)
            if control == 0:
                (r, g, b) = self.palette[value]
            elif control == 1:
                b = value * 17 if bits == 4 else value << 2 | b & 3
            elif control == 2:
                r = value * 17 if bits == 4 else value << 2 | r & 3
            else:
                g = value * 17 if bits == 4 else value << 2 | g & 3
            out += bytes((r, g, b))
        return bytes(out)
    def png(self):
        if self.modes & HAM:
            (rows, palette) = ([self._ham(row) for row in self.pixels], None)
        elif self.modes & EXTRA_HALFBRITE:
            #The sixth plane halves the colour the other five pick: Denise a gun's four bits, Lisa its eight, AA on or not.
            (rows, palette) = (self.pixels, self.palette[:32] + [tuple(gun >> 1 if self.lisa else (gun // 17 >> 1) * 17 for gun in rgb) for rgb in self.palette[:32]])
        else:
            (rows, palette) = (self.pixels, self.palette[:1 << self.depth])
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        header = struct.pack(">IIBBBBB", self.width, self.height, 8, 2 if palette is None else 3, 0, 0, 0)
        image = zlib.compress(b"".join(b"\0" + row for row in rows), 9)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + (b"" if palette is None else chunk(b"PLTE", bytes(gun for rgb in palette for gun in rgb))) + chunk(b"IDAT", image) + chunk(b"IEND", b"")
def frontscreen(session):
    (amiga, execlib, snip) = (session.amiga, session.execlib, session.snip)
    bases = [execlib.OldOpenLibrary(snip.getaddrstr(name)) for name in ("intuition.library", "graphics.library")]
    try:
        return _read(amiga, snip, *bases)
    finally:
        for base in bases:
            execlib.CloseLibrary(base)
def _read(amiga, snip, intuition, graphics):
    screen = amiga.peek32(intuition + ib_FirstScreen)
    if not screen:
        raise LookupError("Intuition has no screen open.")
    head = amiga.readmem(screen, sc_ViewPort + vp_RasInfo + 4)
    (width, height) = struct.unpack_from(">hh", head, sc_Width)
    (title, colormap, rasinfo) = (struct.unpack_from(">I", head, at)[0] for at in (sc_Title, sc_ViewPort + vp_ColorMap, sc_ViewPort + vp_RasInfo))
    modes = struct.unpack_from(">H", head, sc_ViewPort + vp_Modes)[0]
    title = amiga.readstr(title).decode("latin-1") if title else ""
    if modes & DUALPF:
        raise ValueError(f"The front screen, \"{title}\", is a dual-playfield one, which this does not convert.")
    #The RasInfo's bitmap is the one shown, which a double-buffered screen swaps while it draws into the other.
    (bitmap, rx, ry) = struct.unpack(">4xIhh", amiga.readmem(rasinfo, 12))
    bm = amiga.readmem(bitmap, 40)
    (stride, depth) = (struct.unpack_from(">H", bm)[0], bm[5])
    planes = struct.unpack_from(f">{depth}I", bm, 8)
    (cmtype, count, table, low) = struct.unpack(">xBHI4xI", amiga.readmem(colormap, 16))
    high = struct.unpack(f">{count}H", amiga.readmem(table, 2 * count))
    chiprevs = amiga.peek8(graphics + gb_ChipRevBits0)
    if chiprevs & GFXF_AA_LISA and cmtype >= COLORMAP_TYPE_V39:
        palette = [tuple((h >> shift & 15) << 4 | l >> shift & 15 for shift in (8, 4, 0)) for (h, l) in zip(high, struct.unpack(f">{count}H", amiga.readmem(low, 2 * count)))]
    else:
        palette = [tuple((h >> shift & 15) * 17 for shift in (8, 4, 0)) for h in high]
    return Screenshot(title, width, height, depth, modes, palette, bool(chiprevs & (GFXF_AA_LISA | GFXF_AA_MLISA)), _pixels(snip, planes, stride, rx, ry, width, height))
def _pixels(snip, planes, stride, rx, ry, width, height):
    #Row y of a plane is BytesPerRow times y past its pointer, an interleaved bitmap's planes a row apart inside that, so the rows shown are read as spans, overlapping ones merged.
    rowbytes = (rx + width + 7) >> 3
    spans = []
    for (start, end) in sorted((plane + ry * stride, plane + (ry + height - 1) * stride + rowbytes) for plane in planes):
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    blocks = [(start, snip.verifiedreadmem(start, end - start)) for (start, end) in spans]
    def row(addr):
        (start, data) = next((start, data) for (start, data) in blocks if start <= addr < start + len(data))
        return data[addr - start:addr - start + rowbytes]
    pixels = []
    for y in range(ry, ry + height):
        value = 0
        for (index, plane) in enumerate(planes):
            value |= int.from_bytes(b"".join(map(SPREAD.__getitem__, row(plane + y * stride))), "big") << index
        pixels.append(value.to_bytes(rowbytes * 8, "big")[rx:rx + width])
    return pixels
