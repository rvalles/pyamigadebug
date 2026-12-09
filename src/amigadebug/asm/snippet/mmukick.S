;mmukick: the first bytes of the 4K MMU area a 68030 kick puts directly below its image, the map at KICKMMU_MAP and the tables from KICKMMU_ROOT.
;It starts as the image's header with the jmp pointed at entry, so the stub's own check, version test and jmp 2(base) take the area and the image as one.
;Nothing here is written once armed: the kicker fills the fields and the map, buildtables writes the tables, and every descriptor carries used and modified already.
    include "stublayout.i"
start:
    ds.b KICKMMU_HEADERSIZE
km_crp:
    dc.l 0,0 ;$80000002 and the root, loaded as SRP too since the TC enables a supervisor root
km_tc:
    dc.l 0
km_continue:
    dc.l 0 ;where the image goes on, past the first instruction its entry had
km_sp:
    dc.l 0 ;the stack that instruction set, or zero
km_reset:
    dc.l 0 ;the socket ROM's own reset
km_block:
    dc.l 0 ;the kick block, which a1 holds at the stub's handover
km_zero:
    dc.l 0
;A bra.w spelt out, so that vasm can neither shrink it nor leave the offsets behind it unsettled when the checks below are made.
build:
    dc.w $6000,buildtables-build-2
;A reboot that jumps to the entry the header names less 2, where an image keeps the reset before it, lands here.
    nop
entry:
    ifne km_crp-start-KICKMMU_OFF_CRP
    fail "km_crp is not at KICKMMU_OFF_CRP"
    endif
    ifne km_tc-start-KICKMMU_OFF_TC
    fail "km_tc is not at KICKMMU_OFF_TC"
    endif
    ifne km_continue-start-KICKMMU_OFF_CONTINUE
    fail "km_continue is not at KICKMMU_OFF_CONTINUE"
    endif
    ifne km_sp-start-KICKMMU_OFF_SP
    fail "km_sp is not at KICKMMU_OFF_SP"
    endif
    ifne km_reset-start-KICKMMU_OFF_RESET
    fail "km_reset is not at KICKMMU_OFF_RESET"
    endif
    ifne km_block-start-KICKMMU_OFF_BLOCK
    fail "km_block is not at KICKMMU_OFF_BLOCK"
    endif
    ifne entry-start-KICKMMU_ENTRY
    fail "entry is not at KICKMMU_ENTRY"
    endif
    ifne build-start-KICKMMU_BUILD
    fail "build is not at KICKMMU_BUILD"
    endif
    move.w #$2700,sr
