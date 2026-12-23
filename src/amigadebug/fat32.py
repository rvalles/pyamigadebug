#Read-only FAT32, over any source of 512-byte sectors: it is given a read(lba, count) and knows nothing about where the sectors come from.
#The firmware's FatFs is built with exFAT off and no per-type switches, so a stick it accepts is FAT12, FAT16 or FAT32. Only FAT32 is read here, and anything else is named and refused rather than misparsed.
import struct
SECTORSIZE = 512
#The last two directory entry markers: this one ends the directory, 0xE5 marks one deleted.
(ENDOFDIR, DELETED) = (0x00, 0xE5)
ATTRHIDDEN = 0x02
ATTRDIR = 0x10
ATTRVOLUME = 0x08
#A long name entry sets every attribute bit of the four that make no sense together, which is what makes it invisible to a reader that only knows 8.3.
ATTRLONGNAME = 0x0F
LASTLONG = 0x40
#Where the 13 UTF-16 characters of a long name entry sit within its 32 bytes.
LONGCHARS = ((1, 10), (14, 12), (28, 4))
#Cluster values from here up are end-of-chain markers; the field is 28 bits.
(CHAINEND, CLUSTERMASK) = (0x0FFFFFF8, 0x0FFFFFFF)
FREECLUSTER = 0
class Fat32Error(Exception):
    pass
