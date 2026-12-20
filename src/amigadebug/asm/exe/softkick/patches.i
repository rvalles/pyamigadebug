;The patches a kick applies, found in the image by decode as kickpatch.py finds them, and those of PATCH files, resolved as kickfile.resolve does.
;Every pattern holds no ROM address, so relocation does not move what they match; only the keymap's nodes are pointers, and it is found before relocation.
;a0 = the image as built, d0 = its size, d1 = its base; g_keymap and g_nkeymap = the end of ROM-Wack's command keymap and how many ends were found, -1 when there is no ROM-Wack, -2 when our patch is in it already.
keymapsites:
    movem.l d0-d7/a0-a2,-(sp)
    move.w #-1,g_nkeymap(a5)
    clr.l g_keymap(a5)
    movea.l a0,a1
    move.l d0,d7
    lea.l wackbanner(pc),a2
    move.l d7,d2
    subi.l #WACKBANNERSIZE,d2
    bmi .done
.banner
    move.b (a2),d3
    cmp.b (a1)+,d3
    bne.b .nobyte
    moveq.l #WACKBANNERSIZE-2,d3
.match
    move.b 1(a2,d3.w),d4
    cmp.b 0(a1,d3.w),d4
    bne.b .nobyte
    dbra d3,.match
    bra.b .wack
.nobyte
    subq.l #1,d2
    bpl.b .banner
    bra .done
.wack
    moveq.l #0,d3
    bsr.b .scan
    move.w d2,g_nkeymap(a5)
    bne.b .done
;An image read back from a window we patched, or saved from one, carries the patch already, and is kicked as it is.
    moveq.l #1,d3
    bsr.b .scan
    subq.w #1,d2
    bne.b .done
    move.w #-2,g_nkeymap(a5)
    lea.l keymapdonemsg(pc),a0
    bsr puts
    bra.b .done
;d3 = 0 for the site as the ROM has it, or 1 for it with our patch in, its link zero; d2 = how many, g_keymap = the last.
.scan
    moveq.l #0,d2
    movea.l a0,a1
    move.l d1,d4
    addi.l #KEYNODE,d4
    move.l d1,d5
    add.l d7,d5
    move.l d7,d6
    subi.l #KEYNODE*2+4,d6
    lsr.l #1,d6
.node
    tst.w d3
    bne.b .ended
    cmp.l (a1),d4
    bne.b .notnode
    bra.b .linked
.ended
    tst.l (a1)
    bne.b .notnode
.linked
    move.l 6(a1),d0
    btst.l #0,d0
    bne.b .notnode
    cmp.l d1,d0
    blo.b .notnode
    cmp.l d5,d0
    bhs.b .notnode
    tst.l KEYNODE(a1)
    bne.b .notnode
    move.l d4,d0
    addi.l #KEYNODE+4,d0
    cmp.l KEYNODE+4(a1),d0
    bne.b .notnode
    move.l KEYNODE+4+6(a1),d0
    btst.l #0,d0
    bne.b .notnode
    cmp.l d1,d0
    blo.b .notnode
    cmp.l d5,d0
    bhs.b .notnode
    addq.w #1,d2
    move.l a1,d0
    sub.l a0,d0
    move.l d0,g_keymap(a5)
.notnode
    addq.l #2,a1
    addq.l #2,d4
    subq.l #1,d6
    bpl.b .node
    rts
.done
    movem.l (sp)+,d0-d7/a0-a2
    rts
;a0 = the relocated image, d0 = its size, d1 = the destination, d2 = the block; applies every decoded patch but the keymap's, counting each kind.
decodepatches:
    movem.l d0-d7/a0-a3,-(sp)
    movea.l a0,a2
    move.l d0,d7
    move.l d1,d6
    move.l d2,d5
    clr.l g_nreset(a5)
    clr.l g_novl(a5)
    clr.w g_nmask(a5)
    clr.w g_nwackmask(a5)
    clr.w g_nextrom(a5)
    bsr socketreset
    move.l d0,d4
    beq.b .noreset
;Under the MMU a reboot goes to the area's routine, which turns translation off before the socket ROM's reset.
    tst.w k_mode(a5)
    beq.b .target
    move.l k_area(a5),d4
    addi.l #KICKMMU_ENTRY,d4
