#LZ4's block format, the bare block with no frame around it: unpack() for what asm/snippet/lz4pack.S makes on the Amiga, pack() for what lz4unpack.o's decoder takes there.
#A block is sequences: a token (its high 4 bits the count of literals, its low 4 the match's length less 4; 15 in either goes on in bytes, each added, the last one below 255), the literals, the match's offset back as 2 bytes low first, the match length's own bytes. The last sequence ends after its literals.
#A match starts 12 bytes or more before the data's end and ends 5 or more before it, which the format asks of a packer and decoders count on.
def unpack(block, size):
    #The size bytes a block holds; ValueError when it is no LZ4 block of exactly them.
    (out, at, end) = (bytearray(), 0, len(block))
    try:
        while True:
            token = block[at]
            at += 1
            count = token >> 4
            if count == 15:
                while True:
                    more = block[at]
                    at += 1
                    count += more
                    if more != 255:
                        break
            if at + count > end:
                raise ValueError(f"{count} literals where the block has {end - at} bytes left")
            out += block[at:at + count]
            at += count
            if at == end:
                break
            offset = block[at] | block[at + 1] << 8
            at += 2
            length = (token & 15) + 4
            if length == 19:
                while True:
                    more = block[at]
                    at += 1
                    length += more
                    if more != 255:
                        break
            start = len(out) - offset
            if not offset or start < 0 or len(out) + length > size:
                raise ValueError(f"a match of {length} bytes from {offset} back after {len(out)} bytes of {size}")
            if offset >= length:
                out += out[start:start + length]
            else:
                #The match runs into its own bytes: the offset's bytes over and over.
                out += (out[start:] * (length // offset + 1))[:length]
    except IndexError:
        raise ValueError("the block ends inside a sequence") from None
    if len(out) != size:
        raise ValueError(f"the block holds {len(out)} bytes, not {size}")
    return bytes(out)
def _alike(data, a, b, limit):
    #How many bytes at a and at b are the same, up to limit, the first 4 known to be: by slices that double, then halving the one that differed.
    (lo, step) = (4, 4)
    while lo < limit:
        hi = min(lo + step, limit)
        if data[a + lo:a + hi] == data[b + lo:b + hi]:
            (lo, step) = (hi, step * 2)
            continue
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if data[a + lo:a + mid] == data[b + lo:b + mid]:
                lo = mid
            else:
                hi = mid
        return lo
    return limit
def _more(out, value):
    while value >= 255:
        out.append(255)
        value -= 255
    out.append(value)
def _sequence(out, literals, offset, length):
    (count, extra) = (len(literals), length - 4)
    out.append(min(count, 15) << 4 | (min(extra, 15) if offset else 0))
    if count >= 15:
        _more(out, count - 15)
    out += literals
    if offset:
        out += offset.to_bytes(2, "little")
        if extra >= 15:
            _more(out, extra - 15)
def pack(data, depth=16):
    #data as one block: at each place the longest of the last depth places that began with the same 4 bytes, taken as it is found.
    (size, out, head, chain) = (len(data), bytearray(), {}, {})
    (written, at, last) = (0, 0, len(data) - 12)
    while at <= last:
        key = data[at:at + 4]
        (best, offset, limit, earlier, tries) = (0, 0, size - 5 - at, head.get(key), depth)
        while earlier is not None and tries and at - earlier <= 65535:
            if best < limit and data[earlier + best] == data[at + best]:
                length = _alike(data, earlier, at, limit)
                if length > best:
                    (best, offset) = (length, at - earlier)
            (earlier, tries) = (chain.get(earlier), tries - 1)
        (chain[at], head[key]) = (head.get(key), at)
        if best < 4:
            at += 1
            continue
        _sequence(out, data[written:at], offset, best)
        for inside in range(at + 1, min(at + best, last + 1)):
            key = data[inside:inside + 4]
            (chain[inside], head[key]) = (head.get(key), inside)
        at += best
        written = at
    _sequence(out, data[written:], 0, 0)
    return bytes(out)
