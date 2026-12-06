;crc16.S and crc16_xmodem.S for a 68020 and up: CRC-16/KERMIT, or CRC-16/XMODEM built with -Dcrc16xmodem (include/crc16sliced_020.i)
;a0 addr, d0 size. Returns crc16 in d0. Never on a 68000 or 68010.
crc16_020:
    lea.l tables(pc),a1
    moveq.l #0,d1
    ifd crc16xmodem
    bra.b crc16x_020
    else
    bra.b crc16k_020
    endif
    include "crc16sliced_020.i"
    include "crc32sliced_020.i"
;the four sliced tables, each CRC-16 in a longword's high word (helpers/crctable.py CRC-16/KERMIT --sliced, CRC-16/XMODEM --sliced)
tables:
    include "crc16tables.i"
