;Files and memory a run takes, tracked so that exit gives every one back, and on a refusal the reservations too: a refusal changes nothing.
;a0 = a path; d0 = a handle on it opened to read, which exit closes; refuses when it will not open.
openfile:
    movem.l d1-d3/a0-a1,-(sp)
    move.l a0,d3
    move.l a0,d1
    move.l #MODE_OLDFILE,d2
    movea.l g_dos(a5),a6
    jsr _LVOOpen(a6)
    tst.l d0
    bne.b .opened
    jsr _LVOIoErr(a6)
    movea.l $4.w,a6
    lea.l g_args(a5),a1
    move.l d3,(a1)+
    move.l d0,(a1)+
    lea.l noopenmsg(pc),a0
    bra refuseargs
.opened
    movea.l $4.w,a6
    lea.l g_files(a5),a0
    moveq.l #MAXTRACK-1,d1
.slot
    tst.l (a0)+
    dbeq d1,.slot
    move.l d0,-4(a0)
    movem.l (sp)+,d1-d3/a0-a1
    rts
;d0 = a handle openfile gave; closes it and forgets it.
closefile:
    movem.l d0-d1/a0-a1,-(sp)
    lea.l g_files(a5),a0
    moveq.l #MAXTRACK-1,d1
.slot
    cmp.l (a0)+,d0
    dbeq d1,.slot
    bne.b .close
    clr.l -4(a0)
.close
    move.l d0,d1
    movea.l g_dos(a5),a6
    jsr _LVOClose(a6)
    movea.l $4.w,a6
    movem.l (sp)+,d0-d1/a0-a1
    rts
;d0 = a handle; d0 = the file's size, the handle left at its start.
filesize:
    movem.l d1-d4/a0-a1,-(sp)
    move.l d0,d4
    move.l d4,d1
    moveq.l #0,d2
    moveq.l #OFFSET_END,d3
    movea.l g_dos(a5),a6
    jsr _LVOSeek(a6)
    move.l d4,d1
    moveq.l #0,d2
    moveq.l #OFFSET_BEGINNING,d3
    jsr _LVOSeek(a6)
    movea.l $4.w,a6
    movem.l (sp)+,d1-d4/a0-a1
    rts
;d0 = a handle, d1 = an offset from its start, a0 = a buffer, d2 = bytes, a1 = the path, for the refusal a short read gets.
readat:
    movem.l d0-d5/a0-a3,-(sp)
    move.l d0,d4
    move.l d2,d5
    movea.l a0,a2
    movea.l a1,a3
    move.l d1,d2
    move.l d4,d1
    moveq.l #OFFSET_BEGINNING,d3
    movea.l g_dos(a5),a6
    jsr _LVOSeek(a6)
    move.l d4,d1
    move.l a2,d2
    move.l d5,d3
    jsr _LVORead(a6)
    movea.l $4.w,a6
    cmp.l d5,d0
    bne.b .short
    movem.l (sp)+,d0-d5/a0-a3
    rts
.short
    move.l a3,g_args(a5)
    lea.l shortmsg(pc),a0
    bra refuseargs
;a0 = a path; a0 = a buffer holding the whole file and d0 its size, freed at exit.
loadfile:
    movem.l d1-d3/a1-a2,-(sp)
    movea.l a0,a2
    bsr openfile
    move.l d0,d3
    bsr filesize
    move.l d0,d2
    moveq.l #0,d1
    bsr tempalloc
    movea.l d0,a0
    move.l d3,d0
    moveq.l #0,d1
    movea.l a2,a1
    bsr readat
    move.l d3,d0
    bsr closefile
    move.l d2,d0
    movem.l (sp)+,d1-d3/a1-a2
    rts
;a0 = a path, a1 = data, d0 = bytes; writes them as a new file, replacing any of that name.
writefile:
    movem.l d0-d6/a0-a1,-(sp)
    move.l d0,d4
    move.l a1,d5
    move.l a0,d6
    move.l a0,d1
    move.l #MODE_NEWFILE,d2
    movea.l g_dos(a5),a6
    jsr _LVOOpen(a6)
    tst.l d0
    beq.b .fail
    move.l d0,-(sp)
    move.l d0,d1
    move.l d5,d2
    move.l d4,d3
    jsr _LVOWrite(a6)
    move.l d0,d5
    move.l (sp)+,d1
    jsr _LVOClose(a6)
    movea.l $4.w,a6
    cmp.l d4,d5
    bne.b .short
    movem.l (sp)+,d0-d6/a0-a1
    rts
