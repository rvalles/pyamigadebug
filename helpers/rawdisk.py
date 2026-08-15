import sys
import struct
sys.path.append('./')
from Crc import Crc
SYNC_BITS = 32
SYNC_PATTERN = 0x44894489
SECTOR_STRIDE_BITS = 8704 #sync-to-sync stride, 1088 bytes
SECTOR_RAW_BYTES = 1080 #payload following the sync mark, up to the next sector's preamble
SECTORS_PER_TRACK = 11
SECTOR_SIGNATURE = 0xFF
WRAP_DRIFT_SEARCH_BITS = 32 #see decode_wrapped_sector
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
        datalong = (evenlong&mask)|((oddlong&mask)<<1);
        data += struct.pack(">I", datalong)
    return bytes(data)
def _mfmchecksum(chunks):
    csum = 0
    for chunk in chunks:
        for i in range(0, len(chunk), 4):
            csum ^= struct.unpack(">I", chunk[i:i+4])[0]
    return csum & 0x55555555
def find_sync_bit(buffer, start_bit=0):
    #Bit-level search: raw captures aren't byte-aligned, and bit-phase can shift again after crossing the inter-sector gap.
    totalbits = len(buffer)*8
    if start_bit < 0 or start_bit + SYNC_BITS > totalbits:
        return None
    bufint = int.from_bytes(buffer, "big")
    for bit in range(start_bit, totalbits-SYNC_BITS+1):
        shift = totalbits-bit-SYNC_BITS
        if (bufint>>shift)&0xFFFFFFFF == SYNC_PATTERN:
            return bit
    return None
def _decode_sector_fields(raw):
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
        "sectors_remaining": info[3],
        "label": label,
        "header_checksum": struct.unpack(">I", headerchecksum)[0],
        "data_checksum": struct.unpack(">I", datachecksum)[0],
        "data": data,
    }
def decode_sector_at_sync(buffer, sync_bit_offset):
    #Decodes every field at this sync mark; returns None only on truncation, never on checksum mismatch -- validate_header()/validate_data() judge the result separately.
    totalbits = len(buffer)*8
    datastart = sync_bit_offset+SYNC_BITS
    nbits = SECTOR_RAW_BYTES*8
    if datastart+nbits > totalbits:
        return None
    bufint = int.from_bytes(buffer, "big")
    shift = totalbits-datastart-nbits
    raw = ((bufint>>shift)&((1<<nbits)-1)).to_bytes(SECTOR_RAW_BYTES, "big")
    return _decode_sector_fields(raw)
def _drift_search_order(max_drift_bits):
    #0, +1, -1, +2, -2, ... -- try no drift first, then expand outward since smaller drift is more physically plausible.
    yield 0
    for d in range(1, max_drift_bits+1):
        yield d
        yield -d
def decode_wrapped_sector(buffer, sync_bit_offset, wrap_bits, max_drift_bits=WRAP_DRIFT_SEARCH_BITS):
    #A raw read runs slightly past one revolution, so whichever sector was mid-transmission when capture started gets its head re-captured at the buffer's tail (real sync, not enough bits left for the full payload) while its tail was already captured as the leading fragment (bits before the first sync); the two overlap, so stitching them reconstructs the sector.
    #The two fragments are ~1 revolution apart in time and real rotation isn't perfectly bit-periodic (motor jitter), so a fixed splice point can be off by a few bits -- search a small window of splice offsets and accept the first one that validates (resolving a decode-time ambiguity, not a data-quality judgment, so this doesn't conflict with decode_sector_at_sync's no-accept/reject contract); falls back to the undrifted, unvalidated guess if nothing in the window validates.
    totalbits = len(buffer)*8
    datastart = sync_bit_offset+SYNC_BITS
    nbits = SECTOR_RAW_BYTES*8
    trailing_len = totalbits-datastart
    if trailing_len <= 0 or trailing_len >= nbits:
        return None #not actually truncated, or the sync mark itself doesn't fit
    need_more = nbits-trailing_len
    bufint = int.from_bytes(buffer, "big")
    trailing_val = bufint & ((1<<trailing_len)-1)
    fallback_raw = None
    for drift in _drift_search_order(max_drift_bits):
        start = wrap_bits-need_more-drift
        end = wrap_bits-drift
        if start < 0 or end > wrap_bits:
            continue
        leading_val = (bufint>>(totalbits-end)) & ((1<<need_more)-1)
        raw = ((trailing_val<<need_more)|leading_val).to_bytes(SECTOR_RAW_BYTES, "big")
        if fallback_raw is None:
            fallback_raw = raw #first candidate tried (drift=0 if it fits at all)
        headerchunks = [raw[0x00:0x04], raw[0x04:0x08], raw[0x08:0x18], raw[0x18:0x28], raw[0x28:0x2c], raw[0x2c:0x30]]
        datachunks = [raw[0x30:0x34], raw[0x34:0x38], raw[0x38:0x238], raw[0x238:0x438]]
        if _mfmchecksum(headerchunks) == 0 and _mfmchecksum(datachunks) == 0:
            return _decode_sector_fields(raw)
    if fallback_raw is None:
        return None #leading fragment too short to complete the stitch at any drift
    return _decode_sector_fields(fallback_raw)
