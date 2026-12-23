import sys
from ..doslibrary import DosLibrary
from ._common import left, opensession
from .files import _opendos
#What the shell's own Break sends, and what a keyboard nobody is sitting at would have sent.
#RKRM DOS: the shell tests SIGBREAKF_CTRL_D between commands whenever cli_Interactive is false, which is exactly when it is running a script, and answers ERROR_BREAK. Ctrl-C is for interrupting a program.
#Nothing here is asynchronous -- AmigaDOS cannot terminate a process at all -- so a signal is a request that is only looked at when the machine runs and the receiver next checks.
SIGNALS = {"C": DosLibrary.SIGBREAKF_CTRL_C, "D": DosLibrary.SIGBREAKF_CTRL_D,
           "E": DosLibrary.SIGBREAKF_CTRL_E, "F": DosLibrary.SIGBREAKF_CTRL_F}
def register(subparsers):
    parser = subparsers.add_parser("break", help="Send a CLI break to a process, as the shell's own Break command does.")
    parser.add_argument("--signal", choices=sorted(SIGNALS), default="C", help="Which break to send. C stops the running command; D aborts a script, which is what ends a startup-sequence and releases the lock the shell holds on it. Defaults to C, as Break does.")
    parser.add_argument("--cli", type=int, metavar="N", help="Signal CLI number N through FindCliProc instead of the process the debugger interrupted.")
    parser.set_defaults(run=run)
    return parser
def _taskname(session, task):
    name = session.amiga.peek32(task + session.execlib.ln_Name)
    return session.amiga.readmem(name, 32).split(b"\0")[0].decode("latin-1") if name else ""
def run(args):
    mask = SIGNALS[args.signal]
    #Only --cli needs dos.library, and with it the snippet transport to place its name; the default target is the task the debugger interrupted, which only the debugger knows.
    session = opensession(args, snippets=args.cli is not None, proxy=args.cli is not None)
    try:
        if args.cli is None:
            #The process the debugger interrupted. At a maybedebug entry that IS the shell running the startup-sequence, since an AmigaDOS command runs inside the shell's own process rather than one of its own.
            task = session.execlib.calltaskvictim or session.amiga.peek32(session.execlib.base + session.execlib.CurTask)
        else:
            (dosutil, dosbase) = _opendos(session)
            try:
                task = dosutil.doslib.FindCliProc(args.cli)
            finally:
                session.execlib.CloseLibrary(dosbase)
            if not task:
                raise SystemExit(f"there is no CLI {args.cli}.")
        name = _taskname(session, task)
        session.execlib.Signal(task, mask)
    finally:
        session.close()
    print(f"Sent CTRL_{args.signal} ({mask:#x}) to {task:#x} {name!r}.")
    #Signal only sets a bit; nothing looks at it until the machine runs and the shell reaches its next check.
    print("It is a bit set on the task, so nothing happens until the Amiga runs: resume for it to take effect.", file=sys.stderr)
    print(left(session), file=sys.stderr)
    return 0
