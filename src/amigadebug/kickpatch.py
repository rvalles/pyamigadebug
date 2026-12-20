import struct, zlib
from .executils import SLOWRAM
from .kickimage import SUMOFFSET, imageversion, layout, resum
#Patch sets that go with a relocation table. SKick ships a .PAT beside its .RTB for the images that need one, and the two are identified the same way: by the checksum the image stores, so a table and a patch set can only ever be applied to the image they were made for.
#No kickstart needs a set any more: the one patch 1.2 and 1.3 cannot kick without, their ExecBase gate, is found in the image by warmgatesites.
def applypatches(image, original, checksum, patches):
    #Applied to the RELOCATED image and before its checksum is recomputed, which is the order relocate()
    #leaves room for: a patch landing after the sum would break the image the stub checks.
    #Identity is against the ORIGINAL, because that is the checksum a .PAT header names -- relocation has already replaced the one the relocated image carries. Taking both here keeps the gate impossible to skip, which is what relocate() does for the table.
    stored = struct.unpack(">I", original[len(original) - SUMOFFSET:len(original) - SUMOFFSET + 4])[0]
    if checksum != stored:
        raise ValueError(f"this patch set is for the image whose checksum is {checksum:#x}, and this one is {stored:#x}.")
    out = bytearray(image)
    for entry in patches:
        (where, value, width) = entry if len(entry) == 3 else (entry[0], entry[1], 4)
        if where + width > len(out):
            raise ValueError(f"patch offset {where:#x} is past the end of a {len(out)} byte image.")
        struct.pack_into({1: ">B", 2: ">H", 4: ">I"}[width], out, where, value)
    struct.pack_into(">I", out, len(out) - SUMOFFSET, resum(bytes(out)))
    return bytes(out)
#Matched by decode and not by address: A12 low and A13 high select CIA-A register 2, so 40.63's $BFA201 is the same DDRA everything else reaches as $BFE201.
def _isddra(addr):
    return (addr >> 16) == 0xBF and not (addr & 0x1000) and (addr & 0x2000) and ((addr >> 8) & 0xF) == 2 and (addr & 0xFF) == 1
def ovlsites(image, limit=0x4000):
    #Where a kickstart releases /OVL by making port A an input, since while /OVL is high no chip RAM answers the CPU and an image in chip is replaced by the host ROM under its own PC.
    #40.60, 40.63, 40.68's A1200 build and 40.69 do it at $160, 46.x and 47.x a little later, and only to take PA0 from its power-up input state to a driven low -- a step with nothing left to do on a machine that was never power-cycled in between.
    sites = []
    for off in range(0, min(len(image), limit) - 8, 2):
        op = struct.unpack_from(">H", image, off)[0]
        #clr.b abs.l is six bytes and move.b #0,abs.l is eight; anything writing DDRA non-zero is the drive rather than the release, and must stay.
        if op == 0x4239 and _isddra(struct.unpack_from(">I", image, off + 2)[0]):
            sites.append((off, 6))
        elif op == 0x13FC and not image[off + 3] and _isddra(struct.unpack_from(">I", image, off + 4)[0]):
            sites.append((off, 8))
    return sites
def ovlpatches(sites):
    #A NOP per word of the instruction removed, so what follows keeps its address and every relocation site the table named still points where it did.
    return [(off + n, 0x4E71, 2) for (off, length) in sites for n in range(0, length, 2)]
#Runs of a kickstart's code a kick has to find, held as ROMFIXES holds its runs: the run's first word, the stretches of it that count as (offset, length), and those stretches' CRC-32. What lies between two stretches is a displacement or a value that differs by image.
#C:softkick's romsitetable, in asm/exe/softkick/patches.i, is the same table; layoutcheck fails the build when the two differ.
ROMSITES = {
    "gate": ("b0ae", ((0, 5), (6, 6)), 0x5587d2d6),
    "mask": ("2038", ((0, 13), (14, 2)), 0xf4c79655),
    "wackmask": ("2010", ((0, 9), (10, 6)), 0x207a7c43),
    "handoff": ("0c51", ((0, 10),), 0xf5fc9488),
    "handoffpost": ("0c59", ((0, 8),), 0x932df536),
    "handoffabs": ("0c79", ((0, 12), (14, 6)), 0x073a409b),
    "handoffabsl": ("0c79", ((0, 12), (16, 6)), 0x45c8238c),
    "handoffaros": ("41f9", ((0, 13),), 0xb9ba6a7f),
    "sizer": ("41f9", ((0, 12),), 0xd221e1eb),
    "reset": ("4e70", ((0, 8),), 0x94736926),
    "rebootabs": ("41f9", ((0, 20),), 0x5d899d37),
    "rebootabs4": ("41f9", ((0, 18),), 0x29db150c),
    "reboot2": ("41f8", ((0, 8),), 0x6a57cdc5),
    "rebootf8": ("41f9", ((0, 12),), 0xaedf41d0)}
