;Relocation tables: SKick's .RTB, which our generator writes, and MKick's .kick, decoded as kickimage.decodetable and kickfile.readkick do, and applied as kickimage.relocate.
;a0 = a path, a1 = a table to fill; loads the file whole and finds its checksum and its delta stream.
loadtable:
    movem.l d0-d2/a0-a3,-(sp)
    movea.l a1,a3
    move.l a0,TB_NAME(a3)
    bsr loadfile
    move.l a0,TB_BUF(a3)
    move.l d0,TB_SIZE(a3)
    lea.l 0(a0,d0.l),a2
    clr.w TB_KICK(a3)
    clr.l TB_BODY(a3)
    clr.l TB_SUM(a3)
    cmpi.l #8,d0
    blo .short
    cmpi.l #'FORM',(a0)
    bne .rtb
    cmpi.l #12,d0
    blo .short
    cmpi.l #'KICK',8(a0)
    bne .notkick
    move.w #1,TB_KICK(a3)
    moveq.l #0,d2
    lea.l 12(a0),a1
.chunk
    lea.l 8(a1),a0
    cmpa.l a2,a0
    bhi.b .walked
    move.l 4(a1),d1
    lea.l 0(a0,d1.l),a1
    cmpa.l a2,a1
    bhi .short
    cmpi.l #'KSHD',-8(a0)
    bne.b .notheader
    cmpi.l #16,d1
    blo .short
    move.l (a0),TB_VERSION(a3)
    move.l 4(a0),TB_ADDR(a3)
    move.l 8(a0),TB_LENGTH(a3)
    move.l 12(a0),TB_SUM(a3)
    moveq.l #1,d2
.notheader
    cmpi.l #'RTBL',-8(a0)
    bne.b .next
    move.l a0,TB_BODY(a3)
    move.l a1,TB_END(a3)
.next
    move.l a1,d1
    addq.l #1,d1
    bclr.l #0,d1
    movea.l d1,a1
    bra.b .chunk
.walked
    tst.w d2
    beq.b .noheader
    tst.l TB_BODY(a3)
    beq.b .notable
    movem.l (sp)+,d0-d2/a0-a3
    rts
.rtb
    move.l (a0),TB_SUM(a3)
    addq.l #4,a0
    move.l a0,TB_BODY(a3)
    move.l a2,TB_END(a3)
    movem.l (sp)+,d0-d2/a0-a3
    rts
.short
    lea.l shorttablemsg(pc),a0
    bra.b .refuse
.notkick
    lea.l notkickmsg(pc),a0
    bra.b .refuse
.noheader
    lea.l noheadermsg(pc),a0
    bra.b .refuse
.notable
    lea.l notablefilemsg(pc),a0
.refuse
    move.l TB_NAME(a3),g_args(a5)
    bra refuseargs
;a1 = a table, a0 = a decoder; starts the decoder at the table's first site.
startdecode:
    move.l TB_BODY(a1),DC_POS(a0)
    move.l TB_END(a1),DC_END(a0)
    clr.w DC_PHASE(a0)
    rts
;a0 = a decoder, a1 = its table, for the refusals; d0 = the next site, d1 = 0 for a pointer, 1 for a BPTR, -1 at the end.
;An escape's 16-bit delta is word aligned, so the same delta takes three or four bytes by the parity it lands at. The table's body starts even, so the parity is the address's.
nextsite:
    movem.l d2/a2,-(sp)
    movea.l DC_POS(a0),a2
    move.w DC_PHASE(a0),d2
    beq.b .first
    subq.w #1,d2
    beq.b .delta
    subq.w #1,d2
    beq.b .header
    subq.w #1,d2
    beq .bptr
    bra .end
.first
    lea.l 4(a2),a2
    cmpa.l DC_END(a0),a2
    bhi .ranout
    move.l -4(a2),d0
    move.l d0,DC_SITE(a0)
    move.w #1,DC_PHASE(a0)
    bra .site
.delta
    cmpa.l DC_END(a0),a2
    bhs .ranout
    moveq.l #0,d0
    move.b (a2)+,d0
    beq.b .escape
    add.l d0,DC_SITE(a0)
    bra.b .moved