.target
    movea.l a2,a0
    move.l d7,d3
    subq.l #8,d3
    lsr.l #1,d3
    lea.l site_reset(pc),a3
    move.w (a3),d1
.reset
    cmp.w (a0),d1
    bne.b .notreset
    bsr.w sitehas
    bne.b .notreset
    move.w #$4EF9,(a0)
    move.l d4,2(a0)
    addq.w #1,g_nreset(a5)
.notreset
    addq.l #2,a0
    subq.l #1,d3
    bpl.b .reset
.noreset
    movea.l a2,a0
    move.w #($800-16)/2-1,d3
    lea.l site_gate(pc),a3
    move.w (a3),d1
.gate
    cmp.w (a0),d1
    bne.b .notgate
    bsr.w sitehas
    bne.b .notgate
    move.w #$4E71,4(a0)
    move.l MaxLocMem(a6),12(a0)
    addq.w #1,g_ngate(a5)
.notgate
    addq.l #2,a0
    dbra d3,.gate
;1.x's alert path takes an ExecBase outside the first 64K for none at all and reboots, and coldkick moves a 1.x image's ExecBase to the bottom of slow on a machine with slow RAM: the mask becomes even and within 24 bits, where every 1.x exec keeps ExecBase.
    movea.l a2,a0
    move.w #($4000-16)/2-1,d3
    lea.l site_mask(pc),a3
    move.w (a3),d1
.mask
    cmp.w (a0),d1
    bne.b .notmask
    bsr.w sitehas
    bne.b .notmask
    move.l #$FF000001,8(a0)
    addq.w #1,g_nmask(a5)
.notmask
    addq.l #2,a0
    dbra d3,.mask
;ROM-Wack's keymap walk from 0.7 to the 36.x betas cuts every next pointer to 24 bits, so above 16 MB the first byte the host sends takes it into the socket ROM; mapped, its pointers stay below.
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .nowackmask
    movea.l a2,a0
    move.w #($4000-16)/2-1,d3
    lea.l site_wackmask(pc),a3
    move.w (a3),d1
.wackmask
    cmp.w (a0),d1
    bne.b .notwackmask
    bsr.w sitehas
    bne.b .notwackmask
    moveq.l #-1,d0
    move.l d0,4(a0)
    addq.w #1,g_nwackmask(a5)
.notwackmask
    addq.l #2,a0
    dbra d3,.wackmask
.nowackmask
    bsr romfixes
;Only under a $1111 ROM at $F00000 that is not this image, the one place the jump is taken; every cold start reads that word, so reading it here is safe on any machine.
    cmpi.w #$1111,EXTROMBASE
    bne .noextrom
    move.l k_dest(a5),d0
    cmpi.l #EXTROMBASE,d0
    bhi.b .extrom
    add.l k_total(a5),d0
    cmpi.l #EXTROMBASE,d0
    bhi .noextrom
.extrom
;The test for $1111 and the branch over the jump into that ROM, made unconditional: 1.2 to 3.2.2's form, 3.5's, the two of 0.7 to 1.1, and AROS's, each with where in it the branch stands and how far up the first $400 bytes its run fits.
    lea.l site_handoff(pc),a3
    moveq.l #4,d2
    move.w #($400-10)/2,d3
    bsr.b .form
    lea.l site_handoffpost(pc),a3
    moveq.l #4,d2
    move.w #($400-8)/2,d3
    bsr.b .form
    lea.l site_handoffabs(pc),a3
    moveq.l #8,d2
    move.w #($400-20)/2,d3
    bsr.b .form
    lea.l site_handoffabsl(pc),a3
    moveq.l #8,d2
    move.w #($400-22)/2,d3
    bsr.b .form
    lea.l site_handoffaros(pc),a3
    moveq.l #12,d2
    move.w #($400-14)/2,d3
    bsr.b .form
    bra.b .noextrom
;a3 = a form's run, d2 = where in it the branch stands, d3 = the last even offset to try, halved.
.form
    movea.l a2,a0
    move.w (a3),d1
.handoff
    cmp.w (a0),d1
    bne.b .nothandoff
    bsr.w sitehas
    bne.b .nothandoff
    move.b #$60,0(a0,d2.w)
    addq.w #1,g_nextrom(a5)
.nothandoff
    addq.l #2,a0
    dbra d3,.handoff
    rts
