;dos 37.44 and 37.45: the routine behind Open() makes a BSTR of the path and ends it with a NUL stored at 1+length, taking the length byte sign-extended.
;A path of 128 to 255 characters therefore stores that zero 1 to 128 bytes before its buffer: in the previous block, or in the size longword AllocVec() keeps in front of it, or over the length byte itself.
;Open() calls it as `bsr body; move.l d0,d1; rts`, the other callers call it by pc-relative jsr, so only Open() can be reached: its vector gets a copy of the routine with both stores made zero-extending.
;So this fix is partial: on a mask ROM, LoadSeg(), Execute() and the other direct callers keep the fault, and only patching the image at kick time reaches them.
;The copy is relocated by hand: every pc-relative reference out of the routine goes through a jmp in a slot of the copy's own block, and the three string constants it compares against are copied into slots.
;A path of 256 or more characters fails with ERROR_INVALID_COMPONENT_NAME, since the ROM's length byte wraps and it opens the path's first (length mod 256) characters.
    ifnd _LVOOpen
_LVOOpen equ -30
    endc
DOP_BODYLEN equ $20e
DOP_SITE0 equ $5c
DOP_SITE1 equ $19a
DOP_N equ 29
DOP_SLOT equ 12
DOP_ERRSLOT equ 22
dop_pass equ PASS_DOS
dop_name:
    dc.b "dos Open() of paths over 127 characters",0
    even
;The faulty store, 10 bytes, at both of its places in the body: the length taken as a signed byte, and a zero put one past it.
dop_sig:
    dc.w DOP_SITE0,10,DOP_SITE1,10,0,0
    dc.l $0b8ad449
;Each reference out of the routine: its offset and its opcode, jsr or bsr (a slot jumps to the target) or lea (a slot holds the string).
dop_table:
    dc.w $018,$4eba,$02a,$4eba,$030,$4eba,$03e,$4eba,$052,$4eba,$06c,$6100,$07c,$41fa,$08e,$41fa
    dc.w $094,$4eba,$09c,$4eba,$0a8,$41fa,$0ae,$4eba,$0d4,$4eba,$10a,$4eba,$116,$4eba,$156,$4eba
    dc.w $166,$4eba,$17a,$4eba,$188,$4eba,$192,$4eba,$1aa,$4eba,$1b0,$4eba,$1b8,$4eba,$1c2,$4eba
    dc.w $1ce,$4eba,$1dc,$4eba,$1ec,$4eba,$1f6,$4eba,$1fe,$4eba
;The vector's code, copied to the block's start; the routine's copy follows it at dop_codeend.
dop_code:
    movea.l d1,a0
    move.w #255,d0
.len
    tst.b (a0)+
    dbeq d0,.len
    bne.b .long
    bsr.w dop_codeend
    move.l d0,d1
    rts
.long
    moveq.l #105,d0
    add.l d0,d0
    bsr.w dop_codeend+DOP_BODYLEN+DOP_ERRSLOT*DOP_SLOT
    moveq.l #0,d0
    move.l d0,d1
    rts
dop_codeend:
dop_gate:
    lea.l dosname(pc),a1
    bsr rf_findlib
    beq.b .absent
    move.l #(37<<16)|44,d0
    move.l #(37<<16)|45,d1
    bsr rf_window
    bne.b .done
    lea.l dosname(pc),a1
    bsr rf_findlib
    bsr.b dop_find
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
;a0 = dos.library: Z set when its Open() is the ROM's, `bsr body` then the move and rts, and the body has the faulty stores and every reference where the table says; a3 = the body. Changes d0-d2/a0-a2.
dop_find:
    move.w #_LVOOpen,d0
    bsr rf_target
    beq.b .no
    movea.l a0,a2
    cmpi.w #$6100,(a2)
    bne.b .no
    cmpi.l #$22004e75,4(a2)
    bne.b .no
    move.w 2(a2),d0
    ext.l d0
    lea.l 2(a2,d0.l),a3
    movea.l a3,a0
    lea.l dop_sig(pc),a1
    bsr rf_sig
    bne.b .no
    lea.l dop_table(pc),a2
    moveq.l #DOP_N-1,d2
.ref
    move.w (a2)+,d0
    move.w (a2)+,d1
    cmp.w 0(a3,d0.w),d1
    dbne d2,.ref
    bne.b .no
    moveq.l #0,d0
    rts
.no
    moveq.l #1,d0
    rts
dop_install:
    lea.l dosname(pc),a1
    bsr rf_findlib
    bsr.b dop_find
    bne.w .nomem
    move.l #dop_codeend-dop_code+DOP_BODYLEN+DOP_N*DOP_SLOT,d0
    bsr rf_alloc
    beq.b .nomem
    movea.l a0,a2
    lea.l dop_code(pc),a0
    movea.l a2,a1
    move.l #dop_codeend-dop_code,d0
    jsr _LVOCopyMem(a6)
    movea.l a3,a0
    lea.l dop_codeend-dop_code(a2),a1
    move.l #DOP_BODYLEN,d0
    jsr _LVOCopyMem(a6)
    lea.l dop_codeend-dop_code+DOP_SITE0(a2),a0
    bsr.b .store
    lea.l dop_codeend-dop_code+DOP_SITE1(a2),a0
    bsr.b .store
    lea.l dop_table(pc),a4
    lea.l dop_codeend-dop_code+DOP_BODYLEN(a2),a0
    move.l a0,d6
    moveq.l #DOP_N-1,d7
.ref
    move.w (a4)+,d2
    move.w (a4)+,d3
    lea.l 0(a3,d2.w),a0
    move.w 2(a0),d4
    ext.l d4
    lea.l 2(a0,d4.l),a1
    movea.l d6,a0
    cmpi.w #$41fa,d3
    beq.b .string
    move.w #$4ef9,(a0)+
    move.l a1,(a0)
    bra.b .reloc
.string
    moveq.l #9,d1
.copy
    move.b (a1)+,(a0)+
    dbra d1,.copy
.reloc
    lea.l dop_codeend-dop_code+2(a2,d2.w),a0
    move.l d6,d1
    sub.l a0,d1
    move.w d1,(a0)
    addi.l #DOP_SLOT,d6
    dbra d7,.ref
    lea.l dosname(pc),a1
    bsr rf_findlib
    movea.l a0,a1
    move.l a2,d0
    movea.w #_LVOOpen,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;a0 = a copy of one of the stores: moveq #0,d0; move.b (a0),d0; nop in place of the move, the two extensions.
.store
    move.w #$7000,(a0)+
    move.w #$1010,(a0)+
    move.w #$4e71,(a0)
    rts
