;wbdepth N sets the Workbench screen's depth in place, freeing the planes it gives up and allocating any it gains, on 1.x, 2.x and 3.x; built with -Dmono it is wbmono, which only goes to one plane, takes no argument and prints nothing.
;wbdepth with no N changes nothing: it says the depth the screen has and whether it can be set.
;Every change leaves the bitmap as the screen's own close would free it: 1.x and 2.x free Depth planes of BytesPerRow*Rows, and 3.x's FreeBitMap the same, or one block from Planes[0] when bm_Pad holds graphics' interleaved mark.
;3.x draws through the bitmap AllocBitMap gave it (RastPort.BitMap), and Screen.BitMap is a copy that intuition checks: a copy differing from the live bitmap (39) or from its own snapshot (40 and 47) is taken for an old program's change and the screen is switched onto it, while CloseScreen still frees the original.
;So under 39 the copy follows the live bitmap, and under 40 and 47 it is left alone.
;No Workbench screen means nothing to do, and nothing is printed, since output to a 2.x boot shell would open its window and with it the screen.
_LVOForbid equ -132
_LVOPermit equ -138
_LVOAllocMem equ -198
_LVOFreeMem equ -210
_LVOTypeOfMem equ -534
_LVOOldOpenLibrary equ -408
_LVOCloseLibrary equ -414
_LVOLockLayers equ -108
_LVOUnlockLayers equ -114
_LVOWaitBlit equ -228
_LVORemakeDisplay equ -384
_LVOOutput equ -60
_LVOWrite equ -48
LIB_VERSION equ 20
AROSEXEC equ 50 ;no Commodore exec reaches it, and on a 68k nothing else does either
ib_FirstScreen equ 60
sc_Flags equ 20
sc_RastPortBitMap equ 88
sc_BitMap equ 184
sc_LayerInfo equ 224
SCREENTYPE equ 15
WBENCHSCREEN equ 1
bm_Rows equ 2
bm_Depth equ 5
bm_Pad equ 6
bm_Planes equ 8
bm_SIZEOF equ 40
INTERLEAVED equ $805C
MEMB_CHIP equ 1
MEMF_CHIP equ 2
MEMF_CLEAR equ $10000
start:
    ifnd mono
    movea.l a0,a3
    ;The line ends where its length says: started with no arguments by CreateNewProc, a program gets no line at all, a0 and d0 both 0
    lea.l 0(a0,d0.l),a2
    endc
    moveq.l #0,d3
    moveq.l #0,d5
    movea.l $4.w,a6
    lea.l gfxname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    move.l d0,d4
    lea.l layersname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    movea.l d0,a5
    lea.l intname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    movea.l d0,a4
    moveq.l #1,d7
    ifnd mono
.blank
    cmpa.l a2,a3
    beq.b .noarg
    move.b (a3)+,d0
    cmpi.b #' ',d0
    beq.b .blank
    cmpi.b #10,d0
    bne.b .digit
    ;Depth 0 stands for no argument, which asks only what the screen has
.noarg
    moveq.l #0,d7
    bra.b .parsed
.digit
    subi.b #'1',d0
    ;Four planes is what OCS and ECS show in hires; AGA's eight hung fs-uae's A1200
    cmpi.b #4-1,d0
    bhi.w .usage
    cmpi.b #' ',(a3)
    bhi.w .usage
    add.b d0,d7
.parsed
    endc
    movea.l $4.w,a6
;AROS never returns from the change, so it is refused there, as dshell's wbdepth is
    cmpi.w #AROSEXEC,LIB_VERSION(a6)
    ifd mono
    bhs.w .close
    endc
    ifnd mono
    bhs.w .aros
    endc
    jsr _LVOForbid(a6)
    move.l ib_FirstScreen(a4),d0
.next
    beq.b .none
    movea.l d0,a2
    moveq.l #SCREENTYPE,d0
    and.w sc_Flags(a2),d0
    subq.w #WBENCHSCREEN,d0
    beq.b .found
    move.l (a2),d0
    bra.b .next
.none
    jsr _LVOPermit(a6)
    bra.w .close
.found
    ;An RTG board's Workbench keeps no planes in chip memory to free or add to
    movea.l sc_RastPortBitMap(a2),a1
    movea.l bm_Planes(a1),a1
    jsr _LVOTypeOfMem(a6)
    btst #MEMB_CHIP,d0
    ifd mono
    beq.b .none
    endc
    ifnd mono
    sne.b d2
    tst.w d7
    beq.w .report
    tst.b d2
    bne.b .chip
    jsr _LVOPermit(a6)
    moveq.l #10,d3
    lea.l msgnotchip(pc),a0
    bra.w .say
