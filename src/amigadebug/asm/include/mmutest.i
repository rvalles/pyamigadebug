;Whether this 68030's MMU translates, asked of the MMU itself: a map of our own on for a moment, in mmu.library's layout, with one 1K page read through onto another.
;TC's enable bit proves nothing: with its MMU disabled by a jumper (the TF534's JP3) a 68030 takes a TC and translates nothing.
;*** CODE: include it at the end of a tool, as mmuprobe.i, never at the top.
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
;a0 = MMUTEST_SIZE bytes nothing else touches meanwhile, a6 = ExecBase; a 68020 or later, as CACR is read before anything is caught. d0 = 1 where the page read the other's memory, 0 where not or where the CPU has no such registers; every other register kept.
MMUTEST_PATA equ $41414141
MMUTEST_PATB equ $42424242
MMUTEST_TABLES equ 1024+256+1024
;At level 7 with both caches clear and off; CACR, TC, TT0 and TT1 are put back as found, a map someone else left on included, and so are CRP and SRP where they were ever loaded.
mmutest:
    movem.l d1/a0-a3/a5,-(sp)
;The root on 16 bytes, its table of 256K stretches and that of 1K pages after it, then the two pages on 1K each.
    move.l a0,d0
    addi.l #15,d0
    andi.w #$FFF0,d0
    movea.l d0,a1
    move.l d0,d1
    addi.l #MMUTEST_TABLES+1023,d1
    andi.w #$FC00,d1
    movea.l d1,a2
    lea 1024(a2),a3
    move.l #MMUTEST_PATA,(a2)
    move.l #MMUTEST_PATB,(a3)
;The root: every 16 MB its own, but the first page's, which goes through a table of 256K stretches to one of 1K pages.
    movea.l a1,a0
    moveq #$19,d0
    move.w #255,d1
.root
    move.l d0,(a0)+
    add.l #$01000000,d0
    dbra d1,.root
    move.l a2,d0
    andi.l #$FF000000,d0
    ori.b #$19,d0
    moveq #63,d1
.stretches
    move.l d0,(a0)+
    add.l #$40000,d0
    dbra d1,.stretches
    move.l a2,d0
    andi.l #$FFFC0000,d0
    ori.b #$19,d0
    move.w #255,d1
.pages
    move.l d0,(a0)+
    add.l #$400,d0
    dbra d1,.pages
;Hung in: the root's entry to the stretches, the stretch's to the pages, and the first page onto the second's memory.
    move.l a2,d0
    rol.l #8,d0
    andi.w #255,d0
    lsl.w #2,d0
    lea 1024(a1),a0
    move.l a0,d1
    ori.b #$0A,d1
    move.l d1,(a1,d0.w)
    move.l a2,d0
    swap d0
    lsr.w #2,d0
    andi.w #63,d0
    lsl.w #2,d0
    lea 1024+256(a1),a5
    move.l a5,d1
    ori.b #$0A,d1
    move.l d1,(a0,d0.w)
    move.l a2,d0
    lsr.l #8,d0
    andi.w #$03FC,d0
    move.l a3,d1
    ori.b #$19,d1
    move.l d1,(a5,d0.w)
    lea .super(pc),a5
    jsr _LVOSupervisor(a6)
    movem.l (sp)+,d1/a0-a3/a5
    rts
;a1 = the root, a2 = the page read through, a3 = the page it should read. Ends in rte with d0 the answer.
.super
    ori.w #$0700,sr
    moveq #0,d0
    machine 68030
    movec vbr,a0
;Illegal instruction and line-F, the two a CPU without these registers raises at the first of them; every register is read before any is written, so a trap changes nothing but CACR.
    move.l 4*4(a0),-(sp)
    move.l 11*4(a0),-(sp)
    lea .trap(pc),a5
    move.l a5,4*4(a0)
    move.l a5,11*4(a0)
    movec cacr,d1
    move.l d1,-(sp)
    move.l #$0808,d1
    movec d1,cacr
    movea.l sp,a5
    lea -32(sp),sp
    pmove tc,(sp)
    pmove tt0,4(sp)
    pmove tt1,8(sp)
    pmove crp,12(sp)
    pmove srp,20(sp)
    clr.l 28(sp)
    pmove 28(sp),tc
    pmove 28(sp),tt0
    pmove 28(sp),tt1
    move.l a1,-(sp)
    move.l #$80000002,-(sp)
    pmove (sp),crp
    pmove (sp),srp
    addq.l #8,sp
    move.l #KICKMMU_TC,-(sp)
    pmove (sp),tc
    move.l (a2),d1
    clr.l (sp)
    pmove (sp),tc
    addq.l #4,sp
    cmpi.l #MMUTEST_PATB,d1
    bne.b .restore
    moveq #1,d0
.restore
;A root pointer nobody loaded since the reset reads back with an invalid descriptor type, and loading one is an MMU configuration exception: ours stays, harmless with TC off.
    moveq #3,d1
    and.l 20(sp),d1
    beq.b .nosrp
    pmove 20(sp),srp
.nosrp
    moveq #3,d1
    and.l 12(sp),d1
    beq.b .nocrp
    pmove 12(sp),crp
.nocrp
    pmove 8(sp),tt1
    pmove 4(sp),tt0
    pmove (sp),tc
    lea 32(sp),sp
.cacr
    move.l (sp)+,d1
    ori.w #$0808,d1
    movec d1,cacr
    machine 68000
    move.l (sp)+,11*4(a0)
    move.l (sp)+,4*4(a0)
    rte
;Frame formats differ between these CPUs, so the frame is dropped, never read: back to CACR and the vectors with d0 still 0.
.trap
    movea.l a5,sp
    bra.b .cacr