def romsites(image, name, stop):
    #The even offsets below stop where that run stands; stop leaves room for the whole run.
    (first, chunks, crc) = ROMSITES[name]
    (first, sites) = (bytes.fromhex(first), [])
    at = image.find(first)
    while 0 <= at < stop:
        if not at & 1 and zlib.crc32(b"".join(image[at + off:at + off + length] for (off, length) in chunks)) == crc:
            sites.append(at)
        at = image.find(first, at + 1)
    return sites
def warmgatesites(image, limit=0x800):
    #The gate a pre-v36 kickstart applies to the ExecBase it is handed: lib_Version.Revision at +20 against the image's own exec version, then MaxLocMem against a bound that predates 512K of chip. Failing either builds a fresh ExecBase, and only the path that keeps the old one carries KickMemPtr/KickTagPtr/KickCheckSum across -- so the kick block goes unreserved and the resident never runs.
    #The two tests and the branch between them, up to the bound, which follows the run: once in every 1.2 and 1.3 image on hand and in no 2.x or 3.x one.
    #A gate something else already opened has no branch left to match, so an MKick .kshd passed alongside is not applied on top of.
    return [(off, struct.unpack_from(">I", image, off + 12)[0]) for off in romsites(image, "gate", min(len(image), limit) - 16)]
def masksites(image, limit=0x4000):
    #The alert path takes an ExecBase outside the first 64K for no ExecBase at all and reboots, and coldkick moves a 1.x image's ExecBase to the bottom of slow on a machine with slow RAM.
    #Its masking of the ExecBase pointer and the branch on it, once in every image from 1.0 to 1.3 and in no 2.x or 3.x one; the mask is 8 into the run.
    return [off + 8 for off in romsites(image, "mask", min(len(image), limit) - 16)]
def maskpatches(sites):
    #Even and within 24 bits, where every 1.x exec keeps ExecBase: the first-64K limit goes, and a set top byte is refused as a trashed pointer.
    return [(site, 0xFF000001, 4) for site in sites]
def wackmasksites(image, limit=0x4000):
    #ROM-Wack's keymap walk, from 0.7 to the 36.x betas and in no 37.x or later image, cuts every next pointer to 24 bits, so above 16 MB the walk leaves the image for the socket ROM on the first byte the host sends. The mask is 4 into the run.
    return [off + 4 for off in romsites(image, "wackmask", min(len(image), limit) - 16)]
def wackmaskpatches(sites):
    return [(site, 0xFFFFFFFF, 4) for site in sites]
