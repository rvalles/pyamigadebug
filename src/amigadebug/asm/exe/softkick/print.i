;Output: every line goes through RawDoFmt into g_line and out with one Write, so a line is never split between two writes.
;a0 = a RawDoFmt format, a1 = its arguments, longwords throughout. Keeps every register but d0-d1/a0-a1.
print:
    movem.l d2-d3/a2-a3/a6,-(sp)
    tst.w o_dryrun(a5)
    beq.b .format
    bsr dryword
.format
    lea.l putch(pc),a2
    lea.l g_line(a5),a3
    movea.l $4.w,a6
    jsr _LVORawDoFmt(a6)
    lea.l g_line(a5),a0
    move.l a0,d2
.length
    tst.b (a0)+
    bne.b .length
    move.l a0,d3
    sub.l d2,d3
    subq.l #1,d3
    tst.w g_hold(a5)
    beq.b .write
    move.l g_held(a5),d0
    add.l d3,d0
    cmpi.l #HOLDSIZE,d0
    bhi.b .full
    lea.l g_holdbuf(a5),a0
    adda.l g_held(a5),a0
    move.l d0,g_held(a5)
    movea.l d2,a1
    move.l d3,d0
    bra.b .copyin
.copy
    move.b (a1)+,(a0)+
.copyin
    dbra d0,.copy
    bra.b .done
.full
    bsr.b release
.write
    move.l g_out(a5),d1
    beq.b .done
    tst.l d3
    beq.b .done
    movea.l g_dos(a5),a6
    jsr _LVOWrite(a6)
.done
    movem.l (sp)+,d2-d3/a2-a3/a6
    rts
;Writes what QUIET held back, and from here on prints as it goes.
release:
    movem.l d0-d3/a0-a1/a6,-(sp)
    tst.w g_hold(a5)
    beq.b .done
    clr.w g_hold(a5)
    move.l g_held(a5),d3
    beq.b .done
    move.l g_out(a5),d1
    beq.b .done
    lea.l g_holdbuf(a5),a0
    move.l a0,d2
    movea.l g_dos(a5),a6
    jsr _LVOWrite(a6)
.done
    movem.l (sp)+,d0-d3/a0-a1/a6
    rts
;RawDoFmt's PutChProc, which also stores the closing NUL.
putch:
    move.b d0,(a3)+
    rts
;a0 = a format that takes no arguments.
puts:
    suba.l a1,a1
    bra.b print
;a0 = a refusal whose arguments are in g_args.
refuseargs:
    lea.l g_args(a5),a1
    bra.b refuse
;a0 = a refusal that takes no arguments.
refuse0:
    suba.l a1,a1
;Prints a0's format with a1's arguments and gives up: every refusal comes here, and fail undoes what the run reserved.
refuse:
    bsr.b print
;Gives up from any depth: back to the stack the verb started on, ERROR, and exit frees what was reserved.
giveup:
    movea.l g_failsp(a5),sp
    st.b g_failed(a5)
    moveq.l #RETURN_ERROR,d0
    bra exit
;d0 = a CHECK_ method; a0 = its name.
checkname:
    lea.l fletchername(pc),a0
    tst.w d0
    beq.b .named
    lea.l crcname(pc),a0
.named
    rts
;d0 = an index, a0 = a table of words, each the offset of a NUL-ended string from the word itself (the strings follow the table), ended by -1; a0 = the string, or a stand-in when the table has no such entry.
pickname:
    move.l d0,d1
    bmi.b .unknown
.walk
    tst.w (a0)
    bmi.b .unknown
    tst.l d1
    beq.b .found
    addq.l #2,a0
    subq.l #1,d1
    bra.b .walk
.found
    adda.w (a0),a0
    rts
.unknown
    lea.l unknownname(pc),a0
    rts
fletchername:
    dc.b "Fletcher-64W",0
crcname:
    dc.b "CRC-32",0
unknownname:
    dc.b "an unknown state",0
    even
