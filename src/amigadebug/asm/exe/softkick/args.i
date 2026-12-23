;The command line, parsed by hand since 1.3 has no ReadArgs: words split at blanks, a quoted word kept whole, KEY=value taken as two words.
;a0 = the line and d0 its length, as the CLI hands them over; fills g_argv and g_argc.
tokenize:
    movem.l d2/a2,-(sp)
    lea.l g_argbuf(a5),a1
    lea.l g_argv(a5),a2
    moveq.l #0,d2
    cmpi.l #ARGSIZE/2-1,d0
    bhi.b .toolong
.skip
    subq.l #1,d0
    bmi.b .done
    move.b (a0)+,d1
    cmpi.b #' ',d1
    beq.b .skip
    cmpi.b #9,d1
    beq.b .skip
    cmpi.b #10,d1
    beq.b .done
    tst.b d1
    beq.b .done
.start
    cmpi.w #MAXARGS,d2
    bhs.b .toomany
    move.l a1,(a2)+
    addq.w #1,d2
    cmpi.b #'"',d1
    beq.b .quoted
.word
    move.b d1,(a1)+
    subq.l #1,d0
    bmi.b .end
    move.b (a0)+,d1
    cmpi.b #' ',d1
    beq.b .ended
    cmpi.b #9,d1
    beq.b .ended
    cmpi.b #10,d1
    beq.b .end
    tst.b d1
    beq.b .end
    cmpi.b #'=',d1
    bne.b .word
    bra.b .ended
.quoted
    subq.l #1,d0
    bmi.b .end
    move.b (a0)+,d1
    cmpi.b #'"',d1
    beq.b .ended
    cmpi.b #10,d1
    beq.b .end
    move.b d1,(a1)+
    bra.b .quoted
.ended
    clr.b (a1)+
    bra.b .skip
.end
    clr.b (a1)+
.done
    move.w d2,g_argc(a5)
    movem.l (sp)+,d2/a2
    rts
.toomany
    lea.l toomanymsg(pc),a0
    bra refuse0
.toolong
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l #ARGSIZE/2-1,(a1)
    lea.l toolongmsg(pc),a0
    bra refuseargs
;a0 and a1 = two NUL-ended words; Z set when they are equal, ASCII case ignored.
sameword:
.byte
    move.b (a0)+,d0
    move.b (a1)+,d1
    cmpi.b #'a',d0
    blo.b .zero
    cmpi.b #'z',d0
    bhi.b .zero
    subi.b #32,d0
.zero
    cmpi.b #'a',d1
    blo.b .one
    cmpi.b #'z',d1
    bhi.b .one
    subi.b #32,d1
.one
    cmp.b d0,d1
    bne.b .differ
    tst.b d0
    bne.b .byte
.differ
    rts
;a0 = a word; d0 = its value, decimal, $hex or 0xhex, with an optional '-'; d1 = -1 when it was a number, 0 when it was not.
number:
    movem.l d2-d4,-(sp)
    moveq.l #0,d0
    moveq.l #0,d3
    cmpi.b #'-',(a0)
    bne.b .base
    addq.l #1,a0
    moveq.l #1,d3
.base
    moveq.l #10,d2
    cmpi.b #'$',(a0)
    bne.b .zerox
    addq.l #1,a0
    moveq.l #16,d2
    bra.b .first
.zerox
    cmpi.b #'0',(a0)
    bne.b .first
    move.b 1(a0),d1
    ori.b #$20,d1
    cmpi.b #'x',d1
    bne.b .first
    addq.l #2,a0
    moveq.l #16,d2
.first
    tst.b (a0)
    beq.b .bad
.digit
    moveq.l #0,d1
    move.b (a0)+,d1
    beq.b .good
    subi.b #'0',d1
    cmpi.b #9,d1
    bls.b .add
    ori.b #$20,d1
    subi.b #'a'-'0',d1
    bmi.b .bad
    addi.b #10,d1
    cmp.b d2,d1
    bhs.b .bad
.add
    cmp.b d2,d1
    bhs.b .bad
    move.l d0,d4
    cmpi.b #16,d2
    beq.b .sixteen
    add.l d0,d0
    lsl.l #3,d4
    add.l d4,d0
    bra.b .digitin
.sixteen
    lsl.l #4,d0
.digitin
    add.l d1,d0
    bra.b .digit
.good
    tst.w d3
    beq.b .positive
    neg.l d0
.positive
    moveq.l #-1,d1
    movem.l (sp)+,d2-d4
    rts
