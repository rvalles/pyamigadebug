;The 68010+ vector base for the VBR tools: read it, set it, and find or make setvbr's table.
;*** CODE: include it at the end of a tool, as arosdetect.i, never at the top.
;setvbr's table lives in one block found through a public port, since a ROM-Wack entry on 1.3 and 2.04 zeroes VBR and nothing else would lead back to it.
    include "getvbr.i"
    ifnd MemList
MemList equ 322
    endif
    ifnd mh_Attributes
mh_Attributes equ 14
    endif
    ifnd mh_First
mh_First equ 16
    endif
    ifnd mh_Lower
mh_Lower equ 20
    endif
    ifnd mh_Upper
mh_Upper equ 24
    endif
    ifnd mc_Bytes
mc_Bytes equ 4
    endif
    ifnd LIB_VERSION
LIB_VERSION equ 20
    endif
    ifnd _LVODisable
_LVODisable equ -120
    endif
    ifnd _LVOEnable
_LVOEnable equ -126
    endif
    ifnd _LVOForbid
_LVOForbid equ -132
    endif
    ifnd _LVOPermit
_LVOPermit equ -138
    endif
    ifnd _LVOAllocAbs
_LVOAllocAbs equ -204
    endif
    ifnd _LVOFreeMem
_LVOFreeMem equ -210
    endif
    ifnd _LVOAddPort
_LVOAddPort equ -354
    endif
    ifnd _LVORemPort
_LVORemPort equ -360
    endif
    ifnd _LVOFindPort
_LVOFindPort equ -390
    endif
    ifnd _LVOCacheClearU
_LVOCacheClearU equ -636
    endif
VBR_PORT equ 0 ;a MsgPort, PA_IGNORE, never sent to
VBR_NAME equ 34 ;its name, inside the block because the tool that made it is unloaded
VBR_TABLE equ 64
VBR_BLOCK equ VBR_TABLE+1024
VBR_MARGIN equ 256 ;the block sits this far inside its chunk, as AROS's mungwall walls an allocation on both sides (72 bytes before, 32 after)
VBR_SLOW equ $C00000 ;$C00000-$DBFFFF is fast to exec but sits on the chip bus
VBR_SLOWEND equ $DC0000
;d0 into VBR. a6 = ExecBase, kept.
putvbr:
    move.l a5,-(sp)
    lea.l .write(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
    rts
.write
    machine 68010
    movec d0,vbr
    machine 68000
    rte
;d0 = where the table goes: the live table is copied there and VBR pointed at it, interrupts off throughout. a6 = ExecBase.
vbrmove:
    move.l d2,-(sp)
    move.l d0,d2
    jsr _LVODisable(a6)
    bsr.b getvbr
    movea.l d0,a0
    movea.l d2,a1
    cmpa.l a0,a1
    beq.b .set
    move.w #256-1,d1
.copy
    move.l (a0)+,(a1)+
    dbra d1,.copy
.set
    move.l d2,d0
    bsr.b putvbr
    jsr _LVOEnable(a6)
    cmpi.w #37,LIB_VERSION(a6)
    blo.b .done ;1.x never turns a data cache on, and the table is data
    jsr _LVOCacheClearU(a6)
.done
    move.l (sp)+,d2
    rts
;a0 = setvbr's block, or 0 when there is none. a6 = ExecBase.
vbrfind:
    jsr _LVOForbid(a6)
    lea.l vbrname(pc),a1
    jsr _LVOFindPort(a6)
    move.l d0,-(sp)
    jsr _LVOPermit(a6)
    movea.l (sp)+,a0
    rts
;a0 = a new block, its port added, or 0 when no fast RAM off the chip bus could be had. a6 = ExecBase.
;Taken from a region chosen by address, as AllocMem(MEMF_FAST) can answer from $C00000 first (1.3 does when both are there).
vbralloc:
    movem.l d2/a2,-(sp)
    jsr _LVOForbid(a6)
    movea.l MemList(a6),a2
.region
    tst.l (a2)
    beq.b .none
    btst.b #2,mh_Attributes+1(a2) ;MEMF_FAST
    beq.b .next
    cmpi.l #VBR_SLOW,mh_Upper(a2)
    bls.b .take
    cmpi.l #VBR_SLOWEND,mh_Lower(a2)
    bhs.b .take
.next
    movea.l (a2),a2
    bra.b .region
;AllocAbs, not Allocate: AROS's Allocate leaves its allocator's index pointing into the block it hands out
.take
    movea.l mh_First(a2),a1
.chunk
    move.l a1,d0
    beq.b .next
    cmpi.l #VBR_BLOCK+2*VBR_MARGIN,mc_Bytes(a1)
    bhs.b .abs
    movea.l (a1),a1
    bra.b .chunk
.abs
    lea.l VBR_MARGIN(a1),a1
    move.l #VBR_BLOCK,d0
    jsr _LVOAllocAbs(a6)
    tst.l d0
    beq.b .next
    bra.b .got
.none
    moveq.l #0,d0
.got
    move.l d0,d2
    jsr _LVOPermit(a6)
    movea.l d2,a0
    tst.l d2
    beq.b .out
    moveq.l #VBR_TABLE/4-1,d1
.clear
    clr.l (a0)+
    dbra d1,.clear
    movea.l d2,a0
    lea.l VBR_NAME(a0),a1
    move.l a1,10(a0) ;ln_Name
    lea.l vbrname(pc),a0
.name
    move.b (a0)+,(a1)+
    bne.b .name
    movea.l d2,a1
    move.b #4,8(a1) ;NT_MSGPORT
    move.b #2,14(a1) ;PA_IGNORE
    lea.l 24(a1),a0
    move.l a0,20(a1) ;mp_MsgList empty: lh_Head at lh_Tail
    lea.l 20(a1),a0
    move.l a0,28(a1)
    jsr _LVOAddPort(a6)
    movea.l d2,a0
.out
    movem.l (sp)+,d2/a2
    rts
;a0 = setvbr's block, taken off the port list and freed. a6 = ExecBase.
vbrfree:
    move.l a0,-(sp)
    movea.l a0,a1
    jsr _LVORemPort(a6)
    movea.l (sp)+,a1
    move.l #VBR_BLOCK,d0
    jmp _LVOFreeMem(a6)
vbrname:
    dc.b "setvbr.table",0
    even
