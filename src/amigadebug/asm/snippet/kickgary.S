    include "stublayout.i"
RTC_MATCHWORD equ $4afc
RTF_COLDSTART equ 1
NT_UNKNOWN equ 0
GARYCOLDBOOT equ $de0002
;Leaves the A3000's and A4000's cold-boot flag, bit 7 of $DE0002, as the next reset needs it. Their socket ROMs throw ExecBase away at a reset that finds it set, before ColdCapture is ever called.
;Clear for a kick that persists: an A500/A600 image's Gayle probe writes INTENA through $DE109A, which sets it, so this runs below the last such probe, scsi.device's at priority 10.
;Set for a one-shot kick, which is over once it has booted: no stub of ours runs at the next reset, and that cold boot is what turns off a 68030's MMU in an A3000, which a reset out of AROS leaves on.
;The data leads the code behind no jump at all, since exec enters at rt_Init and never at offset 0.
romtag:
    dc.w RTC_MATCHWORD
    dc.l 0 ;rt_MatchTag, patched
    dc.l 0 ;rt_EndSkip, patched
    dc.b RTF_COLDSTART
    dc.b 1 ;rt_Version
    dc.b NT_UNKNOWN
    dc.b KICKGARY_PRI
    dc.l 0 ;rt_Name, patched
    dc.l 0 ;rt_IdString, patched
    dc.l 0 ;rt_Init, patched
init:
    lea romtag(pc),a0
    move.w KICKBLOCK_RESIDENT+KICKRESIDENT_OFF_FLAGS-KICKBLOCK_GARY-KICKGARY_OFF_ROMTAG(a0),d0
    btst #KICKRESIDENT_ONESHOT,d0
    bne.b .cold
    bclr #7,GARYCOLDBOOT
    moveq #0,d0
    rts
.cold
    bset #7,GARYCOLDBOOT
    moveq #0,d0
    rts
