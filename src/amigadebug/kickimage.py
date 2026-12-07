import struct, zlib
from .hunkfile import HUNK_CODE, HUNK_HEADER, flatten, parse
from .romutils import residents
#Both kickstart sizes sit at the top of the 24-bit space and the header magic says which: $1111 is a 256K image at $FC0000, $1114 a 512K one at $F80000.
KICKLAYOUTS = {0x1111: (0x00FC0000, 0x40000), 0x1114: (0x00F80000, 0x80000)}
#Counted back from the end of the image: the checksum, then the size the image claims to be.
(SUMOFFSET, SIZEOFFSET) = (0x18, 0x14)
#Introduces the BPTR site list that follows the delta stream's terminator.
BPTRMARKER = 0xFFFFFFFF
#How far past the ROM top a site's value may lie: the exclusive end $01000000 and 1.3's move.l #$0100000C,d0 are the only such values in any table checked against its image.
PASTTOP = 0x10
#Where the extended ROM of a 1 MB ROM answers, below the gap before its kickstart ROM at $F80000.
EXTBASE = 0x00E00000
#BoingBag 2's exec 45.20 as AmigaOS 3.9's ROM update installs it, the builds softkick kick --exec takes, each named for the machines it was MEASURED to serve with SetPatch 44.38 as the judge (2026-12-05): the A500+, A600, A2000 and A1200 take one, the A3000 and the A4000 one each.
#Each as its name, its whole file's length and zlib CRC-32, which decide, then its code hunk's length, relocations and CRC-32, unrelocated, and the offsets of its alert.hook and its range table, which pick the row a file is checked against and word its refusal.
EXECBUILDS = (("A600 and A1200", 17264, 0xDDE3A892, 0x4238, 65, 0x95BA7825, 0x4186, 0x388),
              ("A3000", 17300, 0x150BEBD8, 0x4258, 66, 0x1B26DE36, 0x41A6, 0x378),
              ("A4000", 17280, 0x61F73179, 0x4244, 66, 0x4E6832F1, 0x4192, 0x362))
#Every build's cold-start entry and exec.library Resident.
(EXECENTRY, EXECLIBRARY) = (0xD2, 0xAE)
#Its header's version.revision as BoingBag 2's SetPatch installs it, $FFFFFFFF in the file: SoftVer 57, so Version prints Kickstart 45.57.
EXECSOFTVER = 0x002D0039
#AmigaOS 3.9's DEVS:AmigaOS ROM Update: a longword count, that many offsets from the file's start, and at each 16 bytes we do not interpret before a hunk executable that runs to the next offset or the file's end.
ROMUPDATEHEAD = 16
#Its Residents as name, rt_Version, rt_Flags and rt_Pri. The table's own range ends at alert.hook, so only KickTagPtr hands that one over.
EXECRESIDENTS = ((b"exec.library", 45, 0x02, 105), (b"alert.hook\r\n", 45, 0x01, -55))
#The table past its own pair: the physical ROM, $F00000 up to it, and the end.
EXECROMPAIRS = (0x00F80000, 0x01000000, 0x00F00000, 0x00F80000, 0xFFFFFFFF)
#Cloanto's emulator builds of 3.X (45.57) and 3.1 (40.68) for the A4000, by the checksum each stores, which is how a kick knows any image. Their cold start holds MOVEQs with bit 8 of the opcode set, illegal instructions to a real CPU that UAE runs for these ROMs alone; Cloanto's knowledge base gives illegal opcodes as a restriction it made (https://cloanto.com/kb/13-145). Refused, never patched into working.
EMULATORBUILDS = (0xC197DAC4, 0x44C3115E)
def layout(image):
    (magic,) = struct.unpack(">H", image[0:2])
    if magic not in KICKLAYOUTS:
        raise ValueError(f"not a kickstart image: it starts {magic:#06x}, and every one starts 0x1111 or 0x1114.")
    return KICKLAYOUTS[magic]