.fail
    jsr _LVOIoErr(a6)
    movea.l $4.w,a6
    lea.l g_args(a5),a1
    move.l d6,(a1)+
    move.l d0,(a1)+
    lea.l nowritemsg(pc),a0
    bra refuseargs
.short
    lea.l g_args(a5),a1
    move.l d5,(a1)+
    move.l d4,(a1)+
    move.l d6,(a1)+
    lea.l shortwritemsg(pc),a0
    bra refuseargs
;d0 = bytes, d1 = AllocMem flags; d0 = the memory, freed at exit, or a refusal.
tempalloc:
    movem.l d1-d2/a0-a1,-(sp)
    move.l d0,d2
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .none
    move.w g_ntemps(a5),d1
    cmpi.w #MAXTRACK,d1
    bhs.b .none
    addq.w #1,g_ntemps(a5)
    lsl.w #3,d1
    lea.l g_temps(a5),a0
    move.l d0,0(a0,d1.w)
    move.l d2,4(a0,d1.w)
    movem.l (sp)+,d1-d2/a0-a1
    rts
.none
    move.l d2,g_args(a5)
    lea.l nomemmsg(pc),a0
    lea.l g_args(a5),a1
    bra refuse
;a1 = memory tempalloc gave; frees it now rather than at exit.
tempfree:
    movem.l d0-d2/a0-a1,-(sp)
    lea.l g_temps(a5),a0
    move.w g_ntemps(a5),d2
    bra.b .in
.temp
    cmpa.l (a0),a1
    beq.b .found
    addq.l #8,a0
.in
    dbra d2,.temp
    bra.b .done
.found
    move.l a0,-(sp)
    move.l 4(a0),d0
    jsr _LVOFreeMem(a6)
    movea.l (sp)+,a0
    subq.w #1,g_ntemps(a5)
    move.w g_ntemps(a5),d0
    lsl.w #3,d0
    lea.l g_temps(a5),a1
    move.l 0(a1,d0.w),(a0)+
    move.l 4(a1,d0.w),(a0)
.done
    movem.l (sp)+,d0-d2/a0-a1
    rts
;a0 = a path, a2 = a source to fill; opens the file and, when it is gzipped, inflates it whole into memory, as the host takes any image gzipped.
opensource:
    movem.l d0-d3/a0-a1,-(sp)
    move.l a0,SR_PATH(a2)
    clr.l SR_MEM(a2)
    clr.l SR_OFF(a2)
    bsr openfile
    move.l d0,SR_HANDLE(a2)
    bsr filesize
    move.l d0,SR_SIZE(a2)
    cmpi.l #2,d0
    blo.b .done
    move.l SR_HANDLE(a2),d0
    moveq.l #0,d1
    lea.l g_scratch(a5),a0
    moveq.l #2,d2
    movea.l SR_PATH(a2),a1
    bsr readat
    cmpi.w #$1F8B,g_scratch(a5)
    bne.b .done
    bsr inmemory
    movea.l SR_MEM(a2),a0
    move.l SR_SIZE(a2),d0
    bsr gzipsize
    move.l d0,d3
    addq.l #1,d0
    moveq.l #0,d1
    bsr tempalloc
    movea.l d0,a1
    bsr crcbuffer
    move.l a2,-(sp)
    movea.l a0,a2
    movea.l (sp),a0
    move.l SR_SIZE(a0),d0
    movea.l SR_MEM(a0),a0
    move.l d3,d1
    bsr gunzip
    movea.l (sp)+,a2
    tst.l d0
    beq.b .inflated
    lea.l g_args(a5),a1
    move.l SR_PATH(a2),(a1)+
    move.l a0,(a1)+
    lea.l notinflatedmsg2(pc),a0
    bra refuseargs
