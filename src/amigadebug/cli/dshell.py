import sys
import re
import struct
import time
from ..doslibrary import DosLibrary
from ..execlibrary import ExecLibrary
from ._common import left, opensession
from .run import ARMPAD, _attached, _rbfresident, _wakeonce, deadline
#dshell names its control port for its CLI number, with a letter after it when that name is taken, as it is for a shell nested in another's CLI; MemClk's own is DSHELL.MEMCLK.
PORTNAME = re.compile(rb"DSHELL\.\d+(\.[A-Z])?")
#One block holds everything the shell and exec touch until the answer is in: the reply port, the soft interrupt the reply causes, that interrupt's code, the RexxMsg, then the command.
PORT = 0
INTERRUPT = 36
CODE = 60
MESSAGE = 72
COMMAND = 200
is_Code = 18
rm_Action = 28
rm_Result1 = 32
rm_Args = 40
RXMSGSIZE = 128
RXCOMM = 0x01000000
#Long enough for a shell idle at its prompt to have answered before the machine is asked back.
POLL = 1.0
def register(subparsers):
    parser = subparsers.add_parser("dshell", help="Drive a running dshell through its control port.")
    sub = parser.add_subparsers(dest="dshellcommand", required=True)
    send = sub.add_parser("send", help="Run a command line in a running dshell as if typed at its prompt, print the return code it answers, and exit with it: 255 for one outside 0 to 255, and 1 is also this tool's own failure. What the command prints goes to the shell's own console, so redirect it to a file to read it back with 'file get'. Needs setrbf resident, which is how the machine is asked back for the answer.")
    send.add_argument("command", nargs="*", help="The command line, e.g. 'echo >RAM:x hello'. None at all is an empty line, which brings an iconified shell's window back.")
    send.add_argument("--port", help="The shell's port, as its portname variable holds it: DSHELL.<CLI number>, or DSHELL.<n>.A to .Z when that was taken. Defaults to the one CLI's, its latest letter when it has several.")
    send.add_argument("--timeout", type=deadline, default=60.0, help="Seconds to wait for the answer, or 'none'. A shell answers between lines, so a long command delays it. Defaults to 60.")
    send.set_defaults(run=runsend)
    return parser
def findport(session, name):
    execlib = session.execlib
    ports = []
    for (addr, header) in execlib.nodeheaders(execlib.base + execlib.PortList):
        portname = execlib.nodeheaderwithname(header)[5]
        if PORTNAME.fullmatch(portname):
            ports.append((addr, portname.decode("latin-1")))
    names = ", ".join(portname for (addr, portname) in ports) or "none"
    if name:
        #Exact, as FindPort compares.
        chosen = [port for port in ports if port[1] == name]
        if not chosen:
            raise SystemExit(f"No port named {name}. dshell ports: {names}.")
        return chosen[0]
    if len({portname.split(".")[1] for (addr, portname) in ports}) != 1:
        raise SystemExit(f"{'No dshell has a control port' if not ports else 'More than one dshell has a port'}; name one with --port. dshell ports: {names}.")
    #Shells nested in one CLI take its letters in turn, so the latest letter is the innermost, the one reading.
    return max(ports, key=lambda port: port[1])
def busy(session, port):
    #A shell at its prompt waits on its port's signal; anything else is a command running, or a wait of its own, and the line then waits for the next prompt.
    amiga = session.amiga
    task = amiga.peek32(port + ExecLibrary.mp_SigTask)
    bit = amiga.peek8(port + ExecLibrary.mp_SigBit)
    if amiga.peek8(task + ExecLibrary.tc_State) == ExecLibrary.TS_WAIT and amiga.peek32(task + ExecLibrary.tc_SigWait) >> bit & 1:
        return None
    cli = amiga.peek32(task + DosLibrary.pr_CLI) << 2
    if cli and amiga.peek32(cli + DosLibrary.cli_Module):
        name = amiga.peek32(cli + DosLibrary.cli_CommandName) << 2
        return "running " + (amiga.readmem(name + 1, amiga.peek8(name)).decode("latin-1") if name else "a command")
    return "busy"
