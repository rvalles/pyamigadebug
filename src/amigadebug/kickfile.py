import io, os, struct
from .iff import iffreader, iffwriter
from .kickimage import BPTRMARKER, decodetable, imagerelease, layout
#Patch kinds as MakeKick's .kshd names them: always, only under a 1.x host ROM, only under 2.0+, a longword the kick's base is added to, only when kicking to $C00000.
KINDS = ("patch", "patch1", "patch2", "relpatch", "c0patch")
#In a .PAT record's offset and a .kick PTAB entry's alike, the bit that makes the longword relative to the kick's base.
RELFLAG = 0x80000000
#MKick's PATCH1 chunk is named by analogy with PAT2: no shipped .kick has one.
PATCHCHUNKS = {"PTAB": "patch", "PAT1": "patch1", "PAT2": "patch2", "CPAT": "c0patch"}
class KickSet(object):
    #One image's relocation table and patch set, read out of and written into SKick's .RTB and .PAT and MKick's .kshd and .kick alike.
    def __init__(self, checksum):
        self.checksum = checksum
        #MKick's header, which SKick's files do not carry.
        (self.version, self.address, self.length, self.diskpos) = (None, None, None, None)
        #The table as an .RTB body, slack included, so one read is written back byte for byte.
        (self.table, self.sites, self.bptrs) = (None, [], [])
        #(kind, offset, bytes) in source order; a relpatch's bytes are the longword before the base is added.
        (self.patches, self.c0end, self.autosum) = ([], [], False)
        #Whatever follows a .PAT's terminating offset, which only 39.046's uses and nothing documents.
        self.pattail = b"\0\0\0\0"
        return
    def settable(self, body):
        (checksum, self.sites, self.bptrs) = decodetable(struct.pack(">I", self.checksum) + body)
        self.table = body
        return
    def tablebody(self):
        return self.table if self.table is not None else encodetable(self.sites, self.bptrs)
def encodetable(sites, bptrs):
    #The delta stream decodetable reads, then the BPTR list and the zero longword the shipped tables end with. The escape's pad byte follows the FILE's parity, which the 4-byte checksum ahead of the body leaves unchanged.
    if not sites:
        raise ValueError("there is no relocation table to write.")
    out = bytearray(struct.pack(">I", sites[0]))
    for (previous, site) in zip(sites, sites[1:]):
        delta = site - previous
        if 1 <= delta <= 255:
            out.append(delta)
            continue
        if not 0 < delta <= 0xFFFF:
            raise ValueError(f"sites {previous:#x} and {site:#x} are {delta:#x} apart, which a table cannot express: it steps at most $FFFF and only forwards.")
        out += b"\0" + b"\0" * ((len(out) + 1) & 1) + struct.pack(">H", delta)
    out += b"\0" + b"\0" * ((len(out) + 1) & 1) + struct.pack(">HI", 0, BPTRMARKER)
    return bytes(out + b"".join(struct.pack(">I", site) for site in bptrs) + bytes(8))
def readrtb(data):
    kickset = KickSet(struct.unpack(">I", data[:4])[0])
    kickset.settable(data[4:])
    return kickset
def writertb(kickset):
    return struct.pack(">I", kickset.checksum) + kickset.tablebody()
def readpat(data):
    kickset = KickSet(struct.unpack(">I", data[:4])[0])
    pos = 4
    while True:
        if pos + 4 > len(data):
            raise ValueError("the patch set ends without a zero offset, so it is truncated or not a patch set.")
        (where,) = struct.unpack(">I", data[pos:pos + 4])
        if not where:
            break
        kind = "relpatch" if where & RELFLAG else "patch"
        kickset.patches.append((kind, where & ~RELFLAG, data[pos + 4:pos + 8]))
        pos += 8
    kickset.pattail = data[pos + 4:]
    return kickset
