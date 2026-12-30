import datetime
import time
class BattClock(object):
    #The battery-backed clock at $DC0000, driven by peeks and pokes on any kickstart: register n is the low nibble of the byte at $DC0003+4n.
    BASE = 0xdc0000
    CUSTOM = 0xdff000
    MSM6242 = "MSM6242"
    RP5C01 = "RP5C01"
    #Both keep seconds, minutes and hours at 0, 2 and 4, units first; the day, month and year follow from here.
    DATE = {MSM6242: 6, RP5C01: 7}
    WEEKDAY = {MSM6242: 12, RP5C01: 6}
    #(register, nibble) writes in 2.x's battclock.resource's order: a reset into counting 24 hours, then the stop and the start around every write of the time, the start's first poke resetting the divider so that the second written starts as it lands.
    INIT = {MSM6242: ((13, 0), (14, 0), (15, 1), (15, 5), (15, 4)), RP5C01: ((14, 0), (13, 1), (10, 1), (15, 3), (15, 0), (13, 8))}
    STOP = {MSM6242: ((15, 5), (13, 0), (14, 0)), RP5C01: ((14, 0), (13, 1), (10, 1))}
    START = {MSM6242: ((15, 4),), RP5C01: ((15, 3), (15, 0), (13, 8))}
    #The year goes in mod 100 and comes out +1900, +100 below 1978.
    YEARS = range(1978, 2078)
    READS = 5
    #A start that went this many seconds late is written again, up to this many times in all.
    LATE = 0.01
    LANDINGS = 3
    def __init__(self, amiga):
        self.amiga = amiga
        self.chip = None
        self.mirror = False
        return
    def regs(self):
        #All sixteen in one read: reading an even byte with them is harmless, only a write there would latch the floating half of the bus.
        return [byte & 15 for byte in self.amiga.readmem(self.BASE, 64)[3::4]]
    def _get(self, reg):
        return self.amiga.peek8(self.BASE + 3 + 4 * reg) & 15
    def _put(self, *writes):
        for (reg, nibble) in writes:
            self.amiga.poke8(self.BASE + 3 + 4 * reg, nibble)
        return
    def find(self):
        #The chip keeping time here, or None: mirror tells the custom chips mirrored here from nothing at all or a chip in no known state, which read alike without a write.
        self.mirror = self._mirrored()
        self.chip = None if self.mirror else self._known()
        return self.chip
    def _mirrored(self):
        #The custom chips mirrored here would pass for a clock. DMACONR, ADKCONR and INTENAR read alike here and at $DFF000 only then; 2.x's INTENA patterns are not for the host, as INTENA written through ROM-Wack landed wrong on real hardware.
        return all(self.amiga.peek16(self.BASE + reg) == self.amiga.peek16(self.CUSTOM + reg) for reg in (0x02, 0x10, 0x1c))
    def _known(self):
        regs = self.regs()
        if regs[15] == 4:
            return self.MSM6242
        #Timer running and alarm off; its 24 hours are in bank 1, which 2.x's battclock.resource leaves selected.
        if regs[13] & 14 != 8:
            return None
        self._put((13, 9))
        hours24 = self._get(10) & 1
        self._put((13, 8))
        return self.RP5C01 if hours24 else None
    def setup(self):
        #Only for a write of the time, as it resets the chip. Register 15's bit 0 reads back on an MSM6242, its reset bit, and reads 0 on an RP5C01, whose register 15 is write-only; the whole nibble cannot tell, a real MSM6242 keeping its 24 hours bit and reading back 5, nor can the MSM6242's interrupt flag, which sets itself every 1/64 s.
        self._put((14, 0), (15, 1))
        chip = self.MSM6242 if self._get(15) & 1 else self.RP5C01
        self._put(*self.INIT[chip])
        self.chip = self._known()
        return self.chip
    def read(self):
        #(year, month, day, hour, minute, second) as the chip holds them. A read a carry crosses gives wrong digits, and over ser2net one takes 1.2 s, so two whole reads never agree: a read counts once its minutes and up match the read before, which brackets its seconds as reads go up from them.
        last = None
        for _ in range(self.READS):
            regs = self.regs()[:13]
            if last and regs[2:] == last[2:]:
                break
            last = regs
        else:
            raise RuntimeError(f"The {self.chip} never read the same minute twice in a row.")
        date = self.DATE[self.chip]
        (second, minute, hour, day, month, year) = [regs[reg] + 10 * regs[reg + 1] for reg in (0, 2, 4, date, date + 2, date + 4)]
        #Kept mod 100, or as year-1900 by 1.3's C:SetClock, whose tens nibble counts past 9: both read right.
        year += 1900 if year >= 78 else 2000
        return (year, month, day, hour, minute, second)
    @staticmethod
    def when(fields):
        #None for a time no clock can hold, as a chip never set reads.
        try:
            return datetime.datetime(*fields)
        except ValueError:
            return None
    def write(self, when):
        #when is a datetime, written as it stands; or the host's clock as a function, when the start's first poke is held back to land as that clock turns to a whole second, the one written. Answers the time written.
        year = (when() if callable(when) else when).year
        if year not in self.YEARS:
            raise ValueError(f"The battery clock holds {self.YEARS[0]} to {self.YEARS[-1]}, not {year}.")
        (stop, start) = (self.STOP[self.chip], self.START[self.chip])
        if not callable(when):
            self._put(*stop, *self._fields(when), *start)
            return when
        took = None
        for _ in range(self.LANDINGS):
            began = time.monotonic()
            self._put(*stop)
            (now, clock) = (when(), time.time())
            #Time for the fields and the start's own poke at the stop's pace and a fifth more, or as long as they took when the start last went late.
            ahead = took or (time.monotonic() - began) / len(stop) * (len(self._fields(now)) + 1) * 1.2
            target = (now + datetime.timedelta(seconds=ahead + 1)).replace(microsecond=0)
            began = time.monotonic()
            self._put(*self._fields(target))
            (reg, nibble) = start[0]
            late = self.amiga.poke8at(self.BASE + 3 + 4 * reg, nibble, clock + (target - now).total_seconds())
            self._put(*start[1:])
            if late < self.LATE:
                return target
            took = (time.monotonic() - began) * 1.2
        raise RuntimeError(f"The {self.chip}'s start went {late:.2f}s late {self.LANDINGS} times running.")
    def _fields(self, when):
        #The time's writes, the chip stopped. An RP5C01's 24 hours and leap-year counter go in first, as a change of mode leaves its hours unknown; then two a field, and the weekday, Sunday 0 as exec's ClockData counts.
        writes = [(11, when.year & 3), (13, 0)] if self.chip == self.RP5C01 else []
        date = self.DATE[self.chip]
        for (reg, value) in ((0, when.second), (2, when.minute), (4, when.hour), (date, when.day), (date + 2, when.month), (date + 4, when.year % 100)):
            writes += [(reg, value % 10), (reg + 1, value // 10)]
        return writes + [(self.WEEKDAY[self.chip], (when.weekday() + 1) % 7)]
