import contextlib
import sys
import struct
from .crc import Crc
SYNCBITS = 32
SYNCPATTERN = 0x44894489
SECTORSTRIDEBITS = 8704 #sync-to-sync stride, 1088 bytes
SECTORRAWBYTES = 1080 #payload following the sync mark, up to the next sector's preamble
SECTORSPERTRACK = 11
SECTORSIGNATURE = 0xFF
RAWTRACKBYTES = 0x3200 #one revolution per the ADF FAQ
#The IBM System 34 format the same drive reads, and what FlashFloppy's direct access track is built as. 512-byte sectors, an ID field naming each one and a data field following it, both CRC-16/IBM-3740 with the sync run and mark included in the cover.
IBMSECTORSIZE = 512
#The raw MFM word every IBM sync run is made of, an encoding violation so it cannot occur in data.
IBMSYNCWORD = b"\x44\x89"
#Written either side of a sector: enough for the drive's write channel to settle and for a scanner to have the run of words it wants before and after.
IBMGAPBYTES = 64
(IBMIDMARK, IBMDATAMARK) = (0xFE, 0xFB)
#Not reciprocal: this model is not reflected, and the reciprocal form would bit-reverse every byte on the way in to use the reflected table.
ibmcrc = Crc(model="CRC-16/IBM-3740", reciprocal=False)
#A 720K PC disk: nine sectors a track over 80 cylinders and two heads, the Amiga track number being cyl*2+head and the image laid out in that order.
IBMSECTORSPERTRACK = 9
IBMTRACKBYTES = IBMSECTORSIZE * IBMSECTORSPERTRACK
IBMIMAGEBYTES = IBMTRACKBYTES * 160
IBMSIZECODE = 2 #128 << N bytes a sector, in the ID field
#The index mark's sync word: 0xC2 with the clock bit between bits 4 and 3 dropped, the same kind of violation as 0x4489.
IBMIAMWORD = b"\x52\x24"
IBMIAMMARK = 0xFC
IBMSYNCBYTES = 12
#A revolution at 300 RPM is 6334 decoded bytes at the PAL Amiga's 253.35 kbps (6250 at a PC's 250), so a RAWTRACKBYTES write runs about 70 past its own start and its tail lands over its head -- MEASURED 2026-09-13 at 72, the splice one byte wide. The lead is gap enough for that, for the splice, and for a spindle well off speed.
IBMLEADBYTES = 300
#After the index mark, between a sector's ID and data fields, and after the data: the 765's own format values for nine DD sectors, so a PC rewriting one sector has the room its formatter would have left.
(IBMGAP1, IBMGAP2, IBMGAP3) = (50, 22, 80)
#1.25 revolutions, so every 654-byte sector is whole somewhere in the capture whatever phase the DMA catches; the minimum is a revolution and a sector, 13808 raw bytes.
IBMCAPTUREBYTES = RAWTRACKBYTES * 5 // 4
def decodeamigamfm(odd, even):
    mask = 0x55555555
    if len(odd) != len(even):
        raise ValueError()
    if len(odd)%4:
        raise ValueError()
    data = bytearray()
    for i in range(0, len(odd), 4):
        oddlong = struct.unpack(">I", odd[i:i+4])[0]
        evenlong = struct.unpack(">I", even[i:i+4])[0]
        datalong = (evenlong&mask)|((oddlong&mask)<<1)
        data += struct.pack(">I", datalong)
    return bytes(data)
def _mfmchecksum(chunks):
    csum = 0
    for chunk in chunks:
        for i in range(0, len(chunk), 4):
            csum ^= struct.unpack(">I", chunk[i:i+4])[0]
    return csum & 0x55555555