.noextrom
    cmpi.l #$200000,d6
    bhs.b .noovl
    movea.l a2,a0
    move.w #($4000-8)/2-1,d3
.ovl
    cmpi.w #$4239,(a0)
    bne.b .notclr
    move.l 2(a0),d0
    bsr isddra
    bne.b .notclr
    move.l #$4E714E71,(a0)
    move.w #$4E71,4(a0)
    addq.w #1,g_novl(a5)
    bra.b .notovl
.notclr
    cmpi.w #$13FC,(a0)
    bne.b .notovl
    tst.b 3(a0)
    bne.b .notovl
    move.l 4(a0),d0
    bsr isddra
    bne.b .notovl
    move.l #$4E714E71,(a0)
    move.l #$4E714E71,4(a0)
    addq.w #1,g_novl(a5)
.notovl
    addq.l #2,a0
    dbra d3,.ovl
.noovl
    move.l d6,d0
    bsr insized
    beq.b .sizer
    move.l d5,d0
    bsr insized
    bne.b .done
.sizer
    movea.l a2,a0
    move.w #($800-20)/2-1,d3
    lea.l site_sizer(pc),a3
    move.w (a3),d1
.c0
    cmp.w (a0),d1
    bne.b .notc0
    bsr.w sitehas
    bne.b .notc0
    lea.l 12(a0),a1
    cmpi.w #$4BFA,(a1)
    bne.b .call
    addq.l #4,a1
.call
    move.w (a1),d0
    cmpi.w #$6000,d0
    beq.b .long
    cmpi.w #$6100,d0
    beq.b .long
    lsr.w #8,d0
    cmpi.b #$60,d0
    beq.b .short
    cmpi.b #$61,d0
    bne.b .notc0
.short
    move.l MaxExtMem(a6),8(a0)
    move.w #$2849,(a1)
    addq.w #1,g_nc0(a5)
    bra.b .notc0
.long
    move.l MaxExtMem(a6),8(a0)
    move.l #$28494E71,(a1)
    addq.w #1,g_nc0(a5)
.notc0
    addq.l #2,a0
    dbra d3,.c0
.done
    movem.l (sp)+,d0-d7/a0-a3
    rts
;A fix of romfixtable past its length, count and kickstarts: where in the run its anchor word stands, that word, the run's CRC-32, the size of its steps and the steps; FIXRUNMAX is the longest run a fix may have.
FIX_ANCHORAT equ 0
FIX_ANCHOR equ 2
FIX_CRC equ 4
FIX_STEPBYTES equ 8
FIX_STEPS equ 10
FIXRUNMAX equ 256
;a2 = the relocated image, d7 = its size; makes each fix of romfixtable whose kickstarts take in k_version where its faulty run occurs exactly as often as the fault does, as kickpatch.py's romfixsites, counting the fixes in g_nromfix.
;Kickstarts 33 to 40 only; NOFIX leaves them all out, for an image burnt by an earlier SAVE.
romfixes:
    movem.l d0-d6/a0-a1/a3-a4,-(sp)
    clr.w g_nromfix(a5)
    tst.w o_nofix(a5)
    bne.b .done
    move.l k_version(a5),d0
    cmpi.l #33,d0
    blo.b .done
    cmpi.l #40,d0
    bhi.b .done
    lea.l romfixtable(pc),a3
.entry
    moveq.l #0,d5
    move.w (a3)+,d5
    beq.b .done
    move.w (a3)+,d4
    move.w (a3)+,d0
    move.w (a3)+,d1
    lea.l FIX_STEPS(a3),a4
    move.l k_version(a5),d6
    cmp.w d0,d6
    blo.b .next
    cmp.w d1,d6
    bhi.b .next
    bsr.b .scan
    cmp.w d4,d2
    bne.b .next
    lea.l g_fixhits(a5),a1
    subq.w #1,d2
.apply
    movea.l (a1)+,a0
    bsr.w .fix
    dbra d2,.apply
    addq.w #1,g_nromfix(a5)
.next
    moveq.l #0,d0
    move.w FIX_STEPBYTES(a3),d0
    addq.w #1,d0
    bclr #0,d0
    lea.l FIX_STEPS(a3,d0.w),a3
    bra.b .entry