;The stub hands over with a1 the block and sp $400 (coldkick.S's last two instructions); any other arrival is one of the image's reboots.
    cmpa.l km_block(pc),a1
    bne.b reboot
    cmpa.w #$400,sp
    bne.b reboot
    lea start(pc),a1
    machine 68030
    pmove km_zero-start(a1),tt0
    pmove km_zero-start(a1),tt1
;Both caches clear and off: they are tagged by logical address and may hold the socket ROM's lines at the window's.
    move.l #$0808,d0
    movec d0,cacr
    pmove km_crp-start(a1),srp
    pmove km_crp-start(a1),crp
    pmove km_tc-start(a1),tc
    move.l km_sp-start(a1),d0
    beq.b .nosp
    movea.l d0,sp
.nosp
    movea.l km_continue-start(a1),a0
    jmp (a0)
;Translation off before the socket ROM's reset, so no RESET ever runs translated: a RESET leaves the MMU as it was, and /OVL then hides chip.
reboot:
    lea start(pc),a1
    pmove km_zero-start(a1),tc
    pmove km_zero-start(a1),tt0
    pmove km_zero-start(a1),tt1
    move.l #$0808,d0
    movec d0,cacr
    machine 68000
    movea.l km_reset-start(a1),a0
    jmp (a0)
;Both kickers run this where the area lies, a0 the area: the tables from the map's (logical, physical, length) triples of whole 256K stretches, each write protected, ended by a zero length.
;In the host's order (softkick.py mmutables), so the two agree byte for byte: the root, the low 16 MB's table, each triple, then the area's own stretch in 1K pages, its four protected.
;d0 = 0, or -1 when the map would need a fourth table of 256K stretches. Keeps d2-d7/a2-a6.
buildtables:
    movem.l d2-d5/a1-a3,-(sp)
    lea KICKMMU_ROOT(a0),a2
    movea.l a2,a3
    move.w #(KICKMMU_SIZE-KICKMMU_ROOT)/4-1,d0
.clear
    clr.l (a3)+
    dbra d0,.clear
    movea.l a2,a3
    moveq #$19,d0
    move.w #255,d1
.root
    move.l d0,(a3)+
    add.l #$01000000,d0
    dbra d1,.root
    move.w #KICKMMU_LOWTABLE,d4
    moveq #0,d2
    bsr.b table
    lea KICKMMU_MAP(a0),a1
.triple
    move.l 8(a1),d5
    beq.b .pages
    move.l (a1)+,d2
    move.l (a1)+,d3
    addq.l #4,a1
.stretch
    bsr.b table
    bmi.b .out
    bsr.b index
    moveq #$1D,d1
    or.l d3,d1
    move.l d1,(a3,d0.w)
    move.l #$40000,d0
    add.l d0,d2
    add.l d0,d3
    sub.l d0,d5
    bne.b .stretch
    bra.b .triple
.pages
    lea KICKMMU_PAGETABLE(a0),a3
    move.l a0,d1
    and.l #$FFFC0000,d1
    moveq #$19,d0
    or.l d0,d1
    move.w #255,d0
.page
    move.l d1,(a3)+
    add.l #$400,d1
    dbra d0,.page
;The area's own pages write protected, from the one (area & $3FFFF) >> 10 indexes.
    move.l a0,d0
    and.l #$3FFFF,d0
    lsr.l #8,d0
    lea KICKMMU_PAGETABLE(a0),a3
    adda.w d0,a3
    moveq #KICKMMU_SIZE/1024-1,d0
.protect
    or.b #4,3(a3)
    addq.l #4,a3
    dbra d0,.protect
    move.l a0,d2
    bsr.b table
    bmi.b .out
    bsr.b index
    move.l a0,d1
    add.l #KICKMMU_PAGETABLE,d1
    or.b #$0A,d1
    move.l d1,(a3,d0.w)
    moveq #0,d0
.out
    movem.l (sp)+,d2-d5/a1-a3
    tst.l d0
    rts
;d2 = an address: d0 = its 256K stretch's place in a table of them.
index:
    move.l d2,d0
    swap d0
    lsr.w #2,d0
    and.w #63,d0
    add.w d0,d0
    add.w d0,d0
    rts
;d2 = an address: a3 = the table of 256K stretches of its 16 MB, made on first use and entered in the root at a2, from d4, the next free one's offset. d0 = 0, or -1 with N set when all three are taken.
table:
    move.l d2,d0
    rol.l #8,d0
    and.w #$FF,d0
    add.w d0,d0
    add.w d0,d0
    move.l (a2,d0.w),d1
    btst #1,d1
    beq.b .new
    and.w #$FFF0,d1
    movea.l d1,a3
    moveq #0,d0
    rts
.new
    cmp.w #KICKMMU_AREATABLE+$100,d4
    bhs.b .full
    lea (a0,d4.w),a3
    move.l a3,d1
    or.b #$0A,d1
    move.l d1,(a2,d0.w)
    add.w #$100,d4
    move.l d2,d1
    and.l #$FF000000,d1
    or.b #$19,d1
    moveq #63,d0
.fill
    move.l d1,(a3)+
    add.l #$40000,d1
    dbra d0,.fill
    lea -256(a3),a3
    moveq #0,d0
    rts
.full
    moveq #-1,d0
    rts
