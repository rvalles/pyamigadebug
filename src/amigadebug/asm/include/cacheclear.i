;The caches cleared after code is copied into memory and before it runs there, for the tools that install a stub or a Process.
;*** CODE: include it past a tool's own entry, as getvbr.i, never at the top.
    ifnd AttnFlags
AttnFlags equ 296
    endif
    ifnd LIB_VERSION
LIB_VERSION equ 20
    endif
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
    ifnd _LVOCacheClearU
_LVOCacheClearU equ -636
    endif
;a6 = ExecBase, kept; d0-d1/a0-a1 are not.
;A 68020+ may hold instruction cache lines for the memory the stub was just copied into, from code that ran there before: CacheClearU from 37, by hand below it.
cacheclear:
    btst.b #1,AttnFlags+1(a6)
    beq.b .done
    cmpi.w #37,LIB_VERSION(a6)
    blo.b .byhand
    jmp _LVOCacheClearU(a6)
.byhand
    move.l a5,-(sp)
    lea.l .clear(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
.done
    rts
.clear
    machine 68020
    movec cacr,d0
    ori.w #$0808,d0
    movec d0,cacr
    machine 68000
    rte
