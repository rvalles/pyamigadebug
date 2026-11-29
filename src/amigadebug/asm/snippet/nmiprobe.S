    include "nmiprobe.i"
;The probe the NMI stub carries on a 68020 or later, copied right behind it: the stub's jmp enters here with its long pushed above the frame, and a held request goes on to where that jmp would have gone.
start:
    nmiprobe flags,4
    move.l (sp),-(sp)
    move.l next(pc),4(sp)
    movea.l (sp)+,a0
    rts
flags:
    dc.b 0
    dc.b 0
gone:
    dc.l 0
;The stub's own target, patched at install.
next:
    dc.l 0
