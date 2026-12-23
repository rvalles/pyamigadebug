#Mirrors asm/snippet/blockpack.S and blockunpack.S. A chunk of 512-byte units crosses the line as the chunk's CRC, a class byte a unit padded with zeros to a longword, then each unit's payload padded with zeros to a longword.
import re, struct
from . import lz4block
UNIT = 512
#raw: the unit's bytes; fill: the longword it repeats; same: nothing, the unit before it again; rle: ByteRun1 to the unit's end.
#lz4: the units from this one to the chunk's end as one LZ4 block, unpadded and the stream's last bytes, which only blockpack.S makes; the classes after it stand for nothing.
(RAW, FILL, SAME, RLE, LZ4) = range(5)
#A run of 3 or more, the shortest that ByteRun1 makes shorter.
RUNS = re.compile(rb"(.)\1{2,}", re.S)
#Four or more alike, the shortest run the escape form makes shorter.
LONGRUNS = re.compile(rb"(.)\1{3,}", re.S)
class Chooser(object):
    #Which of several ways to move a chunk takes the least time, by what each has cost so far: its work (the Amiga's call and any packing here, in seconds a byte of the chunk), the share of the chunk it left to cross the line, and the pace its own bytes crossed at.
    #Running means, an eighth of each new measure. A way never worked goes first; after that the cheapest, and every AGAINth chunk the next cheapest, so that a first measure taken on odd data does not stand for good.
    #lean is for a choice made before the chunk is seen, as a read's is: it names the way to start from and to stay on until another is seen to be cheaper. A chunk sent unpacked that would have packed loses far more than one packed in vain, and a short read has no chunks to spend on trying ways out.
    #So with a lean no way is tried just for being new: each way never worked is weighed in turn, as costing its bytes on the line and nothing else, and the first that would win gets a chunk. The next cheapest gets its AGAINth chunk only where it is within NEAR of the cheapest.
    #None is weighed before some pace is known, or its bytes on the line would cost nothing: a first stream too short to time is the lean way winning by far.
    #prior: seconds of work a byte to weigh a way at until it has worked, in place of none. A CPU slower than the line makes every packing way look worth a chunk it then loses.
    (AGAIN, NEAR) = (32, 1.25)
    def __init__(self, ways, lean=None, prior=None):
        (self.ways, self.lean, self.prior, self.work, self.share, self.scale, self.pace, self.count) = (tuple(ways), lean, prior or {}, {}, {}, {}, {}, 0)
        return
    def _cost(self, way, crossing=None, size=None, extra=None):
        #A way that has not crossed yet is taken to cross as fast as the fastest has, and one never worked to take its prior's work, or none.
        pace = self.pace[way] if way in self.pace else min(self.pace.values(), default=0.0)
        return self.work.get(way, self.prior.get(way, 0.0)) + (crossing[way] / size if crossing else self.share[way]) * pace + ((extra or {}).get(way, 0.0) / size if size else 0.0)
    def pick(self, crossing=None, size=None, extra=None):
        #crossing: where the caller knows them, the bytes each way would leave of this chunk of size bytes, in place of the shares measured so far. extra: seconds a way would take this chunk besides.
        fresh = [way for way in self.ways if way not in self.work]
        if fresh and (self.lean is None or self.lean in fresh):
            return self.lean or fresh[0]
        self.count += 1
        costs = {way: self._cost(way, crossing, size, extra) for way in self.ways if self.pace or way not in fresh}
        best = min(costs[way] for way in costs if way not in fresh)
        new = next((way for way in fresh if way in costs and costs[way] < best), None)
        #The lean way first among equals.
        ranked = sorted((way for way in costs if way not in fresh or way == new), key=lambda way: (costs[way], way != self.lean))
        again = len(ranked) > 1 and not self.count % self.AGAIN and (self.lean is None or costs[ranked[1]] <= self.NEAR * costs[ranked[0]])
        return ranked[1] if again else ranked[0]
    def drop(self, way):
        #For a way the Amiga turns out to have no memory for. The last is kept, as there is always one to pick.
        if len(self.ways) > 1:
            self.ways = tuple(each for each in self.ways if each != way)
        if self.lean == way:
            self.lean = self.ways[0]
        return
    def near(self, way, slack=1.1):
        #Whether a way, by the means so far, costs within slack of the cheapest; True while any is unmeasured.
        if any(each not in self.work or each not in self.share for each in self.ways):
            return True
        costs = {each: self._cost(each) for each in self.ways}
        return costs[way] <= slack * min(costs.values())
    def crossed(self, way, size, seconds):
        #size bytes took seconds on the line this way; a short transfer is mostly its framing and says little.
        if size >= 1024:
            self.pace[way] = self._mean(self.pace.get(way), seconds / size)
        return
    def worked(self, way, size, seconds):
        self.work[way] = self._mean(self.work.get(way), seconds / size)
        return
    def lagged(self, way, size, crossing, seconds):
        #As worked(), for a way that is one transfer and no call, whose crossing bytes are taken to cross as fast as the fastest way's: what it took beyond that is its work, a sender slower than the line.
        self.worked(way, size, max(0.0, seconds - crossing * min(self.pace.values(), default=0.0)))
        return
    def left(self, way, size, crossing):
        self.share[way] = self._mean(self.share.get(way), crossing / size)
        return
    def gauged(self, way, size, crossing, probe):
        #As left(), for a way whose crossing is only known where it moved the chunk: None elsewhere, and guessed then from probe, some measure of the chunk that the way's own crossings have kept a proportion to, and are taken to equal until one has been seen.
        if crossing is not None:
            self.scale[way] = self._mean(self.scale.get(way), crossing / probe)
        self.left(way, size, min(size, self.scale.get(way, 1.0) * probe) if crossing is None else crossing)
        return
    @staticmethod
    def _mean(old, new):
        return new if old is None else old + (new - old) / 8
