;crc32.S for a 68020 and up: the same CRC-32/ISO-HDLC, or CRC-32/ISCSI built with -Dcrc32c, over the same tables (include/crc32sliced_020.i)
;a0 addr, d0 size. Returns crc32 in d0. Never on a 68000 or 68010.
crc32_020:
    lea.l tables(pc),a1
    moveq.l #0,d1
    include "crc32sliced_020.i"
;the four sliced tables, each entry byte-reversed (helpers/crctable.py --sliced)
tables:
    include "crc32tables.i"