.done
    movem.l (sp)+,d0-d6/a0-a1/a3-a4
    rts
;a3 = a fix past its four header words, d5 = its run's length; d2 = how many even offsets of the image hold a run of that length and CRC-32 with the anchor word in its place, the first two of them at g_fixhits. A 512K image is past one dbeq's 64K words, so d3's high word counts the rest.
.scan
    moveq.l #0,d2
    movea.l a2,a0
    move.l d7,d3
    lsr.l #1,d3
    subq.l #1,d3
    move.w FIX_ANCHOR(a3),d1
.find
    cmp.w (a0)+,d1
    dbeq d3,.find
    bne.b .more
    lea.l -2(a0),a1
    suba.w FIX_ANCHORAT(a3),a1
    cmpa.l a2,a1
    blo.b .miss
    move.l a1,d0
    add.l d5,d0
    sub.l a2,d0
    cmp.l d7,d0
    bhi.b .miss
    move.l a0,d6
    movea.l a1,a0
    move.l d5,d0
    bsr.w crcrun
    movea.l d6,a0
    cmp.l FIX_CRC(a3),d0
    bne.b .miss
    tst.w d2
    bne.b .second
    move.l a1,g_fixhits(a5)
.second
    cmpi.w #1,d2
    bne.b .counted
    move.l a1,g_fixhits+4(a5)
.counted
    addq.w #1,d2
.miss
    dbra d3,.find
.more
    subi.l #$10000,d3
    bpl.b .find
    rts
;a0 = a site, a3 = its fix past the four header words, a4 = that fix's steps, d5 = the run's length: the fixed run is built on the stack from the site's own words and the steps' literal ones, then written over the site.
;A step byte with its top bit set copies that many words of the run from the word offset in the next byte; any other takes that many words as they follow it.
.fix
    movem.l d0-d1/a0-a2/a4,-(sp)
    lea.l -FIXRUNMAX(sp),sp
    movea.l sp,a1
    moveq.l #0,d0
    move.w FIX_STEPBYTES(a3),d0
    lea.l 0(a4,d0.l),a2
.step
    cmpa.l a2,a4
    bhs.b .write
    moveq.l #0,d0
    move.b (a4)+,d0
    bmi.b .copy
    subq.w #1,d0
.literal
    move.b (a4)+,(a1)+
    move.b (a4)+,(a1)+
    dbra d0,.literal
    bra.b .step
.copy
    andi.w #$7f,d0
    subq.w #1,d0
    moveq.l #0,d1
    move.b (a4)+,d1
    add.w d1,d1
.word
    move.w 0(a0,d1.w),(a1)+
    addq.w #2,d1
    dbra d0,.word
    bra.b .step
.write
    movea.l sp,a1
    move.w d5,d0
    lsr.w #1,d0
    subq.w #1,d0
.put
    move.w (a1)+,(a0)+
    dbra d0,.put
    lea.l FIXRUNMAX(sp),sp
    movem.l (sp)+,d0-d1/a0-a2/a4
    rts
;a0 = the kickstart ROM as patched so far, d0 = its size: what the area's routine needs, as softkick.py's mmuentrypatches and rebootpatches make it. The header's jmp enters the routine,
;the reset before the entry is a nop and the entry a bra.w back to that jmp; each of the four reboot runs jumps to the routine, in the extended ROM too, which sums on its own.
mmupatches:
    movem.l d0-d3/a0,-(sp)
    move.l k_area(a5),d2
    addi.l #KICKMMU_ENTRY,d2
    move.l d2,4(a0)
    move.l k_entryoff(a5),d1
    move.w #$4E71,-2(a0,d1.l)
    move.w #$6000,0(a0,d1.l)
    move.w d1,d3
    neg.w d3
    move.w d3,2(a0,d1.l)
    clr.w g_nreboot(a5)
    bsr.b rebootruns
    tst.l k_xsize(a5)
    beq.b .done
    movea.l k_buf(a5),a0
    move.l k_xsize(a5),d0
    bsr.b rebootruns
    bsr resum
.done
    movem.l (sp)+,d0-d3/a0
    rts