;a0 = a format: in a dry run, its words for what the run would have done where a0 says it was done.
dryword:
    move.l a1,-(sp)
    lea.l drywords,a1
.pair
    tst.l (a1)
    beq.b .done
    cmpa.l (a1)+,a0
    beq.b .found
    addq.l #4,a1
    bra.b .pair
.found
    movea.l (a1),a0
.done
    movea.l (sp)+,a1
    rts
;Each line a run prints for what it did, and the one a dry run prints in its place, with the same arguments.
drywords:
    dc.l armedkickmsg,dryarmedkickmsg
    dc.l armedromexecmsg,dryarmedromexecmsg
    dc.l regionmsg,dryregionmsg
    dc.l nextresetmsg,drynextresetmsg
    dc.l nextromexecmsg,drynextromexecmsg
    dc.l resettingmsg,dryresettingmsg
    dc.l preparedmsg,drypreparedmsg
    dc.l waitingmsg,drywaitingmsg
    dc.l flushedmsg,dryflushedmsg
    dc.l onrommsg,dryonrommsg
    dc.l triplemsg,drytriplemsg
    dc.l guardedmsg,dryguardedmsg
    dc.l checkedmsg,drycheckedmsg
    dc.l romnotesmsg,dryromnotesmsg
    dc.l moduleresetmsg,drymoduleresetmsg
    dc.l mapgoingmsg,drymapgoingmsg
    dc.l claimermsg,dryclaimermsg
    dc.l blockclaimermsg,dryblockclaimermsg
    dc.l savedmsg,drysavedmsg
    dc.l cutmsg,drycutmsg
    dc.l hidrecordedmsg,dryhidrecordedmsg
    dc.l hidnotrecordedmsg,dryhidnotrecordedmsg
    dc.l unansweredmsg,dryunansweredmsg
    dc.l notnowmsg,drynotnowmsg
    dc.l norivalmsg,drynorivalmsg
    dc.l replacesmsg,dryreplacesmsg
    dc.l downgrademsg,drydowngrademsg
    dc.l blocknotesmsg,dryblocknotesmsg
    dc.l guardovermsg,dryguardovermsg
    dc.l 0
dryrunmsg:
    dc.b "DRYRUN: what follows is what this run would do, worked out in full; it writes nothing the next reset reads, does not reset, and gives back what it reserves.",10,0
drydonemsg:
    dc.b "DRYRUN: nothing was armed, registered or written for the next reset, and there was no reset; what this run reserved is given back.",10,0
dryarmedkickmsg:
    dc.b "would arm: ColdCapture $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld; every reset would check the image by %s, which must come to $%08lx $%08lx, %ld retries %ld counts apart",10,0
dryarmedromexecmsg:
    dc.b "would arm: ColdCapture $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld; every reset would check the physical ROM's header by %s, which must come to $%08lx $%08lx, %ld retries %ld counts apart",10,0
dryregionmsg:
    dc.b "  KickMemPtr would reserve $%08lx..$%08lx, which the incoming exec AllocAbs's before any KickTag runs",10,0
drynextresetmsg:
    dc.b "After a real run the next reset would boot %s from $%08lx; the left mouse button held alone, ESC tapped, or $%02lx sent, during the window would boot the ROM instead.",10,0
drynextromexecmsg:
    dc.b "After a real run the next reset would boot the physical ROM's own modules on exec 45.20 at $%08lx; the left mouse button held alone, ESC tapped, or $%02lx sent, during the window would boot the plain ROM instead.",10,0
dryresettingmsg:
    dc.b "A real run would reset here.",10,0
drypreparedmsg:
    dc.b "would arm: ColdCapture $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld",10
    dc.b "  the next reset would move ExecBase into chip and zero MaxExtMem, which is $%lx now, and hand the machine straight back to the ROM",10
    dc.b "  ONE BOOT ONLY: the ROM clears ColdCapture before calling the stub, so the boot after that would be an ordinary one and the memory would come back",10,0
drywaitingmsg:
    dc.b "  %s: is validating now, so a real run would first wait up to 10s for it to finish, as a reset would start it over",10,0