.chip
    endc
    ;Locked inside the Forbid, so unless LockLayers has to wait nothing can close the screen in between
    lea.l sc_LayerInfo(a2),a0
    movea.l a5,a6
    jsr _LVOLockLayers(a6)
    movea.l $4.w,a6
    jsr _LVOPermit(a6)
    ;A blit started before the lock may still be writing to the planes about to move or go
    movea.l d4,a6
    jsr _LVOWaitBlit(a6)
    movea.l sc_RastPortBitMap(a2),a3
    moveq.l #0,d6
    move.b bm_Depth(a3),d6
    cmp.w d7,d6
    beq.w .same
    cmpi.w #INTERLEAVED,bm_Pad(a3)
    beq.b .interleaved
    move.w (a3),d2
    mulu.w bm_Rows(a3),d2
    ifnd mono
    cmp.w d7,d6
    blo.b .addplanes
    endc
    move.w d7,d0
    lsl.w #2,d0
    lea.l bm_Planes(a3,d0.w),a1
    move.w d6,d0
    sub.w d7,d0
    subq.w #1,d0
.give
    move.l d2,-(sp)
    move.l (a1),-(sp)
    clr.l (a1)+
    addq.w #1,d5
    dbra d0,.give
    bra.w .setdepth
    ifnd mono
.addplanes
    move.w d6,d3
.alloc
    move.l d2,d0
    move.l #MEMF_CHIP|MEMF_CLEAR,d1
    movea.l $4.w,a6
    jsr _LVOAllocMem(a6)
    move.w d3,d1
    lsl.w #2,d1
    move.l d0,bm_Planes(a3,d1.w)
    beq.b .undo
    addq.w #1,d3
    cmp.w d7,d3
    blo.b .alloc
    moveq.l #0,d3
    bra.w .setdepth
.undo
    cmp.w d6,d3
    beq.b .nochip
    subq.w #1,d3
    move.w d3,d1
    lsl.w #2,d1
    lea.l bm_Planes(a3,d1.w),a0
    movea.l (a0),a1
    clr.l (a0)
    move.l d2,d0
    jsr _LVOFreeMem(a6)
    bra.b .undo
    endc
.interleaved
    moveq.l #0,d2
    move.w (a3),d2
    move.l d2,d0
    mulu.w bm_Rows(a3),d0
    move.l d0,-(sp)
    divu.w d6,d2
    swap d2
    clr.w d2
    swap d2
    movea.l bm_Planes(a3),a0
    movea.l a0,a1
    ifnd mono
    cmp.w d7,d6
    blo.b .ilgrow
    endc
    ;Each row keeps its first N planes' bytes, moved down in place, and the block's tail goes back to exec
    move.w d7,d0
    mulu.w d2,d0
    move.w d6,d1
    sub.w d7,d1
    mulu.w d2,d1
    movea.l d1,a6
    move.w bm_Rows(a3),d3
    subq.w #1,d3
    move.w d0,d1
    lsr.w #1,d1
    subq.w #1,d1
.shrow
    move.w d1,d2
.shword
    move.w (a0)+,(a1)+
    dbra d2,.shword
    adda.l a6,a0
    dbra d3,.shrow
    move.w d0,(a3)
    mulu.w bm_Rows(a3),d0
    ;The head as exec rounds it, so the tail starts where FreeBitMap's free of the head will end
    addq.l #7,d0
    andi.w #-8,d0
    sub.l d0,(sp)
    add.l bm_Planes(a3),d0
    move.l d0,-(sp)
    addq.w #1,d5
    moveq.l #0,d3
    move.w d7,d0
    lsl.w #2,d0
    lea.l bm_Planes(a3,d0.w),a1
    move.w d6,d0
    sub.w d7,d0
    subq.w #1,d0
.clear
    clr.l (a1)+
    dbra d0,.clear
    bra.b .setdepth
    ifnd mono
    ;A wider interleaved block replaces the old one, which cannot grow in place, its rows spread out and the new planes left clear
.ilgrow
    move.w d7,d0
    mulu.w d2,d0
    move.w d0,d3
    mulu.w bm_Rows(a3),d0
    move.l #MEMF_CHIP|MEMF_CLEAR,d1
    movea.l $4.w,a6
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .ilnochip
    move.l bm_Planes(a3),-(sp)
    addq.w #1,d5
    movea.l (sp),a0
    movea.l d0,a1
    lea.l bm_Planes(a3),a6
    move.w d7,d1
    subq.w #1,d1
.ilplane
    move.l d0,(a6)+
    add.l d2,d0
    dbra d1,.ilplane
    move.w (a3),d0
    move.w d3,(a3)
    sub.w d0,d3
    lsr.w #1,d0
    subq.w #1,d0
    move.w bm_Rows(a3),d1
    subq.w #1,d1
.grrow
    move.w d0,d2
