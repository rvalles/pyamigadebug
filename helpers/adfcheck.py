#Checks an OFS ADF by AmigaDOS's own checksums on the decoded filesystem, beside rawdisk.py's MFM ones: the root and every directory, file header and data block reached from it. File extension and bitmap blocks are not checked; FFS is refused.
import sys
import struct
import argparse
BSIZE = 512
T_SHORT = 2
T_DATA = 8
ST_ROOT = 1
ST_USERDIR = 2
ST_FILE = -3
#Hard and soft links are directory entries of their own, valid as long as their block is; what they point at is reached on its own path.
ST_LINKS = (3, 4, -4)
def block(data, blocknum):
    return data[blocknum*BSIZE:(blocknum+1)*BSIZE]
def long_at(b, off):
    return struct.unpack_from(">I", b, off)[0]
def slong_at(b, off):
    return struct.unpack_from(">i", b, off)[0]
def is_all_zero(b):
    return b.count(0) == len(b)
def normal_checksum_ok(b):
    #Every block but the bootblock: the 128 longs, checksum included, sum to 0. An all-zero block passes, so callers test is_all_zero() first: a sector a rescue could not recover is zero-filled.
    longs = list(struct.unpack(">128I", b))
    stored = longs[5]
    longs[5] = 0
    total = 0
    for v in longs:
        total = (total+v) & 0xFFFFFFFF
    return ((-total) & 0xFFFFFFFF) == stored
def bootblock_checksum_ok(data):
    #One's-complement, end-around-carry, over the 1024-byte bootblock (2 blocks), checksum at offset 4.
    longs = list(struct.unpack(">256I", data[:1024]))
    stored = longs[1]
    longs[1] = 0
    mask = 0xFFFFFFFF
    csum = 0
    for v in longs:
        csum += v
        if csum > mask:
            csum = (csum+1) & mask
    return ((~csum) & mask) == stored
def scan_hashtable(data, b, path, report, visited):
    #The 72 buckets the root and directory blocks share; the block itself is the caller's to check, so a directory's own header is not visited twice.
    blocks = len(data)//BSIZE
    for i in range(72):
        entry = long_at(b, 0x18+i*4)
        #walk_entry returns early on a block already visited, so a chain that loops is ended here.
        chain = set()
        while entry != 0:
            if entry in chain or entry >= blocks:
                report["errors"].append(f"{path or '/'}: hash chain in bucket {i} {'repeats at' if entry in chain else 'leaves the image at'} block {entry}, stopping")
                break
            chain.add(entry)
            walk_entry(data, entry, path, report, visited)
            eb = block(data, entry)
            entry = long_at(eb, BSIZE-16) #hash_chain
def walk_entry(data, blocknum, parentpath, report, visited):
    if blocknum in visited:
        report["errors"].append(f"{parentpath or '/'}: block {blocknum} reached a second time, skipping")
        return
    visited.add(blocknum)
    b = block(data, blocknum)
    report["blocks_checked"] += 1
    if is_all_zero(b):
        report["errors"].append(f"{parentpath or '/'}: block {blocknum} (header) is entirely zero -- likely a missing/unrecovered sector")
        return
    if not normal_checksum_ok(b):
        report["errors"].append(f"{parentpath or '/'}: block {blocknum} (header) FAILED checksum")
        return
    #A data block carries a valid checksum too, so a damaged directory can point at one: its name and sec_type would be read from file data.
    if long_at(b, 0) != T_SHORT:
        report["errors"].append(f"{parentpath or '/'}: block {blocknum} is no file or directory header (type {long_at(b, 0)})")
        return
    namelen = b[BSIZE-80]
    name = b[BSIZE-79:BSIZE-79+namelen].decode("latin-1")
    path = f"{parentpath}/{name}"
    sectype = slong_at(b, BSIZE-4)
    if sectype == ST_FILE:
        walk_file_data(data, b, path, report, visited)
    elif sectype == ST_USERDIR:
        scan_hashtable(data, b, path, report, visited)
    elif sectype not in ST_LINKS:
        report["errors"].append(f"{path}: block {blocknum} unexpected sec_type {sectype}")