.escape
    move.l a2,d0
    addq.l #1,d0
    bclr.l #0,d0
    movea.l d0,a2
    lea.l 2(a2),a2
    cmpa.l DC_END(a0),a2
    bhi .ranout
    moveq.l #0,d0
    move.w -2(a2),d0
    beq.b .terminator
    add.l d0,DC_SITE(a0)
.moved
    move.l DC_SITE(a0),d0
.site
    moveq.l #0,d1
    bra.b .out
.terminator
    move.w #2,DC_PHASE(a0)
.header
    cmpa.l DC_END(a0),a2
    bhs.b .end
    lea.l 4(a2),a2
    cmpa.l DC_END(a0),a2
    bhi.b .end
    move.l -4(a2),d0
    cmpi.l #-1,d0
    bne.b .continues
    move.w #3,DC_PHASE(a0)
.bptr
    lea.l 4(a2),a2
    cmpa.l DC_END(a0),a2
    bhi.b .end
    move.l -4(a2),d0
    beq.b .end
    moveq.l #1,d1
    bra.b .out
.end
    move.w #4,DC_PHASE(a0)
    moveq.l #-1,d1
.out
    move.l a2,DC_POS(a0)
    movem.l (sp)+,d2/a2
    tst.l d1
    rts
.ranout
    move.l TB_NAME(a1),g_args(a5)
    lea.l ranoutmsg(pc),a0
    bra refuseargs
.continues
    move.l TB_NAME(a1),g_args(a5)
    move.l d0,g_args+4(a5)
    lea.l continuesmsg(pc),a0
    bra refuseargs
;a0 = a ROM's bytes, a1 = its table, d0 = the ROM's size, d1 = its base, d2 = the distance it moves; g_ranges and g_nranges = where a pointer's value may lie and how far it moves; g_infirst = how many of its pointers lay in the first range.
;Every site must hold an address in one range, which refuses a table for another build even where its checksum agreed; a BPTR moves by a quarter of the ROM's own distance.
relocate:
    movem.l d0-d7/a0-a4,-(sp)
    clr.w g_infirst(a5)
    movea.l a0,a3
    movea.l a1,a4
    move.l d0,d5
    move.l d1,d6
    move.l d2,d7
    lea.l g_dec(a5),a0
    movea.l a4,a1
    bsr startdecode
.site
    lea.l g_dec(a5),a0
    movea.l a4,a1
    bsr nextsite
    bmi .done
    move.l d0,d3
    btst.l #0,d3
    bne .outside
    move.l d3,d2
    addq.l #4,d2
    cmp.l d5,d2
    bhi .outside
    move.l 0(a3,d3.l),d4
    tst.l d1
    bne.b .bptr
    lea.l g_ranges(a5),a0
    move.w g_nranges(a5),d2
    bra.b .rangein
.range
    cmp.l RG_LO(a0),d4
    blo.b .nextrange
    cmp.l RG_HI(a0),d4
    bhi.b .nextrange
    add.l RG_DELTA(a0),d4
    move.l d4,0(a3,d3.l)
    lea.l g_ranges(a5),a1
    cmpa.l a1,a0
    bne.b .site
    addq.w #1,g_infirst(a5)
    bra.b .site
.nextrange
    lea.l RG_SIZEOF(a0),a0
.rangein
    dbra d2,.range
    lea.l g_args(a5),a1
    move.l TB_NAME(a4),(a1)+
    move.l d3,(a1)+
    move.l d4,(a1)+
    move.l d6,(a1)+
    move.l d6,d0
    add.l d5,d0
    move.l d0,(a1)+
    lea.l notpointermsg(pc),a0
    bra refuseargs
.bptr
    move.l d4,d0
    lsl.l #2,d0
    cmp.l d6,d0
    blo.b .badbptr
    move.l d6,d1
    add.l d5,d1
    cmp.l d1,d0
    bhs.b .badbptr
    move.l d7,d0
    asr.l #2,d0
    add.l d0,d4
    move.l d4,0(a3,d3.l)
    bra .site
.badbptr
    lea.l g_args(a5),a1
    move.l TB_NAME(a4),(a1)+
    move.l d3,(a1)+
    move.l d4,(a1)+
    lsl.l #2,d4
    move.l d4,(a1)+
    lea.l badbptrmsg(pc),a0
    bra refuseargs