.grword
    move.w (a0)+,(a1)+
    dbra d2,.grword
    adda.w d3,a1
    dbra d1,.grrow
    moveq.l #0,d3
    bra.b .setdepth
.ilnochip
    addq.l #4,sp
.nochip
    moveq.l #20,d3
    bra.b .same
    endc
.setdepth
    move.b d7,bm_Depth(a3)
    cmpi.w #39,LIB_VERSION(a4)
    bne.b .unlock
    movea.l a3,a0
    lea.l sc_BitMap(a2),a1
    moveq.l #bm_SIZEOF/4-1,d0
.mirror
    move.l (a0)+,(a1)+
    dbra d0,.mirror
.unlock
    lea.l sc_LayerInfo(a2),a0
    movea.l a5,a6
    jsr _LVOUnlockLayers(a6)
    ;Freed only once the display is remade, so no copper list built from here on fetches them
    movea.l a4,a6
    jsr _LVORemakeDisplay(a6)
    movea.l $4.w,a6
.free
    subq.w #1,d5
    bmi.b .close
    movea.l (sp)+,a1
    move.l (sp)+,d0
    jsr _LVOFreeMem(a6)
    bra.b .free
.same
    lea.l sc_LayerInfo(a2),a0
    movea.l a5,a6
    jsr _LVOUnlockLayers(a6)
    ifnd mono
    tst.l d3
    beq.b .close
    lea.l msgnochip(pc),a0
    bra.b .say
.aros
    moveq.l #10,d3
    lea.l msgaros(pc),a0
    bra.b .say
.usage
    moveq.l #10,d3
    lea.l msgusage(pc),a0
.say
    move.l a0,d2
    movea.l $4.w,a6
    lea.l dosname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    movea.l d0,a6
    jsr _LVOOutput(a6)
    move.l d0,d1
    movea.l d2,a0
.len
    tst.b (a0)+
    bne.b .len
    move.l d3,-(sp)
    move.l a0,d3
    sub.l d2,d3
    subq.l #1,d3
    jsr _LVOWrite(a6)
    move.l (sp)+,d3
    movea.l a6,a1
    movea.l $4.w,a6
    jsr _LVOCloseLibrary(a6)
    endc
.close
    movea.l $4.w,a6
    movea.l a4,a1
    jsr _LVOCloseLibrary(a6)
    movea.l a5,a1
    jsr _LVOCloseLibrary(a6)
    movea.l d4,a1
    jsr _LVOCloseLibrary(a6)
    move.l d3,d0
    rts
    ifnd mono
.report
    movea.l sc_RastPortBitMap(a2),a1
    moveq.l #0,d6
    move.b bm_Depth(a1),d6
    jsr _LVOPermit(a6)
    lea.l dosname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    movea.l d0,a6
    jsr _LVOOutput(a6)
    move.l d0,d7
    lea.l msgdepth(pc),a0
    bsr.b .put
    ;An RTG screen's depth takes two figures: room for three and their NUL, written from the right
    subq.l #4,sp
    lea.l 4(sp),a0
    clr.b -(a0)
.figure
    divu.w #10,d6
    swap d6
    addi.b #'0',d6
    move.b d6,-(a0)
    clr.w d6
    swap d6
    bne.b .figure
    bsr.b .put
    addq.l #4,sp
    lea.l msgcan(pc),a0
    tst.b d2
    bne.b .settable
    lea.l msgcannot(pc),a0
.settable
    bsr.b .put
    movea.l a6,a1
    movea.l $4.w,a6
    jsr _LVOCloseLibrary(a6)
    bra.w .close
;a0 = a NUL-terminated text for the handle in d7, a6 = dos.library; d2 and d3 are kept
.put
    movem.l d2-d3,-(sp)
    move.l a0,d2
.putlen
    tst.b (a0)+
    bne.b .putlen
    move.l a0,d3
    sub.l d2,d3
    subq.l #1,d3
    move.l d7,d1
    jsr _LVOWrite(a6)
    movem.l (sp)+,d2-d3
    rts
    endc
gfxname:
    dc.b "graphics.library",0
layersname:
    dc.b "layers.library",0
intname:
    dc.b "intuition.library",0
    ifnd mono
dosname:
    dc.b "dos.library",0
msgusage:
    dc.b "wbdepth: a depth from 1 to 4",10,0
msgaros:
    dc.b "wbdepth: not on AROS yet",10,0
msgnochip:
    dc.b "wbdepth: not enough chip memory",10,0
msgnotchip:
    dc.b "wbdepth: Workbench not in chip memory",10,0
msgdepth:
    dc.b "wbdepth: Workbench depth ",0
msgcan:
    dc.b ", can be set from 1 to 4",10,0
msgcannot:
    dc.b ", not in chip memory, cannot be set",10,0
    endc
