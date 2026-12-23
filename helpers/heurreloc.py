#Finds a kickstart's relocation sites, the longwords that hold an address in the ROM, from the image alone, by its 68k code and its own structures, and writes them as a table in SKick's .RTB format.
#A table it writes can be wrong, a site missed or a constant taken for one: check a new one before a kick is trusted to it.
#The tables in src/amigadebug/asm/kicktables are what it writes for their images, byte for byte, with capstone 5.0.9.
#Its rules were chosen by scoring what it finds against known-good relocation tables.
#Where SKick ships a table for an image of those in src/amigadebug/asm/kicktables, the sites are the same.
#Tuned on images based at $F80000 and $FC0000: on one linked elsewhere, as the $200000 developer builds are, it takes constants for sites and misses real ones.
#Needs capstone, which amigadebug does not depend on.
import argparse, collections, os, struct, sys
import capstone
from capstone import m68k
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from amigadebug import kickfile
MD = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_040)
MD.detail = True
(IMM, ABSL, PCDISP) = (m68k.M68K_AM_IMMEDIATE, m68k.M68K_AM_ABSOLUTE_DATA_LONG, m68k.M68K_AM_PCI_DISP)
#The 68020 indexed forms whose base displacement can be a 32-bit address.
BASEDISP = (m68k.M68K_AM_AREGI_INDEX_BASE_DISP, m68k.M68K_AM_MEMI_POST_INDEX, m68k.M68K_AM_MEMI_PRE_INDEX)
ENDS = {"rts", "rte", "rtr", "rtd", "illegal", "stop", "reset", "bra", "jmp"}
#Instruction forms whose long operand was a real site in the tables this was checked against and never a false one; anything else is left alone.
CALLS = {"jsr", "jmp", "pea.l", "lea.l"}
#Spacings at which a pointer between two others marks an array of structures.
STRIDES = range(4, 34, 2)
#Instructions that hand an address to someone else to call: a hook, an interrupt server, a task's entry point.
HANDOFF = {"lea.l", "pea.l", "move.l", "movea.l"}
#Instructions that read a long operand rather than take its address.
LITERAL = {"move", "movea", "cmp", "cmpa", "add", "adda", "sub", "suba"}
#Opcodes no hook or server body starts its run with, so data that decodes into one is not taken for code.
ODD = {"illegal", "bkpt", "reset", "stop", "cas", "cas2", "chk2", "cmp2", "callm", "rtm", "move16", "moves", "tbls", "tblu", "tblsn", "tblun", "lpstop", "bgnd", "pack", "unpk"}
def L(rom, o):
    return struct.unpack_from(">I", rom, o)[0]
def W(rom, o):
    return struct.unpack_from(">H", rom, o)[0]
class Image:
    def __init__(self, rom, base):
        (self.rom, self.base, self.size) = (rom, base, len(rom))
        self.cache = {}
    def inrom(self, v):
        return self.base <= v < self.base + self.size
    def decode(self, o):
        if o in self.cache:
            return self.cache[o]
        i = None
        if 0 <= o < self.size - 1 and not o & 1:
            for i in MD.disasm(self.rom[o:o + 24], self.base + o, 1):
                break
            if i is not None and i.id == 0:
                i = None
        self.cache[o] = i
        return i
def flowtarget(i):
    for op in i.operands:
        if op.type == m68k.M68K_OP_BR_DISP:
            return (i.address + 2 + op.br_disp.disp) & 0xFFFFFFFF
        if op.type == m68k.M68K_OP_MEM and op.address_mode == ABSL:
            return op.imm & 0xFFFFFFFF
        if op.type == m68k.M68K_OP_MEM and op.address_mode == PCDISP:
            return (i.address + 2 + op.mem.disp) & 0xFFFFFFFF
    return None
def refs(i):
    out = []
    for op in i.operands:
        if op.type == m68k.M68K_OP_MEM and op.address_mode == PCDISP:
            out.append((i.address + 2 + op.mem.disp) & 0xFFFFFFFF)
        elif op.type == m68k.M68K_OP_MEM and op.address_mode == ABSL:
            out.append(op.imm & 0xFFFFFFFF)
        elif op.type == m68k.M68K_OP_IMM and op.address_mode == IMM:
            out.append(op.imm & 0xFFFFFFFF)
    return out
def ends(i):
    m = i.mnemonic.split(".")[0]
    return m in ENDS or m68k.M68K_GRP_RET in i.groups or m68k.M68K_GRP_IRET in i.groups
def prologue(w):
    #link, movem.l to -(sp), move.l An,-(sp): how a function body opens.
    return 0x4E50 <= w <= 0x4E57 or w == 0x48E7 or (w & 0xFFF8) == 0x2F08
def oddop(i):
    m = i.mnemonic.split(".")[0]
    return m in ODD or m[0] in "fp" and m != "pea"
def branchword(img, p):
    #The displacement after a bra.w, bsr.w or bcc.w opcode that decodes on cleanly: not a string's "o",0 or a pointer's low word.
    return p >= 2 and (W(img.rom, p - 2) & 0xF0FF) == 0x6000 and codestart(img, p - 2)