;a0 = a ROM, d0 = its size, d2 = the routine: every whole reboot run of the four in romsitetable made a jmp to it, so no RESET runs with translation on. Counted in g_nreboot.
rebootruns:
    movem.l d0-d1/d3-d4/a0/a2-a3,-(sp)
    movea.l a0,a2
    move.l d0,d4
    subi.l #22,d4
    lsr.l #1,d4
    lea.l site_rebootabs(pc),a3
    bsr.b .form
    lea.l site_rebootabs4(pc),a3
    bsr.b .form
    lea.l site_reboot2(pc),a3
    bsr.b .form
    lea.l site_rebootf8(pc),a3
    bsr.b .form
    movem.l (sp)+,d0-d1/d3-d4/a0/a2-a3
    rts
.form
    movea.l a2,a0
    move.l d4,d3
    move.w (a3),d1
.scan
    cmp.w (a0),d1
    bne.b .next
    bsr.w sitehas
    bne.b .next
    move.w #$4EF9,(a0)
    move.l d2,2(a0)
    addq.w #1,g_nreboot(a5)
.next
    addq.l #2,a0
    subq.l #1,d3
    bpl.b .scan
    rts
;a0 = a place in the image, a3 = one of romsitetable's runs; Z set when that run stands there, by the CRC-32 of its stretches. Changes d0.
sitehas:
    movem.l d1-d2/a1/a3,-(sp)
    addq.l #2,a3
    moveq.l #-1,d1
.stretch
    movea.l a0,a1
    adda.w (a3)+,a1
    move.w (a3)+,d2
    beq.b .summed
    subq.w #1,d2
.byte
    move.b (a1)+,d0
    eor.b d0,d1
    moveq.l #7,d0
.bit
    lsr.l #1,d1
    bcc.b .clear
    eori.l #$edb88320,d1
.clear
    dbra d0,.bit
    dbra d2,.byte
    bra.b .stretch
.summed
    not.l d1
    cmp.l (a3),d1
    movem.l (sp)+,d1-d2/a1/a3
    rts
;a0 = data, d0 = its bytes, at most 64K; d0 = its CRC-32, the reflected one with polynomial $EDB88320 and all ones in and out, bit by bit since a fix's run is short and its anchor word has found it first.
crcrun:
    movem.l d1-d3/a0,-(sp)
    moveq.l #-1,d1
    subq.w #1,d0
.byte
    move.b (a0)+,d2
    eor.b d2,d1
    moveq.l #7,d3
.bit
    lsr.l #1,d1
    bcc.b .clear
    eori.l #$edb88320,d1
.clear
    dbra d3,.bit
    dbra d0,.byte
    not.l d1
    move.l d1,d0
    movem.l (sp)+,d1-d3/a0
    rts
;d0 = an address; Z set when it is CIA-A's DDRA in any of its decodes: A12 low and A13 high select CIA-A register 2, so $BFA201 is the $BFE201 everything else uses.
isddra:
    move.l d1,-(sp)
    move.l d0,d1
    clr.w d1
    swap d1
    cmpi.w #$BF,d1
    bne.b .no
    btst.l #12,d0
    bne.b .no
    btst.l #13,d0
    beq.b .no
    move.w d0,d1
    andi.w #$0F00,d1
    cmpi.w #$0200,d1
    bne.b .no
    cmpi.b #1,d0
.no
    movem.l (sp)+,d1
    rts
;d0 = an address; Z set when it is in the $C00000..$DC0000 slow window a kickstart sizes for itself.
insized:
    cmpi.l #SLOWBASE,d0
    blo.b .no
    cmpi.l #SLOWEND,d0
    bhs.b .no
    cmp.b d0,d0
    rts
.no
    moveq.l #1,d1
    rts
;a0 = a PATCH file's path, d0 = the image's stored checksum; loads the set and checks it is for this image, before anything is reserved. .PAT and .kick; a .kshd is converted on the host.
loadpatch:
    movem.l d0-d3/a0-a2,-(sp)
    move.l d0,d3
    movea.l a0,a2
    bsr isrtb
    beq.b .table
    movea.l a2,a0
    bsr loadfile
    move.w g_npatches(a5),d1
    lsl.w #3,d1
    lea.l g_patches(a5),a1
    move.l a0,0(a1,d1.w)
    move.l d0,4(a1,d1.w)
    addq.w #1,g_npatches(a5)
    cmpi.l #8,d0
    blo .short
    cmpi.l #'FORM',(a0)
    beq.b .kick
    moveq.l #0,d1
