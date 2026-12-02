;blitter-interrupts: graphics 36.x to 37.41 enables CIA-B's TOD alarm at init and leaves its low bytes at the 8520's reset value, which the TOD reaches only when interrupts stay off long enough, 14 frames in fs-uae.
;The alarm's handler then starts the blitter interrupt whenever the regular blit queue is empty, and the blitter server, finding nothing queued, never stops it: an interrupt after every blit until a QBlit queue drains.
;The fix disarms the alarm, as the handler itself does when it runs, unless a beam-synced blit waits for it; then it clears INTENA's blitter bit if nothing is queued and the blitter is free.
    ifnd _LVODisable
_LVODisable equ -120
    endc
    ifnd _LVOEnable
_LVOEnable equ -126
    endc
    ifnd _LVOAbleICR
_LVOAbleICR equ -18
    endc
    ifnd CIAICRF_ALRM
CIAICRF_ALRM equ 4
    endc
    ifnd INTF_BLIT
INTF_BLIT equ $40
    endc
BI_CIA equ 42
BI_BLTHD equ 58
BI_BSBLTHD equ 66
BI_TIMSRV equ 96
BI_BEAMSYNC equ 162
BI_BLITLOCK equ 170
;cia.resource (all but the 36.10 and 36.11 betas) keeps each ICR bit's is_Data, is_Code and node at 64+12*bit, and the alarm runs that is_Code.
BI_ALRMCODE equ 92
BI_ALRMNODE equ 96
bi_pass equ PASS_COLD
bi_name:
    dc.b "graphics blitter interrupts",0
bi_gfxname:
    dc.b "graphics.library",0
    even
;The alarm handler whole, 38 bytes: AbleICR(CIAICRF_ALRM), then INTENA and INTREQ's blitter bits set if blthd is empty.
bi_sig:
    dc.w 0,$26,0,0
    dc.l $411bd547
bi_gate:
    lea.l bi_gfxname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l d0,a2
    move.l #36<<16,d0
    move.l #(37<<16)|41,d1
    bsr rf_window
    bne.b .done
    movea.l BI_CIA(a2),a3
    lea.l BI_TIMSRV(a2),a0
    cmpa.l BI_ALRMNODE(a3),a0
    bne.b .notfaulty
    movea.l BI_ALRMCODE(a3),a0
    lea.l bi_sig(pc),a1
    bsr rf_sig
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
;Under Disable, so neither queue nor the alarm changes between the checks and the writes.
bi_install:
    lea.l bi_gfxname(pc),a1
    bsr rf_findlib
    movea.l d0,a2
    jsr _LVODisable(a6)
;A waiting beam-synced blit is the alarm's one real use; graphics arms it afresh for each such wait, and clears the bit once that queue has run.
    tst.l BI_BSBLTHD(a2)
    bne.b .enable
    tst.w BI_BEAMSYNC(a2)
    bne.b .enable
    movea.l a6,a3
    movea.l BI_CIA(a2),a6
    moveq.l #CIAICRF_ALRM,d0
    jsr _LVOAbleICR(a6)
    movea.l a3,a6
;A queued blit needs the bit until its queue drains, which clears it; BlitLock below 0 means nobody owns or waits for the blitter either.
    tst.l BI_BLTHD(a2)
    bne.b .enable
    tst.w BI_BLITLOCK(a2)
    bpl.b .enable
    move.w #INTF_BLIT,$dff09a
.enable
    jsr _LVOEnable(a6)
    moveq.l #FX_INSTALLED,d0
    rts