def writepat(kickset, image=None, hostversion=None):
    #Answers the file and what it could not carry. A .PAT holds whole longwords and nothing conditional, so a shorter patch takes the image's own bytes beside it, and a host-conditional one goes in only for the host exec version named.
    (records, dropped) = ([], [])
    for (kind, where, data) in kickset.patches:
        if kind == "relpatch":
            records.append((where | RELFLAG, data))
            continue
        if kind in ("patch1", "patch2") and hostversion is None:
            dropped.append(f"{kind} at {where:#x}: a .PAT has nothing conditional on the host ROM, so give --host 1 or --host 2 to fold it in")
            continue
        if kind == "c0patch" or (kind == "patch1" and hostversion >= 36) or (kind == "patch2" and hostversion < 36):
            dropped.append(f"{kind} at {where:#x}" + (": only for a kick to $C00000, which a .PAT cannot say" if kind == "c0patch" else ": not for the host named"))
            continue
        if len(data) < 4:
            if image is None:
                raise ValueError(f"the {len(data)}-byte patch at {where:#x} needs the image's own bytes beside it to make a whole longword; give --image.")
            data = data + image[where + len(data):where + 4]
        #A tail shorter than a longword ends where the patch ends, overlapping bytes it already wrote with the same values.
        for at in list(range(where, where + len(data) - 3, 4)) + ([where + len(data) - 4] if len(data) % 4 else []):
            records.append((at, data[at - where:at - where + 4]))
    dropped += [f"c0end at {where:#x}: only for a kick to $C00000" for where in kickset.c0end]
    if kickset.autosum:
        dropped.append("autosum: a .PAT has no flag for re-summing on every reset")
    if kickset.bptrs:
        dropped.append(f"{len(kickset.bptrs)} BCPL relocations: they belong in the .RTB, not the .PAT")
    body = b"".join(struct.pack(">I", where) + data for (where, data) in records)
    return (struct.pack(">I", kickset.checksum) + body + b"\0\0\0\0" + kickset.pattail, dropped)
def readkshd(text):
    (held, fields) = ("", [])
    for line in text.splitlines():
        #MakeKick documents a '\' ending a line as carrying the command on to the next.
        if line.rstrip().endswith("\\"):
            held += line.rstrip()[:-1] + " "
            continue
        (line, held) = ((held + line).split(";")[0].split(), "")
        if line:
            fields.append(line)
    header = {}
    for (word, *rest) in fields:
        word = word.lower()
        if word in ("version", "address", "length", "checksum", "diskpos"):
            header[word] = rest[0]
    if "checksum" not in header:
        raise ValueError("this .kshd names no checksum, so it cannot be tied to an image.")
    kickset = KickSet(int(header["checksum"], 16))
    if "version" in header:
        kickset.version = tuple(int(part) for part in header["version"].split("."))
    (kickset.address, kickset.length, kickset.diskpos) = (int(header[key], 16) if key in header else None for key in ("address", "length", "diskpos"))
    for (word, *rest) in fields:
        word = word.lower()
        if word in ("patch", "patch1", "patch2", "c0patch") and len(rest) >= 2:
            kickset.patches.append((word, int(rest[0], 16), b"".join(bytes.fromhex(value) for value in rest[1:])))
        elif word == "relpatch" and len(rest) == 2:
            kickset.patches.append((word, int(rest[0], 16), struct.pack(">I", int(rest[1], 16))))
        elif word == "c0end":
            kickset.c0end += [int(value, 16) for value in rest]
        elif word == "brel":
            kickset.bptrs += [int(value, 16) for value in rest]
        elif word == "autosum":
            kickset.autosum = True
        elif word not in header:
            raise ValueError(f"{word!r} is not a .kshd command MakeKick documents.")
    return kickset
def writekshd(kickset, image=None):
    header(kickset, image)
    lines = [f"version\t{kickset.version[0]}.{kickset.version[1]}", f"address\t{kickset.address:X}", f"length\t{kickset.length:X}", f"checksum\t{kickset.checksum:08X}"]
    if kickset.diskpos is not None:
        lines.append(f"diskpos\t{kickset.diskpos:X}")
    if kickset.autosum:
        lines.append("autosum")
    for (kind, where, data) in kickset.patches:
        words = [data[at:at + 2].hex().upper() for at in range(0, len(data), 2)]
        if kind == "relpatch":
            words = [data.hex().upper()]
        lines.append(f"{kind}\t{where:05X} " + " \\\n\t".join(" ".join(words[at:at + 8]) for at in range(0, len(words), 8)))
    if kickset.c0end:
        lines.append("c0end\t" + " ".join(f"{where:05X}" for where in kickset.c0end))
    for at in range(0, len(kickset.bptrs), 8):
        lines.append("brel\t" + " ".join(f"{site:05X}" for site in kickset.bptrs[at:at + 8]))
    return "\n".join(lines) + "\n"
