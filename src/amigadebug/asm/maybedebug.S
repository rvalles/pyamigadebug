;Calls execlib->Debug() only if the longword at address 0 reads $FFFFFFFF.
;Meant for early in s:startup-sequence, so the debugger can decide from the bootblock whether this boot stops in a Process context.
;Address 0 is the reset initial-SSP slot, only fetched under the ROM overlay, so it is free once the OS is up.
;MEASURED: a value here does NOT survive a reset, as exec zeroes this cell early in ColdStart, so arming only works from the bootblock onwards.
;ONE-SHOT: the arming is consumed before Debug() is called, not after, so a re-arm from inside the session survives the resume.
;RETURNS 0 when it did nothing, so an ordinary boot is never disturbed.
;The debug path gives back whatever Debug() left in d0, so startup-sequence can branch on what the session decided.
_LVODebug equ -114
STRAPCELL equ 0
STRAPARM equ -1
start:
    cmpi.l #STRAPARM,STRAPCELL
    bne.b .notarmed
    clr.l STRAPCELL
    movea.l $4,a6
    jsr _LVODebug(a6)
    rts
.notarmed
    moveq.l #0,d0
    rts
