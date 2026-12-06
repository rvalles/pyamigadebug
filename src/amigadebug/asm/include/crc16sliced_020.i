;CRC-16/KERMIT and CRC-16/XMODEM for a 68020 and up, four bytes a turn through crc32sliced_020.i's loop, which an includer links too, over crc16tables.i's four tables.
;*** CODE: it assembles where it is included, so an includer puts it past its own entry.
;That loop complements the CRC going in and coming out, as CRC-32 wants, and these undo it; XMODEM's tables keep its bytes in order where the loop keeps a CRC byte-reversed, so XMODEM's are swapped as well.
;a0 = data, d0 = bytes, d1 = the CRC-16 of the data before (0 to start), a1 = the model's four tables; d0 = the CRC-16, a0 past the data.
crc16k_020:
    not.l d1
    bsr crc32sliced_020
    not.l d0
    rts
crc16x_020:
    ror.w #8,d1
    not.l d1
    bsr crc32sliced_020
    not.l d0
    ror.w #8,d0
    rts
