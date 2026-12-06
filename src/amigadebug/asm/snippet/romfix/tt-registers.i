;tt-registers: AmigaOS 3.2's 68030.library loads TT0 and TT1 with $00FF8707 before every reboot it makes: every address transparent, cache inhibited. No A500, A600, A1200, A2000 or A4000 kickstart writes them, so on a 68030 that keeps them across a RESET instruction whatever boots next caches nothing, and reads no translation table it sets up.
;ttr clears a register that is enabled for every address with cache inhibit set, while translation is off: nobody sets that to keep it.
;By AttnFlags, so under a 1.x exec, which knows no 68030, they stay as found.
    ifnd AFB_68030
AFB_68030 equ 2
    endc
    ifnd AFB_68040
AFB_68040 equ 3
    endc
;Enabled, all eight bits of the address mask, cache inhibit
TTR_STALE equ $00ff8400
;After 3.1 one pass runs: the cold one for the resident, the dos one for C:romfix.
ttr_pass equ PASS_COLD|PASS_COLD41|PASS_DOS41
ttr_name:
    dc.b "68030 transparent translation registers",0
    even
;Nothing stale is nothing to fix on this machine, and romfix says nothing of it.
ttr_gate:
    btst.b #AFB_68030,AttnFlags+1(a6)
    beq.b .absent
    btst.b #AFB_68040,AttnFlags+1(a6)
    bne.b .absent
    moveq.l #0,d2
    bsr.b ttr_super
    tst.w d3
    beq.b .absent
    moveq.l #FX_INSTALLED,d0
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
ttr_install:
    moveq.l #1,d2
    bsr.b ttr_super
    moveq.l #FX_INSTALLED,d0
    rts
;d3 = how many of the two are stale; with d2 set each of those is cleared. Neither is stale while translation is on.
ttr_super:
    move.l a5,-(sp)
    lea.l .super(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
    rts
.super
    machine 68030
    moveq.l #0,d3
    move.l #TTR_STALE,d1
    clr.l -(sp)
    subq.l #4,sp
    pmove tc,(sp)
    tst.l (sp)
    bmi.b .out
    pmove tt0,(sp)
    move.l (sp),d0
    and.l d1,d0
    cmp.l d1,d0
    bne.b .second
    addq.w #1,d3
    tst.w d2
    beq.b .second
    pmove 4(sp),tt0
.second
    pmove tt1,(sp)
    move.l (sp),d0
    and.l d1,d0
    cmp.l d1,d0
    bne.b .out
    addq.w #1,d3
    tst.w d2
    beq.b .out
    pmove 4(sp),tt1
.out
    addq.l #8,sp
    machine 68000
    rte
