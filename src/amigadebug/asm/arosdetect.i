;Positive AROS identification for the tools that must choose a stub layout, included rather than linked because each of these assembles to its own standalone binary.
;It has to be positive: "the scan found neither Commodore debugger" is an ABSENCE, and would be just as true of any ROM we do not happen to know.
;exec's lib_IdString carries AROS's target triplet. Verified 2026-09-03 against the running machine and against every Commodore-lineage ROM in scratch: 33.192, 34.2, 37.132, 39.47, 40.10 and Hyperion 47.10 all begin "exec " and none contains "amiga-m68k", while AROS answers "exec.library amiga-m68k 51.8 (31.8.2026)".
;*** INCLUDE THIS AT THE END OF A TOOL, NEVER AT THE TOP. Unlike stublayout.i, which is only equates, this emits CODE: included before the entry point it becomes the entry point.
;Note the string AROS does NOT contain: "AROS". Matching that would find nothing.
;lib_Version would also separate them today, 51 against a highest-seen 47, but a bare number is a weaker promise about ROMs that do not exist yet.
LIB_IDSTRING equ 24
AROSIDSPAN equ 64 ;the triplet sits well inside this, and the search stops at the string's NUL anyway
isaros: ;Z set and d0 zero when this is AROS, Z clear and d0 -1 otherwise. Registers are all given back.
    movem.l d1-d2/a0-a2,-(sp)
    movea.l 4.w,a0
    movea.l LIB_IDSTRING(a0),a0
    move.l a0,d0
    beq.b .no ;a library with no id string is not one of ours to recognise
    moveq #AROSIDSPAN-1,d2
.outer
    tst.b (a0)
    beq.b .no
    movea.l a0,a1
    lea.l arostag(pc),a2
.inner
    move.b (a2)+,d1
    beq.b .yes ;reached the tag's terminator, so every byte of it matched
    cmp.b (a1)+,d1
    beq.b .inner
    addq.l #1,a0 ;a1 may have walked past the id string's own NUL, which simply fails the compare
    dbra d2,.outer
.no
    moveq #-1,d0
    bra.b .out
.yes
    moveq #0,d0
.out
    tst.l d0 ;movem leaves the flags alone, so the caller can branch on Z straight after the rts
    movem.l (sp)+,d1-d2/a0-a2
    rts
arostag:
    dc.b "amiga-m68k",0
    even