#Our in-image fixes for faults in Commodore's ROMs, each written from the fault itself and as long as the run it replaces: its name, the kickstarts carrying the faulty run, how often the run occurs in one, the run's length, where in it a word of it stands and that word, the run's CRC-32, and the steps that make the fixed run.
#The run is not kept, only what tells it apart. A step byte with its top bit set copies that many words of the run from the word offset in the next byte; any other takes that many words as they follow it.
#C:softkick's romfixtable, in asm/exe/softkick/patches.i, is the same table; layoutcheck fails the build when the two differ.
ROMFIXES = (
    ("dos Open() of paths over 127 characters", 36, 37, 2, 10, 6, "4230", 0xba3c3727, "0170008100014e718203"),
    ("console.device CMD_CLEAR", 36, 37, 1, 10, 6, "0176", 0xd674361f, "82000142a88203"),
    ("CIA interrupt server priority", 36, 37, 1, 12, 0, "137c", 0xddc7db7d, "84000100788105"),
    ("intuition IAddress of mouse messages", 37, 37, 1, 64, 52, "336b", 0x460f3923, "06236f0028001c0803000a670c82040123488308037018c0836722820f052348001c08280004005381160308030004670c861a"),
    ("layers DeleteLayer unlock", 33, 34, 1, 46, 12, "e41c", 0x3cafe4e6, "8800016710820a020018588f810f01e4308111821301588f8215024e714e71"),
    ("layers DeleteLayer unlock", 33, 34, 1, 46, 12, "e4ac", 0xe1036769, "8800016710820a020018588f810f01e4c08111821301588f8215024e714e71"),
    ("expansion DiagArea copy", 33, 33, 1, 26, 14, "672a", 0xe3d481f3, "820381080167328209027000302f810c044e714e714e714e71"),
    ("trackdisk TD_RAWREAD and TD_RAWWRITE length check", 33, 34, 1, 12, 4, "b0b9", 0x7f1b65b9, "820001b0bc8303"),
    ("exec FreePooled empty puddle test", 39, 40, 1, 20, 8, "d0a9", 0xdb2b10fd, "830001001c8604"),
    ("graphics BltBitMap d7", 39, 39, 1, 164, 34, "be28", 0xfa179feb, "c70086480150c7844e"),
    ("graphics WriteChunkyPixels a2/a6", 40, 40, 1, 54, 8, "48a7", 0x027f8107, "86000248e700a28209020022518f890e034cef4400001c8117010028811a"),
    ("ExAll() error requester", 40, 40, 1, 22, 8, "c1e2", 0x972ec69d, "810305c1e822176708e589244182070124408209"))
def fixedrun(steps, old):
    (new, at) = (bytearray(), 0)
    while at < len(steps):
        count = steps[at]
        if count & 0x80:
            new += old[2 * steps[at + 1]:2 * (steps[at + 1] + (count & 0x7F))]
            at += 2
        else:
            new += steps[at + 1:at + 1 + 2 * count]
            at += 1 + 2 * count
    return bytes(new)
def romfixsites(image):
    #Each fix whose faulty run is found exactly as often as the fault puts it there, as (name, offsets, old, new), and each found any other number of times as (name, found, wanted), left alone.
    #Kickstarts 33 to 40 only: past 40, the ROM's updates are H&P's and Hyperion's SetPatches' to make.
    (found, odd) = ([], [])
    version = imageversion(image)
    for (name, first, last, wanted, length, anchorat, anchor, crc, steps) in ROMFIXES:
        if not first <= version <= last:
            continue
        anchor = bytes.fromhex(anchor)
        (sites, at) = ([], image.find(anchor))
        while at >= 0:
            if not at & 1 and 0 <= at - anchorat <= len(image) - length and zlib.crc32(image[at - anchorat:at - anchorat + length]) == crc:
                sites.append(at - anchorat)
            at = image.find(anchor, at + 1)
        if len(sites) == wanted:
            old = image[sites[0]:sites[0] + length]
            found.append((name, sites, old, fixedrun(bytes.fromhex(steps), old)))
        elif sites:
            odd.append((name, len(sites), wanted))
    return (found, odd)
def romfixpatches(found):
    return [(site + n, new[n], 1) for (name, sites, old, new) in found for site in sites for n in range(len(old)) if old[n] != new[n]]
#Where a CDTV's extended ROM sits, and a $1111 there is what every cold start jumps to.
EXTROMBASE = 0xF00000
#The test for $1111 and the branch over the jump into that ROM, in the forms the images on hand have, each with where in it the branch stands: 1.2 to 3.2.2's, 3.5's, the two of 0.7 to 1.1, and AROS's.
EXTROMHANDOFFS = (("handoff", 4), ("handoffpost", 4), ("handoffabs", 8), ("handoffabsl", 8), ("handoffaros", 12))
def extromsites(image, limit=0x400):
    #Every cold start hands the machine to a ROM at $F00000 that starts with $1111, and on a CDTV that is the extended ROM's own exec: a kicked image gives the machine back to it, with ColdCapture already spent.
    stop = min(len(image), limit) + 1
    return sorted(off + branch for (name, branch) in EXTROMHANDOFFS for off in romsites(image, name, stop - max(start + length for (start, length) in ROMSITES[name][1])))
