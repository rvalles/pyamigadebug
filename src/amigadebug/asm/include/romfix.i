;romfix's layouts, shared by the resident (snippet/romfixmodule.S) and C:romfix (exe/romfix.S), which incbins it.
;InitResident calls init with a0 = 0, a kick tag having no segment list; C:romfix calls it with a0 = its request.
ROMFIX_VERSION equ 1
ROMFIX_REVISION equ 0
;The id string; the module puts $VER: before it, so `version` finds it in the resident and, through the incbin, in C:romfix.
romfixid macro
    dc.b "romfix \<ROMFIX_VERSION>.\<ROMFIX_REVISION> (30.12.2026)",13,10,0
    endm
ROMFIX_PRI equ -30
;The request: its result, then one entry per fix the installer looked at.
RFQ_RESULT equ 0
RFQ_COUNT equ 2
RFQ_INSTALLED equ 4
RFQ_FLAGS equ 6 ;C:romfix's options, one bit each; a gate finds the request in a4, which is 0 in the resident
RFB_NOAGA equ 0 ;NOAGA: leave the AA chip set off
RFQ_FIXES equ 8
RFQ_NAME equ 0 ;an entry: the fix's name, absolute
RFQ_OUTCOME equ 4
RFQ_ENTRY equ 8
RFQ_MAXFIXES equ 32
RFQ_SIZE equ RFQ_FIXES+RFQ_MAXFIXES*RFQ_ENTRY
RF_DONE equ 0 ;markers planted, the fixes as reported
RF_KICKSTART equ 1 ;older than 1.2 (exec below 33): nothing done
RF_OURS equ 2 ;romfix was already in
RF_OTHER equ 3 ;another SetPatch was already in
RF_NOMEM equ 4
RF_AAONLY equ 5 ;exec 41 and up: no markers, and only the fixes that declare those kickstarts' passes
;A fix's outcome, from its gate or its install.
FX_INSTALLED equ 0
FX_OTHERROM equ 1 ;outside the fault's version window
FX_NOTFAULTY equ 2 ;the faulty code is not there: fixed in the image, or already patched by someone else
FX_ABSENT equ 3 ;what it fixes is not on this machine
FX_NOMEM equ 4
FX_ON equ 5 ;what it would turn on is on already
;Which passes of init run a fix, one bit each: the first, from cold start, or the second, once dos.library is up (2.0 and later only).
PASS_COLD equ 1
PASS_DOS equ 2
PASS_AGAIN equ 4 ;also C:romfix run with romfix already in, so its options still take effect
;The same two passes on exec 41 and up, which plant no markers, since Hyperion's SetPatch must still run there.
PASS_COLD41 equ 8
PASS_DOS41 equ 16
;The state block, made at the first pass of each boot: the three markers Commodore's SetPatches look for, in one allocation.
RS_SEM equ 0 ;a public SignalSemaphore: a MinList of what is installed at +46, version.w and revision.w at +58/+60, its name at +62
RS_SEMLIST equ RS_SEM+46
RS_SEMVER equ RS_SEM+58
RS_SEMREV equ RS_SEM+60
RS_SEMNAME equ RS_SEM+62
RS_PORT equ 80 ;"SetPatch Port": version.w +34, revision.w +36, a table +38 and its stride +42, its name +48
RS_PORTVER equ RS_PORT+34
RS_PORTREV equ RS_PORT+36
RS_PORTTABLE equ RS_PORT+38
RS_PORTSTRIDE equ RS_PORT+42
RS_PORTNAME equ RS_PORT+48
RS_PORTENTRY equ RS_PORT+64 ;the table: one entry, whose zero first longword ends it
RS_PORT01 equ 160 ;"SetPatch-01", its name at +34
RS_PORT01NAME equ RS_PORT01+34
RS_NODE equ 208 ;the semaphore's first node, which names romfix as the maker
RS_NODENAME equ RS_NODE+8
RS_SIZE equ 224
