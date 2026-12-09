;Whether this 68030's MMU translates, in d0 for the host: a0 = MMUTEST_SIZE bytes of the host's, a6 = ExecBase.
    include "stublayout.i"
    bsr.b mmutest
    rts
    include "mmutest.i"