def extrompatches(sites, image):
    #The bne.s made bra.s with its displacement kept, so the cold start goes on as if no such ROM were there.
    return [(site, 0x6000 | image[site + 1], 2) for site in sites]
def insized(addr):
    return SLOWRAM[0] <= addr < SLOWRAM[1]
def c0sites(image, limit=0x800):
    #Where the image sizes external memory for itself, by WRITING a probe word at (block top) - $F66 every 256K across the window -- straight over an image or a kick block living there. MEASURED: a 512K image at $D00000 came back holding $B698 at $D3F09A and $D7F09A and refused its own checksum on the next boot, which is what SKick's C0PATCH/C0END exist for.
    #Found by the two bounds the call sets up rather than by an offset, which is one site in each image on hand and nothing else in the first 2K.
    sites = []
    for off in romsites(image, "sizer", min(len(image), limit) - 20):
        #1.3 reaches the sizer with a bra and a return address in a5 where 2.04 and 3.1 use a bsr, and 3.1's bsr is two bytes where 2.04's is four, so the call is measured rather than assumed.
        call = off + 12
        if struct.unpack_from(">H", image, call)[0] == 0x4BFA:
            call += 4
        op = struct.unpack_from(">H", image, call)[0]
        if op in (0x6000, 0x6100):
            sites.append((off + 8, call, 4))
        elif op >> 8 in (0x60, 0x61):
            sites.append((off + 8, call, 2))
    return sites
def c0patches(sites, maxextmem):
    #The bound becomes the HOST's own MaxExtMem, the number the target would have measured for itself and which a static patch file cannot know, exactly as warmgatepatches passes the host's MaxLocMem.
    #The call becomes movea.l a1,a4, so that bound is taken as the answer without one probe write, and falling through lands on the instruction the sizer would have returned to -- 1.3's a5 return point included, since its lea is left alone.
    return [patch for (bound, call, width) in sites
            for patch in ((bound, maxextmem, 4), (call, 0x2849 if width == 2 else 0x28494E71, width))]
def warmgatepatches(sites, maxlocmem):
    #The bound becomes the host's own MaxLocMem rather than a constant, since that is the value the target will test; Commodore's A3000 1.3 ROM already ships $200000 there where the A500 ones have $80000.
    return [patch for (off, bound) in sites for patch in ((off + 4, 0x4E71, 2), (off + 12, maxlocmem, 4))]
#In every ROM-Wack image on hand and in no SAD one, so it says which images carry the keymap below.
WACKBANNER = b"\nrom-wack\0"
#A keymap node is next.l, first.b, last.b, handler.l, and ROM-Wack lays each list out contiguously, so a node's next is its own address plus its size.
KEYNODE = 10
def keymapsites(image, ended=False):
    #ROM-Wack's command keymap ends in a four-byte node whose range and handler fields are really the first bytes of the next list. On the ROM that range claims only NUL (#80); relocated below $800000 it claims every control character up to the destination's bits 16-23, and its handler is a wild jump.
    #Scanned on the ORIGINAL image, since relocated pointers name the destination. The end is the node whose successor is a zero longword followed directly by another node: one site in each ROM-Wack image on hand, none in any SAD one.
    (base, size) = layout(image)
    def isnode(off, last=False):
        if off + KEYNODE > len(image):
            return False
        (link, handler) = (struct.unpack_from(">I", image, off)[0], struct.unpack_from(">I", image, off + 6)[0])
        return link == (0 if last else base + off + KEYNODE) and not handler & 1 and base <= handler < base + size
    #ended: the same site with our patch in it already, its link zero; in none of the ROM-Wack dumps on hand does an unpatched image hold one.
    return [off for off in range(0, len(image) - 2 * KEYNODE, 2)
            if isnode(off, ended) and not struct.unpack_from(">I", image, off + KEYNODE)[0] and isnode(off + KEYNODE + 4)]