def imagerelease(image):
    #The kickstart's own version and revision, the ones SKick forks its pre-v36 handling on. 0.7 to 1.1 leave them $FFFF, and only exec's, at $10, says how old those are.
    (version, revision, execversion, execrevision) = struct.unpack(">HHHH", image[0xC:0x14])
    return (execversion, execrevision) if version == 0xFFFF else (version, revision)
def imageversion(image):
    return imagerelease(image)[0]
def isaros(image):
    #Both AROS ROMs start their banner here, "AROS ROM" and "AROS EXT", where Commodore's ROMs have exec's id string.
    return image[0x18:0x1C] == b"AROS"
def romsum(data):
    #A longword sum with the carry folded back in, which is the check the ROM makes on itself. A whole image comes out -1.
    total = 0
    for (value,) in struct.iter_unpack(">I", data):
        total += value
        if total > 0xFFFFFFFF:
            total = (total & 0xFFFFFFFF) + 1
    return total
def resum(image):
    #The stored checksum is whatever makes the whole image sum to -1, so it is computed with its own field zeroed.
    body = bytearray(image)
    struct.pack_into(">I", body, len(body) - SUMOFFSET, 0)
    return ~romsum(bytes(body)) & 0xFFFFFFFF
def storedsum(image):
    return struct.unpack(">I", image[len(image) - SUMOFFSET:len(image) - SUMOFFSET + 4])[0]
def refuseemulator(image):
    if storedsum(image) in EMULATORBUILDS:
        raise ValueError("Cloanto emulator ROM: Known broken on real hardware via illegal moveq emulator handles, deliberate to prevent rom burning (Cloanto FAQ).")
def validate(image):
    (base, size) = layout(image)
    if len(image) != size:
        raise ValueError(f"the header calls this a {size // 1024}K image but the file is {len(image) // 1024}K.")
    if image[2:4] != b"\x4e\xf9":
        raise ValueError(f"the header is not the 4EF9 jmp every kickstart starts with, but {image[2:4].hex()}.")
    (claimed,) = struct.unpack(">I", image[len(image) - SIZEOFFSET:len(image) - SIZEOFFSET + 4])
    if claimed != size:
        raise ValueError(f"the image's own size field says {claimed:#x}, not {size:#x}.")
    (entry,) = struct.unpack(">I", image[4:8])
    #An image built for another address, or one already relocated, names an entry outside its own range.
    if not base <= entry < base + size:
        raise ValueError(f"entry {entry:#010x} is outside the {size:#x} bytes at {base:#010x}, so this image was not built for that address.")
    if romsum(image) != 0xFFFFFFFF:
        raise ValueError(f"checksum {storedsum(image):#010x} does not validate; the image is damaged or already patched.")
    refuseemulator(image)
    return (base, size, entry)
def _bptrsites(data, pos):
    #Past the delta stream sits a second list, of sites holding BPTRs rather than pointers. 2.04 and 3.1 leave it empty; 1.2 and 1.3 fill it with dos.library's own BCPL seglist chain, which is in ROM and is therefore addressed relative to the ROM. Skipping it costs nothing until dos takes over, and then the machine follows a BPTR into whatever ROM is physically fitted.
    if pos >= len(data):
        return []
    (marker,) = struct.unpack(">I", data[pos:pos + 4])
    if marker != BPTRMARKER:
        raise ValueError(f"the table continues past its terminator with {marker:#010x}, not the {BPTRMARKER:#010x} that introduces the BPTR list.")
    (sites, pos) = ([], pos + 4)
    while pos + 4 <= len(data):
        (site,) = struct.unpack(">I", data[pos:pos + 4])
        pos += 4
        if not site:
            break
        sites.append(site)
    return sites
