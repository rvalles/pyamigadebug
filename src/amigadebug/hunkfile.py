import struct
#dos/doshunks.i. Only the block types a loadable executable can actually contain are named; the rest are recognised well enough to be skipped.
(HUNK_UNIT, HUNK_NAME, HUNK_CODE, HUNK_DATA, HUNK_BSS, HUNK_RELOC32) = (999, 1000, 1001, 1002, 1003, 1004)
(HUNK_SYMBOL, HUNK_DEBUG, HUNK_END, HUNK_HEADER) = (1008, 1009, 1010, 1011)
(HUNK_DREL32, HUNK_RELOC32SHORT) = (1015, 1020)
#Bits 30 and 31 of a size or type longword ask for CHIP or FAST; both set means an extra longword of MEMF_ flags follows. We place the hunks ourselves, so the request is read and discarded rather than honoured.
(HUNKF_CHIP, HUNKF_FAST) = (1 << 30, 1 << 31)
SIZEMASK = 0x3FFFFFFF
(MEMF_CHIP, MEMF_FAST, MEMF_KICK) = (1 << 1, 1 << 2, 1 << 10)
class HunkError(ValueError):
    pass
class _Reader(object):
    def __init__(self, data):
        (self.data, self.pos) = (data, 0)
    def long(self):
        if self.pos + 4 > len(self.data):
            raise HunkError(f"the file ends inside a longword at {self.pos:#x}.")
        (value,) = struct.unpack_from(">I", self.data, self.pos)
        self.pos += 4
        return value
    def word(self):
        (value,) = struct.unpack_from(">H", self.data, self.pos)
        self.pos += 2
        return value
    def block(self, longs):
        (start, self.pos) = (self.pos, self.pos + longs * 4)
        if self.pos > len(self.data):
            raise HunkError(f"a block of {longs} longwords at {start:#x} runs past the end of the file.")
        return self.data[start:self.pos]
    def skipstrings(self):
        #A zero-terminated list of length-prefixed strings, the length being in longwords. Used by the resident-library list in the header and by HUNK_NAME.
        while (longs := self.long()):
            self.block(longs & SIZEMASK)
def _sizeflags(reader, value):
    #Both flag bits set is the escape that introduces an explicit MEMF_ longword, so it must be consumed even though the request is not honoured.
    if value & HUNKF_CHIP and value & HUNKF_FAST:
        reader.long()
    return value & SIZEMASK
def _reloc32(reader):
    while (count := reader.long()):
        hunk = reader.long()
        yield (hunk, struct.unpack(f">{count}I", reader.block(count)))
def _reloc32short(reader):
    #The same table in words, and the whole block is padded to a longword boundary rather than each entry.
    start = reader.pos
    entries = []
    while (count := reader.word()):
        hunk = reader.word()
        entries.append((hunk, [reader.word() for n in range(count)]))
    if (reader.pos - start) % 4:
        reader.word()
    return entries
def memflags(data):
    #Each hunk's MEMF_ request from the header, the explicit longword when there is one; AROS's RAM ROM marks the segment its own scan never reaches MEMF_KICK.
    reader = _Reader(data)
    if reader.long() != HUNK_HEADER:
        raise HunkError("this does not start with HUNK_HEADER, so it is not an Amiga executable.")
    reader.skipstrings()
    (table, first, last) = (reader.long(), reader.long(), reader.long())
    flags = []
    for n in range(last - first + 1):
        value = reader.long()
        both = value & HUNKF_CHIP and value & HUNKF_FAST
        flags.append(reader.long() if both else (MEMF_CHIP if value & HUNKF_CHIP else 0) | (MEMF_FAST if value & HUNKF_FAST else 0))
    return flags
def parse(data):
    #Returns the hunks as (type, contents, allocated size, {target hunk: [offsets]}). Contents is empty for BSS, whose size is still allocated and must be zeroed.
    reader = _Reader(data)
    if reader.long() != HUNK_HEADER:
        raise HunkError("this does not start with HUNK_HEADER, so it is not an Amiga executable.")
    reader.skipstrings()
    (table, first, last) = (reader.long(), reader.long(), reader.long())
    if not table or last < first or last >= table:
        raise HunkError(f"the header claims {table} hunks numbered {first}..{last}, which is not a range this file can hold.")
    sizes = [_sizeflags(reader, reader.long()) for n in range(last - first + 1)]
    hunks = []
    for size in sizes:
        #HUNK_NAME and the debug blocks may appear before the hunk's own type longword, so the type is looked for rather than assumed.
        #A bare HUNK_END belongs to no hunk and is skipped rather than counted: the NDK's own overlaid "atom" puts one after each group of four, and counting them walks the size table out of step -- its hunk 16 is $68 bytes and only lines up with the header once the four strays are ignored.
        while (kind := reader.long() & SIZEMASK) in (HUNK_NAME, HUNK_DEBUG, HUNK_SYMBOL, HUNK_END):
            if kind == HUNK_NAME:
                reader.skipstrings()
            elif kind != HUNK_END:
                reader.block(reader.long())
        if kind not in (HUNK_CODE, HUNK_DATA, HUNK_BSS):
            raise HunkError(f"expected HUNK_CODE, HUNK_DATA or HUNK_BSS at {reader.pos - 4:#x}, found {kind}.")
        length = _sizeflags(reader, reader.long())
        contents = b"" if kind == HUNK_BSS else reader.block(length)
        relocs = {}
        while True:
            block = reader.long() & SIZEMASK
            if block == HUNK_END:
                break
            if block == HUNK_RELOC32:
                for (target, offsets) in _reloc32(reader):
                    relocs.setdefault(target, []).extend(offsets)
            #In a load file 1015 is the short form too: V37's LoadSeg took it for that, and files meant to load under V37 are written with it.
            elif block in (HUNK_RELOC32SHORT, HUNK_DREL32):
                for (target, offsets) in _reloc32short(reader):
                    relocs.setdefault(target, []).extend(offsets)
            elif block == HUNK_SYMBOL:
                while (longs := reader.long()):
                    reader.block((longs & SIZEMASK) + 1)
            elif block in (HUNK_DEBUG, HUNK_NAME):
                reader.skipstrings() if block == HUNK_NAME else reader.block(reader.long())
            else:
                raise HunkError(f"unsupported block {block} at {reader.pos - 4:#x}; only code, data, bss and 32-bit relocations are handled.")
        #The header's size is what LoadSeg allocates: a linker makes it larger than the bytes that follow for BSS merged into the hunk.
        hunks.append((kind, contents, max(size, length) * 4, relocs))
    return hunks
def flatten(hunks, base, align=4):
    #One contiguous image at base, since nothing here needs the hunks apart. BSS is zeroed rather than merely reserved, so the image is whole wherever it lands.
    (addresses, offset) = ([], 0)
    for (kind, contents, size, relocs) in hunks:
        addresses.append(base + offset)
        offset += (size + align - 1) & ~(align - 1)
    out = bytearray(offset)
    for (n, (kind, contents, size, relocs)) in enumerate(hunks):
        start = addresses[n] - base
        out[start:start + len(contents)] = contents
        for (target, offsets) in relocs.items():
            if target >= len(hunks):
                raise HunkError(f"hunk {n} relocates against hunk {target}, which this file does not have.")
            for where in offsets:
                if where + 4 > size:
                    raise HunkError(f"hunk {n} has a relocation at {where:#x}, past its own {size:#x} bytes.")
                (value,) = struct.unpack_from(">I", out, start + where)
                struct.pack_into(">I", out, start + where, (value + addresses[target]) & 0xFFFFFFFF)
    return (bytes(out), addresses)