dryflushedmsg:
    dc.b "  disk filesystems a real run would ask to write out their buffers before the reset: %ld",10,0
dryonrommsg:
    dc.b "no kick is armed, so this would register against the ROM at $%08lx: %ld bytes of chip at $%08lx",10,0
drytriplemsg:
    dc.b "would set the Kick triple: KickMemPtr $%08lx KickTagPtr $%08lx KickCheckSum $%08lx",10,0
dryguardedmsg:
    dc.b "  would install the module guard at $%08lx: the left mouse button held alone, ESC tapped, or $%02lx sent, in the first %ld counts of a boot, two a frame, would drop every module registered against the ROM, as a body failing its check would; either way the guard resets into a cold start, ExecBase rebuilt",10,0
drycheckedmsg:
    dc.b "  its %s $%08lx $%08lx would be checked at every boot before exec reads the triple, entry %ld of the guard's %ld",10,0
dryromnotesmsg:
    dc.b "  would register: %ld kick tag(s) reachable from KickTagPtr",10
    dc.b "  The ROM processes the triple on its own cold start, so this would run on the next reset with nothing else armed.",10
    dc.b "  NOTE after a real run this chip stays taken until a reboot, and UNKICK clears the triple and with it every module registered this way.",10,0
drymoduleresetmsg:
    dc.b "A real run would reset here, so that the modules registered run.",10,0
dryclaimermsg:
    dc.b "  claimer would be installed at $%08lx at priority %ld, and again at %ld for a body whose memory is listed later, registered as kick tags of their own",10,0
dryblockclaimermsg:
    dc.b "  claimer would be installed at $%08lx at priority %ld, registered as a kick tag of its own",10,0
drysavedmsg:
    dc.b "  a real run would save it to %s for $%08lx, checksum $%08lx; nothing on the Amiga would be changed",10,0
dryunansweredmsg:
    dc.b "A real run would not reboot: A filesystem did not answer.",10,0
drynotnowmsg:
    dc.b "What a real run armed or registered would take effect at the next reset.",10,0
drynorivalmsg:
    dc.b "  the running kickstart has no %s, so this would add a Resident rather than replace one",10,0
dryreplacesmsg:
    dc.b "  would replace the running kickstart's %s at the next reset: version %ld priority %ld outranks its %ld and %ld",10,0
drydowngrademsg:
    dc.b "  DOWNGRADE: %s's version %ld priority %ld would be raised to %ld and %ld, so it would replace the running kickstart's at the next reset",10,0
dryguardovermsg:
    dc.b "  ColdCapture holds our module guard at $%08lx: the kick would take it over, and the kicked image would boot with its block's own modules, not the ones LOADMODULE registered against the running ROM",10,0
dryblocknotesmsg:
    dc.b "  would register: %ld kick tag(s), and the block's free space would reach $%lx of $%lx",10
    dc.b "  The stub recomputes KickCheckSum at handover, so this would need no further arming; it would run on the next reset.",10,0
drylivemsg:
    dc.b "%s at $%08lx would go in memory the running kick holds, which a real run writes over in place and DRYRUN does not touch",10,0
drycutmsg:
    dc.b "MaxLocMem would be cut from $%lx to $%lx and ExecBase's checksum refitted",10
    dc.b "  the host would come back with %ldK of chip, its stack at $%lx, and $%lx..$%lx in no MemHeader",10,0
dryhidrecordedmsg:
    dc.b "  it would be recorded at $%lx, so KICK would find that chip and put the image at its top",10,0
dryhidnotrecordedmsg:
    dc.b "  it would NOT be recorded (no record for a top of $%lx, or that memory is taken), so KICK would need DEST and BLOCK by hand",10,0
drymapgoingmsg:
    dc.b "  a real run would stage it at $%08lx, and the routine at $%08lx would write it over $%08lx, read it back through the window and reset into $%08lx, where it would stay through every reset until the Amiga is switched off or another image is written over it",10,0
    even
