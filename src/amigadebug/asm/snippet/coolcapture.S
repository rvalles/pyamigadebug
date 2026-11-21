_LVODebug equ -114
;The capture vector a soft kick can actually be diagnosed from. ColdCapture runs before exec exists, so Debug() there kills the machine -- measured, a blink and a reset with no debugger at all. CoolCapture is called with exec up and the ROM's serial already initialised, and BEFORE the resident walk, which is exactly the window a kicked boot has been dying in. crashstrap plants the same vector for the same reason; this is its reset-proof twin, living in the kick block rather than in the snippet pool.
;NO STACK IS TOUCHED, which is not a style choice: crashstrap's version is two instructions for exactly this reason, and a movem to -(sp) here would write through whatever SP happens to hold at a point in the boot where exec may not have set SysStkUpper yet. A capture vector that corrupts memory to save registers would be a worse instrument than none. The cost is that this does not return, so the boot ends here rather than carrying on -- the same bargain crashstrap already makes.
start:
    movea.l $4.w,a6
    jmp _LVODebug(a6)
