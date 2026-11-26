import sys
from ..gdbserver import GDBServer
from ._common import opensession
def register(subparsers):
    parser = subparsers.add_parser("gdbserver", help="Serve the halted Amiga to gdb over the remote serial protocol.")
    parser.add_argument("--listen", default="127.0.0.1", help="Address to listen on. Defaults to 127.0.0.1: the protocol has no authentication and grants whoever connects full memory access.")
    parser.add_argument("--port", type=int, default=2159, help="TCP port to listen on. Defaults to 2159.")
    parser.set_defaults(run=run)
    return parser
def run(args):
    #No snippets: their transport is bootstrapped behind a session-long Disable(), and this session hands the machine back every time gdb continues.
    session = opensession(args, execlib=False, snippets=False, proxy=False)
    #A plain Debug() entry under AROS has no frame for gdb's registers or its continue, and a session without exec does not promote one at its attach.
    session._promote()
    server = GDBServer(debugger=session.amiga, debug=args.debug)
    try:
        server.serve(args.listen, args.port)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
    finally:
        if server.running:
            #Not close(): the machine is not at a prompt, so restoring a context would write registers at a running CPU.
            print("gdb left the Amiga running; closing the port without touching it.", file=sys.stderr)
            session.serial.close()
        else:
            session.close()
    return 0