.inflated
    move.l d3,SR_SIZE(a2)
    move.l SR_MEM(a2),d0
    move.l a1,SR_MEM(a2)
    movea.l d0,a1
    bsr tempfree
.done
;Cloanto's encrypted format, told by how it starts as romutils.refusekeyed tells it, before its size is taken for anything.
    moveq.l #12,d2
    cmp.l SR_SIZE(a2),d2
    bhi.b .plain
    moveq.l #0,d1
    lea.l g_scratch(a5),a0
    bsr fetch
    lea.l keyedrom(pc),a1
    moveq.l #11-1,d0
.keyed
    cmpm.b (a0)+,(a1)+
    dbne d0,.keyed
    bne.b .plain
    move.l SR_PATH(a2),g_args(a5)
    lea.l keyedmsg(pc),a0
    bra refuseargs
.plain
    movem.l (sp)+,d0-d3/a0-a1
    rts
;a2 = a source; its whole file in memory and the file closed, if it was not already.
inmemory:
    movem.l d0-d2/a0-a1,-(sp)
    tst.l SR_MEM(a2)
    bne.b .done
    move.l SR_SIZE(a2),d0
    moveq.l #0,d1
    bsr tempalloc
    move.l d0,SR_MEM(a2)
    movea.l d0,a0
    move.l SR_HANDLE(a2),d0
    moveq.l #0,d1
    move.l SR_SIZE(a2),d2
    movea.l SR_PATH(a2),a1
    bsr readat
    bsr closefile
    clr.l SR_HANDLE(a2)
.done
    movem.l (sp)+,d0-d2/a0-a1
    rts
;a2 = a source, d1 = an offset into its part, a0 = a buffer, d2 = bytes; the bytes copied there.
fetch:
    movem.l d0-d1/a0-a1,-(sp)
    add.l SR_OFF(a2),d1
    move.l SR_MEM(a2),d0
    beq.b .file
    movea.l a0,a1
    movea.l d0,a0
    adda.l d1,a0
    move.l d2,d0
    jsr _LVOCopyMem(a6)
    bra.b .done
.file
    move.l SR_HANDLE(a2),d0
    movea.l SR_PATH(a2),a1
    bsr readat
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;Closes what the kick's sources still hold open; a 1 MB file's two parts share one handle.
closesources:
    move.l d0,-(sp)
    move.l k_src+SR_HANDLE(a5),d0
    beq.b .kick
    bsr closefile
    cmp.l x_src+SR_HANDLE(a5),d0
    bne.b .kick
    clr.l x_src+SR_HANDLE(a5)
.kick
    clr.l k_src+SR_HANDLE(a5)
    move.l x_src+SR_HANDLE(a5),d0
    beq.b .done
    bsr closefile
    clr.l x_src+SR_HANDLE(a5)
.done
    move.l (sp)+,d0
    rts
;d0 = an address, d1 = bytes: memory AllocAbs gave, which exit frees only on a refusal, since a kick keeps it.
reserved:
    movem.l d2/a0,-(sp)
    move.w g_nundo(a5),d2
    cmpi.w #MAXTRACK,d2
    bhs.b .full
    addq.w #1,g_nundo(a5)
    lsl.w #3,d2
    lea.l g_undo(a5),a0
    move.l d0,0(a0,d2.w)
    move.l d1,4(a0,d2.w)
.full
    movem.l (sp)+,d2/a0
    rts
noopenmsg:
    dc.b "%s will not open: dos error %ld",10,0
shortmsg:
    dc.b "%s ended before its own size said it would",10,0
nowritemsg:
    dc.b "%s cannot be written: dos error %ld",10,0
shortwritemsg:
    dc.b "only %ld of %ld bytes went into %s",10,0
notinflatedmsg2:
    dc.b "%s will not inflate: %s",10,0
keyedmsg:
    dc.b "%s: Cloanto encrypted ROM: "
;romutils.py's KEYEDROM as layoutcheck holds it, where the message names it.
keyedrom:
    dc.b "AMIROMTYPE1 file only an emulator reads, with its rom.key, deliberate to prevent rom burning (Cloanto FAQ).",10,0
nomemmsg:
    dc.b "no memory for %ld bytes",10,0
    even