def validate_header(sector):
    #Recomputes the header checksum from sector['raw']; doesn't look at sector['data'].
    raw = sector["raw"]
    chunks = [raw[0x00:0x04], raw[0x04:0x08], raw[0x08:0x18], raw[0x18:0x28], raw[0x28:0x2c], raw[0x2c:0x30]]
    return _mfmchecksum(chunks) == 0
def validate_data(sector):
    #Recomputes the data checksum from sector['raw'].
    raw = sector["raw"]
    chunks = [raw[0x30:0x34], raw[0x34:0x38], raw[0x38:0x238], raw[0x238:0x438]]
    return _mfmchecksum(chunks) == 0
def _sector_looks_plausible(sector, track):
    #Sanity checks independent of checksum validity: an unsettled seek can capture data that genuinely belongs to an adjacent track and still passes its own checksums -- this catches that before it's ever trusted.
    return (sector["signature"] == SECTOR_SIGNATURE
            and sector["track"] == track
            and 0 <= sector["sector"] < SECTORS_PER_TRACK)
def classify_sector(sector, track):
    #Returns human-readable issues found with this candidate (empty if trustworthy); checks are independent and non-exclusive, e.g. a checksum-passing sector can still have the wrong track (confirmed on real hardware, not hypothetical).
    issues = []
    hdrok = validate_header(sector)
    if not hdrok:
        issues.append("bad header checksum")
    suffix = " despite good header checksum" if hdrok else ""
    if sector["signature"] != SECTOR_SIGNATURE:
        issues.append(f"bad signature ({sector['signature']:#04x}, expected {SECTOR_SIGNATURE:#04x}){suffix}")
    if sector["track"] != track:
        issues.append(f"wrong track (decoded {sector['track']}, expected {track}){suffix}")
    if not (0 <= sector["sector"] < SECTORS_PER_TRACK):
        issues.append(f"sector number out of range ({sector['sector']}){suffix}")
    if not validate_data(sector):
        issues.append("bad data checksum")
    if any(sector["label"]) and hdrok:
        issues.append(f"non-zero label ({sector['label'].hex()}) despite good header checksum -- unusual but not necessarily wrong")
    return issues
def _merge_one_sector(results, good, pending, anomalies, sector, track, debug=False):
    #Folds one freshly-decoded candidate into the running state. An implausible or header-invalid candidate is never trusted (its own sector-number key could be garbage); a slot already in `good` is never revisited.
    #The XOR checksum is weak enough that a marginal read can pass validate_data() with genuinely wrong content (confirmed on real hardware: the same sector, reread, can produce different checksum-passing-but-different data each time), so a slot is only promoted to `good` once the SAME bytes have been seen on two separate passing reads; until then the latest candidate sits in `pending` for comparison next time, and two passing reads that disagree is logged as a real case, not silently overwritten.
    #A header-plausible but data-invalid read is kept as a last-resort fallback (metadata, or something to show if max_attempts runs out) but never counted as good and never overwrites an already-good slot.
    #`anomalies` collects one string per noteworthy event (rejections, disagreements, bad-checksum fallbacks) always, regardless of `debug`; `debug` only adds the routine per-candidate trace.
    secnum = sector["sector"]
    issues = classify_sector(sector, track)
    implausible = not _sector_looks_plausible(sector, track)
    badheader = "bad header checksum" in issues
    if implausible or badheader:
        msg = f"sector {secnum}: REJECTED ({'; '.join(issues) or 'implausible'})"
        anomalies.append(msg)
        if debug:
            print(f"  {msg}")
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
                    print(f"  sector {secnum}: CONFIRMED (2 matching reads)")
            else:
                msg = f"sector {secnum}: checksum ok but DISAGREES with a previous checksum-ok read -- marginal sector"
                anomalies.append(msg)
                if debug:
                    print(f"  {msg}, holding for another match")
                pending[secnum] = data
                results[secnum] = sector
        else:
            pending[secnum] = data
            results[secnum] = sector
            if debug:
                print(f"  sector {secnum}: checksum ok, first candidate, awaiting confirmation")
    else:
        if secnum not in results:
            results[secnum] = sector
        msg = f"sector {secnum}: {'; '.join(issues)} (kept as fallback metadata only)"
        anomalies.append(msg)
        if debug:
            print(f"  {msg}")