.bad
    moveq.l #0,d1
    movem.l (sp)+,d2-d4
    rts
;a0 = the verb's option table, d0 = the globals offset of its one positional word, or -1 for none. Fills the options from the words after the verb, and refuses a word it does not know.
;An entry is a kind byte, a pad byte, the word offset in the globals, then the keyword in capitals, NUL-ended and padded even; a zero kind ends the table.
parseopts:
    movem.l d2-d4/a2-a4,-(sp)
    movea.l a0,a3
    move.l d0,d4
    lea.l g_argv+4(a5),a2
    move.w g_argc(a5),d2
    subq.w #1,d2
.next
    subq.w #1,d2
    bmi .parsed
    movea.l (a2)+,a4
    movea.l a3,a0
.entry
    tst.b (a0)
    beq.b .positional
    move.l a0,d3
    movea.l a4,a1
    addq.l #4,a0
    bsr sameword
    beq.b .found
    movea.l d3,a0
    addq.l #4,a0
.name
    tst.b (a0)+
    bne.b .name
    move.l a0,d0
    addq.l #1,d0
    bclr.l #0,d0
    movea.l d0,a0
    bra.b .entry
.found
    movea.l d3,a0
    move.w 2(a0),d1
    move.b (a0),d0
    cmpi.b #OPT_SWITCH,d0
    bne.b .valued
    move.w #1,0(a5,d1.w)
    bra.b .next
.valued
    subq.w #1,d2
    bmi.b .novalue
    movea.l (a2)+,a1
    cmpi.b #OPT_NUMBER,d0
    bne.b .text
    move.l d1,d3
    movea.l a1,a0
    move.l a1,-(sp)
    bsr number
    movea.l (sp)+,a1
    tst.l d1
    beq.b .notnumber
    move.l d0,0(a5,d3.w)
    move.w #1,4(a5,d3.w)
    bra .next
.text
    cmpi.b #OPT_MULTI,d0
    beq.b .multi
    move.l a1,0(a5,d1.w)
    bra .next
.multi
    move.w MAXPATCH*4(a5,d1.w),d0
    cmpi.w #MAXPATCH,d0
    bhs.b .toomanyfiles
    addq.w #1,MAXPATCH*4(a5,d1.w)
    lsl.w #2,d0
    add.w d0,d1
    move.l a1,0(a5,d1.w)
    bra .next
.positional
    tst.l d4
    bmi.b .unknown
    btst.l #30,d4
    bne.b .many
    tst.l 0(a5,d4.w)
    bne.b .unknown
    move.l a4,0(a5,d4.w)
    bra .next
.many
    move.w MAXPATCH*4(a5,d4.w),d0
    cmpi.w #MAXPATCH,d0
    bhs.b .toomanynames
    addq.w #1,MAXPATCH*4(a5,d4.w)
    lsl.w #2,d0
    add.w d4,d0
    move.l a4,0(a5,d0.w)
    bra .next
.parsed
    movem.l (sp)+,d2-d4/a2-a4
    rts
.unknown
    move.l a4,-(sp)
    lea.l unknownmsg(pc),a0
    movea.l sp,a1
    bra refuse
.novalue
    move.l a4,-(sp)
    lea.l novaluemsg(pc),a0
    movea.l sp,a1
    bra refuse
.notnumber
    move.l a1,-(sp)
    move.l a4,-(sp)
    lea.l notnumbermsg(pc),a0
    movea.l sp,a1
    bra refuse
.toomanynames
    pea.l MAXPATCH.w
    move.l g_argv(a5),-(sp)
    lea.l toomanynamesmsg(pc),a0
    movea.l sp,a1
    bra refuse
.toomanyfiles
    pea.l MAXPATCH.w
    move.l a4,-(sp)
    lea.l toomanyfilesmsg(pc),a0
    movea.l sp,a1
    bra refuse
toomanymsg:
    dc.b "too many words on the command line",10,0
toolongmsg:
    dc.b "the command line is %ld characters, and softkick reads %ld",10,0
unknownmsg:
    dc.b "%s is not an option of this verb",10,0
novaluemsg:
    dc.b "%s needs a value after it",10,0
notnumbermsg:
    dc.b "%s takes a number, decimal, $hex or 0xhex, not %s",10,0
toomanynamesmsg:
    dc.b "%s takes at most %ld names in one run",10,0
toomanyfilesmsg:
    dc.b "%s can be given at most %ld times",10,0
    even
