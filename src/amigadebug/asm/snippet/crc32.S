;CRC-32/ISO-HDLC, or CRC-32/ISCSI built with -Dcrc32c
;aka CRC-32, CRC-32/ADCCP, CRC-32/V-42, CRC-32/XZ, PKZIP
;a0 addr, d0 size. Returns crc32 in d0.
;Sliced by four over 4 KB of tables (include/crc32sliced.i); crc32_1lut.S is the one-table form
crc32:
    lea.l tables(pc),a1
    moveq.l #0,d1
    include "crc32sliced.i"
;the four sliced tables, each entry byte-reversed (helpers/crctable.py --sliced)
tables:
    include "crc32tables.i"
