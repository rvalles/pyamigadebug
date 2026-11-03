from ..callproxy import CallProxy, Woken
from ..crashstrap import openlink, waitforentry
from ..debugentry import preparevbrback
from ..debugger import DebuggerLinkError
from ..doslibrary import DosLibrary
from ..execlibrary import ExecLibrary
from ..session import DEBUGGERS
from ..stublayout import RBFMAGIC, RBF_IVECT, RBF_MAGIC
from ._common import left, opensession
from .files import _opendos
#Chosen to be somewhere a write costs nothing and survives no reboot, since this is a scratch file the host deletes again.
DEFAULTOUTPUT = "RAM:amigadebug-run.out"
#setrbf's magic byte: how the machine is asked back once the child has finished dying.
MAGIC = 0xED
#Just an rts, for a machine with no setrbf to wake.
RTSPAD = b"\x4e\x75"
#move.w #INTF_SETCLR|INTF_RBF,INTENA then rts. THIS HAS TO RUN ON THE AMIGA, after the resume: every debugger entry disables RBF, ROM-Wack's own restore is a second clear rather than a restore, and setrbf's daemon only re-arms after its OWN Debug() returns, so anything the host writes before resuming is undone and the magic byte stays dead until the next reboot.
ARMPAD = bytes.fromhex("33fc880000dff09a4e75")
#A wake has to end whether or not it succeeds: by then the child has already exited, so a machine that has not answered the byte is not going to, and "wait forever" would hang on a dead setrbf rather than say so.
WAKETIMEOUT = 60.0
def deadline(text):
    #"none" rather than 0, since a zero timeout reads as "do not wait" and this means the opposite.
    return None if text.strip().lower() == "none" else float(text)
def register(subparsers):
    parser = subparsers.add_parser("run", help="Run an Amiga executable and print what it printed. The machine runs while it does, and comes back on its own when it exits.")
    parser.add_argument("path", help="Amiga-side path of the executable, e.g. C:rbfstatus or DF1:WhichAmiga.")
    parser.add_argument("--output", help=f"Send its output to this Amiga-side path and leave it there, instead of the temporary {DEFAULTOUTPUT} that is deleted once read.")
    parser.add_argument("--timeout", type=deadline, default=60.0, help="Seconds to wait for it to exit and hand the machine back, or 'none' to wait for as long as it takes, which is what a program you quit yourself needs. Defaults to 60.")
    parser.add_argument("--detach", action="store_true", help="Launch it and leave the machine running, instead of waiting for it at all. For something that never exits on its own: a demo, an intro, anything that takes the machine over. Nothing is read back and the Amiga is left running, so getting it back is yours to do.")
    parser.add_argument("--stack", type=int, default=8192, help="Stack for the new process. Defaults to 8192.")
    parser.add_argument("--resident", action="store_true", help="Take the path as the NAME of a resident command rather than a file to load, which is what the shell does before it looks at the path. LoadSeg never consults that list, so a ROM command has no file to load.")
    parser.add_argument("--cli", action="store_true", help="Give it a CLI structure. Our own tools do not need one, but a program written as a shell command blocks without it, taking itself for Workbench-launched.")
    parser.add_argument("--host", action="store_true", help="Take the path as a file on THIS machine: a hunk executable the debugger relocates and writes into Amiga memory itself, instead of LoadSeg on an Amiga path. For running something that is not on any Amiga disk.")
    parser.add_argument("--args", default="", help="The command line to hand it, as a shell would, e.g. 'x RAM:file.lha'. Most programs read it only when given --cli.")
    parser.set_defaults(run=run)
    return parser
def _rbfresident(session):
    #Arming an interrupt nothing handles would be a storm, since nothing would clear INTREQ, so the pad only arms when setrbf's own magic is behind the vector.
    data = session.amiga.peek32(session.amiga.execbase + RBF_IVECT)
    return bool(data) and not data & 1 and session.amiga.peek32(data + RBF_MAGIC) == RBFMAGIC
def _attached(args, **kwargs):
    #Attaching is the only thing that finds a debugger already parked, and every caller here wants a session
    #anyway, so the attach IS the test. Probing with alreadyparked() first and then opening the real session
    #is two attaches back to back, and the probe closes its link the moment it syncs, without draining: what
    #the ROM says after that last read sits in the host's UART and is handed to the NEXT connection, ahead of
    #its own traffic. MEASURED: the second attach then read an address echo whose newline belonged to the
    #stale line and stalled. That is #75 in a new place, and one attach cannot race itself.
    try:
        return opensession(args, **kwargs)
    except (DebuggerLinkError, TimeoutError):
        return None
