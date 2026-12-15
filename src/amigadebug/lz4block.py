#LZ4's block format, the bare block with no frame around it: unpack() for what asm/snippet/lz4pack.S makes on the Amiga.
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