def codestart(img, o):
    #A handed-off address is taken for code only where a clean run from it reaches a flow end: data rarely decodes that far without an illegal, line-A or line-F word.
    #Two printable bytes and a NUL are as often move.l #imm,-(sp) as text.
    if not 0 <= o < img.size - 1 or o & 1 or W(img.rom, o) == 0 or isstring(img.rom, o) and img.rom.find(b"\0", o) - o >= 4:
        return False
    for _ in range(64):
        i = img.decode(o)
        if i is None:
            return False
        #A zero longword, even across two instructions, ends a TagItem list or pads a structure; code does not have one.
        if oddop(i) or any(L(img.rom, q) == 0 for q in range(o, min(o + i.size, img.size - 3), 2)):
            return False
        if ends(i):
            return True
        o += i.size
    return False
def romtags(img):
    return [o for o in range(0, img.size - 26, 2) if W(img.rom, o) == 0x4AFC and L(img.rom, o + 2) == img.base + o]
def functable(img, o):
    #Both forms: absolute longwords ending -1, or $FFFF then word offsets from the table ending $FFFF.
    (rom, entries, sites) = (img.rom, [], [])
    if not 0 <= o < img.size - 4:
        return None
    if W(rom, o) == 0xFFFF:
        p = o + 2
        while p < img.size - 2 and W(rom, p) != 0xFFFF:
            entries.append(o + struct.unpack_from(">h", rom, p)[0])
            p += 2
    else:
        p = o
        while p < img.size - 4 and L(rom, p) != 0xFFFFFFFF:
            if not img.inrom(L(rom, p)):
                return None
            entries.append(L(rom, p) - img.base)
            sites.append(p)
            p += 4
    if len(entries) < 2 or any(not 0 <= e < img.size or e & 1 for e in entries):
        return None
    if not all(runs(img, e, 3) for e in entries):
        return None
    return (entries, sites)
def runs(img, o, n):
    for _ in range(n):
        i = img.decode(o)
        if i is None or i.mnemonic == "illegal":
            return False
        if ends(i):
            return True
        o += i.size
    return True
def initstruct(img, o, limit=1024):
    #exec InitStruct: word-aligned command byte (type 7-6, size 5-4, count 3-0), a byte or 24-bit offset for types 2 and 3, word-aligned data, and a zero command to end.
    (rom, p, longs, n) = (img.rom, o, [], 0)
    while p < min(img.size - 1, o + limit):
        p += p & 1
        c = rom[p]
        p += 1
        if c == 0:
            return longs if n >= 2 else None
        (kind, sz, count) = (c >> 6, (c >> 4) & 3, (c & 15) + 1)
        if sz == 3:
            return None
        p += (0, 0, 1, 3)[kind]
        width = (4, 2, 1)[sz]
        if width > 1:
            p += p & 1
        for _ in range(1 if kind == 1 else count):
            if width == 4:
                longs.append(p)
            p += width
        n += 1
    return None
