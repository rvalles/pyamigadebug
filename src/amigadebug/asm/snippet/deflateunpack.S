;A chunk of 512-byte units unpacked from one gzip member (RFC 1952 around RFC 1951's DEFLATE) by the tree's own inflater, exe/softkick/inflate.i: it reads nothing past the member, writes nothing outside the units, and holds the member to the size and the CRC-32 its trailer gives. For a member nothing has vouched for; deflateunpack_unsafe.S is the faster one for a member that crossed the line checked.
;a0 the member, d1 its length, a1 the units, d0 how many (1 to 65535), a2 0 for no CRC and anything else for one, a3 INF_SIZE bytes (8452) on an even address for the inflater's codes, a4 the first of crc32.o's four tables.
;Returns d0 the CRC of the units: the trailer's own where the member inflated to exactly them under it, else taken of them as the member left them, holding anything and nothing outside them touched.
;Or where a2 is 0, gunzip's answer with the trailer's CRC unchecked, 0 for a member that inflated to exactly the units: for a caller whose check of them comes later, such as a disk write's read-back.
;What inflate.i is laid out by, as softkick lays it out: a code's limits and biases by length, its symbols sorted, and a first-level table of 1<<LOOKBITS longwords; then the work area of three such codes.
LOOKBITS equ 9
HUF_LIMIT equ 0
HUF_BIAS equ HUF_LIMIT+2*16
HUF_SORTED equ HUF_BIAS+2*16
HUF_LOOK equ HUF_SORTED+2*288
HUF_SIZE equ HUF_LOOK+(4<<LOOKBITS)
INF_LENGTHS equ 0
INF_LITLEN equ 320
INF_DIST equ INF_LITLEN+HUF_SIZE
INF_CODELEN equ INF_DIST+HUF_SIZE
INF_COUNT equ INF_CODELEN+HUF_SIZE
INF_NEXTCODE equ INF_COUNT+2*16
INF_INEND equ INF_NEXTCODE+2*16
INF_SIZE equ INF_INEND+4
;gunzip takes its work area at g_inflate past a5: here a5 is that area.
g_inflate equ 0
deflateunpack:
    movem.l d2-d7/a2-a6,-(sp)
    movea.l a3,a5
    move.l a2,d2
    beq.b .bare
    movea.l a4,a2
.bare
    movea.l a0,a4
    move.l d1,d7
    moveq.l #9,d1
    lsl.l d1,d0
    move.l d0,d1
    move.l d7,d0
    bsr.w gunzip
    move.l a2,d2
    beq.b .out
    tst.l d0
    bne.b .astray
    lea.l -8(a4,d7.l),a0
    bsr.w le32
    bra.b .out
.astray
    movea.l a1,a0
    move.l d1,d0
    moveq.l #0,d1
    movea.l a2,a1
    bsr.w crc32sliced
.out
    movem.l (sp)+,d2-d7/a2-a6
    rts
    include "softkick/inflate.i"
;gunzip calls crc32sliced: a 68020's build gives it the scaled-index one under that name.
    ifd CPU020
crc32sliced:
    include "crc32sliced_020.i"
    else
    include "crc32sliced.i"
    endif
