;softkick maprom: a kickstart image written over the RAM a board shows in the ROM window, read back through the window, then reset into.
;a0 the image, d0 its length in bytes, a multiple of 4; a1 the board's RAM; a2 the window; a3 the image's entry.
;It returns only where the window does not read back what was written, so nothing was kicked: d0 is then the first window address that differs.
_LVOSupervisor equ -30
    machine 68020
maprom:
    movem.l d2-d7/a2-a6,-(sp)
    movea.l 4.w,a6
    lea.l super(pc),a5
    jsr _LVOSupervisor(a6)
    movem.l (sp)+,d2-d7/a2-a6
    rts
super:
    ;No interrupt may run ROM code while the window holds part of one image and part of the other.
    move.w #$2700,sr
    movec cacr,d5
    ;Both caches cleared and off, so the window is read from the board and not from a line of the old image.
    move.l #$0808,d1
    movec d1,cacr
    movea.l a0,a4
    movea.l a1,a5
    move.l d0,d1
    lsr.l #2,d1
.copy
    move.l (a4)+,(a5)+
    subq.l #1,d1
    bne.b .copy
    movea.l a0,a4
    movea.l a2,a5
    move.l d0,d1
    lsr.l #2,d1
.check
    cmpm.l (a4)+,(a5)+
    bne.b .differs
    subq.l #1,d1
    bne.b .check
    ;A cold start for the image: an ExecBase it took over would bring the old kickstart's capture vectors and KickTags with it.
    clr.l 4.w
    ;A 1.x exec never sets the VBR, and the old table names handlers in the image just overwritten.
    moveq.l #0,d1
    movec d1,vbr
    ;Fetched together, whatever the reset does to the memory this runs from.
    cnop 0,4
    reset
    jmp (a3)
.differs
    movec d5,cacr
    move.l a5,d0
    subq.l #4,d0
    rte
