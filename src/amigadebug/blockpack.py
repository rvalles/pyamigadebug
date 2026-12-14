#Mirrors asm/snippet/blockpack.S and blockunpack.S. A chunk of 512-byte units crosses the line as the chunk's CRC, a class byte a unit padded with zeros to a longword, then each unit's payload padded with zeros to a longword.
import re, struct
UNIT = 512
#raw: the unit's bytes; fill: the longword it repeats; same: nothing, the unit before it again; rle: ByteRun1 to the unit's end.
(RAW, FILL, SAME, RLE) = range(4)
#A run of 3 or more, the shortest that ByteRun1 makes shorter.
RUNS = re.compile(rb"(.)\1{2,}", re.S)
def pad(n):
    return (n + 3) & ~3
def packedsize(size):
    #The longest stream size bytes of units can make, every unit raw.
    return 4 + pad(size // UNIT) + size
def byterun1(unit):
    #Runs of 3 to 128 as (1 - length, byte) and the bytes between as (count - 1, bytes) in pieces of up to 128, as blockpack.S makes them.
    out = bytearray()
    def literals(data):
        for at in range(0, len(data), 128):
            piece = data[at:at + 128]
            out.append(len(piece) - 1)
            out.extend(piece)
    start = 0
    for match in RUNS.finditer(unit):
        (first, end, byte) = (match.start(), match.end(), match.group(1))
        literals(unit[start:first])
        while end - first >= 3:
            length = min(end - first, 128)
            out.append((1 - length) & 0xFF)
            out.extend(byte)
            first += length
        #One or two left of a run past 128 go with the bytes after it.
        start = first
    literals(unit[start:])
    return bytes(out)
def pack(data, crc, rle=True):
    #As blockpack.S packs data, a whole number of units, behind the CRC given; None where the stream would be no shorter than the data, as blockpack.S answers 0.
    units = len(data) // UNIT
    (classes, payloads) = (bytearray(pad(units)), bytearray())
    for k in range(units):
        unit = data[k * UNIT:(k + 1) * UNIT]
        if k and unit == data[(k - 1) * UNIT:k * UNIT]:
            classes[k] = SAME
        elif unit == unit[:4] * (UNIT // 4):
            classes[k] = FILL
            payloads += unit[:4]
        elif rle and len(run := byterun1(unit)) <= UNIT - 4:
            classes[k] = RLE
            payloads += run + bytes(-len(run) & 3)
        else:
            payloads += unit
    stream = struct.pack(">I", crc) + bytes(classes) + bytes(payloads)
    return stream if len(stream) < len(data) else None
def unpack(stream, units):
    #(the CRC the stream carries, its units' bytes); ValueError for anything blockpack.S cannot have made.
    at = 4 + pad(units)
    if len(stream) < at:
        raise ValueError(f"{len(stream)} bytes, short of the {at} of a CRC and {units} classes")
    out = bytearray()
    for k in range(units):
        kind = stream[4 + k]
        if kind == RAW:
            unit = stream[at:at + UNIT]
            at += UNIT
        elif kind == FILL:
            unit = stream[at:at + 4] * (UNIT // 4)
            at += 4
        elif kind == SAME and k:
            unit = out[-UNIT:]
        elif kind == RLE:
            (unit, at) = unrun(stream, at)
            at = pad(at)
        else:
            raise ValueError(f"unit {k} has class {kind}")
        if len(unit) != UNIT or at > len(stream):
            raise ValueError(f"unit {k} is not {UNIT} bytes, or runs past the stream's end")
        out += unit
    if at != len(stream) or any(stream[4 + units:4 + pad(units)]):
        raise ValueError(f"{len(stream) - at} bytes past its last unit, or a class past its count")
    return (struct.unpack_from(">I", stream)[0], bytes(out))
def unrun(stream, at):
    #One unit of ByteRun1 from at: (its bytes, where it ends); short when the stream ends first, too long when a count runs past the unit.
    out = bytearray()
    while len(out) < UNIT and at < len(stream):
        count = stream[at]
        if count < 128:
            out += stream[at + 1:at + 2 + count]
            at += 2 + count
        elif count > 128:
            out += stream[at + 1:at + 2] * (257 - count)
            at += 2
        else:
            at += 1
    return (bytes(out), at)
