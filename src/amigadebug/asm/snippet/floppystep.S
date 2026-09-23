;Pulses STEP on one drive a fixed number of times in one direction, and nothing else.
;The motor is left alone: stepping does not need it, and a drive latches that line on the falling edge of its own select, so driving both in the one write the CIA gives us would be a race.
;FlashFloppy refuses a step that would carry the cylinder past max-cyl or below zero, so stepping the whole range in one direction lands on that end whatever cylinder the head started on, and no recalibrate is needed first.
;Host round trips are what made this slow: two pokes per edge at tens of milliseconds each, against about a millisecond per step here.
;The body is shared with floppyxfer, which reaches the same routines rather than carrying a second copy. The include comes first because callargs enters this object at offset 0.
    include "floppystep.i"