def parse_track_buffer(buffer, track, results=None, good=None, pending=None, anomalies=None, debug=False):
    #Walks one raw-read buffer using the SG (sectors remaining) countdown from each header, per RKRM: after a validated header, the next SG-1 sectors are gap-free and found by fixed stride alone; falls back to find_sync_bit() only at the real inter-sector gap. The one sector straddling the buffer's wrap point is completed via decode_wrapped_sector() using the leading fragment discarded by the first find_sync_bit() call.
    #`track` is checked against each decode via _sector_looks_plausible() before it's trusted to drive/continue the walk (an unsettled seek can capture an adjacent track's data, checksums and all).
    #Accepts the running confirmation state (same shapes recover_track() threads across reads) and feeds every decoded sector through _merge_one_sector() as found, so a buffer spanning multiple revolutions (an "overdumped" track, read with a larger io_Length) benefits from the same two-matching-reads policy using independent samples within one capture, not just across separate readrawtrack() calls. Fresh empty state is used if none is supplied. Returns (results, good, pending, anomalies).
    if results is None: results = {}
    if good is None: good = set()
    if pending is None: pending = {}
    if anomalies is None: anomalies = []
    wrap_bits = find_sync_bit(buffer, 0)
    bit = wrap_bits
    while bit is not None:
        if len(good) >= SECTORS_PER_TRACK:
            break #already fully confirmed, no need to keep walking a bigger buffer
        sector = decode_sector_at_sync(buffer, bit) or decode_wrapped_sector(buffer, bit, wrap_bits)
        if sector is None or not _sector_looks_plausible(sector, track):
            break
        _merge_one_sector(results, good, pending, anomalies, sector, track, debug=debug)
        if not validate_header(sector):
            break
        sg = sector["sectors_remaining"]
        expected_sg = sg-1
        for _ in range(sg-1):
            bit += SECTOR_STRIDE_BITS
            sector = decode_sector_at_sync(buffer, bit) or decode_wrapped_sector(buffer, bit, wrap_bits)
            #SG only resets to a fresh count right after the real gap, and decrements by exactly 1 per sector within a run -- a mismatch here means the stride walk has drifted off real sector boundaries, so it's treated the same as an implausible/failed decode.
            if sector is None or not _sector_looks_plausible(sector, track) or sector["sectors_remaining"] != expected_sg:
                break
            _merge_one_sector(results, good, pending, anomalies, sector, track, debug=debug)
            expected_sg -= 1
        bit = find_sync_bit(buffer, bit+SECTOR_STRIDE_BITS)
    return results, good, pending, anomalies
def recover_track(floppyutil, floppy, track, max_attempts=20, debug=False, raw_size=None):
    #Repeated readrawtrack() calls land at different rotational phases, so merging across attempts can complete a track no single read gets clean. Stops early once every sector is CONFIRMED; otherwise returns whatever was assembled after max_attempts, for the caller to inspect via validate_header()/validate_data().
    #`raw_size`, if given, is passed to floppyutil.readrawtrack() (which must accept a `size` kwarg) to request a larger, multi-revolution capture -- see parse_track_buffer's docstring.
    #Returns (results, attempts_used, anomalies); anomalies is always populated regardless of `debug`, which only adds the routine per-candidate trace.
    results = {}
    good = set()
    pending = {}
    anomalies = []
    for attempt in range(1, max_attempts+1):
        if debug:
            print(f"track {track}, attempt {attempt}:")
        if raw_size is None:
            buffer = floppyutil.readrawtrack(floppy, track, floppy.IOTDB_WORDSYNC)
        else:
            buffer = floppyutil.readrawtrack(floppy, track, floppy.IOTDB_WORDSYNC, size=raw_size)
        results, good, pending, anomalies = parse_track_buffer(buffer, track, results, good, pending, anomalies, debug=debug)
        if len(good) >= SECTORS_PER_TRACK:
            return results, attempt, anomalies
    return results, max_attempts, anomalies
def main():
    with open("trackdumpX.raw", "rb") as fh:
        trackdata = fh.read()
    results, good, pending, anomalies = parse_track_buffer(trackdata, 0) #FIXME: assumes trackdumpX.raw is track 0
    for secnum in sorted(results):
        sector = results[secnum]
        hdrok = validate_header(sector)
        dataok = validate_data(sector)
        print(f'sector {secnum}: track={sector["track"]} sg={sector["sectors_remaining"]} header={"ok" if hdrok else "BAD"} data={"ok" if dataok else "BAD"}')
if __name__ == "__main__":
    main()