def walk_file_data(data, headerblock, path, report, visited):
    blocks = len(data)//BSIZE
    bytesize = long_at(headerblock, BSIZE-188)
    expectedblocks = (bytesize+487)//488 if bytesize else 0
    nextptr = long_at(headerblock, 0x10) #first_data
    seen = 0
    totalbytes = 0
    while nextptr != 0:
        if nextptr >= blocks:
            report["errors"].append(f"{path}: data block pointer (seq {seen+1}) leaves the image at block {nextptr}, stopping")
            break
        if nextptr in visited:
            report["errors"].append(f"{path}: data block {nextptr} reached a second time, stopping")
            break
        visited.add(nextptr)
        db = block(data, nextptr)
        report["blocks_checked"] += 1
        if is_all_zero(db):
            report["errors"].append(f"{path}: data block {nextptr} (seq {seen+1}) is entirely zero -- likely a missing/unrecovered sector")
            break
        if not normal_checksum_ok(db):
            report["errors"].append(f"{path}: data block {nextptr} (seq {seen+1}) FAILED checksum")
        elif long_at(db, 0) != T_DATA:
            report["errors"].append(f"{path}: block {nextptr} (seq {seen+1}) is no data block (type {long_at(db, 0)})")
        dsize = long_at(db, 0x0c)
        totalbytes += dsize
        seen += 1
        nextptr = long_at(db, 0x10) #next_data
    if seen != expectedblocks:
        report["errors"].append(f"{path}: expected {expectedblocks} data blocks (byte_size={bytesize}), found {seen}")
    elif totalbytes != bytesize:
        report["errors"].append(f"{path}: data blocks total {totalbytes} bytes, header says byte_size={bytesize}")
def main():
    parser = argparse.ArgumentParser(description="Validate an OFS ADF image using AmigaDOS's own block checksums.")
    parser.add_argument("adf", help="Path to the .adf file to validate.")
    args = parser.parse_args()
    with open(args.adf, "rb") as f:
        data = f.read()
    if len(data) not in (BSIZE*1760, BSIZE*3520):
        print(f"WARNING: {len(data)} bytes, neither a DD ADF's {BSIZE*1760} nor an HD one's {BSIZE*3520}.")
    dostype = data[0:4]
    if dostype[0:3] != b"DOS":
        print(f"Not an AmigaDOS disk (bootblock signature {dostype[0:3]!r}, expected b'DOS').")
        sys.exit(1)
    flags = dostype[3]
    if flags & 1:
        print(f"This is an FFS disk (bootblock flags {flags:#04x}), not OFS. Only OFS is supported for now.")
        sys.exit(1)
    print(f"Bootblock: OFS{' international' if flags & 2 else ''}{' dircache' if flags & 4 else ''} (flags {flags:#04x})")
    #The checksum is what makes a disk bootable, and a disk formatted but never installed fails it: worth saying, but no fault of the filesystem.
    print(f"Bootblock checksum: {'ok, bootable' if bootblock_checksum_ok(data) else 'does not hold: not bootable'}")
    report = {"blocks_checked": 1, "errors": []}
    #A floppy's root lies in its middle: 880 on a DD disk, 1760 on an HD one; a short image is taken for DD.
    rootnum = 1760 if len(data) >= BSIZE*3520 else 880
    rootblock = block(data, rootnum)
    if is_all_zero(rootblock):
        print(f"Root block {rootnum} is entirely zero -- cannot walk filesystem.")
        sys.exit(1)
    if not normal_checksum_ok(rootblock):
        print(f"Root block {rootnum} FAILED checksum -- cannot walk filesystem.")
        sys.exit(1)
    if long_at(rootblock, 0) != T_SHORT or slong_at(rootblock, BSIZE-4) != ST_ROOT:
        print(f"Block {rootnum} is no root block (type {long_at(rootblock, 0)}, sec_type {slong_at(rootblock, BSIZE-4)}) -- cannot walk filesystem.")
        sys.exit(1)
    print(f"Root block {rootnum} checksum: ok")
    scan_hashtable(data, rootblock, "", report, {rootnum})
    print(f"Checked {report['blocks_checked']} filesystem blocks.")
    if report["errors"]:
        print(f"{len(report['errors'])} problem(s) found:")
        for e in report["errors"]:
            print(f"  {e}")
        sys.exit(1)
    print("The root and every directory, file header and data block reached from it have valid checksums.")
if __name__ == "__main__":
    main()
