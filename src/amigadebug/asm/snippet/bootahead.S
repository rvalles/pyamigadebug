;Entered from 1.3's strap in place of dos.library's rt_Init, which the boot block was made to hand it: by then the boot block has returned and the strap has made the floppy's own boot node and queued it.
;dos.library boots the head of expansion's boot list and then mounts every floppy drive but the boot volume's itself, so with another node merely put ahead of the strap's it mounts DF0 twice.
;So the strap's node comes off the list, the wanted one goes to its head, and dos.library is entered with every register as the strap left it.
_LVOAddHead equ -240
_LVORemove equ -252
eb_MountList equ 74
bn_DeviceNode equ 16
dn_Name equ 40
start:
    movem.l d0-d1/a0-a2/a6,-(sp)
    movea.l 4.w,a6
    movea.l expansion(pc),a2
    movea.l eb_MountList(a2),a1
.next
    move.l (a1),d1 ;zero at the list's tail
    beq.b .gone
    movea.l bn_DeviceNode(a1),a0
    move.l dn_Name(a0),d0
    lsl.l #2,d0
    movea.l d0,a0
    cmpi.l #$03444630,(a0) ;the BSTR "DF0", which the strap alone makes
    beq.b .found
    movea.l d1,a1
    bra.b .next
.found
    jsr _LVORemove(a6)
.gone
    movea.l wanted(pc),a1
    jsr _LVORemove(a6)
    lea.l eb_MountList(a2),a0
    movea.l wanted(pc),a1
    jsr _LVOAddHead(a6)
    movem.l (sp)+,d0-d1/a0-a2/a6
    movea.l dosinit(pc),a0
    jmp (a0)
;Filled in by the host: ExpansionBase, the wanted BootNode, dos.library's rt_Init.
expansion:
    dc.l 0
wanted:
    dc.l 0
dosinit:
    dc.l 0
