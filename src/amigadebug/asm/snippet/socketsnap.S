;The socket ROM as the hardware holds it, for the host: a0 = SOCKETSNAP_SIZE bytes of the host's, a6 = ExecBase.
    include "stublayout.i"
    bsr.b socketsnap
    rts
    include "socketsnap.i"