.text
    move.b 0(a0,d1.l),d2
    cmpi.b #9,d2
    beq.b .printable
    cmpi.b #10,d2
    beq.b .printable
    cmpi.b #13,d2
    beq.b .printable
    cmpi.b #32,d2
    blo.b .pat
    cmpi.b #127,d2
    bhs.b .pat
.printable
    addq.l #1,d1
    cmp.l d0,d1
    bhs.b .kshd
    cmpi.l #1024,d1
    blo.b .text
.kshd
    lea.l kshdmsg(pc),a0
    bra.b .refuse
.pat
    move.l (a0),d1
    bra.b .gate
.kick
    cmpi.l #36,d0
    blo .short
    cmpi.l #'KICK',8(a0)
    bne.b .short
    cmpi.l #'KSHD',12(a0)
    bne.b .short
    move.l 32(a0),d1
.gate
    cmp.l d3,d1
    beq.b .done
    lea.l g_args(a5),a1
    move.l a2,(a1)+
    move.l d1,(a1)+
    move.l d3,(a1)+
    lea.l patchsummsg(pc),a0
    bra refuseargs
.done
    movem.l (sp)+,d0-d3/a0-a2
    rts
.table
    lea.l patchtablemsg(pc),a0
    bra.b .refuse
.short
    lea.l shortpatchmsg(pc),a0
.refuse
    move.l a2,g_args(a5)
    bra refuseargs
;a0 = the relocated image, d0 = its size, d1 = the destination; applies every PATCH set in order, later ones winning. PAT1 is for a host below 36, PAT2 for 36 and up, a relative patch adds the destination, and CPAT and CEND are left to the sizer's decode.
;A .kick's entries are six bytes and their data, so they lie on any byte, and a 68000 reads them a byte at a time.
applypatchfiles:
    movem.l d0-d7/a0-a4,-(sp)
    movea.l a0,a3
    move.l d0,d7
    move.l d1,d6
    clr.w g_nfilewrites(a5)
    clr.w g_nskipped(a5)
    lea.l g_patches(a5),a4
    move.w g_npatches(a5),d5
    bra .setin
.set
    movea.l (a4)+,a0
    move.l (a4)+,d4
    lea.l 0(a0,d4.l),a2
    cmpi.l #'FORM',(a0)
    beq.b .kick
    addq.l #4,a0
.record
    lea.l 4(a0),a1
    cmpa.l a2,a1
    bhi .setnext
    move.l (a0)+,d1
    beq .setnext
    lea.l 4(a0),a1
    cmpa.l a2,a1
    bhi .setnext
    move.l d1,d0
    bclr.l #31,d0
    move.l (a0)+,d2
    btst.l #31,d1
    beq.b .plain
    add.l d6,d2
.plain
    moveq.l #4,d3
    bsr.b .write
    bra.b .record
.kick
    lea.l 12(a0),a1
.chunk
    lea.l 8(a1),a0
    cmpa.l a2,a0
    bhi .setnext
    move.l -8(a0),d4
    move.l 4(a1),d1
    lea.l 0(a0,d1.l),a1
    cmpa.l a2,a1
    bhi .setnext
    cmpi.l #'PTAB',d4
    beq.b .entries
    cmpi.l #'PAT1',d4
    bne.b .notpat1
    cmpi.w #36,LIB_VERSION(a6)
    blo.b .entries
    bra.b .skipchunk
.notpat1
    cmpi.l #'PAT2',d4
    bne.b .notpat2
    cmpi.w #36,LIB_VERSION(a6)
    bhs.b .entries
    bra.b .skipchunk
.notpat2
    cmpi.l #'CPAT',d4
    beq.b .skipchunk
    cmpi.l #'CEND',d4
    bne.b .nextchunk
.skipchunk
    addq.w #1,g_nskipped(a5)
    bra.b .nextchunk
.entries
    cmpa.l a1,a0
    bhs.b .nextchunk
    moveq.l #4-1,d0