class Analysis:
    def __init__(self, img):
        self.img = img
        self.insns = {}
        self.code = bytearray(img.size)
        self.sites = {}
        self.tables = {}
        self.seen = set()
        self.tried = set()
        #Word offsets of switch tables, which look like pointers in a 512K ROM and never are.
        self.notptr = set()
        self.fence = None
    def site(self, p, why):
        if self.img.inrom(L(self.img.rom, p)) and p - 2 not in self.sites and p + 2 not in self.sites and p not in self.notptr and p + 2 not in self.notptr:
            self.sites.setdefault(p, why)
    def descend(self, work):
        (img, insns, code) = (self.img, self.insns, self.code)
        while work:
            o = work.pop()
            #A start that does not decode would otherwise be handed back by follow() on every pass, and the fixpoint never ends.
            self.tried.add(o)
            prev = None
            while 0 <= o < img.size - 1 and o not in insns:
                i = img.decode(o)
                if i is None:
                    break
                insns[o] = i
                code[o:o + i.size] = b"\x01" * min(i.size, img.size - o)
                if m68k.M68K_GRP_JUMP in i.groups or m68k.M68K_GRP_BRANCH_RELATIVE in i.groups:
                    t = flowtarget(i)
                    if t is not None and img.inrom(t):
                        work.append(t - img.base)
                    if i.mnemonic == "jmp" and i.operands[0].address_mode == m68k.M68K_AM_PCI_INDEX_8_BIT_DISP:
                        work += self.switch(o, i, prev)
                for t in refs(i):
                    if img.inrom(t) and t not in self.seen:
                        self.seen.add(t)
                        ft = functable(img, t - img.base)
                        if ft:
                            self.tables[t - img.base] = ft
                            work += ft[0]
                        elif i.mnemonic in HANDOFF and codestart(img, t - img.base):
                            work.append(t - img.base)
                if ends(i):
                    break
                (prev, o) = ((o, i), o + i.size)
    def switch(self, o, i, prev):
        #jmp or jsr d(pc,dN): after move.w d(pc,dN),dN naming the same base, a table of word offsets from it; otherwise a run of branches the index lands on.
        (img, rom) = (self.img, self.img.rom)
        base = o + 2 + i.operands[0].mem.disp
        (out, k) = ([], 0)
        if prev and prev[1].mnemonic == "move.w" and prev[1].operands[0].address_mode == m68k.M68K_AM_PCI_INDEX_8_BIT_DISP and prev[0] + 2 + prev[1].operands[0].mem.disp == base:
            first = img.size
            #The bound test's branch to the default case, just before the index is doubled and read, lands where the table ends.
            for q in range(prev[0] - 8, prev[0], 2):
                j = img.decode(q)
                if j is not None and j.mnemonic[:1] == "b" and j.mnemonic.split(".")[0] not in ("bra", "bsr", "btst", "bset", "bclr", "bchg") and q + j.size in (prev[0], prev[0] - 2):
                    t = flowtarget(j)
                    if t is not None and t - img.base > base:
                        first = min(first, t - img.base)
            while k < 512 and base + 2 * k < min(first, img.size - 1):
                t = base + struct.unpack_from(">h", rom, base + 2 * k)[0]
                if t & 1 or not 0 <= t < img.size or img.decode(t) is None:
                    break
                out.append(t)
                self.notptr.update((base + 2 * k, base + 2 * k + 1))
                first = min(first, t) if t > base else first
                k += 1
            return out
        p = base
        while k < 256 and 0 <= p < img.size - 1:
            j = img.decode(p)
            if j is None or j.mnemonic.split(".")[0] not in ("bra", "jmp"):
                break
            out.append(p)
            (p, k) = (p + j.size, k + 1)
        return out
    def seeds(self):
        (img, rom) = (self.img, self.img.rom)
        work = [L(rom, 4) - img.base]
        if img.size == 0x80000 and W(rom, 0x40000) == 0x1111 and W(rom, 0x40002) == 0x4EF9 and img.inrom(L(rom, 0x40004)):
            self.site(0x40004, "header")
            work.append(L(rom, 0x40004) - img.base)
        for t in romtags(img):
            for f in (2, 6, 14, 18, 22):
                self.site(t + f, "romtag")
            (flags, init) = (rom[t + 10], L(rom, t + 22))
            if not img.inrom(init):
                continue
            if not flags & 0x80:
                work.append(init - img.base)
                continue
            it = init - img.base
            for f in (4, 8, 12):
                self.site(it + f, "autoinit")
            (ft, dt, ir) = (L(rom, it + 4), L(rom, it + 8), L(rom, it + 12))
            if img.inrom(ir):
                work.append(ir - img.base)
            if img.inrom(ft):
                f = functable(img, ft - img.base)
                if f:
                    self.tables[ft - img.base] = f
                    work += f[0]
            if img.inrom(dt):
                for p in initstruct(img, dt - img.base) or ():
                    self.site(p, "initstruct")
        return work
    def sweep(self):
        #A linear decode of what the descent did not reach; a zero word after an end of flow is padding, which as ori.b swallows the next opcode.
        (img, out, o, flowed) = (self.img, {}, 0, True)
        while o < img.size - 1:
            if self.code[o]:
                (o, flowed) = (o + 1, True)
                continue
            o += o & 1
            if flowed and W(img.rom, o) == 0:
                o += 2
                continue
            i = img.decode(o)
            #An instruction that would run into descended code is data in front of it.
            if i is None or any(self.code[o:o + i.size]):
                (o, flowed) = (o + 2, True)
                continue
            out[o] = i
            o += i.size
            flowed = ends(i)
        return out
    def operands(self, insns, why, code=False):
        (img, rom) = (self.img, self.img.rom)
        top = img.base + img.size
        for (o, i) in insns.items():
            for (p, kind, op) in longoperands(img, o, i):
                if accepted(img, i, kind, op, L(rom, p), code or why == "code") and not (i.mnemonic == "move.l" and kind == "imm" and notpointer(img, insns, o, i)):
                    self.site(p, why)
                #1.x works its own start out from move.l #$0100000C, a point just past its top, less the size in its footer, so that constant moves with the rest.
                elif why == "code" and kind == "imm" and img.size == 0x40000 and i.mnemonic in ("move.l", "movea.l") and top < L(rom, p) <= top + 0x10:
                    self.sites.setdefault(p, why)
            #A longword the code reads PC-relative is a literal, and an address in the ROM there is a pointer: exec's resident range table is named this way.
            if why == "code" and i.mnemonic.split(".")[0] in LITERAL and i.mnemonic.endswith(".l") and i.operands and i.operands[0].type == m68k.M68K_OP_MEM and i.operands[0].address_mode == PCDISP:
                t = o + 2 + i.operands[0].mem.disp
                if 0 <= t <= img.size - 4 and not t & 1 and not self.code[t]:
                    self.site(t, "pclit")
    def thunks(self):
        #A jmp, jsr or pea with an absolute-long operand, outside the descent, wherever the sweep fell out of step with it: the opcode word alone is evidence enough.
        (img, rom) = (self.img, self.img.rom)
        for p in range(2, img.size - 3, 2):
            if self.code[p - 2] or self.code[p] or p in self.sites or not img.inrom(L(rom, p)):
                continue
            if W(rom, p - 2) == 0x4879 or W(rom, p - 2) in (0x4EB9, 0x4EF9) and not L(rom, p) & 1:
                self.site(p, "thunk")
    def structures(self):
        (img, rom) = (self.img, self.img.rom)
        for (entries, fsites) in self.tables.values():
            for p in fsites:
                self.site(p, "functable")
        #A library's InitStruct table opens with INITBYTE LN_TYPE or INITLONG LN_NAME, which is distinctive enough to parse wherever it occurs.
        for o in range(0, img.size - 8, 2):
            if rom[o] == 0xA0 and rom[o + 1] == 0x08 and rom[o + 3] == 0 and 1 <= rom[o + 2] <= 15 or W(rom, o) == 0x800A and img.inrom(L(rom, o + 2)) and isstring(rom, L(rom, o + 2) - img.base):
                for p in initstruct(img, o) or ():
                    self.site(p, "libinit")
        #Six consecutive even longwords into the ROM, at least four different and all within 4K of each other, are part of a jump or dispatch table.
        for p in range(0, img.size - 23, 2):
            vals = [L(rom, r) for r in range(p, p + 24, 4)]
            if all(img.inrom(v) and not v & 1 for v in vals) and len(set(vals)) >= 4 and max(vals) - min(vals) <= 4096:
                for r in range(p, p + 24, 4):
                    if not self.code[r]:
                        self.site(r, "table")
        #A longword pointing within 64 bytes of itself is a list node or a structure naming its own inline data.
        for p in range(0, img.size - 3, 2):
            if not self.code[p] and -64 <= L(rom, p) - img.base - p <= 64 and not branchword(img, p):
                self.site(p, "near")
        #The ROM range table: (start, exclusive end) pairs ending -1. Only the pair naming this image moves; the extended-ROM pair beside it does not.
        for o in range(0, img.size - 7, 2):
            if L(rom, o) == img.base and L(rom, o + 4) == img.base + img.size:
                self.sites.setdefault(o, "range")
                self.sites.setdefault(o + 4, "range")
        self.site(img.size - 0x1C, "footer")
    def run(self):
        #Accepted calls and tables lead to more code, so everything after the descent is redone until nothing new turns up.
        self.outer()
        (work, fixed) = (self.seeds(), dict(self.sites))
        while True:
            self.descend(work)
            self.sites = dict(fixed)
            self.operands(self.insns, "code")
            self.swept = self.sweep()
            #An island is code by its shape, so its absolute operands are addresses as in descended code.
            island = self.islands()
            self.operands({o: i for (o, i) in self.swept.items() if o in island}, "island", True)
            self.operands(self.swept, "sweep")
            self.thunks()
            self.structures()
            self.pointerruns()
            work = self.follow() + self.datasweep()
            if not work:
                spans = self.images()
                for p in [p for (p, why) in self.sites.items() if why == "data" and any(a <= p < b for (a, b) in spans)]:
                    del self.sites[p]
                return self.sites
    def images(self):
        #An Image's bitmap holds no pointer whatever its rows look like (1.x's depth gadget: 00FFFC00 six times); an Image is known by its ImageData site and a plausible place, size, depth and NextImage.
        (img, rom, spans) = (self.img, self.img.rom, [])
        for q in self.sites:
            s = q - 10
            if s < 0 or s + 20 > img.size:
                continue
            (x, y, w, h, d) = struct.unpack_from(">hhHHH", rom, s)
            if -1024 < x < 1024 and -1024 < y < 1024 and 1 <= w <= 1024 and 1 <= h <= 1024 and 1 <= d <= 8 and (L(rom, s + 16) == 0 or img.inrom(L(rom, s + 16))):
                t = L(rom, q) - img.base
                spans.append((t, t + (w + 15) // 16 * 2 * h * bin(rom[s + 14] & ((1 << d) - 1)).count("1")))
        return spans
    def outer(self):
        #The ROM's own scaffolding that names other regions: a range table's pairs after this image's own, up to its -1, and a header copied in away from a 256K boundary, which nothing boots through.
        (img, rom) = (self.img, self.img.rom)
        for o in range(0, img.size - 7, 2):
            if L(rom, o) == img.base and L(rom, o + 4) == img.base + img.size:
                q = o + 8
                while q < min(o + 136, img.size - 3) and L(rom, q) != 0xFFFFFFFF and not L(rom, q) & 0xFFFF:
                    self.notptr.update(range(q, q + 4))
                    q += 4
            if o % 0x40000 and W(rom, o) in (0x1111, 0x1114) and W(rom, o + 2) == 0x4EF9:
                self.notptr.update(range(o + 4, o + 8))
    def islands(self):
        #Runs of swept instructions that decode cleanly and end in a flow end or fall into descended code: code nothing reached, whose operands only look like pointers.
        (cover, run, prev) = (set(), [], None)
        bad = lambda i: oddop(i) or i.bytes[:2] == b"\0\0"
        #A branch into a zero word or to an odd address is data decoding as code.
        def wild(i):
            if not any(op.type == m68k.M68K_OP_BR_DISP for op in i.operands):
                return False
            t = flowtarget(i) - self.img.base
            return 0 <= t < self.img.size - 1 and (t & 1 or W(self.img.rom, t) == 0)
        #Three ROM addresses in a row at a spacing of four or eight are a pointer table, which decodes as ori.
        inr = lambda q: 0 <= q <= self.img.size - 4 and self.img.inrom(L(self.img.rom, q))
        table = lambda o: any(inr(o - j * s) and inr(o + (1 - j) * s) and inr(o + (2 - j) * s) for s in (4, 8) for j in (0, 1, 2))
        def close():
            if len(run) >= 2:
                (lo, li) = run[-1]
                if any(table(q) for (o, i) in run for q in range(o, o + i.size, 2)):
                    run.clear()
                    return
                #A run of $00xx opcodes alone is a pool of pointers in front of code, which decode as ori.
                if (ends(li) or lo + li.size in self.insns) and not any(bad(i) or wild(i) for (_, i) in run) and any(i.bytes[0] for (_, i) in run):
                    for (o, i) in run:
                        cover.update(range(o, o + i.size))
            run.clear()
        for o in sorted(self.swept):
            i = self.swept[o]
            if prev is not None and o != prev:
                close()
            run.append((o, i))
            prev = o + i.size
            if ends(i):
                close()
                prev = None
        close()
        #Three branches back to back are a jump table some computed jmp lands in.
        for o in self.swept:
            q = o
            while q in self.swept and self.swept[q].mnemonic.split(".")[0] in ("bra", "jmp"):
                q += self.swept[q].size
            if q - o >= 6 and len([r for r in range(o, q) if r in self.swept]) >= 3:
                cover.update(range(o, q))
        #And from a function's opening on, until a flow end, a zero word, an odd opcode or a gap, once that is three instructions.
        for o in self.swept:
            if not prologue(W(self.img.rom, o)):
                continue
            (q, piece) = (o, [])
            while q in self.swept and not bad(self.swept[q]):
                piece.append(q)
                if ends(self.swept[q]):
                    break
                q += self.swept[q].size
            if len(piece) >= 3:
                for q in piece:
                    cover.update(range(q, q + self.swept[q].size))
        return cover
    def keymaps(self):
        #A KeyMap is eight pointers: types and map for the 64 low keys and the 56 high ones; a key typed as string or dead, and not NOP, maps to a pointer, odd as often as not.
        (img, rom, out) = (self.img, self.img.rom, [])
        for p in range(0, img.size - 32, 2):
            ptrs = [L(rom, p + 4 * k) - img.base for k in range(8)]
            if not all(0 <= v < img.size for v in ptrs):
                continue
            sites = []
            for (types, table, n) in ((ptrs[0], ptrs[1], 0x40), (ptrs[4], ptrs[5], 0x38)):
                if table & 1 or table + 4 * n > img.size or types + n > img.size:
                    sites = None
                    break
                keyed = [table + 4 * k for k in range(n) if rom[types + k] & 0xE0 in (0x20, 0x40, 0x60)]
                if not all(img.inrom(L(rom, q)) for q in keyed):
                    sites = None
                    break
                sites += keyed
            if sites and len(sites) >= 3:
                out += sites
        return out
    def fonts(self):
        #A ROM TextFont's glyph bitmap and tables are raw words, located exactly through the font found by its name.
        (img, rom, fence) = (self.img, self.img.rom, set())
        o = rom.find(b"topaz.font\0")
        while o >= 0:
            v = img.base + o
            for q in range(10, img.size - 52, 2):
                if L(rom, q) != v:
                    continue
                #ln_Type is not NT_FONT in the ROM's copy, so the TextFont is told by its own fields; the 1.x fonts and 3.1's topaz 9 leave out mn_ReplyPort, 4 bytes.
                for f in (q - 10, q - 14):
                    (ysize, xsize, lo, hi, data, modulo, loc, space, kern) = (W(rom, f + 20), W(rom, f + 24), rom[f + 32], rom[f + 33], L(rom, f + 34), W(rom, f + 38), L(rom, f + 40), L(rom, f + 44), L(rom, f + 48))
                    if not (4 <= ysize <= 32 and 4 <= xsize <= 32 and lo <= hi and img.inrom(data) and img.inrom(loc) and 0 < modulo <= 2048):
                        continue
                    n = hi - lo + 2
                    for (a, size) in ((data, modulo * ysize), (loc, 4 * n), (space, 2 * n), (kern, 2 * n)):
                        if img.inrom(a) and size < 0x10000:
                            fence.update(range(a - img.base, a - img.base + size))
            o = rom.find(b"topaz.font\0", o + 1)
        return fence
    def switches(self):
        #move.w d(pc,dN),dN / jmp or jsr d(pc,dN) wherever the bytes say so, reached or not: its word table is fenced and what it names is code.
        (img, rom, out) = (self.img, self.img.rom, [])
        for o in range(4, img.size - 8, 2):
            if W(rom, o) in (0x4EFB, 0x4EBB):
                j = img.decode(o)
                if j is None or j.operands[0].address_mode != m68k.M68K_AM_PCI_INDEX_8_BIT_DISP:
                    continue
                i = img.decode(o - 4) if (W(rom, o - 4) & 0xF1FF) == 0x303B else None
                out += self.switch(o, j, (o - 4, i) if i is not None else None)
                #A table the code also lea's and walks to a zero longword holds offsets and codes, not pointers (46.143 scsi.device's SCSI command table).
                base = o + 2 + j.operands[0].mem.disp
                if any((W(rom, q) & 0xF1FF) == 0x41FA and q + 2 + struct.unpack_from(">h", rom, q + 2)[0] == base for q in range(max(0, o - 64), o, 2)):
                    end = next((e for e in range(base, min(base + 1024, img.size - 3), 2) if L(rom, e) == 0), None)
                    if end is not None:
                        self.notptr.update(range(base, end + 4))
        return [t for t in out if t not in self.insns]
    def datasweep(self):
        work = []
        #Outside code every in-window longword is a pointer unless its shape says otherwise: a target inside an instruction, an odd target with no pointer near it, a repeated word, or a low word of $0000 or $FFFF, which masks and 64K bounds have and objects never do.
        (img, rom) = (self.img, self.img.rom)
        island = self.islands()
        if self.fence is None:
            self.fence = self.fonts()
            self.keyed = self.keymaps()
            work += self.switches()
        for q in self.keyed:
            if not any(q + d in self.sites for d in (-2, 0, 2)):
                self.sites[q] = "keymap"
        #Only rules other than this one vouch for a target, or false pointers in a bitmap would vouch for each other.
        self.pointed = {L(rom, p) - img.base for (p, why) in self.sites.items() if why != "data"}
        inr = lambda q: 0 <= q <= img.size - 4 and img.inrom(L(rom, q))
        shaped = lambda q: inr(q) and W(rom, q) != W(rom, q + 2) and W(rom, q + 2) not in (0, 0xFFFF)
        last = None
        #A twin of a taken pointer has its target and the same eight bytes of structure in front, but for the word just before: an array's member that an island hid.
        twins = collections.defaultdict(set)
        for q in self.sites:
            if q >= 10:
                twins[L(rom, q)].add(rom[q - 10:q - 2])
        #A relative function table is words up to its closing $FFFF; from four entries, a library's least, no longword in it is a pointer (layers' 00FE00CA).
        relwords = {q for (t, (entries, _)) in self.tables.items() if W(rom, t) == 0xFFFF and len(entries) >= 4 for q in range(t, t + 4 + 2 * len(entries), 2)}
        for p in range(0, img.size - 3, 2):
            v = L(rom, p)
            if not img.inrom(v) or p in self.sites or p - 2 in self.sites or p + 2 in self.sites or any(self.code[p:p + 4]) or last == p - 2:
                continue
            if p in island and not (p >= 10 and rom[p - 10:p - 2] in twins.get(v, ())):
                continue
            (t, lo) = (v - img.base, v & 0xFFFF)
            k = self.kind(t)
            #The descent can run on from code into the text after it and decode across the function that follows, which a target opening like a function, or right after an rts and its pad, corrects.
            if k == "mid" and (prologue(W(rom, t)) or W(rom, t - 2) == 0x4E75 or W(rom, t - 2) == 0 and W(rom, t - 4) == 0x4E75) and codestart(img, t):
                k = "fn"
            #A target inside an instruction is a straddle, unless pointers on both sides say this is an array and the decode there was wrong.
            if lo in (0, 0xFFFF) or v >> 16 == lo or k == "mid" and not (inr(p - 4) and inr(p + 4)) or t & 1 and k != "str" and not any(inr(p + d) for d in (-8, -4, 4, 8)) or k == "odd":
                continue
            #Inside code nothing reached a target must start an instruction, as in descended code.
            if t in island and t not in self.swept:
                continue
            #Among words below $800 a $00Fx word is a table entry, unless it points at a string of eight or more characters, sits between two pointers, or follows a zero word with a pointer or zero after; the two- to four-character "strings" such tables point at are code.
            text = k == "str" and rom.index(0, t) - t >= 8
            table = lambda lim: lo < lim and W(rom, p - 2) < lim and p + 6 <= img.size and W(rom, p + 4) < lim and not text and not (shaped(p - 4) and shaped(p + 4)) and not (W(rom, p - 2) == 0 and (L(rom, p + 4) == 0 or shaped(p + 4)))
            #Words up to $FFF (graphics' 12-bit colours, dos's date fields) make such a table too. A pointer just taken opens a record, and so does a zero longword, below $800 only before code or an object.
            opened = p - 4 in self.sites or L(rom, p - 4) == 0 and (k in ("fn", "obj", "swfn") or not table(0x800))
            if table(0x1000) and not opened:
                continue
            #A word in front of a function body nothing reached, which only the straddle makes look like a pointer.
            if p + 4 <= img.size - 2 and prologue(W(rom, p + 2)) and codestart(img, p + 2):
                continue
            #A 68040 transparent-translation value loaded for movec, in code nothing reached.
            if p >= 2 and (W(rom, p - 2) & 0xF1FF) == 0x203C and p + 6 <= img.size and W(rom, p + 4) == 0x4E7B:
                continue
            #The displacement of a bra.w, bsr.w or bcc.w, and the mask of an and.w #imm,Dn, in code nothing reached (A4000 scsi.device's branch table, mathieeesingbas' FPU exception mapper).
            if branchword(img, p) or p >= 2 and (W(rom, p - 2) & 0xF1FF) == 0xC07C and codestart(img, p - 2):
                continue
            #A locale record, {UWORD id, UWORD length, text ending its NUL at that length}: 3.2's extended workbench.library strings.
            if 2 <= lo < 0x200 and not lo & 1 and p + 4 + lo <= img.size and 32 <= rom[p + 4] < 127 and rom[p + 3 + lo] == 0:
                continue
            #Its low word under other high words 4 or 8 bytes off, those outside the ROM, is a record's field and no pointer (NCR scsi.device's SCRIPTS jumps read two bytes off: $E0808C, $F8808C, $20808C).
            if 8 <= p <= img.size - 12 and any(W(rom, p + d + 2) == lo and not img.inrom(L(rom, p + d)) and L(rom, p + d) >> 16 != v >> 16 for d in (-8, -4, 4, 8)):
                continue
            #A longword opening with the word the two before it repeat ends a word table (3.2's workbench jump table, 00E6 fifteen times).
            if p >= 4 and W(rom, p) == W(rom, p - 2) == W(rom, p - 4):
                continue
            #Eight rising non-zero bytes before it make it part of a byte table (card.resource's access speeds).
            if p >= 8 and rom[p - 8] and all(rom[p - 8 + j] < rom[p - 7 + j] for j in range(7)):
                continue
            if p in relwords:
                continue
            if p in self.notptr or p + 2 in self.notptr or p in self.fence or p + 3 in self.fence:
                continue
            self.sites[p] = "data"
            twins[v].add(rom[p - 10:p - 2])
            last = p
            #What a data pointer names may be code nothing else reaches: a hook or a dispatcher, taken only where it decodes cleanly to a flow end.
            if t not in self.insns and t not in self.tried and codestart(img, t):
                work.append(t)
        return work
    def follow(self):
        (img, rom, work) = (self.img, self.img.rom, [])
        for (p, why) in self.sites.items():
            t = L(rom, p) - img.base
            if why in ("sweep", "island", "thunk") and W(rom, p - 2) in (0x4EB9, 0x4EF9) and t not in self.insns and t not in self.tried:
                work.append(t)
            elif t not in self.tables and t not in self.insns:
                ft = functable(img, t)
                if ft:
                    self.tables[t] = ft
                    work += [e for e in ft[0] if e not in self.insns and e not in self.tried]
        return work
    def targets(self):
        #What a pointer may point at: a function entry, a string, or an object something else already names.
        (img, rom) = (self.img, self.img.rom)
        (fn, after, named) = (set(), set(), set())
        for (o, i) in self.insns.items():
            if m68k.M68K_GRP_JUMP in i.groups or m68k.M68K_GRP_BRANCH_RELATIVE in i.groups:
                t = flowtarget(i)
                if t is not None and img.inrom(t):
                    fn.add(t - img.base)
            named |= {v - img.base for v in refs(i) if img.inrom(v)}
        for (entries, _) in self.tables.values():
            fn |= set(entries)
        for d in (self.insns, self.swept):
            for (o, i) in d.items():
                if ends(i):
                    after.add(o + i.size)
        self.fn = {t for t in fn | after if t in self.insns}
        self.swfn = {t for t in after if t in self.swept and not t & 1}
        self.named = named
        self.mid = {o + k for (o, i) in self.insns.items() for k in range(1, i.size)}
    def kind(self, t):
        if t in self.mid:
            return "mid"
        if t in self.fn:
            return "fn"
        if isstring(self.img.rom, t):
            return "str"
        if t in self.named or t in self.pointed:
            return "obj"
        if t in self.swfn:
            return "swfn"
        return "odd" if t & 1 else "none"
    def pointerruns(self):
        #A plausible pointer between two others at one spacing is in a table, and so is one beside a pointer already taken.
        (img, rom) = (self.img, self.img.rom)
        self.targets()
        cands = {o for o in range(0, img.size - 3, 2) if img.inrom(L(rom, o))}
        good = lambda q: q in cands and self.kind(L(rom, q) - img.base) in ("fn", "str", "obj", "swfn", "odd")
        while True:
            self.pointed = {L(rom, p) - img.base for p in self.sites}
            new = []
            for p in sorted(cands):
                if p in self.sites or self.code[p] or any(p + d in self.sites for d in (-2, 2)) or not good(p) or p in self.notptr or p + 2 in self.notptr:
                    continue
                if any(good(p - k) and good(p + k) for k in STRIDES) or (p - 4 in self.sites or p + 4 in self.sites) and self.kind(L(rom, p) - img.base) != "odd":
                    new.append(p)
            for p in new:
                if not any(p + d in self.sites for d in (-2, 2)):
                    self.sites[p] = "run"
            if not new:
                return
def isstring(rom, t):
    k = 0
    while t + k < len(rom) and (32 <= rom[t + k] < 127 or rom[t + k] in (9, 10, 13, 0x9B, 0xA9)):
        k += 1
    return k >= 2 and t + k < len(rom) and rom[t + k] == 0 and (t == 0 or not 32 <= rom[t - 1] < 127)
def longoperands(img, o, i):
    out = []
    taken = set()
    for (n, op) in enumerate(i.operands):
        if op.type == m68k.M68K_OP_IMM and op.address_mode == IMM:
            kind = "imm"
        elif op.type == m68k.M68K_OP_MEM and op.address_mode == ABSL:
            kind = "abs"
        elif op.type == m68k.M68K_OP_MEM and op.address_mode in BASEDISP and op.mem.in_disp:
            kind = "bd"
        else:
            continue
        v = (op.mem.in_disp if kind == "bd" else op.imm) & 0xFFFFFFFF
        for k in range(2, i.size - 3, 2):
            if k not in taken and L(img.rom, o + k) == v:
                taken.add(k)
                out.append((o + k, kind, n))
                break
    return out
def accepted(img, i, kind, n, v, code=False):
    #A 24-bit mask is the top byte of a 512K ROM, and never a pointer to it.
    if not img.inrom(v) or v == 0x00FFFFFF:
        return False
    m = i.mnemonic
    ops = list(i.operands)
    if m in CALLS:
        return n == 0
    #Reading the ROM header's version words, or comparing its first longword with another ROM's, is about the physical ROM, and no table moves it; lea and cmpa.l of the base itself do move.
    if v - img.base < 0x18 and (kind == "abs" or m in ("move.l", "movea.l")):
        return False
    #In code the descent reached, an absolute-long or 32-bit base-displacement operand is an address whatever the instruction and side: no constant is written that way.
    if code and kind in ("abs", "bd"):
        return True
    other = ops[1 - n] if len(ops) == 2 else None
    if other is None or n:
        return False
    if kind == "imm" and m in ("move.l", "movea.l", "cmpa.l", "adda.l", "suba.l"):
        return True
    #exec's exception code takes a label from a stacked PC, which is pointer arithmetic; against a data register the same opcodes walk tag values instead.
    if kind == "imm" and m in ("subi.l", "cmpi.l"):
        return other.address_mode not in (m68k.M68K_AM_REG_DIRECT_DATA, m68k.M68K_AM_REG_DIRECT_ADDR)
    if kind == "abs" and m.split(".")[0] in ("move", "movea"):
        return True
    return False
def notpointer(img, insns, o, i):
    #68040 transparent-translation values and masks look like ROM addresses, and go next to movec or a logical operation.
    if (W(img.rom, o) & 0xF1FF) != 0x203C:
        return False
    reg = f"d{(W(img.rom, o) >> 9) & 7}"
    q = o + i.size
    for _ in range(4):
        j = insns.get(q) or img.decode(q)
        if j is None:
            return False
        if reg in j.op_str.replace(",", " ").split():
            return j.mnemonic.split(".")[0] in ("movec", "and", "andi", "or", "ori", "eor", "eori")
        if ends(j):
            return False
        q += j.size
    return False
def analyse(rom, base):
    return Analysis(Image(rom, base)).run()
def bptrs(rom, base):
    #1.x's BCPL dos: segments open with a BPTR to the next (or 0) and a length in longwords, and a seglist array names them; a BPTR is the address over four, which the kick moves by a quarter of the distance.
    def segment(t):
        return 0 <= t <= len(rom) - 8 and not t & 3 and 0 < L(rom, t + 4) < 0x4000 and (L(rom, t) == 0 or base <= L(rom, t) << 2 < base + len(rom))
    return sorted(p for p in range(0, len(rom) - 3, 4) if 0 < L(rom, p) < 0x400000 and base <= L(rom, p) << 2 < base + len(rom) and segment((L(rom, p) << 2) - base))
def geometry(rom):
    size = 0x40000 if rom[0:2] == b"\x11\x11" else 0x80000
    return (struct.unpack(">I", rom[4:8])[0] & ~(size - 1) & 0xFFFFFFFF, size)
def main():
    ap = argparse.ArgumentParser(description="Find a kickstart image's relocation sites from the image alone, and write them as a relocation table.")
    ap.add_argument("rom", help="The kickstart image, 256K or 512K; with --kind a 1 MB file or an extended ROM.")
    ap.add_argument("-o", "--out", help="Write the table here, in SKick's .RTB format.")
    ap.add_argument("--why", action="store_true", help="List every site with the longword it holds and the rule that took it.")
    ap.add_argument("--kind", choices=("kickstart", "extended"), help="Which ROM of a 1 MB file, or that a 512K file is an extended ROM.")
    a = ap.parse_args()
    rom = open(a.rom, "rb").read()
    if a.kind:
        rom = rom[0x80000:] if a.kind == "kickstart" else rom[:0x80000]
    (base, size) = geometry(rom) if a.kind != "extended" else (0xE00000, 0x80000)
    rom = rom[:size]
    sites = analyse(rom, base)
    print(f"{len(sites)} sites, base {base:#x}, stored checksum {L(rom, size - 0x18):08X}, by rule {dict(collections.Counter(sites.values()))}")
    if a.why:
        for p in sorted(sites):
            print(f"{p:06x} {L(rom, p):08x} {sites[p]}")
    if a.out:
        kickset = kickfile.KickSet(L(rom, size - 0x18))
        kickset.sites = sorted(sites)
        #Only 1.x's dos is BCPL, and only a 256K image carries it.
        kickset.bptrs = bptrs(rom, base) if size == 0x40000 else []
        open(a.out, "wb").write(kickfile.writertb(kickset))
        print(f"wrote {a.out}, {len(kickset.bptrs)} BCPL pointer sites")
if __name__ == "__main__":
    main()
