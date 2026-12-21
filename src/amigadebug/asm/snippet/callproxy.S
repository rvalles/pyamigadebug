;Library calls and memory access for the host by framed requests over Paula, so a session pays a few milliseconds a request instead of a debugger round trip.
;Entered as a call: d0.w its SERPER, d0.hw the debugger's; d1 the payload limit; d2 the build's key, which greetings and PING carry; a0 crc32.o; a1 the workspace, W_FRAME+8 plus the limit; a2 the first of crc32.o's four tables.
;Or by setrbf at wake, with a1 a workspace a call has filled in: it greets with a WAKE frame at the debugger's rate and stays there until RATE; EXIT or DEBUG go back to setrbf, DEBUG with d0 set so setrbf calls Debug().
;Or by a run's exit, with a0 that run's record besides and the program's return code in d0: it greets with a HOOK frame from the exiting program's own context, and answers its caller as it answers setrbf.
;Frames both ways: SYNC, SEQ, CODE, LEN.w, LEN bytes, then CRC-32 (crc32.o's) of SEQ through the payload. EXIT returns through the call's pad at the debugger's rate, with d0-a6 from W_REGS.
SYNCREQ equ $A5
SYNCREP equ $5A
CMD_PING equ 0
CMD_CALL equ 1
CMD_READ8 equ 2
CMD_READ16 equ 3
CMD_READ32 equ 4
CMD_WRITE8 equ 5
CMD_WRITE16 equ 6
CMD_WRITE32 equ 7
CMD_EXIT equ 8
CMD_DEBUG equ 9
CMD_RATE equ 10
CMD_PUT equ 11
REP_OK equ 0
REP_ACCEPTED equ 1
REP_NAK equ 2
REP_BADCMD equ 3
REP_WAKE equ 4
REP_HOOK equ 5
PROTOCOL equ 0
;setrbf's magic byte, which a proxy still waiting for its first request answers by greeting again.
MAGIC equ $ED
GREET_WAKE equ 1
GREET_HOOK equ 2
;VHPOSR bit-7 flips allowed between two bytes of a frame: two a frame, so about a second on PAL and 0.8 on NTSC, whatever the CPU.
DEADLINE equ 100
;Such flips spent listening at the debugger's rate for a host gone back to it: 3s on PAL, 2.5 on NTSC and 1.25 on a 31 kHz screen of 525 lines, which must outlast the second between two of the host's F's.
AWAY equ 300
W_SERPER equ 0
;The SERPER hunted at: the call's own, the debugger's when greeted, then RATE's.
W_RATE equ 2
W_LIMIT equ 4
W_CRC equ 8
W_REGS equ 12
W_WOKEN equ 72
;The line is a conversation's from an entry to its way out, which a run's exit waits for.
W_BUSY equ 73
;Which greeting the magic byte repeats, until the first request clears it.
W_GREET equ 74
W_LASTSEQ equ 75
W_RECORD equ 76
;Set by the host that launches this build, so a host can tell its own proxy from another build's by what it answers.
W_KEY equ 80
;The first of crc32.o's four tables, which a READ8's answer takes its CRC through a byte at a time.
W_TABLE equ 84
W_FRAME equ 88
_LVODisable equ -120
_LVOEnable equ -126
;Offsets from a6 = SERDATR, $DFF018.
SERDAT equ 24
SERPER equ 26
INTREQ equ 132
VHPOSR equ -18
;The byte in d1 taken into the CRC in d5 through the table at a2; d3 is lost.
crc macro
    rol.l #8,d5
    moveq #0,d3
    move.b d1,d3
    eor.b d5,d3
    clr.b d5
    add.w d3,d3
    add.w d3,d3
    move.l 0(a2,d3.w),d3
    eor.l d3,d5
    endm
callproxy:
    bra.s call
;setrbf's entry and a run's exit's, 2 and 6 bytes in as callproxy.py's WAKEOFF and HOOKOFF have them: jmp d16(pc) written as data, a size -phxass cannot change.
wakeentry:
    dc.w $4EFA,wake-wakeentry-2
hookentry:
    dc.w $4EFA,hook-hookentry-2
call:
    movea.l a1,a5
    move.l a0,W_CRC(a5)
    move.l d1,W_LIMIT(a5)
    move.l d2,W_KEY(a5)
    move.l a2,W_TABLE(a5)
    clr.b W_LASTSEQ(a5)
    sf W_WOKEN(a5)
    sf W_GREET(a5)
    st W_BUSY(a5)
;The debugger's SERPER and ours, as d0 holds them.
    move.l d0,W_SERPER(a5)
    lea.l $DFF018,a6
.tsre
    btst #12,(a6) ;SERDATR TSRE, as we change serper
    beq.s .tsre
    move.w d0,SERPER(a6)
;Any byte, as floppyxfer's start: one sent before the rate changed arrives garbled and still counts.
.start
    btst #14,(a6) ;SERDATR RBF
    beq.s .start
    move.w #$0800,INTREQ(a6)
    move.w #$0100|SYNCREP,d1
    bsr sendbyte
hunt:
    move.w (a6),d1
    btst #14,d1
    beq.s hunt
    move.w #$0800,INTREQ(a6)
    cmp.b #SYNCREQ,d1
    beq.s .frame
;A host that came after the greeting asks for it with the byte it wakes setrbf by; once a request has come that byte is line noise again.
    cmp.b #MAGIC,d1
    beq.s .magic
    and.w #$01FF,d1
    bne.s hunt
    bra away
.magic
    tst.b W_GREET(a5)
    beq.s hunt
    bsr greet
    bra.s hunt
.frame
    lea.l W_FRAME(a5),a0
    bsr recvframe
    bne.s hunt
    moveq #0,d0
    move.w W_FRAME+2(a5),d0
    lea.l W_FRAME(a5),a0
    addq.l #4,d0
    movea.l W_CRC(a5),a2
    jsr (a2)
    moveq #3,d2
.crc
    rol.l #8,d0
    cmp.b (a0)+,d0
    bne.s nak
    dbra d2,.crc
    moveq #0,d0
    move.b W_FRAME+1(a5),d0
    cmp.b #CMD_PUT,d0
    bhi.s badcmd
    sf W_GREET(a5)
;Every request run moves the number on, so a new one 255 requests later cannot pass for a retry.
    move.b W_LASTSEQ(a5),d3
    move.b W_FRAME(a5),W_LASTSEQ(a5)
    add.w d0,d0
    move.w .table(pc,d0.w),d0
    jmp .table(pc,d0.w)
.table
    dc.w doping-.table,docall-.table,doread8-.table,doread16-.table,doread32-.table,dowrite8-.table,dowrite16-.table,dowrite32-.table,doexit-.table,dodebug-.table,dorate-.table,doput-.table
nak:
    moveq #REP_NAK,d0
    bra.s empty
badcmd:
    moveq #REP_BADCMD,d0
    bra.s empty
done:
    moveq #REP_OK,d0
empty:
    moveq #0,d2
answer:
    bsr reply
    bra.s hunt
;setrbf's entry. Disabled here as a session's attach Disables, so the frames keep up at the snippet rate.
wake:
    movem.l d2-d7/a2-a6,-(sp)
    movea.l a1,a5
    movea.l $4.w,a6
    jsr _LVODisable(a6)
    moveq #GREET_WAKE,d0
    bra.s greeted
;A run's exit: the return code goes into the record's first longword, which the greeting carries and the caller reloads.
;A conversation whose call is waiting may hold the line while this program exits, and a greeting into it would be taken for that call's answer; so this waits its turn with interrupts on.
hook:
    movem.l d2-d7/a2-a6,-(sp)
    movea.l a1,a5
    movea.l a0,a4
    move.l d0,(a4)
    movea.l $4.w,a6
.turn
    jsr _LVODisable(a6)
    tst.b W_BUSY(a5)
    beq.s .ours
    jsr _LVOEnable(a6)
    moveq #-1,d0
.spin
    dbra d0,.spin
    bra.s .turn
.ours
    move.l a4,W_RECORD(a5)
    moveq #GREET_HOOK,d0
greeted:
    move.b d0,W_GREET(a5)
    st W_BUSY(a5)
    lea.l $DFF018,a6
    clr.b W_LASTSEQ(a5)
    st W_WOKEN(a5)
.tsre
    btst #12,(a6)
    beq.s .tsre
    move.w W_SERPER(a5),SERPER(a6)
    move.w W_SERPER(a5),W_RATE(a5)
    bsr.s greet
    bra hunt
;A frame the host did not ask for, so its number is 0: who this is, and from a run's exit that run's record and the return code in it.
greet:
    clr.b W_FRAME(a5)
    bsr.s ident
    moveq #REP_WAKE,d0
    moveq #14,d2
    cmpi.b #GREET_HOOK,W_GREET(a5)
    bne.s .send
    movea.l W_RECORD(a5),a0
    move.l a0,W_FRAME+18(a5)
    move.l (a0),W_FRAME+22(a5)
    moveq #REP_HOOK,d0
    moveq #22,d2
.send
    bra reply
;What a greeting and a PING's answer begin with: PROTOCOL, the limit, the workspace and the build's key.
ident:
    move.w #PROTOCOL,W_FRAME+4(a5)
    move.l W_LIMIT(a5),W_FRAME+6(a5)
    move.l a5,W_FRAME+10(a5)
    move.l W_KEY(a5),W_FRAME+14(a5)
    rts
;a0 = W_FRAME: the header, then LEN+4 more bytes for the payload and its CRC. Z clear when the line went quiet first or LEN is over the limit. Uses d1-d6.
;Reading SERDATR and clearing RBF has to fit a byte time at serper 6, 140 cycles of a 7 MHz 68000: about 120 at worst here, the header-to-payload turn included, which a second bsr would push past it.
recvframe:
    move.w #DEADLINE,d3
    move.b VHPOSR(a6),d4
    moveq #4,d2
    moveq #0,d6
.loop
    move.w (a6),d1
    btst #14,d1
    bne.s .got
    move.b VHPOSR(a6),d5
    eor.b d5,d4
    bpl.s .same
    subq.w #1,d3
    beq.s .late
.same
    move.b d5,d4
    bra.s .loop
.got
    move.w #$0800,INTREQ(a6)
    move.b d1,(a0)+
    move.w #DEADLINE,d3
    subq.w #1,d2
    bne.s .loop
    not.b d6
    beq.s .whole
    move.w -2(a0),d2
    cmp.w W_LIMIT+2(a5),d2
    bhi.s .late
    addq.w #4,d2
    bra.s .loop
.whole
    rts
.late
    moveq #-1,d3
    rts
;d1.w = $0100|byte.
sendbyte:
    btst #13,(a6) ;SERDATR TBE
    beq.s sendbyte
    move.w d1,SERDAT(a6)
    rts
;d0.b = the code, d2.w = the payload's length, the payload already at W_FRAME+4 and the request's SEQ still at W_FRAME.
reply:
    move.b d0,W_FRAME+1(a5)
    move.w d2,W_FRAME+2(a5)
    lea.l W_FRAME(a5),a0
    moveq #0,d0
    move.w d2,d0
    addq.l #4,d0
    movea.l W_CRC(a5),a2
    jsr (a2)
    move.l d0,d6
    move.w #$0100|SYNCREP,d1
    bsr.s sendbyte
    lea.l W_FRAME(a5),a0
    move.w W_FRAME+2(a5),d2
    addq.w #3,d2
.out
    move.w #$0100,d1
    move.b (a0)+,d1
    bsr.s sendbyte
    dbra d2,.out
    moveq #3,d2
.crc
    rol.l #8,d6
    move.w #$0100,d1
    move.b d6,d1
    bsr.s sendbyte
    dbra d2,.crc
    rts
;A host that comes upon a proxy in the middle of another's conversation learns from this whether it is a woken one, which it can take over.
doping:
    bsr ident
    move.b W_WOKEN(a5),W_FRAME+18(a5)
    clr.b W_FRAME+19(a5)
    moveq #REP_OK,d0
    moveq #16,d2
    bra.s answer
;The memory sent from where it lies, the answer's CRC-32 taken as each byte goes, in the clocks the loop would wait for the transmitter: a copy into the frame and a pass of crc32.o's over it cost a 68000 77 clocks a byte beside the line's 140.
;The request: the address, the length as a word (to 65535, whatever the limit), the form as a byte (0 the bytes as they lie) and the escape as a byte.
;The escape form: a byte as itself, all but the escape; the escape, a count n of 1 to 255 and a byte for that byte n + 3 times; the escape and 0 for the escape itself. LEN and the CRC are the memory's own in either form.
;The CRC is kept byte-reversed, as crc32sliced.i keeps it, and the table's entries are byte-reversed too.
doread8:
    move.b #REP_OK,W_FRAME+1(a5)
    move.w W_FRAME+8(a5),W_FRAME+2(a5)
    movea.l W_TABLE(a5),a2
    move.w #$0100|SYNCREP,d1
    bsr sendbyte
    moveq #-1,d5
    lea.l W_FRAME(a5),a0
    moveq #3,d2
.head
    move.b (a0)+,d1
    bsr sendbyte
    crc
    dbra d2,.head
    move.w W_FRAME+10(a5),d7
    movea.l W_FRAME+4(a5),a0
    moveq #0,d0
    move.w W_FRAME+2(a5),d0
    beq .trailer
    tst.b W_FRAME+10(a5)
    bne.s .escaped
    subq.w #1,d0
;124 clocks a byte on a 68000, under the 140 a character takes at serper 6
.loop
    btst #13,(a6) ;SERDATR TBE
    beq.s .loop
    move.b (a0)+,d1
    move.w d1,SERDAT(a6)
    crc
    dbra d0,.loop
    bra .trailer
.escaped
    lea.l 0(a0,d0.l),a4
;Four alike can begin below a3 only
    lea.l -3(a4),a3
.next
    cmpa.l a3,a0
    bcc .tail
    move.b (a0)+,d1
    cmp.b (a0),d1
    beq.s .pair
.lit
    crc
    cmp.b d7,d1
    beq.s .esc
.put
    bsr sendbyte
    bra.s .next
.esc
    bsr sendbyte
    clr.b d1
    bra.s .put
.pair
    cmp.b 1(a0),d1
    bne.s .lit
    cmp.b 2(a0),d1
    bne.s .lit
;Four alike from the byte before a0: counted on, to 258 in all or the end
    lea.l 3(a0),a1
    move.l a4,d3
    sub.l a1,d3
    cmpi.l #254,d3
    bls.s .capped
    move.w #254,d3
.capped
    subq.w #1,d3
    bcs.s .counted
.count
    cmp.b (a1)+,d1
    dbne d3,.count
    beq.s .counted
    subq.l #1,a1
.counted
;Every byte of the run goes into the CRC
    move.l a1,d4
    sub.l a0,d4
.runcrc
    crc
    dbra d4,.runcrc
    move.l a1,d3
    sub.l a0,d3
    subq.w #2,d3
    movea.l a1,a0
    move.b d1,d4
    move.b d7,d1
    bsr sendbyte
    move.b d3,d1
    bsr sendbyte
    move.b d4,d1
    bra.s .put
.tail
    cmpa.l a4,a0
    bcc.s .trailer
    move.b (a0)+,d1
    crc
    cmp.b d7,d1
    bne.s .last
    bsr sendbyte
    clr.b d1
.last
    bsr sendbyte
    bra.s .tail
.trailer
    ror.w #8,d5
    swap d5
    ror.w #8,d5
    not.l d5
    moveq #3,d4
.sum
    rol.l #8,d5
    move.b d5,d1
    bsr sendbyte
    dbra d4,.sum
    bra hunt
doread16:
    movea.l W_FRAME+4(a5),a1
    move.w (a1),W_FRAME+4(a5)
    moveq #REP_OK,d0
    moveq #2,d2
    bra.s answer
doread32:
    movea.l W_FRAME+4(a5),a1
    move.l (a1),W_FRAME+4(a5)
    moveq #REP_OK,d0
    moveq #4,d2
    bra.s answer
;A write or a call with the number of the request before it is a retry of one whose answer went missing: answered again, never run twice.
dowrite8:
    bsr.s again
    beq.s done
    movea.l W_FRAME+4(a5),a1
    lea.l W_FRAME+8(a5),a0
    move.w W_FRAME+2(a5),d1
    subq.w #4,d1
    bra.s .next
.copy
    move.b (a0)+,(a1)+
.next
    dbra d1,.copy
    bra.s done
dowrite16:
    bsr.s again
    beq.s done
    movea.l W_FRAME+4(a5),a1
    move.w W_FRAME+8(a5),(a1)
    bra.s done
dowrite32:
    bsr.s again
    beq.s done
    movea.l W_FRAME+4(a5),a1
    move.l W_FRAME+8(a5),(a1)
    bra.s done
;The address, the count and the bytes' CRC came checked in the frame; once ACCEPTED has told the host to go on, that many bytes come straight to their place, and are checked there.
;A write's one check, taken where the bytes lie, with no copy behind it as WRITE8's: a mismatch is a NAK, and a retry sends the bytes again, so it is run again.
doput:
    moveq #REP_ACCEPTED,d0
    moveq #0,d2
    bsr reply
    movea.l W_FRAME+4(a5),a0
    move.l W_FRAME+8(a5),d2
    bsr.s recvraw
    bne nak
    movea.l W_FRAME+4(a5),a0
    move.l W_FRAME+8(a5),d0
    movea.l W_CRC(a5),a2
    jsr (a2)
    cmp.l W_FRAME+12(a5),d0
    bne nak
    bra done
;a0 = where the bytes go, d2.l = how many: Z clear when the line went quiet first. recvframe's loop, keeping nothing but the bytes. Uses d1-d5.
recvraw:
    tst.l d2
    beq.s .whole
    move.w #DEADLINE,d3
    move.b VHPOSR(a6),d4
.loop
    move.w (a6),d1
    btst #14,d1
    bne.s .got
    move.b VHPOSR(a6),d5
    eor.b d5,d4
    bpl.s .same
    subq.w #1,d3
    beq.s .late
.same
    move.b d5,d4
    bra.s .loop
.got
    move.w #$0800,INTREQ(a6)
    move.b d1,(a0)+
    move.w #DEADLINE,d3
    subq.l #1,d2
    bne.s .loop
.whole
    rts
.late
    moveq #-1,d3
    rts
;Z set when this request's number is the one before it, which the dispatch left in d3.
again:
    cmp.b W_FRAME(a5),d3
    rts
docall:
    bsr.s again
    beq.s .result
    moveq #REP_ACCEPTED,d0
    moveq #0,d2
    bsr reply
;The workspace pointer rides the stack, since the callee may hand back any register; 8 bytes past the pad, as 1.3's Initial CLI has only 1600.
    move.l a5,-(sp)
    pea.l .back(pc)
    move.l W_FRAME+4(a5),-(sp)
    movem.l W_FRAME+8(a5),d0-d7/a0-a6
    rts
.back
    move.l a5,-(sp)
    movea.l 4(sp),a5
    movem.l d0-d7/a0-a4,W_REGS(a5)
    move.l (sp)+,W_REGS+52(a5)
    move.l a6,W_REGS+56(a5)
    addq.l #4,sp
    lea.l $DFF018,a6
.result
    lea.l W_REGS(a5),a0
    lea.l W_FRAME+4(a5),a1
    moveq #14,d0
.copy
    move.l (a0)+,(a1)+
    dbra d0,.copy
    moveq #REP_OK,d0
    moveq #60,d2
    bra answer
doexit:
    bsr.s handback
exited:
    tst.b W_WOKEN(a5)
    bne.s .woken
    sf W_BUSY(a5)
;The host writes the interrupted context's registers there first, so the frame the pad's return leaves needs no write after (#339).
    movem.l W_REGS(a5),d0-d7/a0-a6
    rts
;Woken, the F is answered, since no debugger speaks to say the exit is done.
.woken
    move.w #$0100|'F',d1
    bsr sendbyte
    moveq #0,d7
    bra.s leave
;Woken only. The caller makes the Debug() call, setrbf or a run's exit, not us, so a session that frees callproxy.o in the debugger is not returned into.
dodebug:
    tst.b W_WOKEN(a5)
    beq badcmd
    bsr.s handback
    moveq #1,d7
leave:
    sf W_BUSY(a5)
    movea.l $4.w,a6
    jsr _LVOEnable(a6)
    move.l d7,d0
    movem.l (sp)+,d2-d7/a2-a6
    rts
;The answer at the old rate, then the new one once TSRE says it has left. A retry whose answer was lost arrives at the old rate and never parses.
dorate:
    moveq #REP_OK,d0
    moveq #0,d2
    bsr reply
.tsre
    btst #12,(a6)
    beq.s .tsre
    move.w W_FRAME+4(a5),SERPER(a6)
    move.w W_FRAME+4(a5),W_RATE(a5)
    bra hunt
;The answer goes out at our rate, then the debugger's comes back once TSRE says it has left, and an F at that rate ends it, as memsend's does.
;Only an F, so an EXIT retried after its answer was lost stays here rather than spilling into the debugger.
handback:
    moveq #REP_OK,d0
    moveq #0,d2
    bsr reply
.tsre
    btst #12,(a6)
    beq.s .tsre
    move.w W_SERPER(a5),SERPER(a6)
.end
    move.w (a6),d1
    btst #14,d1
    beq.s .end
    move.w #$0800,INTREQ(a6)
    cmp.b #'F',d1
    bne.s .end
    rts
;A character of all zeros with no stop bit was not sent at our rate: it is how a faster rate reads a host gone back to the debugger's, whose F cannot be heard from here.
;So the F that ends an EXIT's wait is listened for at that rate, and ours comes back when none comes: a later host's first bytes read the same, and it looks for the proxy where it was left.
;Not from the debugger's own rate, where such a character is a break.
away:
    move.w W_RATE(a5),d0
    cmp.w W_SERPER(a5),d0
    beq hunt
.tsre
    btst #12,(a6)
    beq.s .tsre
    move.w W_SERPER(a5),SERPER(a6)
    move.w #AWAY,d3
    move.b VHPOSR(a6),d4
.wait
    move.w (a6),d1
    btst #14,d1
    bne.s .got
    move.b VHPOSR(a6),d5
    eor.b d5,d4
    bpl.s .same
    subq.w #1,d3
    beq.s .ours
.same
    move.b d5,d4
    bra.s .wait
.got
    move.w #$0800,INTREQ(a6)
    cmp.b #'F',d1
    bne.s .wait
    bra exited
.ours
    move.w W_RATE(a5),SERPER(a6)
    bra hunt