def keymappatches(sites):
    #Ending the list at its last real node makes a character it does not claim fall through, which is what a lone ^X already does on the ROM.
    return [(site, 0, 4) for site in sites]
def resetsites(image):
    #The end of the reboot routine that ig, boot and Alert reach (exec's $FC05F0 in 1.3), from its reset on, in every image from 0.7 to the early 2.0 betas.
    #Run from a copy on a Zorro II board, that reset unconfigures the board and what follows it is fetched from nothing: MEASURED in fs-uae, the CPU halted ten bytes on.
    return romsites(image, "reset", len(image) - 8)
def resetpatches(sites, target):
    #A jmp.l over the reset alone, so the countdown before it stays and the reset and cold start at target run from the socket ROM, which no reset takes away.
    return [patch for site in sites for patch in ((site, 0x4EF9, 2), (site + 2, target, 4))]
def mmuwrites(image):
    #Every 68030 PMOVE into TC, SRP, CRP, TT0 or TT1, FD or not, by its encoding: an image that sets up the MMU itself (the A3000 builds) is relocated rather than mapped under its feet.
    targets = {0x4000, 0x4100, 0x4800, 0x4900, 0x4C00, 0x4D00, 0x0800, 0x0900, 0x0C00, 0x0D00}
    found = []
    for at in range(0, len(image) - 4, 2):
        (op, ext) = struct.unpack_from(">HH", image, at)
        (mode, reg) = ((op >> 3) & 7, op & 7)
        if op & 0xFFC0 == 0xF000 and (mode in (2, 5, 6) or mode == 7 and reg in (0, 1)) and ext in targets:
            found.append(at)
    return found
def rebootsites(image):
    #Every whole run from the lea that loads a0 to the reset and jmp (a0) of a 2.0-and-later reboot, in its four forms over the 78 dumps: 65, 3, 4 and 2 of them.
    #Under the MMU each becomes a jmp to the area's routine, so no RESET runs translated: the CPU keeps its MMU through a RESET, and /OVL then hides chip.
    return sorted(site for name in ("rebootabs", "rebootabs4", "reboot2", "rebootf8") for site in romsites(image, name, len(image) - 20))
def rebootpatches(sites, target):
    return [patch for site in sites for patch in ((site, 0x4EF9, 2), (site + 2, target, 4))]
def ourpatches(image, maxlocmem=None, maxextmem=None, reset=None, overlay=False, sizer=False, extrom=False):
    #What a kick of this image applies by decode, as named groups of writes, and the groups that need a value this call was not given. Every site is found on the original image: none of the patterns holds a ROM address, so relocation does not move what they match.
    (made, missing) = ([], [])
    if WACKBANNER in image:
        sites = keymapsites(image)
        if len(sites) == 1:
            made.append(("ROM-Wack's command keymap ended at its last real node", keymappatches(sites)))
        else:
            missing.append(f"ROM-Wack's command keymap: its end was found {len(sites)} times rather than once")
    for (name, sites, value, option, make) in (
            ("the reboot run from the socket ROM's reset", resetsites(image), reset, "--reset, the socket ROM's reset address", resetpatches),
            ("1.x's ExecBase gate opened", warmgatesites(image), maxlocmem, "--maxlocmem, the host's MaxLocMem", warmgatepatches),
            ("the $C00000 memory sizer stopped", c0sites(image) if sizer else [], maxextmem, "--maxextmem, the host's MaxExtMem", c0patches)):
        if sites and value is None:
            missing.append(f"{name}: give {option}")
        elif sites:
            made.append((name, make(sites, value)))
    if (sites := masksites(image)):
        made.append(("1.x's alert path taking an ExecBase above 64K", maskpatches(sites)))
    if (sites := wackmasksites(image)):
        made.append(("ROM-Wack's keymap walk taking pointers above 16 MB", wackmaskpatches(sites)))
    for fix in romfixsites(image)[0]:
        made.append((fix[0], romfixpatches([fix])))
    if extrom and (sites := extromsites(image)):
        made.append(("the handoff to a $1111 ROM at $F00000 skipped", extrompatches(sites, image)))
    if overlay and (sites := ovlsites(image)):
        made.append(("40.63's /OVL release NOPped", ovlpatches(sites)))
    return (made, missing)