class Fat32:
    def __init__(self, read, write=None):
        #read(lba, count) returns count*512 bytes, and bounding it against the real device is that caller's business: every lba derived here is inside the volume the BPB describes, because the cluster walk refuses one that is not.
        #write(lba, data) is optional, and only ever reaches clusters a chain already holds: nothing here allocates, frees or touches the FAT or a directory entry.
        (self.read, self.write) = (read, write)
        self.base = self._findvolume()
        self._readbpb()
        self.fatcache = {}
    def _findvolume(self):
        #A stick is either partitioned or a superfloppy, and FatFs accepts both, so both are tried in the same order it does.
        sector = self.read(0, 1)
        if sector[510:512] != b"\x55\xaa":
            raise Fat32Error("no boot signature in sector 0: this is not a PC-formatted volume")
        if self._isfat(sector):
            return 0
        for entry in range(4):
            (start, count) = struct.unpack_from("<II", sector, 446 + 16 * entry + 8)
            if count and start and self._isfat(self.read(start, 1)):
                return start
        raise Fat32Error("no FAT volume found in sector 0 or in any of the four partition entries")
    def _isfat(self, sector):
        #The BPB's own fields are the test; the type string further down the boot sector is documentation and is not required to be right.
        (bytespersector, sectorspercluster, reserved, nrfats) = struct.unpack_from("<HBHB", sector, 11)
        return (sector[510:512] == b"\x55\xaa" and bytespersector == SECTORSIZE and reserved
                and nrfats in (1, 2) and sectorspercluster in (1, 2, 4, 8, 16, 32, 64, 128))
    def _readbpb(self):
        bpb = self.read(self.base, 1)
        (self.bytespersector, self.sectorspercluster, self.reserved, self.nrfats) = struct.unpack_from("<HBHB", bpb, 11)
        (self.rootentries, self.smallsectors) = struct.unpack_from("<HH", bpb, 17)
        (self.smallfatsize,) = struct.unpack_from("<H", bpb, 22)
        (self.largesectors, self.largefatsize) = struct.unpack_from("<II", bpb, 32)
        (self.rootcluster,) = struct.unpack_from("<I", bpb, 44)
        self.fatsize = self.smallfatsize or self.largefatsize
        self.totalsectors = self.smallsectors or self.largesectors
        if self.bytespersector != SECTORSIZE:
            raise Fat32Error(f"{self.bytespersector}-byte sectors, and only {SECTORSIZE} is supported")
        if not self.fatsize or not self.sectorspercluster or not self.nrfats:
            raise Fat32Error("the BPB does not describe a FAT volume")
        self.datastart = self.reserved + self.nrfats * self.fatsize + (self.rootentries * 32 + SECTORSIZE - 1) // SECTORSIZE
        clusters = (self.totalsectors - self.datastart) // self.sectorspercluster
        #The cluster count is what defines the type, not the label in the boot sector: this is the same rule FatFs applies.
        self.kind = "FAT12" if clusters < 4085 else "FAT16" if clusters < 65525 else "FAT32"
        if self.kind != "FAT32":
            raise Fat32Error(f"this volume is {self.kind}, with {clusters} clusters, and only FAT32 is supported")
        self.clusters = clusters
        self.end = self.base + self.totalsectors
    def _fatentry(self, cluster):
        #One FAT sector holds 128 entries, and a chain walk revisits the same sector constantly, so the sector is what gets cached.
        (sector, offset) = divmod(cluster, SECTORSIZE // 4)
        if sector not in self.fatcache:
            self.fatcache[sector] = self.read(self.base + self.reserved + sector, 1)
        return struct.unpack_from("<I", self.fatcache[sector], offset * 4)[0] & CLUSTERMASK
    def chain(self, cluster):
        #Yields every cluster of a file or directory, refusing to loop forever on a corrupt chain.
        seen = set()
        while FREECLUSTER < cluster < CHAINEND:
            if cluster in seen or cluster >= self.clusters + 2:
                raise Fat32Error(f"cluster {cluster} {'repeats' if cluster in seen else 'is past the end of the volume'}: the chain is corrupt")
            seen.add(cluster)
            yield cluster
            cluster = self._fatentry(cluster)
    def clusterdata(self, cluster):
        return self.read(self.base + self.datastart + (cluster - 2) * self.sectorspercluster, self.sectorspercluster)
    def writecluster(self, cluster, data):
        if self.write is None:
            raise Fat32Error("this volume was opened without a writer")
        if len(data) != self.sectorspercluster * SECTORSIZE:
            raise Fat32Error(f"a cluster is {self.sectorspercluster * SECTORSIZE} bytes and this is {len(data)}")
        self.write(self.base + self.datastart + (cluster - 2) * self.sectorspercluster, data)
    def writefile(self, cluster, size, data):
        #Overwrites a file in the clusters it already holds. The length has to match what the entry declares, because changing it means rewriting a directory entry and nothing here does.
        #A short final cluster is read first and rewritten whole, so the slack past the end keeps whatever was in it.
        if len(data) != size:
            raise Fat32Error(f"the entry declares {size} bytes and this is {len(data)}: an in-place write cannot change a file's length")
        clusters = list(self.chain(cluster))
        clustersize = self.sectorspercluster * SECTORSIZE
        if len(data) > len(clusters) * clustersize:
            raise Fat32Error(f"{len(data)} bytes will not fit the {len(clusters) * clustersize} the chain actually holds")
        for (n, current) in enumerate(clusters):
            chunk = data[n * clustersize:(n + 1) * clustersize]
            if not chunk:
                break
            if len(chunk) < clustersize:
                chunk += self.clusterdata(current)[len(chunk):]
            self.writecluster(current, chunk)
    def readdir(self, cluster=None):
        #Yields (name, attributes, cluster, size) for every live entry, long names reassembled from the entries that precede each short one.
        longparts = {}
        for current in self.chain(self.rootcluster if cluster is None else cluster):
            data = self.clusterdata(current)
            for offset in range(0, len(data), 32):
                entry = data[offset:offset + 32]
                if entry[0] == ENDOFDIR:
                    return
                if entry[0] == DELETED:
                    longparts = {}
                    continue
                if entry[11] == ATTRLONGNAME:
                    #A name's last part comes first, so whatever is held by then has lost its own entry.
                    longparts = {} if entry[0] & LASTLONG else longparts
                    longparts[entry[0] & ~LASTLONG] = (entry[13], "".join(
                        entry[start:start + length].decode("utf-16-le", "replace") for (start, length) in LONGCHARS))
                    continue
                if entry[11] & ATTRVOLUME:
                    longparts = {}
                    continue
                name = self._longname(longparts, entry[:11]) or self._shortname(entry)
                (cluster_, size) = (struct.unpack_from("<H", entry, 20)[0] << 16 | struct.unpack_from("<H", entry, 26)[0],
                                    struct.unpack_from("<I", entry, 28)[0])
                longparts = {}
                yield (name, entry[11], cluster_, size)
    def _longname(self, parts, short):
        #Each part carries a checksum of the 8.3 name it belongs to: a system without long names renames or deletes that entry alone and leaves the parts to whatever takes its place.
        total = 0
        for byte in short:
            total = ((total << 7 | total >> 1) + byte) & 0xff
        if not parts or sorted(parts) != list(range(1, len(parts) + 1)) or any(checksum != total for (checksum, text) in parts.values()):
            return None
        name = "".join(parts[n][1] for n in sorted(parts))
        return name.split("\x00")[0]
    def _shortname(self, entry):
        (stem, extension) = (entry[0:8].decode("cp437").rstrip(), entry[8:11].decode("cp437").rstrip())
        #The two case bits Windows added, so a lowercase 8.3 name does not come back shouting.
        stem = stem.lower() if entry[12] & 0x08 else stem
        extension = extension.lower() if entry[12] & 0x10 else extension
        return f"{stem}.{extension}" if extension else stem
    def find(self, path, cluster=None):
        #Walks a slash-separated path and returns its (name, attributes, cluster, size), or None for the root and for anything not there. Matching is case insensitive, as FAT itself is.
        entry = None
        for part in [p for p in path.replace("\\", "/").split("/") if p]:
            for entry in self.readdir(cluster):
                if entry[0].lower() == part.lower():
                    cluster = entry[2]
                    break
            else:
                return None
        return entry
    def readfile(self, cluster, size):
        data = bytearray()
        for current in self.chain(cluster):
            data += self.clusterdata(current)
            if len(data) >= size:
                break
        if len(data) < size:
            raise Fat32Error(f"the chain ends after {len(data)} bytes and the entry declares {size}: the file is truncated")
        return bytes(data[:size])
