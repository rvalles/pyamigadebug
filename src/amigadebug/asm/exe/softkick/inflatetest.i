;INFLATE <file>, only in the inflatetest build: inflates a gzip file whole and prints its size, its CRC-32 and the ticks it took, or why it would not inflate. A fixture for the host's corpus test, which knows each stream's size and CRC-32.
_LVODateStamp equ -192
runinflate:
    movem.l d2-d7/a2-a4,-(sp)
    move.l o_pos(a5),d0
    bne.b .file
    lea.l nofilemsg(pc),a0
    bra refuse0
.file
    movea.l d0,a0
    bsr loadfile
    movea.l a0,a3
    move.l d0,d3
    bsr gzipsize
    move.l d0,d4
    moveq.l #0,d1
    addq.l #1,d0
    bsr tempalloc
    movea.l d0,a4
    move.l #4096,d0
    moveq.l #0,d1
    bsr tempalloc
    movea.l d0,a2
    movea.l a2,a0
    bsr crctables
    bsr .ticks
    move.l d0,d7
    movea.l a3,a0
    move.l d3,d0
    movea.l a4,a1
    move.l d4,d1
    bsr gunzip
    move.l d0,d2
    bsr .ticks
    sub.l d7,d0
    move.l d0,d7
    tst.l d2
    beq.b .inflated
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l a0,(a1)+
    lea.l notinflatedmsg(pc),a0
    bra refuseargs
.inflated
    movea.l a4,a0
    move.l d4,d0
    moveq.l #0,d1
    movea.l a2,a1
    bsr crc32sliced
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d4,(a1)+
    move.l d0,(a1)+
    move.l d7,(a1)+
    lea.l inflatedmsg(pc),a0
    bsr printargs
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #0,d0
    rts
;d0 = ticks since midnight, from DateStamp.
.ticks
    movem.l d1-d2/a0-a1,-(sp)
    lea.l g_scratch(a5),a0
    move.l a0,d1
    movea.l g_dos(a5),a6
    jsr _LVODateStamp(a6)
    movea.l $4.w,a6
    move.l g_scratch+4(a5),d0
    mulu.w #50*60,d0
    add.l g_scratch+8(a5),d0
    movem.l (sp)+,d1-d2/a0-a1
    rts
nofilemsg:
    dc.b "INFLATE needs a gzip file",10,0
notinflatedmsg:
    dc.b "%s: %s",10,0
inflatedmsg:
    dc.b "%s: inflated to %ld bytes, CRC-32 $%08lx, in %ld ticks",10,0
    even