def header(kickset, image):
    #MKick's header fields, from the image when the source was SKick's and carried none.
    if None in (kickset.version, kickset.address, kickset.length):
        if image is None:
            raise ValueError("MKick's header names the image's version, address and length, which SKick's files do not carry; give --image.")
        (base, size) = layout(image)
        kickset.version = kickset.version or imagerelease(image)
        (kickset.address, kickset.length) = (kickset.address or base, kickset.length or size)
    return
def readkick(data):
    reader = iffreader(io.BytesIO(data))
    if reader.form != "KICK":
        raise ValueError(f"this is an IFF {reader.form}, not MKick's KICK.")
    chunks = {}
    for (ctype, csize, cdata) in reader.getchunk():
        chunks[ctype] = cdata
    if "KSHD" not in chunks:
        raise ValueError("this .kick has no KSHD chunk, so it names no image.")
    (version, revision, address, length, checksum) = struct.unpack(">HHIII", chunks.pop("KSHD"))
    kickset = KickSet(checksum)
    (kickset.version, kickset.address, kickset.length) = ((version, revision), address, length)
    kickset.autosum = chunks.pop("ASUM", None) is not None
    for (ctype, kind) in PATCHCHUNKS.items():
        (body, pos) = (chunks.pop(ctype, b""), 0)
        while pos < len(body):
            (where, size) = struct.unpack(">IH", body[pos:pos + 6])
            if where & RELFLAG and ctype != "PTAB":
                raise ValueError(f"a relative patch in {ctype}, which no shipped .kick has.")
            kickset.patches.append(("relpatch" if where & RELFLAG else kind, where & ~RELFLAG, body[pos + 6:pos + 6 + size]))
            pos += 6 + size
    kickset.c0end = list(struct.unpack(f">{len(chunks.get('CEND', b'')) // 4}I", chunks.pop("CEND", b"")))
    brel = list(struct.unpack(f">{len(chunks.get('BREL', b'')) // 4}I", chunks.pop("BREL", b"")))
    if "RTBL" in chunks:
        kickset.settable(chunks.pop("RTBL"))
        if brel and brel != kickset.bptrs:
            raise ValueError("BREL and the table's own BCPL list disagree.")
    kickset.bptrs = kickset.bptrs or brel
    if chunks:
        raise ValueError(f"chunks this reader does not know: {', '.join(chunks)}.")
    return kickset
def writekick(kickset, image=None):
    #In the order every shipped .kick has its chunks; PAT1 has no shipped example to place it by.
    header(kickset, image)
    if kickset.diskpos is not None:
        raise ValueError("no shipped .kick carries DISKPOS, so its chunk is unknown.")
    if not kickset.sites and kickset.table is None:
        raise ValueError("a .kick carries the relocation table, and this set has none; give the .RTB too.")
    fd = io.BytesIO()
    writer = iffwriter(fd, "KICK")
    writer.writechunk("KSHD", struct.pack(">HHIII", *kickset.version, kickset.address, kickset.length, kickset.checksum))
    if kickset.autosum:
        writer.writechunk("ASUM", b"")
    for (ctype, kinds) in (("PTAB", ("patch", "relpatch")), ("PAT1", ("patch1",)), ("PAT2", ("patch2",)), ("CPAT", ("c0patch",))):
        body = b"".join(struct.pack(">IH", where | (RELFLAG if kind == "relpatch" else 0), len(data)) + data for (kind, where, data) in kickset.patches if kind in kinds)
        if body:
            writer.writechunk(ctype, body)
    if kickset.bptrs:
        writer.writechunk("BREL", b"".join(struct.pack(">I", site) for site in kickset.bptrs))
    if kickset.c0end:
        writer.writechunk("CEND", b"".join(struct.pack(">I", where) for where in kickset.c0end))
    writer.writechunk("RTBL", kickset.tablebody())
    writer.close()
    #MKick counts the FORM's size without its type, four short of IFF's own rule, in every shipped .kick.
    out = bytearray(fd.getvalue())
    struct.pack_into(">I", out, 4, len(out) - 12)
    return bytes(out)
def istext(data):
    #A .kshd is text and the binary formats are not in any real case; sniffed rather than keyed on a word, since a .kshd may carry any amount of comment first.
    return all(byte in b"\t\r\n" or 32 <= byte < 127 for byte in data[:1024])
