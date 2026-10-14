;CRC-16/KERMIT
;aka CRC-16/CCITT, CRC-16/CCITT-TRUE, CRC-16/V-41-LSB, CRC-CCITT, KERMIT
;a0 addr, d0 size. Returns crc16 in d0.
;The CRC kept as two bytes over two 256-byte tables, four bytes a turn, so no lsr.w #8 (22 clocks a byte on a 68000/010); crc16_1lut.S is the one-table form
crcstep macro
    move.b (a0)+,d2
    eor.b d0,d2
    move.b (a1,d2.w),d0
    eor.b d1,d0
    move.b (a2,d2.w),d1
    endm
crc16:
    tst.l d0
    bne.b .prepare
    rts
.prepare
    movem.l d2-d3/a2,-(sp)
    lea.l .lo(pc),a1
    lea.l .hi(pc),a2
    move.l d0,d3
    moveq.l #0,d0 ;the CRC's low byte, which indexes both tables
    moveq.l #0,d1 ;its high byte
    moveq.l #0,d2
    btst.l #0,d3
    beq.b .two
    crcstep
.two
    btst.l #1,d3
    beq.b .fours
    crcstep
    crcstep
.fours
    lsr.l #2,d3
    beq.b .done
    subq.l #1,d3 ;for dbra
    bra.b .loop
.oloop
    swap d3
.loop
    crcstep
    crcstep
    crcstep
    crcstep
    dbra d3,.loop
    swap d3
    dbra d3,.oloop
.done
    lsl.w #8,d1
    move.b d0,d1
    move.l d1,d0
    movem.l (sp)+,d2-d3/a2
    rts
;the reciprocal table's low bytes, then its high bytes
.lo
    dc.b $00,$89,$12,$9b,$24,$ad,$36,$bf,$48,$c1,$5a,$d3,$6c,$e5,$7e,$f7
    dc.b $81,$08,$93,$1a,$a5,$2c,$b7,$3e,$c9,$40,$db,$52,$ed,$64,$ff,$76
    dc.b $02,$8b,$10,$99,$26,$af,$34,$bd,$4a,$c3,$58,$d1,$6e,$e7,$7c,$f5
    dc.b $83,$0a,$91,$18,$a7,$2e,$b5,$3c,$cb,$42,$d9,$50,$ef,$66,$fd,$74
    dc.b $04,$8d,$16,$9f,$20,$a9,$32,$bb,$4c,$c5,$5e,$d7,$68,$e1,$7a,$f3
    dc.b $85,$0c,$97,$1e,$a1,$28,$b3,$3a,$cd,$44,$df,$56,$e9,$60,$fb,$72
    dc.b $06,$8f,$14,$9d,$22,$ab,$30,$b9,$4e,$c7,$5c,$d5,$6a,$e3,$78,$f1
    dc.b $87,$0e,$95,$1c,$a3,$2a,$b1,$38,$cf,$46,$dd,$54,$eb,$62,$f9,$70
    dc.b $08,$81,$1a,$93,$2c,$a5,$3e,$b7,$40,$c9,$52,$db,$64,$ed,$76,$ff
    dc.b $89,$00,$9b,$12,$ad,$24,$bf,$36,$c1,$48,$d3,$5a,$e5,$6c,$f7,$7e
    dc.b $0a,$83,$18,$91,$2e,$a7,$3c,$b5,$42,$cb,$50,$d9,$66,$ef,$74,$fd
    dc.b $8b,$02,$99,$10,$af,$26,$bd,$34,$c3,$4a,$d1,$58,$e7,$6e,$f5,$7c
    dc.b $0c,$85,$1e,$97,$28,$a1,$3a,$b3,$44,$cd,$56,$df,$60,$e9,$72,$fb
    dc.b $8d,$04,$9f,$16,$a9,$20,$bb,$32,$c5,$4c,$d7,$5e,$e1,$68,$f3,$7a
    dc.b $0e,$87,$1c,$95,$2a,$a3,$38,$b1,$46,$cf,$54,$dd,$62,$eb,$70,$f9
    dc.b $8f,$06,$9d,$14,$ab,$22,$b9,$30,$c7,$4e,$d5,$5c,$e3,$6a,$f1,$78
.hi
    dc.b $00,$11,$23,$32,$46,$57,$65,$74,$8c,$9d,$af,$be,$ca,$db,$e9,$f8
    dc.b $10,$01,$33,$22,$56,$47,$75,$64,$9c,$8d,$bf,$ae,$da,$cb,$f9,$e8
    dc.b $21,$30,$02,$13,$67,$76,$44,$55,$ad,$bc,$8e,$9f,$eb,$fa,$c8,$d9
    dc.b $31,$20,$12,$03,$77,$66,$54,$45,$bd,$ac,$9e,$8f,$fb,$ea,$d8,$c9
    dc.b $42,$53,$61,$70,$04,$15,$27,$36,$ce,$df,$ed,$fc,$88,$99,$ab,$ba
    dc.b $52,$43,$71,$60,$14,$05,$37,$26,$de,$cf,$fd,$ec,$98,$89,$bb,$aa
    dc.b $63,$72,$40,$51,$25,$34,$06,$17,$ef,$fe,$cc,$dd,$a9,$b8,$8a,$9b
    dc.b $73,$62,$50,$41,$35,$24,$16,$07,$ff,$ee,$dc,$cd,$b9,$a8,$9a,$8b
    dc.b $84,$95,$a7,$b6,$c2,$d3,$e1,$f0,$08,$19,$2b,$3a,$4e,$5f,$6d,$7c
    dc.b $94,$85,$b7,$a6,$d2,$c3,$f1,$e0,$18,$09,$3b,$2a,$5e,$4f,$7d,$6c
    dc.b $a5,$b4,$86,$97,$e3,$f2,$c0,$d1,$29,$38,$0a,$1b,$6f,$7e,$4c,$5d
    dc.b $b5,$a4,$96,$87,$f3,$e2,$d0,$c1,$39,$28,$1a,$0b,$7f,$6e,$5c,$4d
    dc.b $c6,$d7,$e5,$f4,$80,$91,$a3,$b2,$4a,$5b,$69,$78,$0c,$1d,$2f,$3e
    dc.b $d6,$c7,$f5,$e4,$90,$81,$b3,$a2,$5a,$4b,$79,$68,$1c,$0d,$3f,$2e
    dc.b $e7,$f6,$c4,$d5,$a1,$b0,$82,$93,$6b,$7a,$48,$59,$2d,$3c,$0e,$1f
    dc.b $f7,$e6,$d4,$c5,$b1,$a0,$92,$83,$7b,$6a,$58,$49,$3d,$2c,$1e,$0f