def findsyncbit(buffer, startbit=0):
    #Bit-level search: raw captures aren't byte-aligned, and bit-phase can shift again after crossing the inter-sector gap.
    totalbits = len(buffer)*8
    if startbit < 0 or startbit + SYNCBITS > totalbits:
        return None
    #Each of the eight bit phases is made byte aligned once, so the pattern is located by bytes.find in C instead of by shifting a buffer-sized integer per bit.
    pattern = SYNCPATTERN.to_bytes(SYNCBITS // 8, "big")
    (value, mask, best) = (int.from_bytes(buffer, "big"), (1 << totalbits) - 1, None)
    for phase in range(8):
        shifted = ((value << phase) & mask).to_bytes(len(buffer), "big")
        found = shifted.find(pattern, max(0, -(-(startbit - phase) // 8)))
        if found >= 0:
            bit = found * 8 + phase
            #A later match in the same phase is only ever further into the buffer, so a match that runs off the end rules the phase out entirely.
            if bit + SYNCBITS <= totalbits and (best is None or bit < best):
                best = bit
    return best
def _decodesectorfields(raw):
    info = decodeamigamfm(raw[0x00:0x04], raw[0x04:0x08])
    label = decodeamigamfm(raw[0x08:0x18], raw[0x18:0x28])
    headerchecksum = decodeamigamfm(raw[0x28:0x2c], raw[0x2c:0x30])
    datachecksum = decodeamigamfm(raw[0x30:0x34], raw[0x34:0x38])
    data = decodeamigamfm(raw[0x38:0x238], raw[0x238:0x438])
    return {
        "raw": raw,
        "signature": info[0],
        "track": info[1],
        "sector": info[2],
        "sectorsremaining": info[3],
        "label": label,
        "headerchecksum": struct.unpack(">I", headerchecksum)[0],
        "datachecksum": struct.unpack(">I", datachecksum)[0],
        "data": data,
    }
def decodesectoratsync(buffer, syncbitoffset):
    #Decodes every field at this sync mark; returns None only on truncation, never on checksum mismatch -- validateheader()/validatedata() judge the result separately.
    totalbits = len(buffer)*8
    datastart = syncbitoffset+SYNCBITS
    nbits = SECTORRAWBYTES*8
    if datastart+nbits > totalbits:
        return None
    bufint = int.from_bytes(buffer, "big")
    shift = totalbits-datastart-nbits
    raw = ((bufint>>shift)&((1<<nbits)-1)).to_bytes(SECTORRAWBYTES, "big")
    return _decodesectorfields(raw)
def decodewrappedsector(buffer, syncbitoffset, wrapbits):
    #A raw read runs slightly past one revolution, so whichever sector was mid-transmission when capture started gets its head re-captured at the buffer's tail (real sync, not enough bits left for the full payload) while its tail was already captured as the leading fragment (bits before the first sync); the two overlap, so stitching them reconstructs the sector.
    #The head is placed by the sector's own sync and the tail by the next sector's, a preamble behind the payload's end: one splice, whatever the revolution's length. A search passes wrong ones, as an XOR of longs is blind to a tail one long off wherever the long lost held no data.
    totalbits = len(buffer)*8
    datastart = syncbitoffset+SYNCBITS
    nbits = SECTORRAWBYTES*8
    trailinglen = totalbits-datastart
    if trailinglen <= 0 or trailinglen >= nbits:
        return None #not actually truncated, or the sync mark itself doesn't fit
    needmore = nbits-trailinglen
    end = wrapbits-(SECTORSTRIDEBITS-SYNCBITS-nbits)
    if needmore > end:
        return None #leading fragment too short to complete the stitch
    bufint = int.from_bytes(buffer, "big")
    leadingval = (bufint>>(totalbits-end)) & ((1<<needmore)-1)
    sector = _decodesectorfields((((bufint & ((1<<trailinglen)-1))<<needmore)|leadingval).to_bytes(SECTORRAWBYTES, "big"))
    #The tail lies before the first sector found, so it is this sector's only where that one is next on the track: before the track's first sector lies the gap.
    follower = decodesectoratsync(buffer, wrapbits)
    if follower is None or follower["sectorsremaining"] != sector["sectorsremaining"]-1:
        return None
    return sector
def validateheader(sector):
    #Recomputes the header checksum from sector['raw']; doesn't look at sector['data'].
    raw = sector["raw"]
    chunks = [raw[0x00:0x04], raw[0x04:0x08], raw[0x08:0x18], raw[0x18:0x28], raw[0x28:0x2c], raw[0x2c:0x30]]
    return _mfmchecksum(chunks) == 0
def validatedata(sector):
    #Recomputes the data checksum from sector['raw'].
    raw = sector["raw"]
    chunks = [raw[0x30:0x34], raw[0x34:0x38], raw[0x38:0x238], raw[0x238:0x438]]
    return _mfmchecksum(chunks) == 0
def _sectorlooksplausible(sector, track):
    #Sanity checks independent of checksum validity: an unsettled seek can capture data that genuinely belongs to an adjacent track and still passes its own checksums -- this catches that before it's ever trusted.
    return (sector["signature"] == SECTORSIGNATURE
            and sector["track"] == track
            and 0 <= sector["sector"] < SECTORSPERTRACK)
def classifysector(sector, track):
    #Returns human-readable issues found with this candidate (empty if trustworthy); checks are independent and non-exclusive, e.g. a checksum-passing sector can still have the wrong track (confirmed on real hardware, not hypothetical).
    issues = []
    hdrok = validateheader(sector)
    if not hdrok:
        issues.append("bad header checksum")
    suffix = " despite good header checksum" if hdrok else ""
    if sector["signature"] != SECTORSIGNATURE:
        issues.append(f"bad signature ({sector['signature']:#04x}, expected {SECTORSIGNATURE:#04x}){suffix}")
    if sector["track"] != track:
        issues.append(f"wrong track (decoded {sector['track']}, expected {track}){suffix}")
    if not (0 <= sector["sector"] < SECTORSPERTRACK):
        issues.append(f"sector number out of range ({sector['sector']}){suffix}")
    if not validatedata(sector):
        issues.append("bad data checksum")
    if any(sector["label"]) and hdrok:
        issues.append(f"non-zero label ({sector['label'].hex()}) despite good header checksum -- unusual but not necessarily wrong")
    return issues
def _mergeonesector(results, good, pending, anomalies, sector, track, debug=False):
    #Folds one freshly-decoded candidate into the running state. An implausible or header-invalid candidate is never trusted (its own sector-number key could be garbage); a slot already in `good` is never revisited.
    #The XOR checksum is weak enough that a marginal read can pass validatedata() with genuinely wrong content (confirmed on real hardware: the same sector, reread, can produce different checksum-passing-but-different data each time), so a slot is only promoted to `good` once the SAME bytes have been seen on two separate passing reads; until then the latest candidate sits in `pending` for comparison next time, and two passing reads that disagree is logged as a real case, not silently overwritten.
    #A header-plausible but data-invalid read is kept as a last-resort fallback (metadata, or something to show if maxattempts runs out) but never counted as good and never overwrites an already-good slot.
    #`anomalies` collects one string per noteworthy event (rejections, disagreements, bad-checksum fallbacks) always, regardless of `debug`; `debug` only adds the routine per-candidate trace.
    secnum = sector["sector"]
    issues = classifysector(sector, track)
    implausible = not _sectorlooksplausible(sector, track)
    badheader = "bad header checksum" in issues
    if implausible or badheader:
        msg = f"sector {secnum}: REJECTED ({'; '.join(issues) or 'implausible'})"
        anomalies.append(msg)
        if debug:
            print(f"  {msg}", file=sys.stderr)
        return
    if secnum in good:
        return
    baddata = "bad data checksum" in issues
    if not baddata:
        data = sector["data"]
        if secnum in pending:
            if pending[secnum] == data:
                results[secnum] = sector
                good.add(secnum)
                del pending[secnum]
                if debug:
                    print(f"  sector {secnum}: CONFIRMED (2 matching reads)", file=sys.stderr)
            else:
                msg = f"sector {secnum}: checksum ok but DISAGREES with a previous checksum-ok read -- marginal sector"
                anomalies.append(msg)
                if debug:
                    print(f"  {msg}, holding for another match", file=sys.stderr)
                pending[secnum] = data
                results[secnum] = sector
        else:
            pending[secnum] = data
            results[secnum] = sector
            if debug:
                print(f"  sector {secnum}: checksum ok, first candidate, awaiting confirmation", file=sys.stderr)
    else:
        if secnum not in results:
            results[secnum] = sector
        msg = f"sector {secnum}: {'; '.join(issues)} (kept as fallback metadata only)"
        anomalies.append(msg)
        if debug:
            print(f"  {msg}", file=sys.stderr)
def parsetrackbuffer(buffer, track, results=None, good=None, pending=None, anomalies=None, debug=False):
    #Walks one raw-read buffer using the SG (sectors remaining) countdown from each header, per RKRM: after a validated header, the next SG-1 sectors are gap-free and found by fixed stride alone; falls back to findsyncbit() only at the real inter-sector gap. The one sector straddling the buffer's wrap point is completed via decodewrappedsector() using the leading fragment discarded by the first findsyncbit() call.
    #`track` is checked against each decode via _sectorlooksplausible() before it's trusted to drive/continue the walk (an unsettled seek can capture an adjacent track's data, checksums and all).
    #Accepts the running confirmation state (same shapes recovertrack() threads across reads) and feeds every decoded sector through _mergeonesector() as found, so a buffer spanning multiple revolutions (an "overdumped" track, read with a larger io_Length) benefits from the same two-matching-reads policy using independent samples within one capture, not just across separate readrawtrack() calls. Fresh empty state is used if none is supplied. Returns (results, good, pending, anomalies).
    if results is None: results = {}
    if good is None: good = set()
    if pending is None: pending = {}
    if anomalies is None: anomalies = []
    wrapbits = findsyncbit(buffer, 0)
    bit = wrapbits
    while bit is not None:
        if len(good) >= SECTORSPERTRACK:
            break #already fully confirmed, no need to keep walking a bigger buffer
        sector = decodesectoratsync(buffer, bit) or decodewrappedsector(buffer, bit, wrapbits)
        if sector is None or not _sectorlooksplausible(sector, track):
            break
        _mergeonesector(results, good, pending, anomalies, sector, track, debug=debug)
        if not validateheader(sector):
            break
        sg = sector["sectorsremaining"]
        expectedsg = sg-1
        for _ in range(sg-1):
            bit += SECTORSTRIDEBITS
            sector = decodesectoratsync(buffer, bit) or decodewrappedsector(buffer, bit, wrapbits)
            #SG only resets to a fresh count right after the real gap, and decrements by exactly 1 per sector within a run -- a mismatch here means the stride walk has drifted off real sector boundaries, so it's treated the same as an implausible/failed decode.
            if sector is None or not _sectorlooksplausible(sector, track) or sector["sectorsremaining"] != expectedsg:
                break
            _mergeonesector(results, good, pending, anomalies, sector, track, debug=debug)
            expectedsg -= 1
        bit = findsyncbit(buffer, bit+SECTORSTRIDEBITS)
    return results, good, pending, anomalies
def mfmtobin(word):
    #MFM interleaves a clock bit before each data bit, so the data is every other bit; this is the usual compaction of them.
    value = word & 0x5555
    value = (value | (value >> 1)) & 0x3333
    value = (value | (value >> 2)) & 0x0F0F
    return (value | (value >> 4)) & 0x00FF
def bintomfm(data, previous=0):
    #The inverse of mfmtobin over a run of bytes, returning (mfm, lastbit). A clock bit is set only between two zero data bits, so the encoding of a byte depends on the bit before it and the run has to be carried across byte boundaries.
    out = bytearray()
    for byte in data:
        word = 0
        for shift in range(7, -1, -1):
            bit = (byte >> shift) & 1
            word = (word << 2) | ((0 if previous or bit else 1) << 1) | bit
            previous = bit
        out += word.to_bytes(2, "big")
    return (bytes(out), previous)
def _mfmword(track, bit):
    return int.from_bytes(track[bit // 8:bit // 8 + 3], "big") >> (8 - bit % 8) & 0xFFFF
def _mfmnibble(byte):
    #The four data bits of one MFM byte, which is mfmtobin over half a word.
    value = byte & 0x55
    value = (value | (value >> 1)) & 0x33
    return (value | (value >> 2)) & 0x0F
_MFMNIBBLE = bytes(_mfmnibble(byte) for byte in range(256))
def _mfmbytes(track, bit, count):
    #Every word of the run shares one bit phase, so the span is brought into byte alignment once and decoded by table, rather than sliced and masked a word at a time.
    span = track[bit // 8:bit // 8 + 2 * count + 1]
    value = (int.from_bytes(span, "big") >> (8 * len(span) - bit % 8 - 16 * count)) & ((1 << (16 * count)) - 1)
    nibbles = value.to_bytes(2 * count, "big").translate(_MFMNIBBLE)
    return bytes((high << 4) | low for (high, low) in zip(nibbles[0::2], nibbles[1::2]))
def ibmsectors(track):
    #Yields (mark, payload) for every sync run that decodes, leaving the caller to judge the marks. Sync runs are three 0xA1 on this format, but skipping however many there are costs nothing and assumes less.
    bit = findsyncbit(track, 0)
    while bit is not None:
        skipped = bit
        while skipped + 16 <= len(track) * 8 and mfmtobin(_mfmword(track, skipped)) == 0xA1:
            skipped += 16
        marks = (skipped - bit) // 16
        if marks and skipped + 16 * (4 + IBMSECTORSIZE + 2) <= len(track) * 8:
            mark = mfmtobin(_mfmword(track, skipped))
            #The CRC covers the sync bytes and the mark as well, which is why they are rebuilt here rather than skipped.
            body = bytes([0xA1] * 3) + _mfmbytes(track, skipped, 1 + (IBMSECTORSIZE + 2 if mark == IBMDATAMARK else 4 + 2))
            yield (mark, body)
        bit = findsyncbit(track, bit + 16)
def ibmsectormap(track, cyl, head=None):
    #Every sector of the capture in one pass, as {number: data}. ibmfindsector rescans the whole track per sector, which costs 0.36s of Python each time on a 16000-byte capture; a window wants nine of them.
    #The head is checked when given: a track written to the wrong side carries the right cylinder, and on an image whose sides match it would otherwise verify.
    out = {}
    wanted = None
    for (mark, body) in ibmsectors(track):
        if mark == IBMIDMARK and len(body) >= 10:
            (idcyl, idhead, sec, size) = body[4:8]
            wanted = sec if ibmcrc.crc(body[:8]) == struct.unpack(">H", body[8:10])[0] and idcyl == cyl and head in (None, idhead) else None
        elif mark == IBMDATAMARK and wanted is not None:
            data = body[4:4 + IBMSECTORSIZE]
            if ibmcrc.crc(body[:4 + IBMSECTORSIZE]) == struct.unpack(">H", body[4 + IBMSECTORSIZE:4 + IBMSECTORSIZE + 2])[0]:
                out[wanted] = data
            wanted = None
    return out
def ibmfindsector(track, sector, cyl):
    #Returns the 512 data bytes of that sector, or None. The ID field names the sector and the data field that follows it carries it.
    wanted = None
    for (mark, body) in ibmsectors(track):
        if mark == IBMIDMARK and len(body) >= 10:
            (idcyl, head, sec, size) = body[4:8]
            if ibmcrc.crc(body[:8]) == struct.unpack(">H", body[8:10])[0] and idcyl == cyl and sec == sector:
                wanted = True
        elif mark == IBMDATAMARK and wanted:
            data = body[4:4 + IBMSECTORSIZE]
            if ibmcrc.crc(body[:4 + IBMSECTORSIZE]) == struct.unpack(">H", body[4 + IBMSECTORSIZE:4 + IBMSECTORSIZE + 2])[0]:
                return data
            wanted = None
    return None
def ibmidoffset(track):
    #Where the first ID address mark sits in the capture, as a bit offset. Captured with IOTDF_INDEXSYNC that
    #is the track's position relative to the index pulse, which is what says a write landed index aligned
    #rather than at whatever rotational phase the command happened to fire at.
    bit = findsyncbit(track, 0)
    while bit is not None:
        skipped = bit
        while skipped + 16 <= len(track) * 8 and mfmtobin(_mfmword(track, skipped)) == 0xA1:
            skipped += 16
        if skipped > bit and skipped + 16 <= len(track) * 8 and mfmtobin(_mfmword(track, skipped)) == IBMIDMARK:
            return bit
        bit = findsyncbit(track, bit + 16)
    return None
def ibmfield(mark, payload):
    #One field of a sector, ID or data by the mark: the sync run raw, then the mark, the payload and the CRC over all of it, encoded from the phase 0xA1 leaves. Returns (mfm, lastbit) like bintomfm.
    body = bytes([0xA1] * 3 + [mark]) + bytes(payload)
    (encoded, previous) = bintomfm(body[3:] + ibmcrc.crc(body).to_bytes(2, "big"), previous=1)
    return (IBMSYNCWORD * 3 + encoded, previous)
def ibmtrack(cyl, head, data):
    #One 720K PC track as RAWTRACKBYTES of MFM: the lead, the index mark, nine sectors of an ID field and a data field each, and 4E to the end. The IBM System 34 layout the same drive reads, with the 765's own gaps.
    out = bytearray()
    previous = 0
    def run(byte, count):
        nonlocal previous
        (mfm, previous) = bintomfm(bytes([byte]) * count, previous=previous)
        out.extend(mfm)
    def field(mark, payload):
        nonlocal previous
        (mfm, previous) = ibmfield(mark, payload)
        out.extend(mfm)
    run(0x4E, IBMLEADBYTES)
    run(0x00, IBMSYNCBYTES)
    out.extend(IBMIAMWORD * 3)
    #The index mark's last data bit is 0, where a sync run's is 1.
    (mfm, previous) = bintomfm(bytes([IBMIAMMARK]), previous=0)
    out.extend(mfm)
    run(0x4E, IBMGAP1)
    for sector in range(IBMSECTORSPERTRACK):
        run(0x00, IBMSYNCBYTES)
        field(IBMIDMARK, bytes([cyl, head, sector + 1, IBMSIZECODE]))
        run(0x4E, IBMGAP2)
        run(0x00, IBMSYNCBYTES)
        field(IBMDATAMARK, data[sector * IBMSECTORSIZE:(sector + 1) * IBMSECTORSIZE])
        run(0x4E, IBMGAP3)
    run(0x4E, (RAWTRACKBYTES - len(out)) // 2)
    return bytes(out)
@contextlib.contextmanager
def rawlimit(amiga, execlib):
    #Trackdisk before V36 checks a raw read's or write's io_Length against the long AT $8000 (cmp.l $8000,d0, meant as #$8000), which a cleared buffer over it makes 0: held with $8000 in it, the limit is the 32K the autodoc gives.
    held = execlib.version < 36 and execlib.AllocAbs(8, 0x8000)
    if held:
        amiga.poke32(0x8000, 0x8000)
    try:
        yield
    finally:
        if held:
            execlib.FreeMem(0x8000, 8)
def rawerror(ioerr, version):
    #252 is IOERR_BADLENGTH, which before V36 a raw transfer gets wherever rawlimit() could not hold $8000 or its length is above $8000.
    return " (IOERR_BADLENGTH: before V36 trackdisk refuses a length above the long at address $8000, which it reads where #$8000 was meant)" if ioerr == 252 and version < 36 else ""
def readbackadvice(lined):
    #What a track that read back wrong points at: with every transfer checked on the line only the disk is left, else the line is as likely.
    if lined:
        return "Every track was checked as it crossed the line, so the disk did not keep what was written: suspect bad media."
    return "The transfer itself was not checked: --verify 3 checks it as well and sends a damaged track again before writing it, so a read-back that still fails is the media's."
class FloppyUtils(object):
    def __init__(self, **kwargs):
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        self.snip = kwargs["snippets"]
    def bootblocksum(self, data):
        cksum = 0
        mask = (1 << 32) - 1
        for i in struct.unpack('>256I', data):
            cksum += i
            if cksum > mask:
                cksum += 1
                cksum &= mask
        cksum = (~cksum) & mask
        return cksum
    def readfloppy(self, floppy):
        #In pieces of five tracks, the most that go in one chunk of the crunched read: the whole disk at once wants 880 KB in one block.
        tracksize = 512 * SECTORSPERTRACK
        size = tracksize * 5
        if self.execlib.version >= 36:
            bufaddr = self.execlib.AllocMem(size, self.execlib.MEMF_PUBLIC)
        else:
            bufaddr = self.execlib.AllocMem(size, self.execlib.MEMF_CHIP|self.execlib.MEMF_PUBLIC)
        diskdump = bytearray()
        try:
            #The CRC below only proves host and Amiga agree about whatever is in the buffer.
            if ioerr := floppy.clear():
                raise IOError(f"CMD_CLEAR before reading the disk failed with io_Error {ioerr}.")
            #A failed read must not leave the drive spinning: nothing else stops it.
            try:
                for track in range(0, 160, 5):
                    print(f'Reading Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                    if ioerr := floppy.read(bufaddr, size, track * tracksize):
                        raise IOError(f"CMD_READ of tracks {track} to {track + 4} failed with io_Error {ioerr}.")
                    diskdump += self.snip.packedreadmem(bufaddr, size)
                print("Done    ", file=sys.stderr)
            finally:
                #A motor that will not stop does not make the bytes already read any less real.
                floppy.motoroff()
            return bytes(diskdump)
        finally:
            self.execlib.FreeMem(bufaddr, size)
    def writefloppy(self, floppy, blockdump, verify=2):
        #Verify 0:None/1:CRCxfer/2:CRCread/3:Both, as FloppyXferUtils.writefloppy takes it.
        #No Inhibit: this path exists to be reachable when dos.library is not, so DOS keeps what it cached and the disk wants re-inserting.
        tracksize = 512*SECTORSPERTRACK
        disksize = tracksize * 80 * 2
        if len(blockdump) != disksize:
            raise ValueError(f"{len(blockdump)} bytes is not a standard DD floppy ADF image ({disksize}).")
        if self.execlib.version >= 36:
            bufaddr = self.execlib.AllocMem(tracksize, self.execlib.MEMF_PUBLIC)
        else:
            bufaddr = self.execlib.AllocMem(tracksize, self.execlib.MEMF_CHIP|self.execlib.MEMF_PUBLIC)
        #The debugger's writemem, not the snippets' own, whose call takes a session off the call proxy for the rest of it.
        sendmem = self.snip.packedwritemem if verify % 2 else self.amiga.writemem
        #Whether every track crossed the line checked: packedwritemem checks its own, and the call proxy's writemem says True for its.
        lined = True
        try:
            for track in range(0, 160):
                trackstart = track*tracksize
                trackend = trackstart+tracksize
                print(f'Writing   Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                if sendmem(bufaddr, blockdump[trackstart:trackend]) is not True and not verify % 2:
                    lined = False
                if ioerr := floppy.tdformat(bufaddr, tracksize, trackstart):
                    raise BufferError(f"TD_FORMAT of track {track} failed with io_Error {ioerr}. Is the floppy write-protected, missing, or bad?")
            if verify & 2:
                for track in range(0, 160):
                    trackstart = track*tracksize
                    trackend = trackstart+tracksize
                    print(f'Verifying Cyl:{track//2:02} Side:{track%2}', end='\r', flush=True, file=sys.stderr)
                    #Without it the readback can come from trackdisk's cache of what was just written.
                    if ioerr := floppy.clear():
                        raise BufferError(f"CMD_CLEAR before verifying track {track} failed with io_Error {ioerr}.")
                    if ioerr := floppy.read(bufaddr, tracksize, trackstart):
                        raise BufferError(f"CMD_READ of track {track} to verify it failed with io_Error {ioerr}.")
                    if self.snip.amigakeysum(bufaddr, tracksize) != self.snip.keysum(blockdump[trackstart:trackend]):
                        raise BufferError(f"Verify CRC mismatch on track {track}. {readbackadvice(lined)}")
            print("Done     ", file=sys.stderr)
        finally:
            #A failed write must not leave the drive spinning: nothing else stops it.
            floppy.motoroff()
            self.execlib.FreeMem(bufaddr, tracksize)
        return
    def writebootblockformat(self, floppy, bootblock):
        #TD_FORMAT lays down fresh MFM for the whole of track 0, which is what lets an unformatted disk take a bootblock at all. Nothing is read from the disk first, so nothing is inherited: the image's own fs flags, root block and checksum are what land.
        if len(bootblock) > 1024:
            raise NotImplementedError("Passed bootblock is above 1024 bytes. Not supported.")
        tracksize = 512 * SECTORSPERTRACK
        bufaddr = self.execlib.AllocMem(tracksize, self.execlib.MEMF_CHIP)
        try:
            #The rest of the track goes down zeroed rather than as whatever the buffer held.
            self.snip.verifiedwritemem(bufaddr, bytes(bootblock) + bytes(tracksize - len(bootblock)))
            floppy.clear()
            if ioerr := floppy.tdformat(bufaddr, tracksize, 0):
                raise BufferError(f"Couldn't format track 0: ioerr {ioerr:#x}. Is the floppy write-protected, missing, or bad?")
            if ioerr := floppy.update():
                raise BufferError(f"Couldn't update after formatting: ioerr {ioerr:#x}.")
        finally:
            #A failed write must not leave the drive spinning: nothing else stops it.
            floppy.motoroff()
            self.execlib.FreeMem(bufaddr, tracksize)
        return
    def writebootblock(self, floppy, bootblock):
        if len(bootblock) > 1024:
            raise NotImplementedError("Passed bootblock is above 1024 bytes. Not supported.")
        bootblock = bytearray(bootblock)
        if len(bootblock) < 1024:
            bootblock += bytes(1024 - len(bootblock))
        bufaddr = self.execlib.AllocMem(1024, self.execlib.MEMF_CHIP)
        try:
            ioerr = floppy.read(bufaddr, 1024, 0)
            if ioerr:
                raise BufferError("bootblock on target can't be read. Is this floppy formatted?")
            bbhdr = self.amiga.readmem(bufaddr, 12)
            if bbhdr[0:3] != b"DOS":
                raise NotImplementedError("Floppy's current bootblock lacks DOS signature. Guessing flags/root block is not supported.")
            bootblock[3] = bbhdr[3]
            bootblock[4:8] = bytes(4)
            bootblock[8:12] = bbhdr[8:12]
            bootblock[4:8] = struct.pack(">I", self.bootblocksum(bootblock))
            self.snip.verifiedwritemem(bufaddr, bootblock)
            if ioerr := floppy.write(bufaddr, 1024, 0):
                raise BufferError("Couldn't write. Is the floppy write-protected?")
            if ioerr := floppy.update():
                raise BufferError("Couldn't update after write. Is the floppy write-protected?")
        finally:
            #A failed write must not leave the drive spinning: nothing else stops it.
            ioerr = floppy.motoroff()
            self.execlib.FreeMem(bufaddr, 1024)
        if ioerr:
            raise Exception("Couldn't stop motor. Why?!")
        return
    def rawbuffer(self, size=RAWTRACKBYTES):
        #On rawops the buffer has to be chip.
        return self.execlib.AllocMem(size, self.execlib.MEMF_CHIP|self.execlib.MEMF_PUBLIC|self.execlib.MEMF_CLEAR)
    def readrawtrack(self, floppy, track, flags, size=RAWTRACKBYTES, bufaddr=None, fxio=None):
        #A track is 11968 (1088*11) + a 696 gap. Pass a larger size, up to TD_RAWREAD's ~32K limit, for multiple revolutions in one DMA transfer.
        #bufaddr lets a caller doing repeated reads own the buffer: AllocMem and FreeMem are a library call each, and one costs about as much as the transfer itself.
        #TD_RAWREAD DMAs the full io_Length only when it runs; a failed one leaves the previous capture, which parsetrackbuffer would confirm against itself.
        #Through the snippet the whole exchange is serial rather than a DoIO and a readmem through the debugger, which is where nearly all of a per-attempt cost goes. The buffer was given to it once at setup, so bufaddr is the caller's business either way.
        if fxio is not None:
            fxio.setflags(flags)
            fxio.settrack(track)
            fxio.setlength(size)
            if (ioerr := fxio.rawread()):
                raise IOError(f"TD_RAWREAD of track {track} failed with io_Error {ioerr}{rawerror(ioerr, self.execlib.version)}.")
            return fxio.recvbuffer()
        owned = bufaddr is None
        if owned:
            bufaddr = self.rawbuffer(size)
        try:
            if (ioerr := floppy.rawread(bufaddr, size, track, flags)):
                raise IOError(f"TD_RAWREAD of track {track} failed with io_Error {ioerr}{rawerror(ioerr, self.execlib.version)}.")
            return self.snip.verifiedreadmem(bufaddr, size)
        finally:
            if owned:
                self.execlib.FreeMem(bufaddr, size)
    def writerawtrack(self, floppy, trackdata, track, flags):
        size = len(trackdata)
        bufaddr = self.execlib.AllocMem(size, self.execlib.MEMF_CHIP|self.execlib.MEMF_PUBLIC|self.execlib.MEMF_CLEAR)
        self.snip.verifiedwritemem(bufaddr, trackdata)
        ioerr = floppy.rawwrite(bufaddr, size, track, flags)
        print(f"rawwrite ioerr: {ioerr}", file=sys.stderr)
        self.execlib.FreeMem(bufaddr, size)
        return
    def recovertrack(self, floppy, track, maxattempts=20, debug=False, rawsize=None, bufaddr=None, fxio=None):
        #Repeated readrawtrack() calls land at different rotational phases, so merging across attempts can complete a track no single read gets clean. Stops early once every sector is CONFIRMED; otherwise returns whatever was assembled after maxattempts, for the caller to inspect via validateheader()/validatedata().
        #`rawsize`, if given, requests a larger, multi-revolution capture -- see parsetrackbuffer's docstring.
        #Returns (results, good, attemptsused, anomalies). Only `good` is confirmed by two matching reads; `results` also holds single-read candidates and bad-checksum fallbacks. anomalies is always populated regardless of `debug`, which only adds the routine per-candidate trace.
        results = {}
        good = set()
        pending = {}
        anomalies = []
        size = RAWTRACKBYTES if rawsize is None else rawsize
        owned = bufaddr is None
        if owned:
            bufaddr = self.rawbuffer(size)
        try:
            for attempt in range(1, maxattempts+1):
                if debug:
                    print(f"track {track}, attempt {attempt}:", file=sys.stderr)
                try:
                    #Without word sync, which leaves the sector behind the gap a single sync word wherever the gap is not whole words: a sector is found by the pair.
                    buffer = self.readrawtrack(floppy, track, 0, size=size, bufaddr=bufaddr, fxio=fxio)
                except IOError as error:
                    #The attempt is spent either way, so a drive that answers nothing still terminates.
                    anomalies.append(f"attempt {attempt}: {error}")
                    if debug:
                        print(f"  {error}", file=sys.stderr)
                    continue
                #Less its last word: Paula does not always store a read's last word (Hardware Reference Manual, DSKLEN: "the last word in a disk-read DMA operation may not come in").
                results, good, pending, anomalies = parsetrackbuffer(buffer[:-2], track, results, good, pending, anomalies, debug=debug)
                if len(good) >= SECTORSPERTRACK:
                    return results, good, attempt, anomalies
            return results, good, maxattempts, anomalies
        finally:
            if owned:
                self.execlib.FreeMem(bufaddr, size)
