import sys
import serial
#The Amiga clocks its serial off the colour carrier, so a SERPER means different bitrates on PAL and NTSC.
PALCLOCK = 3546895
NTSCCLOCK = 3579545
#Async framing tolerates a few percent end to end, so past this a link is not worth attempting.
RATETOLERANCE = 0.025
def clockfor(pal):
    return PALCLOCK if pal else NTSCCLOCK
def rateforserper(serper, pal):
    return clockfor(pal) // (serper + 1)
def serperforrate(rate, pal):
    #The Hardware Reference Manual's formula, but rounded: its example drops the fraction, which would put PAL 115200 on serper 29, 2.6% off, where 30 is within 0.7%.
    return max(0, round(clockfor(pal) / rate) - 1)
def usablerate(ser, rate):
    #Probes rather than applies: the caller is mid-session at the debugger's own rate, so the port has to be left as it was found.
    #ser.BAUDRATES is the port's own account of what it supports, so nothing here carries a rate table.
    #Measured against the Amiga's rate, which is exact: a crystal divided by SERPER, so any mismatch is the host's.
    previous = ser.baudrate
    try:
        try:
            ser.baudrate = rate
            return rate
        except (ValueError, serial.SerialException):
            pass
        nearest = min(ser.BAUDRATES, key=lambda candidate: abs(candidate - rate))
        off = abs(nearest - rate) / rate
        if off > RATETOLERANCE:
            raise ValueError(f"The port cannot run at {rate} baud, and the nearest it offers, {nearest}, is {off:.1%} away.")
        print(f"WARNING: the port cannot run at {rate} baud, using {nearest}, {off:.1%} away.", file=sys.stderr)
        return nearest
    finally:
        ser.baudrate = previous