class Unescaper(object):
    #The escape form memsend.S and callproxy.S send memory in: a byte as itself, all but the escape; the escape, a count n of 1 to 255 and a byte for that byte n + 3 times; the escape and 0 for the escape itself.
    #Fed the stream a piece at a time as it arrives, it takes of each piece only what size bytes of memory need and answers how much that was: what lies behind is not the stream's. left is 0 once out holds them all.
    #MOST is the most memory one byte of the stream can stand for, so left // MOST more bytes are sure to come.
    MOST = 258
    def __init__(self, size, escape):
        (self.size, self.escape, self.left, self.out, self.state, self.count) = (size, escape, size, bytearray(), 0, 0)
        return
    def feed(self, got):
        at = 0
        while at < len(got) and (len(self.out) < self.size or self.state):
            if self.state == 0:
                most = at + self.size - len(self.out)
                found = got.find(self.escape, at, most)
                end = found if found >= 0 else min(len(got), most)
                self.out += got[at:end]
                (at, self.state) = (end + (found >= 0), int(found >= 0))
            elif self.state == 1:
                (self.count, at) = (got[at], at + 1)
                if self.count:
                    self.state = 2
                else:
                    self.out.append(self.escape)
                    self.state = 0
            else:
                self.out += got[at:at + 1] * (self.count + 3)
                (at, self.state) = (at + 1, 0)
        if len(self.out) > self.size:
            raise ValueError("an escape stream that runs past the memory asked for")
        #A code begun at the memory's very end still has bytes to come.
        self.left = self.size - len(self.out) or self.state
        return at
def escaped(data, escape):
    #How long data is in the escape form: every escape that no run takes with it costs a byte more, and four or more alike go as three bytes for each 258 of them, what is left under four as it lies.
    length = len(data) + data.count(escape)
    for run in LONGRUNS.finditer(data):
        n = run.end() - run.start()
        (whole, rest) = divmod(n, 258)
        length += 3 * whole + (rest if rest < 4 else 3) - n
        if run.group(1)[0] == escape:
            length -= n - (rest if rest < 4 else 0)
    return length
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
        elif kind == LZ4:
            if any(stream[5 + k:4 + pad(units)]):
                raise ValueError(f"a class past unit {k}, whose LZ4 block runs to the chunk's end")
            #ValueError is lz4block's own for a block that is not these units'.
            out += lz4block.unpack(stream[at:], (units - k) * UNIT)
            return (struct.unpack_from(">I", stream)[0], bytes(out))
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
