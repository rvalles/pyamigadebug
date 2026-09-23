;Flash autoselect identify.
;Runs entirely from RAM so it stays safe in Mode II, where the kickstart is the flash die itself and an autoselect would starve the CPU's own fetches.
;a0 window base. Returns (manufacturer<<16)|device in d0.
flashid:
    move.w #$aaaa,$aaa(a0)
    move.w #$5555,$554(a0)
    move.w #$9090,$aaa(a0)
    move.w (a0),d1 ;first read after a command cycle can glitch, discard it
    moveq #0,d0
    move.w (a0),d0
    swap d0
    move.w 2(a0),d1
    move.w 2(a0),d0
    move.w #$f0f0,(a0) ;back to reading array data
    rts