def decodetable(data):
    #SKick's .RTB: the ROM checksum it belongs to, the first site, then a delta stream. The escape's 16-bit delta is WORD ALIGNED, so the same delta is three or four bytes depending only on the parity it lands at, and reading a fixed three-byte escape desynchronises within about 43 entries.
    (checksum, first) = struct.unpack(">II", data[0:8])
    (sites, site, pos) = ([first], first, 8)
    while pos < len(data):
        step = data[pos]
        pos += 1
        if step:
            site += step
        else:
            pos += pos & 1
            (delta,) = struct.unpack(">H", data[pos:pos + 2])
            pos += 2
            if not delta:
                return (checksum, sites, _bptrsites(data, pos))
            site += delta
        sites.append(site)
    raise ValueError("the relocation table ran out before its terminator.")
def relocate(image, table, dest):
    #Relocating is adding one delta to every site. SKick stores it as a flat adjustment of bits 16-23 because it only ever moves an image inside the 24-bit space; adding the delta outright says the same thing and does not care.
    #The table is taken whole rather than as a bare site list so its checksum gate cannot be skipped. That gate is what stops a table for another build being applied to this one, and SKick refuses on it too.
    (checksum, sites, bptrs) = table
    if checksum != storedsum(image):
        raise ValueError(f"this table is for the image whose checksum is {checksum:#010x}, and this one is {storedsum(image):#010x}.")
    (base, size) = layout(image)
    if dest % size:
        raise ValueError(f"{dest:#x} is not {size // 1024}K aligned, and a kickstart's own address arithmetic assumes it is.")
    (out, beyond) = (bytearray(image), [])
    for site in sites:
        (value,) = struct.unpack(">I", image[site:site + 4])
        #A value below the ROM base, or well past its top, was never a ROM pointer, so the table is wrong there even with the checksum agreeing: MKick's 34.5 table names three longwords of expansion's version string.
        if not base <= value <= base + size + PASTTOP:
            raise ValueError(f"site {site:#x} holds {value:#010x}, which is no address in the ROM at {base:#x}..{base + size:#x}, so the table names a site that is not a pointer.")
        #Past the top is legitimate and rare: an exclusive range end, or 1.3's move.l #$0100000C,d0 which is the ROM top plus twelve. Reported rather than refused, since these are the ones a flat byte adjustment cannot express.
        if value > base + size:
            beyond.append((site, value, value + dest - base))
        struct.pack_into(">I", out, site, value + dest - base)
    #A BPTR is a byte address shifted down by two, so it moves by a quarter of the delta. Getting this wrong is invisible: exec, strap and the bootblock never read one, and the machine only goes wild once dos follows the chain.
    for site in bptrs:
        (value,) = struct.unpack(">I", image[site:site + 4])
        if not base <= value * 4 < base + size:
            raise ValueError(f"BPTR site {site:#x} holds {value:#010x}, which is {value * 4:#010x} as a byte address and outside the ROM.")
        struct.pack_into(">I", out, site, value + (dest - base) // 4)
    struct.pack_into(">I", out, len(out) - SUMOFFSET, resum(bytes(out)))
    return (bytes(out), beyond)
def relocatepair(ext, exttable, rom, romtable, dest):
    #The extended and kickstart ROMs as one image, extended first as a 1 MB ROM file holds them, so the extended ROM's header jmp into the kickstart ROM is the way in. Either ROM points into either, so a site moves by the delta of the ROM its value lies in.
    if dest % len(ext):
        raise ValueError(f"{dest:#x} is not {len(ext) // 1024}K aligned, and each ROM's address arithmetic assumes it is.")
    #A table made for the kickstart ROM kicked alone leaves its pointers into the extended ROM where they are, and the pair would then look for that ROM in its socket.
    if not any(EXTBASE <= struct.unpack(">I", rom[site:site + 4])[0] <= EXTBASE + len(ext) for site in romtable[1]):
        raise ValueError(f"the kickstart ROM's table moves nothing that points into the extended ROM, so kicked with it the kickstart would still look for that ROM at {EXTBASE:#x}: this table is for the kickstart ROM kicked alone.")
    roms = ((ext, exttable, EXTBASE, dest), (rom, romtable, layout(rom)[0], dest + len(ext)))
    out = []
    for (image, (checksum, sites, bptrs), base, at) in roms:
        if checksum != storedsum(image):
            raise ValueError(f"the table for the ROM built for {base:#x} is for checksum {checksum:#010x}, and this ROM's is {storedsum(image):#010x}.")
        body = bytearray(image)
        for site in sites:
            (value,) = struct.unpack(">I", image[site:site + 4])
            moved = [value - b + a for (part, _, b, a) in roms if b <= value <= b + len(part)]
            if not moved:
                raise ValueError(f"site {site:#x} of the ROM built for {base:#x} holds {value:#010x}, inside neither ROM.")
            struct.pack_into(">I", body, site, moved[0])
        struct.pack_into(">I", body, len(body) - SUMOFFSET, resum(bytes(body)))
        out.append(bytes(body))
    return b"".join(out)
def execupdate(data):
    #The build as EXECBUILDS has it, the hunks and the offset of the range table, once every fact the kick rests on is found as stated: anything else is refused, a build --exec does not take by its numbers.
    hunks = parse(data)
    if len(hunks) != 1 or hunks[0][0] != HUNK_CODE or set(hunks[0][3]) - {0}:
        raise ValueError(f"it holds {len(hunks)} hunk(s), not the one code hunk exec 45.20 is, relocated against itself.")
    (kind, code, size, relocs) = hunks[0]
    sites = set(relocs.get(0, ()))
    long = lambda at: struct.unpack_from(">I", code, at)[0]
    if code[:4] != bytes.fromhex("11144EF9") or 4 not in sites or long(8) != 0xFFFF:
        raise ValueError("it does not begin as exec 45.20 does, with the word $1114, a jmp through a relocated longword and $0000FFFF.")
    found = []
    for at in range(0, len(code) - 26 + 1, 2):
        if code[at:at + 2] == b"\x4a\xfc" and at + 2 in sites and long(at + 2) == at:
            (flags, version, kind, pri, name) = struct.unpack_from(">BBBbI", code, at + 10)
            found.append((at, bytes(code[name:]).split(b"\0")[0], version, flags, pri))
    if [tag[1:] for tag in found] != list(EXECRESIDENTS):
        describe = lambda tags: " and ".join(f"{name.decode('latin-1')!r} version {version} flags {flags:#x} pri {pri}" for (name, version, flags, pri) in tags) or "none"
        raise ValueError(f"its Residents are {describe([tag[1:] for tag in found])}, where exec 45.20's are {describe(EXECRESIDENTS)}.")
    tables = [at for at in range(0, len(code) - 28 + 1, 2) if at in sites and at + 4 in sites and not {at + 8, at + 12} & sites and (long(at + 8), long(at + 12)) == EXECROMPAIRS[:2]]
    if len(tables) != 1:
        raise ValueError(f"exec 45.20's range table, a relocated range and then the physical ROM's, is in it {len(tables)} times, where it must be once to be rewritten.")
    shape = (len(code), len(sites), long(4), found[0][0], found[1][0], tables[0])
    builds = [build for build in EXECBUILDS if (build[3], build[4], EXECENTRY, EXECLIBRARY, build[6], build[7]) == shape]
    if not builds:
        raise ValueError(f"it is exec 45.20, but none of the builds --exec takes: its code hunk is {len(code):#x} bytes with {len(sites)} relocations, its Residents at {found[0][0]:#x} and {found[1][0]:#x} and its range table at {tables[0]:#x}, where "
                         + ", ".join(f"the {name} build's is {length:#x} bytes with {count}, {EXECLIBRARY:#x} and {alerthook:#x}, and {table:#x}" for (name, filelength, filecrc, length, count, codecrc, alerthook, table) in EXECBUILDS) + ".")
    (name, filelength, filecrc, length, count, codecrc, alerthook, table) = builds[0]
    held = tuple(long(table + 4 * n) for n in range(7))
    if held != (0, alerthook) + EXECROMPAIRS:
        raise ValueError(f"its range table holds {' '.join(f'{value:#x}' for value in held)}, not its own range to alert.hook and then {' '.join(f'{value:#x}' for value in EXECROMPAIRS)}.")
    if (crc := zlib.crc32(code)) != codecrc:
        raise ValueError(f"it is laid out as the {name} build, but its code hunk's CRC-32 is {crc:#010x}, where that build's is {codecrc:#010x}: a damaged or altered copy.")
    if (crc := zlib.crc32(data)) != filecrc:
        raise ValueError(f"its code hunk is the {name} build's, but the file's CRC-32 over its {len(data)} bytes is {crc:#010x}, where that build's is {filecrc:#010x} over {filelength}: its hunk header or relocations differ.")
    return (builds[0], hunks, table)
def placeexec(hunks, table, where, dest, size):
    #Relocated to where, its physical ROM pair naming the kicked image, and the table ended after it: $F00000 is where a flash bank or a CDTV's ROM answers, and every module there would join the kicked system.
    code = bytearray(flatten(hunks, where)[0])
    struct.pack_into(">4I", code, table + 8, dest, dest + size, 0xFFFFFFFF, 0xFFFFFFFF)
    struct.pack_into(">I", code, 0xC, EXECSOFTVER)
    return bytes(code)
def romupdate(data):
    #Its entries as (the four header longwords, the hunk executable), or ValueError where data is not laid out as one.
    count = struct.unpack_from(">I", data)[0] if len(data) >= 4 else 0
    if count == HUNK_HEADER:
        raise ValueError("it is a hunk executable, a module on its own, not an AmigaOS ROM Update of several.")
    if not count or len(data) < 4 + 4 * count:
        raise ValueError("it is neither a hunk executable nor an AmigaOS ROM Update, whose first longword counts the offsets after it.")
    offsets = struct.unpack_from(f">{count}I", data, 4) + (len(data),)
    if offsets[0] != 4 + 4 * count or any(end - start < ROMUPDATEHEAD + 4 or data[start + ROMUPDATEHEAD:start + ROMUPDATEHEAD + 4] != struct.pack(">I", HUNK_HEADER) for (start, end) in zip(offsets, offsets[1:])):
        raise ValueError(f"it starts as an AmigaOS ROM Update of {count} entries, but its offsets do not each lead, in order, to {ROMUPDATEHEAD} bytes and a hunk executable.")
    return [(struct.unpack_from(">4I", data, start), data[start + ROMUPDATEHEAD:end]) for (start, end) in zip(offsets, offsets[1:])]
def moduleid(hunk):
    #rt_IdString of the first Resident a hunk executable carries, the id a ROM update entry goes by, or None.
    image = flatten(parse(hunk), 0)[0]
    tags = residents(image, 0)
    return image[struct.unpack_from(">I", image, tags[0] + 18)[0]:].split(b"\0")[0].decode("latin-1").strip() if tags else None
def execentry(data):
    #The builds --exec takes from a file of its own or from the ROM update that carries them, each as execupdate's answer and the entry's index, None for a file of its own; of a build an update carries twice, as BoingBag 2's does the A600 and A1200 one, the first entry that passes.
    if data[:4] == struct.pack(">I", HUNK_HEADER):
        return [execupdate(data) + (None,)]
    (entries, found) = (romupdate(data), {})
    for (index, (head, hunk)) in enumerate(entries):
        try:
            build = execupdate(hunk)
        except ValueError:
            continue
        found.setdefault(build[0], build + (index,))
    if not found:
        ids = ", ".join(f"{index} {moduleid(hunk) or 'no Resident'}" for (index, (head, hunk)) in enumerate(entries))
        raise ValueError(f"it is an AmigaOS ROM Update of {len(entries)} entries and none is a build of exec 45.20 that --exec takes: {ids}.")
    return list(found.values())