def build(session, line):
    execlib = session.execlib
    text = line.encode("latin-1") + b"\0"
    size = COMMAND + len(text)
    block = execlib.AllocMem(size, execlib.MEMF_PUBLIC | execlib.MEMF_CLEAR)
    if not block:
        raise SystemExit(f"The Amiga has no {size} bytes free for the message.")
    image = bytearray(size)
    #A soft interrupt, not a signal: no task waits here, and its code re-arms RBF, which only setrbf's own entry re-arms on resume, so the reply itself lets the magic byte in.
    image[PORT + ExecLibrary.ln_Type] = ExecLibrary.NT_MSGPORT
    image[PORT + ExecLibrary.mp_Flags] = ExecLibrary.PA_SOFTINT
    struct.pack_into(">I", image, PORT + ExecLibrary.mp_SigTask, block + INTERRUPT)
    image[PORT + ExecLibrary.mp_MsgList + ExecLibrary.lh_Type] = ExecLibrary.NT_MESSAGE
    struct.pack_into(">I", image, PORT + ExecLibrary.mp_MsgList + ExecLibrary.lh_Head, block + PORT + ExecLibrary.mp_MsgList + ExecLibrary.lh_Tail)
    struct.pack_into(">I", image, PORT + ExecLibrary.mp_MsgList + ExecLibrary.lh_TailPred, block + PORT + ExecLibrary.mp_MsgList + ExecLibrary.lh_Head)
    image[INTERRUPT + ExecLibrary.ln_Type] = ExecLibrary.NT_INTERRUPT
    struct.pack_into(">I", image, INTERRUPT + is_Code, block + CODE)
    image[CODE:CODE + len(ARMPAD)] = ARMPAD
    image[MESSAGE + ExecLibrary.ln_Type] = ExecLibrary.NT_MESSAGE
    struct.pack_into(">I", image, MESSAGE + ExecLibrary.mn_ReplyPort, block + PORT)
    struct.pack_into(">H", image, MESSAGE + ExecLibrary.mn_Length, RXMSGSIZE)
    struct.pack_into(">I", image, MESSAGE + rm_Action, RXCOMM)
    struct.pack_into(">I", image, MESSAGE + rm_Args, block + COMMAND)
    image[COMMAND:] = text
    session.amiga.writemem(block, bytes(image))
    execlib.ClearCacheU()
    return (block, size)
def replied(session, block):
    return session.amiga.peek32(block + PORT + ExecLibrary.mp_MsgList + ExecLibrary.lh_Head) == block + MESSAGE
def runsend(args):
    line = " ".join(args.command)
    session = opensession(args)
    try:
        (port, name) = findport(session, args.port)
        if not _rbfresident(session):
            raise SystemExit("setrbf is not resident, so the machine could not be asked back for the answer. Run setrbf on the Amiga first.")
        if (doing := busy(session, port)):
            print(f"{name} is not at its prompt ({doing}), so the line waits until it is.", file=sys.stderr)
        (block, size) = build(session, line)
        session.execlib.PutMsg(port, block + MESSAGE)
    except BaseException:
        session.close()
        raise
    print(f"Sent {line!r} to {name}. Resuming until it answers.", file=sys.stderr)
    limit = None if args.timeout is None else time.time() + args.timeout
    while True:
        #The snippets stay for the next attach to reuse: freeing and uploading them again was 100 of a send's 140s (MEASURED under fs-uae 37.175).
        session.close(resume=True, free=False)
        time.sleep(POLL)
        if not args.wake and not _wakeonce(args):
            raise SystemExit(f"The machine did not answer the magic byte, so it is STILL RUNNING. The message at {block:#x} stays allocated for {name} to answer.")
        session = _attached(args)
        if session is None:
            raise SystemExit(f"The machine answered the magic byte, but attaching to it failed. The message at {block:#x} stays allocated for {name} to answer.")
        if replied(session, block):
            break
        if limit is not None and time.time() > limit:
            session.close(resume=True)
            raise SystemExit(f"{name} has not answered within {args.timeout}s. The Amiga is RUNNING, and the message at {block:#x} stays allocated for it to answer.")
    try:
        rc = struct.unpack(">i", session.amiga.readmem(block + MESSAGE + rm_Result1, 4))[0]
        session.execlib.FreeMem(block, size)
    finally:
        session.close()
    print(f"{name} answered return code {rc}.")
    print(left(session), file=sys.stderr)
    #An exit status is 8 bits, so 256 would read as success.
    return rc if 0 <= rc <= 255 else 255
