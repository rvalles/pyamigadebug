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
    session = opensession(args, execlib=False, snippets=False)
    try:
        GDBServer(debugger=session.amiga, debug=args.debug).serve(args.listen, args.port)
    except KeyboardInterrupt:
        print("Interrupted.")
    finally:
        session.close()
    return 0