.outside
    lea.l g_args(a5),a1
    move.l TB_NAME(a4),(a1)+
    move.l d3,(a1)+
    move.l d5,(a1)+
    lea.l outsidemsg(pc),a0
    bra refuseargs
.done
    movem.l (sp)+,d0-d7/a0-a4
    rts
;a0 and a1 = two tables; Z set when they decode to the same sites, pointers and BPTRs alike.
sametables:
    movem.l d0-d3/a0-a3,-(sp)
    movea.l a0,a2
    movea.l a1,a3
    lea.l g_dec(a5),a0
    movea.l a2,a1
    bsr startdecode
    lea.l g_dec2(a5),a0
    movea.l a3,a1
    bsr startdecode
.pair
    lea.l g_dec(a5),a0
    movea.l a2,a1
    bsr nextsite
    move.l d0,d2
    move.l d1,d3
    lea.l g_dec2(a5),a0
    movea.l a3,a1
    bsr nextsite
    cmp.l d1,d3
    bne.b .done
    tst.l d1
    bmi.b .same
    cmp.l d0,d2
    beq.b .pair
    bra.b .done
.same
    moveq.l #0,d0
.done
    movem.l (sp)+,d0-d3/a0-a3
    rts
;d0 = an image's stored checksum, a0 = its file's path for the messages, a1 = the table to fill. With no TABLE, the one table in TABLES, DEVS:Kickstarts by default, that names the checksum.
;Every .RTB by name and every FORM KICK by content is read; the name alone tells an .RTB from the .PAT beside it, since both open on a bare checksum. Two that both name it are used only when their sites agree.
looktable:
    movem.l d0-d7/a0-a4,-(sp)
    move.l d0,d7
    move.l a0,d6
    movea.l a1,a4
    clr.b g_found(a5)
    moveq.l #0,d5
    move.l o_tables(a5),d4
    bne.b .dir
    lea.l devskickname(pc),a0
    move.l a0,d4
.dir
    move.l d4,d1
    moveq.l #ACCESS_READ,d2
    movea.l g_dos(a5),a6
    jsr _LVOLock(a6)
    move.l d0,g_lock(a5)
    bne.b .locked
    jsr _LVOIoErr(a6)
    movea.l $4.w,a6
    lea.l g_args(a5),a1
    move.l d4,(a1)+
    move.l d0,(a1)+
    lea.l nodirmsg(pc),a0
    bra refuseargs
.locked
    move.l d0,d1
    lea.l g_fib(a5),a0
    move.l a0,d2
    jsr _LVOExamine(a6)
    movea.l $4.w,a6
.entry
    move.l g_lock(a5),d1
    lea.l g_fib(a5),a0
    move.l a0,d2
    movea.l g_dos(a5),a6
    jsr _LVOExNext(a6)
    movea.l $4.w,a6
    tst.l d0
    beq .listed
    tst.l g_fib+FIB_DIRENTRYTYPE(a5)
    bgt.b .entry
    movea.l d4,a0
    lea.l g_fib+FIB_FILENAME(a5),a1
    lea.l g_path(a5),a2
    bsr joinpath
    cmpi.l #8,g_fib+FIB_SIZE(a5)
    blo.b .entry
    lea.l g_path(a5),a0
    bsr openfile
    move.l d0,d3
    moveq.l #0,d1
    lea.l g_head(a5),a0
    moveq.l #36,d2
    cmp.l g_fib+FIB_SIZE(a5),d2
    bls.b .full
    moveq.l #8,d2
.full
    lea.l g_path(a5),a1
    bsr readat
    move.l d3,d0
    bsr closefile
    lea.l g_head(a5),a0
    move.l (a0),d0
    cmpi.l #'FORM',d0
    bne.b .byname
    cmpi.l #36,g_fib+FIB_SIZE(a5)
    blo .entry
    cmpi.l #'KICK',8(a0)
    bne .entry
    cmpi.l #'KSHD',12(a0)
    bne .entry
    move.l 32(a0),d0
    bra.b .sum
.byname
    lea.l g_fib+FIB_FILENAME(a5),a0
    bsr isrtb
    bne .entry
    move.l g_head(a5),d0