def _cameback(args, **kwargs):
    #A child that exits at once parks BEFORE a listening link can be opened, and its entry banner goes into a
    #connection nobody is holding; a parked debugger then says nothing further, so listening alone waits out
    #the whole timeout for a byte that has already been and gone.
    #MEASURED: harmless at LAN latency, fatal at 130ms, where the gap is long enough to lose every fast exit.
    #The child parks at its exit hook in the debugger, which a magic byte must never reach.
    session = _attached(args, wake=False, **kwargs)
    if session is not None:
        return session
    if not waitforentry(args.serial, args.timeout, args.debugger):
        return None
    return _attached(args, wake=False, **kwargs)
def _wakeonce(args):
    #Exactly one byte: setrbf triggers on the first, and waitforentry's poke loop would send thousands more that land in the debugger's own input once it has parked.
    #Only ever reached with the machine running, since the caller has already tried attaching: that is what keeps a poke away from a parked SAD, whose idle banner only comes when its serial read times out and which a poke would suppress.
    #A proxy setrbf now points at greets instead of a debugger, and is sent on to Debug(), so the attach that follows finds the debugger as before.
    link = openlink(args.serial, args.debugger)
    try:
        woken = CallProxy(Woken(link, DEBUGGERS[args.debugger]))
        if woken.wake(timeout=WAKETIMEOUT if args.timeout is None else args.timeout):
            woken.handover(attach=False)
        return True
    except DebuggerLinkError:
        return False
    finally:
        link.close()