def formatof(data, name=""):
    #By content where it says, and by name where it does not: an .RTB and a .PAT both open on a bare checksum.
    if data[:4] == b"FORM":
        return "kick"
    if istext(data):
        return "kshd"
    return "rtb" if name.lower().endswith(".rtb") else "pat"
READERS = {"kick": readkick, "kshd": lambda data: readkshd(data.decode("latin-1")), "rtb": readrtb, "pat": readpat}
def read(data, name=""):
    return READERS[formatof(data, name)](data)
def readtable(data):
    #The (checksum, sites, BPTR sites) relocate() takes, from an .RTB or the RTBL of a .kick.
    kickset = readkick(data) if data[:4] == b"FORM" else readrtb(data)
    if kickset.table is None:
        raise ValueError("this .kick carries no relocation table.")
    return (kickset.checksum, kickset.sites, kickset.bptrs)
def findtable(directory, checksum):
    #The table a directory holds for the ROM with this stored checksum, as (file name, table), or None: every .RTB and MKick .kick in it is asked, as C:softkick asks DEVS:Kickstarts. Two files for one ROM must hold the same table.
    found = []
    for name in sorted(os.listdir(directory)):
        data = open(os.path.join(directory, name), "rb").read() if os.path.isfile(os.path.join(directory, name)) else b""
        if data[:4] == b"FORM" and data[8:12] == b"KICK" and readkick(data).table is not None or name.upper().endswith(".RTB") and data[:4] == struct.pack(">I", checksum):
            table = readtable(data)
            if table[0] == checksum:
                found.append((name, table))
    for (name, table) in found[1:]:
        if table != found[0][1]:
            raise ValueError(f"{found[0][0]} and {name} in {directory} both name checksum {checksum:#010x} but hold different tables: name one with --table.")
    return found[0] if found else None
def merge(kicksets):
    #One set from several files about one image: say an .RTB and its .PAT, or a .kshd and the .RTB MakeKick took the table from.
    merged = KickSet(kicksets[0].checksum)
    for kickset in kicksets:
        if kickset.checksum != merged.checksum:
            raise ValueError(f"these files are for different images: checksums {merged.checksum:#010x} and {kickset.checksum:#010x}.")
        for field in ("version", "address", "length", "diskpos"):
            (mine, theirs) = (getattr(merged, field), getattr(kickset, field))
            if None not in (mine, theirs) and mine != theirs:
                raise ValueError(f"the files disagree on the image's {field}: {mine} and {theirs}.")
            setattr(merged, field, mine if mine is not None else theirs)
        if kickset.table is not None:
            if merged.table is not None and merged.sites != kickset.sites:
                raise ValueError(f"two relocation tables for the image, which differ: {len(merged.sites)} and {len(kickset.sites)} sites, {len(set(merged.sites) ^ set(kickset.sites))} not in both.")
            (merged.table, merged.sites) = (kickset.table, kickset.sites)
        if kickset.bptrs and merged.bptrs and kickset.bptrs != merged.bptrs:
            raise ValueError("the files disagree on the BCPL relocations.")
        merged.bptrs = merged.bptrs or kickset.bptrs
        merged.patches += kickset.patches
        merged.c0end += [where for where in kickset.c0end if where not in merged.c0end]
        merged.autosum = merged.autosum or kickset.autosum
        if kickset.pattail != b"\0\0\0\0":
            merged.pattail = kickset.pattail
    return merged
def pieces(where, data):
    #A patch as the (offset, value, width) writes applypatches makes.
    out = []
    while data:
        width = 4 if len(data) >= 4 else 2 if len(data) >= 2 else 1
        out.append((where, int.from_bytes(data[:width], "big"), width))
        (where, data) = (where + width, data[width:])
    return out
def resolve(kickset, hostversion, base):
    #The writes a kick at base under that host makes, and the patches it leaves out and why. $C00000's c0patch and c0end are left to c0sites, which finds the sizer by decode.
    (writes, skipped) = ([], [])
    for (kind, where, data) in kickset.patches:
        if kind == "relpatch":
            writes.append((where, (base + struct.unpack(">I", data)[0]) & 0xFFFFFFFF, 4))
        elif kind == "patch" or (kind == "patch1" and hostversion < 36) or (kind == "patch2" and hostversion >= 36):
            writes += pieces(where, data)
        else:
            skipped.append(f"{kind} at {where:#x}")
    skipped += [f"c0end at {where:#x}" for where in kickset.c0end]
    return (writes, skipped)