.offset
    lsl.l #8,d1
    move.b (a0)+,d1
    dbra d0,.offset
    moveq.l #0,d3
    move.b (a0)+,d3
    lsl.w #8,d3
    move.b (a0)+,d3
    move.l d1,d0
    bclr.l #31,d0
    btst.l #31,d1
    beq.b .bytes
    move.b (a0)+,d2
    lsl.l #8,d2
    move.b (a0)+,d2
    lsl.l #8,d2
    move.b (a0)+,d2
    lsl.l #8,d2
    move.b (a0)+,d2
    add.l d6,d2
    moveq.l #4,d3
    bsr.b .write
    bra.b .entries
.bytes
    move.l d0,d2
    add.l d3,d2
    cmp.l d7,d2
    bhi .past
.byte
    subq.l #1,d3
    bmi.b .counted
    move.b (a0)+,0(a3,d0.l)
    addq.l #1,d0
    bra.b .byte
.counted
    addq.w #1,g_nfilewrites(a5)
    bra.b .entries
.nextchunk
    move.l a1,d1
    addq.l #1,d1
    bclr.l #0,d1
    movea.l d1,a1
    bra .chunk
.setnext
.setin
    dbra d5,.set
    movem.l (sp)+,d0-d7/a0-a4
    rts
;d0 = an offset, d2 = a longword; written there a byte at a time, since a patch may land on any byte.
.write
    move.l d0,d1
    addq.l #4,d1
    cmp.l d7,d1
    bhi.b .past
    rol.l #8,d2
    move.b d2,0(a3,d0.l)
    rol.l #8,d2
    move.b d2,1(a3,d0.l)
    rol.l #8,d2
    move.b d2,2(a3,d0.l)
    rol.l #8,d2
    move.b d2,3(a3,d0.l)
    addq.w #1,g_nfilewrites(a5)
    rts
.past
    move.l d0,g_args(a5)
    move.l d7,g_args+4(a5)
    lea.l patchpastmsg(pc),a0
    bra refuseargs
;The runs of a kickstart's code a kick has to find, kickpatch.py's ROMSITES as layoutcheck holds it: per run its first word, the stretches of it that count as offset and length, a zero length ending them, and those stretches' CRC-32.
romsitetable:
site_gate:
    dc.w $b0ae,0,5,6,6,0,0
    dc.l $5587d2d6
site_mask:
    dc.w $2038,0,13,14,2,0,0
    dc.l $f4c79655
site_wackmask:
    dc.w $2010,0,9,10,6,0,0
    dc.l $207a7c43
site_handoff:
    dc.w $0c51,0,10,0,0
    dc.l $f5fc9488
site_handoffpost:
    dc.w $0c59,0,8,0,0
    dc.l $932df536
site_handoffabs:
    dc.w $0c79,0,12,14,6,0,0
    dc.l $073a409b
site_handoffabsl:
    dc.w $0c79,0,12,16,6,0,0
    dc.l $45c8238c
site_handoffaros:
    dc.w $41f9,0,13,0,0
    dc.l $b9ba6a7f
site_sizer:
    dc.w $41f9,0,12,0,0
    dc.l $d221e1eb
site_reset:
    dc.w $4e70,0,8,0,0
    dc.l $94736926
site_rebootabs:
    dc.w $41f9,0,20,0,0
    dc.l $5d899d37
site_rebootabs4:
    dc.w $41f9,0,18,0,0
    dc.l $29db150c
site_reboot2:
    dc.w $41f8,0,8,0,0
    dc.l $6a57cdc5
site_rebootf8:
    dc.w $41f9,0,12,0,0
    dc.l $aedf41d0
;Our in-image ROM fixes, kickpatch.py's ROMFIXES as layoutcheck holds it: per fix the length of its run, how often the run occurs, the first and last kickstart it is in, where in the run its anchor word stands and that word, the run's CRC-32, and its steps with their size before them, padded to a word.
romfixtable:
;dos Open() of paths over 127 characters
    dc.w 10,2,36,37,6,$4230
    dc.l $ba3c3727
    dc.w 10
    dc.b $01,$70,$00,$81,$00,$01,$4e,$71,$82,$03
    even
;console.device CMD_CLEAR
    dc.w 10,1,36,37,6,$0176
    dc.l $d674361f
    dc.w 7
    dc.b $82,$00,$01,$42,$a8,$82,$03
    even
;CIA interrupt server priority
    dc.w 12,1,36,37,0,$137c
    dc.l $ddc7db7d
    dc.w 7
    dc.b $84,$00,$01,$00,$78,$81,$05
    even