def run(args):
    outpath = args.output or DEFAULTOUTPUT
    session = opensession(args)
    try:
        (dosutil, dosbase) = _opendos(session)
        seglist = None
        if args.resident and args.host:
            raise SystemExit("--resident names something already in the machine and --host something on this one, so only one of them can say where the code comes from.")
        hostdata = open(args.path, "rb").read() if args.host else None
        if args.resident:
            entry = dosutil.findresident(args.path)
            if not entry:
                raise SystemExit(f"{args.path} is not in the resident list; 'resident list' shows what is.")
            seglist = entry["seg"]
        wakeable = _rbfresident(session)
        padcode = ARMPAD if wakeable else RTSPAD
        #A registered breakpoint, not a hand-built pad: on SAD the TRAP #15 vector goes back the moment nothing wants it, and being registered is what holds it across the resume.
        pad = session.snip.getaddr(padcode)
        session.amiga.setbreak(pad)
        original = session.amiga.breakvector()
        restorer = preparevbrback(session)
        (process, fh, leftovers) = dosutil.launch(args.path, outpath, pad, stacksize=args.stack, cli=args.cli, args=args.args, seglist=seglist, hostdata=hostdata)
        session.execlib.CloseLibrary(dosbase)
    except BaseException:
        session.close()
        raise
    print(f"Started {'resident ' if args.resident else ''}{'host-loaded ' if args.host else ''}{args.path}{f' with arguments {args.args!r}' if args.args else ''} as process {process:#x}, output to {outpath}. "
          + ("Resuming and letting go." if args.detach else "Resuming until it exits."))
    #free=False keeps the snippet block, and with it the breakpoint the child is going to return through.
    session.close(resume=True, free=False)
    if args.detach:
        #Deliberately everything the waiting path would have done, left undone: the handle stays open, the wrapper block stays allocated and the exit hook stays armed, because the child may still reach it.
        print("Detached. The Amiga is RUNNING and nothing here is waiting for it.")
        #Two outcomes and they need different answers, so say both rather than offering one that may be dead.
        print(f"If it exits it stops at the exit hook by itself and you will find the machine halted, with "
              f"{outpath} still open and the launch block still allocated, since nothing here freed them.")
        print(f"If it never exits, which is what --detach is for, the pad that arms RBF never runs and "
              f"{MAGIC:#x} will not wake it: that is the 84berry or a power cycle.")
        return 0
    #No snippets, and not just for speed: on SAD they bring the promotion with them, which moves the pc into a debugloop and hides the very entry this is about to read.
    session = _cameback(args, snippets=False)
    if session is None:
        raise SystemExit(f"{args.path} did not reach its exit within {args.timeout}s, so the Amiga is STILL RUNNING and this is the one command that leaves it that way. Enter the debugger yourself, by poking {MAGIC:#x} if setrbf is resident or through the 84berry, then read {outpath} with 'file get'.")
    #Our breakpoint means it reached the exit; anywhere else means it did not get that far.
    state = session.amiga.getmachinestate()
    pc = state["pc"]
    landed = pc - 2 == pad or pc == pad
    print(f"Came back at pc {pc:#x}: {'the exit hook' if landed else f'NOT the exit hook at {pad:#x}, so it did not reach its exit'}.")
    if not landed:
        #Never dispatched is a different failure from ran-and-went-astray, and the two need different next steps: still READY means the machine came back before the child had the CPU at all.
        taskstate = session.amiga.peek8(process + ExecLibrary.tc_State)
        if taskstate == ExecLibrary.TS_READY:
            print(f"The child at {process:#x} is still READY, so it never ran: the machine re-entered the debugger before exec dispatched it, and {outpath} will be empty.")
    #d0 at the hook is what the program returned: NP_ExitCode is handed it there, and the wrapper's jsr to the hook leaves the program's own d0 untouched, so both paths mean the same thing at the same point.
    if landed:
        print(f"Return code {state['d'][0] & 0xFFFFFFFF} ({'ok' if not state['d'][0] else 'non-zero'}).")
    if leftovers and landed and args.cli:
        #Ours to take back before dos tears the process down: the structure lives in the block reap() frees, and zero is what dos expects of a process it never gave a CLI to. A poke needs neither dos nor the snippets phase 2 must not ask for.
        session.amiga.poke32(process + DosLibrary.pr_CLI, 0)
    #On v36+ the exit hook runs BEFORE dos closes NP_Output, so nothing may be read yet: the word goes back and the child is let go to finish in its own context, arming RBF on its way out.
    #Restored by hand rather than through clearbreak, since this session never registered the breakpoint and its own bookkeeping does not know it.
    #The pc has to come back with it where the debugger does not rewind one itself: it sits past the trap, which is the middle of the pad's first instruction, and resuming there runs the operand as code.
    if not session.amiga.autoclears:
        #The SNAPSHOT is what has to be corrected, not just the register: resume() restores the context it took at attach over the frame, so a setreg here would simply be written back over.
        session.amiga.context["pc"] = pad
    session.amiga.poke16(pad, int.from_bytes(padcode[:2], "big"))
    #The hook is spent, so the vector its trap borrowed goes back: the session that borrowed it ended at the resume that let the child run, and none since has borrowed it to give back.
    session.amiga.releasebreakvector(original)
    #A ROM-Wack below exec 47 zeroed VBR at its trap, so the resume arms the restorer, which puts it back at the first level-3 interrupt; the cache clear below covers its code too.
    session.amiga.vbrrestorer = restorer
    #The child resumes on the word the trap was just fetched from, so close() clears the cache first.
    session.amiga.codedirty = True
    session.close(resume=True, free=False)
    if not wakeable:
        raise SystemExit(f"{args.path} reached its exit, but setrbf is not resident so there is no way to ask the machine back. It is STILL RUNNING and its output is in {outpath}; read it with 'file get' once you are back in the debugger.")
    session = _attached(args, wake=False)
    if session is None:
        if not args.wake and not _wakeonce(args):
            raise SystemExit(f"{args.path} finished, but the machine did not answer the {MAGIC:#x} byte, so it is STILL RUNNING. Its output is in {outpath}; read it with 'file get' once you are back in the debugger.")
        session = _attached(args)
    if session is None:
        raise SystemExit(f"{args.path} finished and the machine answered {MAGIC:#x}, but attaching to it failed. Its output is in {outpath}; read it with 'file get' once you are back in the debugger.")
    try:
        (dosutil, dosbase) = _opendos(session)
        try:
            #CreateProc was never told about this handle, so dos closes nothing at the child's death: MEASURED, the file is still exclusively locked here, and the buffer is still unwritten.
            if leftovers and landed:
                dosutil.doslib.Close(fh)
            data = dosutil.readfile(outpath)
            if not args.output:
                dosutil.doslib.DeleteFile(session.snip.getaddrstr(outpath))
            if leftovers and landed:
                dosutil.reap(leftovers)
        finally:
            session.execlib.CloseLibrary(dosbase)
    finally:
        session.close()
    print(f"--- {len(data)} bytes from {args.path} ---")
    print(data.decode("latin-1"), end="" if data.endswith(b"\n") else "\n")
    print(left(session))
    return 0
