;One ATA command by PIO on a task file laid out as Gayle's (registers 4 bytes apart, device control elsewhere), its data words moved here so a sector is one call and not 256 host round trips.
;In: a0 the task file, a2 device control (alternate status when read), a1 the data buffer.
;d0 bits 0-7 the command, 8-15 the protocol (0 no data, 1 PIO in, 2 PIO out, 3 software reset and no command, 4 no command), bit 16 set for a 48-bit command, whose HOB bytes go first.
;d1 the device byte; d2 the sector, cylinder low, cylinder high and the sector's HOB, from the low byte up; d3 the count, its HOB, then the cylinder low and high HOBs; d4 the features and its HOB.
;d5 the sectors to move; d6 the ticks any one wait may take, a tick being each time the beam reaches line 0 or 256 (about 10ms).
;Out: d0 0, or the step that failed: 1 busy before selecting, 2 busy after selecting, 3 no data request or no completion, 4 ERR or DF set, 5 busy after the last sector written.
;d1 the error byte above the status; d2 the sector, cylinder low, cylinder high and device read back, from the low byte up; d3 the count read back; d5 the sectors moved.
TF_DATA equ $00
TF_FEATURES equ $04
TF_COUNT equ $08
TF_SECTOR equ $0c
TF_CYLLO equ $10
TF_CYLHI equ $14
TF_DEVICE equ $18
TF_COMMAND equ $1c
VHPOSR equ $dff006
CTL_NIEN equ $02
CTL_SRST equ $04
ST_BSY equ 7
ST_DF equ 5
ST_DRQ equ 3
ST_ERR equ 0
ataio:
    movea.l d0,a4
    movea.l d4,a6
    movea.l d5,a3
    suba.l a5,a5
;nIEN for the whole command, so a device finishing raises no interrupt that nothing on a driverless system would serve.
    move.b #CTL_NIEN,(a2)
    move.l a4,d0
    lsr.w #8,d0
    cmpi.b #3,d0
    bne.b .ready
    move.b #CTL_NIEN|CTL_SRST,(a2)
    bsr aline
    bsr aline
    move.b #CTL_NIEN,(a2)
    moveq #2,d7
.settle
    bsr tick
    bne.b .settle
.ready
    moveq #1,d4
    bsr notbusy
    bne fin
    move.b d1,TF_DEVICE(a0)
    bsr settle400
    moveq #2,d4
    bsr notbusy
    bne fin
    move.l a4,d0
    lsr.w #8,d0
    cmpi.b #3,d0
    bcc .done
    move.l a4,d0
    btst #16,d0
    beq.b .current
    move.l a6,d0
    lsr.w #8,d0
    move.b d0,TF_FEATURES(a0)
    move.w d3,d0
    lsr.w #8,d0
    move.b d0,TF_COUNT(a0)
    move.l d2,d0
    rol.l #8,d0
    move.b d0,TF_SECTOR(a0)
    move.l d3,d0
    swap d0
    move.b d0,TF_CYLLO(a0)
    lsr.w #8,d0
    move.b d0,TF_CYLHI(a0)
.current
    move.l a6,d0
    move.b d0,TF_FEATURES(a0)
    move.b d3,TF_COUNT(a0)
    move.b d2,TF_SECTOR(a0)
    move.l d2,d0
    lsr.l #8,d0
    move.b d0,TF_CYLLO(a0)
    lsr.l #8,d0
    move.b d0,TF_CYLHI(a0)
    move.l a4,d0
    move.b d0,TF_COMMAND(a0)
    bsr settle400
    move.l a4,d0
    lsr.w #8,d0
    move.l a3,d5
    cmpi.b #1,d0
    beq.b .in
    cmpi.b #2,d0
    beq.b .out
    moveq #3,d4
    bsr notbusy
    bne fin
    bra.b .checked
.in
    moveq #3,d4
    bsr notbusy
    bne fin
    bsr.b failed
    bne fin
    moveq #31,d0
.inwords
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    move.w (a0),(a1)+
    dbf d0,.inwords
    subq.l #1,d5
    bne.b .in
    bra.b .done
.out
    moveq #3,d4
    bsr.b notbusy
    bne.b fin
    bsr.b failed
    bne.b fin
    moveq #31,d0
.outwords
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    move.w (a1)+,(a0)
    dbf d0,.outwords
    subq.l #1,d5
    bne.b .out
    bsr.b settle400
    moveq #5,d4
    bsr.b notbusy
    bne.b fin
.checked
    moveq #4,d4
    andi.b #(1<<ST_ERR)|(1<<ST_DF),d0
    bne.b fin
.done
    moveq #0,d4
fin:
    moveq #0,d1
    move.b TF_FEATURES(a0),d1
    lsl.w #8,d1
;The status register itself, not the alternate one, so a device left asking for an interrupt is answered before interrupts are allowed again.
    move.b TF_COMMAND(a0),d1
    moveq #0,d2
    move.b TF_DEVICE(a0),d2
    lsl.l #8,d2
    move.b TF_CYLHI(a0),d2
    lsl.l #8,d2
    move.b TF_CYLLO(a0),d2
    lsl.l #8,d2
    move.b TF_SECTOR(a0),d2
    moveq #0,d3
    move.b TF_COUNT(a0),d3
    move.b #0,(a2)
    move.l a3,d0
    sub.l d5,d0
    move.l d0,d5
    move.l d4,d0
    rts
;Z set for a sector to move: BSY clear (the caller waited), DRQ set, neither ERR nor DF; d4 the failing step otherwise.
failed:
    moveq #4,d4
    btst #ST_ERR,d0
    bne.b .no
    btst #ST_DF,d0
    bne.b .no
    moveq #3,d4
    btst #ST_DRQ,d0
    beq.b .no
    cmp.b d0,d0
    rts
.no
    tst.l d4
    rts
;Z set once BSY is clear, with the status in d0; Z clear when d6 ticks pass first.
notbusy:
    move.l d6,d7
.poll
    move.b (a2),d0
    bpl.b .clear
    bsr.b tick
    bne.b .poll
    moveq #1,d0
    rts
.clear
    cmp.b d0,d0
    rts
;Takes one tick off d7 each time the beam arrives at line 0 or 256; Z set once d7 is spent. a5 marks a visit already counted.
tick:
    move.w VHPOSR,d0
    andi.w #$ff00,d0
    bne.b .away
    cmpa.w #0,a5
    bne.b .left
    addq.l #1,a5
    subq.l #1,d7
    rts
.away
    suba.l a5,a5
.left
    tst.l d7
    rts
;ATA gives a device 400ns after a command or a select before its status means anything; four reads of the alternate status are more than that on any bus here.
settle400:
    tst.b (a2)
    tst.b (a2)
    tst.b (a2)
    tst.b (a2)
    rts
;Returns once the beam has moved to another line, at most 64us later: twice holds SRST well past ATA's 5us.
aline:
    move.w VHPOSR,d7
.same
    move.w VHPOSR,d0
    eor.w d7,d0
    andi.w #$ff00,d0
    beq.b .same
    rts