.sum
    cmp.l d7,d0
    bne .entry
    tst.l d5
    bne.b .second
    moveq.l #1,d5
    lea.l g_path(a5),a0
    lea.l g_found(a5),a1
.copy
    move.b (a0)+,(a1)+
    bne.b .copy
    lea.l g_found(a5),a0
    movea.l a4,a1
    bsr loadtable
    bra .entry
.second
    lea.l g_path(a5),a0
    lea.l g_other(a5),a1
    bsr loadtable
    movea.l a4,a0
    lea.l g_other(a5),a1
    bsr sametables
    beq .entry
    lea.l g_args(a5),a1
    pea.l g_found(a5)
    move.l (sp)+,(a1)+
    pea.l g_path(a5)
    move.l (sp)+,(a1)+
    move.l d7,(a1)+
    lea.l disagreemsg(pc),a0
    bra refuseargs
.listed
    move.l g_lock(a5),d1
    clr.l g_lock(a5)
    movea.l g_dos(a5),a6
    jsr _LVOUnLock(a6)
    movea.l $4.w,a6
    tst.l d5
    bne.b .found
    lea.l g_args(a5),a1
    move.l d6,(a1)+
    move.l d4,(a1)+
    move.l d7,(a1)+
    lea.l notfoundmsg(pc),a0
    bra refuseargs
.found
    movem.l (sp)+,d0-d7/a0-a4
    rts
;a0 = a directory, a1 = a name, a2 = room for PATHSIZE; the two joined, with a slash unless the directory is empty or ends in one or a colon.
joinpath:
    movem.l d0-d1/a0-a3,-(sp)
    movea.l a2,a3
    move.l a2,d0
    addi.l #PATHSIZE-1,d0
.dir
    cmp.l a2,d0
    bls.b .ended
    move.b (a0)+,(a2)+
    bne.b .dir
    subq.l #1,a2
    cmpa.l a3,a2
    beq.b .name
    move.b -1(a2),d1
    cmpi.b #':',d1
    beq.b .name
    cmpi.b #'/',d1
    beq.b .name
    move.b #'/',(a2)+
.name
    cmp.l a2,d0
    bls.b .ended
    move.b (a1)+,(a2)+
    bne.b .name
    bra.b .done
.ended
    clr.b (a2)
.done
    movem.l (sp)+,d0-d1/a0-a3
    rts
;a0 = a file name; Z set when it ends in .RTB, case ignored.
isrtb:
    move.l a0,d1
.end
    tst.b (a0)+
    bne.b .end
    subq.l #1,a0
    move.l a0,d0
    sub.l d1,d0
    cmpi.l #4,d0
    blo.b .no
    lea.l -4(a0),a0
    lea.l rtbsuffix(pc),a1
    bra sameword
.no
    moveq.l #1,d0
    rts
devskickname:
    dc.b "DEVS:Kickstarts",0
rtbsuffix:
    dc.b ".RTB",0
shorttablemsg:
    dc.b "%s is too short for the relocation table it should be",10,0
notkickmsg:
    dc.b "%s is an IFF file but not MKick's KICK",10,0
noheadermsg:
    dc.b "%s is a .kick with no KSHD chunk, so it names no image",10,0
notablefilemsg:
    dc.b "%s is a .kick that carries no relocation table",10,0
ranoutmsg:
    dc.b "%s's relocation table ran out before its terminator",10,0
continuesmsg:
    dc.b "%s's table continues past its terminator with $%08lx, not the $FFFFFFFF that introduces the BPTR list",10,0
notpointermsg:
    dc.b "%s names site $%lx, holding $%08lx, which is no address in the ROM at $%08lx..$%08lx: the table is for another image",10,0
badbptrmsg:
    dc.b "%s names BPTR site $%lx, holding $%08lx, which is $%08lx as a byte address and outside the ROM",10,0
outsidemsg:
    dc.b "%s names site $%lx, which is odd or past the %ld bytes of the image",10,0
nodirmsg:
    dc.b "no TABLE was given, and %s cannot be read to look for one: dos error %ld",10,0
disagreemsg:
    dc.b "%s and %s both name checksum $%08lx but hold different tables; name one with TABLE",10,0
notfoundmsg:
    dc.b "no TABLE was given for %s, and no table in %s names its checksum $%08lx",10,0
    even