;intuition IAddress of mouse messages
    dc.w 64,1,37,37,52,$336b
    dc.l $460f3923
    dc.w 51
    dc.b $06,$23,$6f,$00,$28,$00,$1c,$08,$03,$00,$0a,$67,$0c,$82,$04,$01
    dc.b $23,$48,$83,$08,$03,$70,$18,$c0,$83,$67,$22,$82,$0f,$05,$23,$48
    dc.b $00,$1c,$08,$28,$00,$04,$00,$53,$81,$16,$03,$08,$03,$00,$04,$67
    dc.b $0c,$86,$1a
    even
;layers DeleteLayer unlock
    dc.w 46,1,33,34,12,$e41c
    dc.l $3cafe4e6
    dc.w 31
    dc.b $88,$00,$01,$67,$10,$82,$0a,$02,$00,$18,$58,$8f,$81,$0f,$01,$e4
    dc.b $30,$81,$11,$82,$13,$01,$58,$8f,$82,$15,$02,$4e,$71,$4e,$71
    even
;layers DeleteLayer unlock
    dc.w 46,1,33,34,12,$e4ac
    dc.l $e1036769
    dc.w 31
    dc.b $88,$00,$01,$67,$10,$82,$0a,$02,$00,$18,$58,$8f,$81,$0f,$01,$e4
    dc.b $c0,$81,$11,$82,$13,$01,$58,$8f,$82,$15,$02,$4e,$71,$4e,$71
    even
;expansion DiagArea copy
    dc.w 26,1,33,33,14,$672a
    dc.l $e3d481f3
    dc.w 25
    dc.b $82,$03,$81,$08,$01,$67,$32,$82,$09,$02,$70,$00,$30,$2f,$81,$0c
    dc.b $04,$4e,$71,$4e,$71,$4e,$71,$4e,$71
    even
;trackdisk TD_RAWREAD and TD_RAWWRITE length check
    dc.w 12,1,33,34,4,$b0b9
    dc.l $7f1b65b9
    dc.w 7
    dc.b $82,$00,$01,$b0,$bc,$83,$03
    even
;exec FreePooled empty puddle test
    dc.w 20,1,39,40,8,$d0a9
    dc.l $db2b10fd
    dc.w 7
    dc.b $83,$00,$01,$00,$1c,$86,$04
    even
;graphics BltBitMap d7
    dc.w 164,1,39,39,34,$be28
    dc.l $fa179feb
    dc.w 9
    dc.b $c7,$00,$86,$48,$01,$50,$c7,$84,$4e
    even
;graphics WriteChunkyPixels a2/a6
    dc.w 54,1,40,40,8,$48a7
    dc.l $027f8107
    dc.w 30
    dc.b $86,$00,$02,$48,$e7,$00,$a2,$82,$09,$02,$00,$22,$51,$8f,$89,$0e
    dc.b $03,$4c,$ef,$44,$00,$00,$1c,$81,$17,$01,$00,$28,$81,$1a
    even
;ExAll() error requester
    dc.w 22,1,40,40,8,$c1e2
    dc.l $972ec69d
    dc.w 20
    dc.b $81,$03,$05,$c1,$e8,$22,$17,$67,$08,$e5,$89,$24,$41,$82,$07,$01
    dc.b $24,$40,$82,$09
    even
    dc.w 0
;ROM-Wack's banner, in every ROM-Wack image and in no SAD one, and the size of a keymap node: next.l, first.b, last.b, handler.l.
wackbanner:
    dc.b 10,"rom-wack",0
WACKBANNERSIZE equ *-wackbanner
KEYNODE equ 10
kshdmsg:
    dc.b "PATCH %s is MKick's .kshd text, which is converted on the host: amigadebug kickfile convert",10,0
patchtablemsg:
    dc.b "PATCH %s is a relocation table, not a patch set",10,0
shortpatchmsg:
    dc.b "PATCH %s is too short or not a patch set",10,0
patchsummsg:
    dc.b "PATCH %s is for the image whose checksum is $%08lx, and this one's is $%08lx",10,0
patchpastmsg:
    dc.b "a patch at $%lx is past the end of a %ld byte image",10,0
keymapdonemsg:
    dc.b "  keymap patch: in the image already",10,0
    even
