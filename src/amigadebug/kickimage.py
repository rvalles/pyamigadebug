import struct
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
