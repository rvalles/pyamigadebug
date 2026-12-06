;Sliced CRC-32 by crc32sliced_020.i's loop on a 68020 and up and by crc32sliced.i's on a 68000 or 68010, both included and the CPU asked at each call: a check made at reset may meet another CPU than its kick was armed on.
;*** CODE: it assembles where it is included, so an includer puts it past its own entry.
;A 68000 or 68010 ignores a scaled index's scale, so the word read below lands on the 0 there and on the 1 on a 68020 and up.
crc32sliced_probe:
    dc.w 0,1
;a0 = data, d0 = bytes, d1 = the CRC of the data before (0 to start), a1 = the four tables; d0 = the CRC, a0 past the data.
crc32sliced_cpu:
    move.l d2,-(sp)
    moveq.l #2,d2
    machine 68020
    move.w crc32sliced_probe-2(pc,d2.w*2),d2
    machine 68000
    movem.l (sp)+,d2 ;which leaves the flags as the read set them
    beq crc32sliced
    include "crc32sliced_020.i"
    include "crc32sliced.i"
