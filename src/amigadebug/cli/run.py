import sys
import struct
import time
from ..callproxy import CallProxy, Woken, hookplace
from ..crashstrap import openlink
from ..debugger import DebuggerLinkError
from ..doslibrary import DosLibrary
from ..execlibrary import ExecLibrary
from ..resources import asmdata
from ..session import DEBUGGERS
from ..stublayout import RBFMAGIC, RBF_IVECT, RBF_MAGIC, RUNEXIT_ARM, RUNEXIT_HOOK, RUNEXIT_RECORD, RUNEXIT_WORK, RUNEXITBLOCK
from ._common import left, opensession
from .files import _opendos
#Chosen to be somewhere a write costs nothing and survives no reboot, since this is a scratch file the host deletes again.
DEFAULTOUTPUT = "RAM:amigadebug-run.out"
#A detached program's exit: nothing waits for it, so nothing stops there.
RTSPAD = b"\x4e\x75"
#move.w #INTF_SETCLR|INTF_RBF,INTENA then rts, for dshell send's reply interrupt. THIS HAS TO RUN ON THE AMIGA, after the resume: every debugger entry disables RBF, ROM-Wack's own restore is a second clear rather than a restore, and setrbf's daemon only re-arms after its OWN Debug() returns, so anything the host writes before resuming is undone and the magic byte stays dead until the next reboot.
ARMPAD = bytes.fromhex("33fc880000dff09a4e75")
#A wake has to end whether or not it succeeds: a machine that has not answered the byte by then is not going to, and "wait forever" would hang on a dead setrbf rather than say so.
WAKETIMEOUT = 60.0
#What a finished program gets to leave exec's lists in, before the read-back gives up on it.
GONEWAIT = 30.0
def deadline(text):
    #"none" rather than 0, since a zero timeout reads as "do not wait" and this means the opposite.
    return None if text.strip().lower() == "none" else float(text)
def register(subparsers):
    parser = subparsers.add_parser("run", help="Run an Amiga executable and print what it printed. The machine runs while it does, and comes back on its own when it exits.")
    parser.add_argument("path", help="Amiga-side path of the executable, e.g. C:rbfstatus or DF1:WhichAmiga.")
    parser.add_argument("--output", help=f"Send its output to this Amiga-side path and leave it there, instead of the temporary {DEFAULTOUTPUT} that is deleted once read.")
    parser.add_argument("--timeout", type=deadline, default=60.0, help="Seconds to wait for it to exit, or 'none' to wait for as long as it takes, which is what a program you quit yourself needs. Defaults to 60. Past it the program runs on, and when it does exit the Amiga waits there until a host answers, which any --wake command does.")
    parser.add_argument("--detach", action="store_true", help="Launch it and leave the machine running, instead of waiting for it at all. For something that never exits on its own: a demo, an intro, anything that takes the machine over. Nothing is read back, its output goes to NIL: unless --output names a file, and its exit stops nothing.")
    parser.add_argument("--stack", type=int, default=8192, help="Stack for the new process. Defaults to 8192.")
    parser.add_argument("--resident", action="store_true", help="Take the path as the NAME of a resident command rather than a file to load, which is what the shell does before it looks at the path. LoadSeg never consults that list, so a ROM command has no file to load.")
    parser.add_argument("--cli", action="store_true", help="Give it a CLI structure. Our own tools do not need one, but a program written as a shell command blocks without it, taking itself for Workbench-launched. As a shell does, what cli_Module names at its exit is unloaded, so a program that zeroes it to stay resident, as SetPatch does, stays loaded (with --detach, nothing is judged).")
    parser.add_argument("--host", action="store_true", help="Take the path as a file on THIS machine: a hunk executable the debugger relocates and writes into Amiga memory itself, instead of LoadSeg on an Amiga path. For running something that is not on any Amiga disk.")
    parser.add_argument("--args", default="", help="The command line to hand it, as a shell would, e.g. 'x RAM:file.lha'. Most programs read it only when given --cli.")
    parser.set_defaults(run=run)
    return parser
def _rbfresident(session):
    #Arming an interrupt nothing handles would be a storm, since nothing would clear INTREQ, so the exit only arms when setrbf's own magic is behind the vector.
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
def _armexit(session, wakeable):
    #A block of its own for each run, so two runs never meet at one exit; its record's address is what the proxy's greeting names this run by.
    image = bytearray(asmdata("runexit.o"))
    (hook, work) = hookplace(session.snip)
    struct.pack_into(">H", image, RUNEXIT_ARM, 1 if wakeable else 0)
    struct.pack_into(">I", image, RUNEXIT_HOOK, hook)
    struct.pack_into(">I", image, RUNEXIT_WORK, work)
    pad = session.execlib.AllocMem(RUNEXITBLOCK, session.execlib.MEMF_PUBLIC)
    if not pad:
        raise MemoryError(f"AllocMem() failed for the {RUNEXITBLOCK}-byte exit block.")
    session.snip.verifiedwritemem(pad, bytes(image))
    #The exit is code the new process will run.
    session.execlib.ClearCacheU()
    return pad
def _gone(session, process):
    #Off both of exec's lists. The wake runs in setrbf's Process or a call task, so a program still on its way out is ready or waiting.
    return not any(addr == process for offset in (ExecLibrary.TaskReady, ExecLibrary.TaskWait) for (addr, header) in session.execlib.nodeheaders(session.execlib.base + offset))
def _readback(args, process, fh, leftovers, pad, outpath, module):
    #dos closes the output as the program dies (v37+), and below that nothing may be closed or freed under a program still returning through it; so each wake looks first, and lets go again while the program is there.
    end = time.monotonic() + GONEWAIT
    while True:
        session = opensession(args, wake=True)
        try:
            if _gone(session, process):
                (dosutil, dosbase) = _opendos(session)
                try:
                    #CreateProc was never told about this handle, so dos closes nothing at the child's death: MEASURED, the file is still exclusively locked here, and the buffer is still unwritten.
                    if leftovers and leftovers[1]:
                        dosutil.doslib.Close(fh)
                    data = dosutil.readfile(outpath)
                    if not args.output:
                        dosutil.doslib.DeleteFile(session.snip.getaddrstr(outpath))
                    if leftovers:
                        dosutil.reap(leftovers, module)
                    session.execlib.FreeMem(pad, RUNEXITBLOCK)
                finally:
                    session.execlib.CloseLibrary(dosbase)
                return (data, session)
        finally:
            session.close()
        if time.monotonic() > end:
            raise SystemExit(f"{args.path} reached its exit and was let go, but is still on exec's lists {GONEWAIT}s later, so nothing of it was closed or freed. Its output is in {outpath}; read it with 'file get' once it is gone.")
        time.sleep(0.2)
def run(args):
    outpath = args.output or ("NIL:" if args.detach else DEFAULTOUTPUT)
    session = opensession(args)
    pad = None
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
        if not args.detach:
            pad = _armexit(session, wakeable)
        try:
            (process, fh, leftovers) = dosutil.launch(args.path, outpath, pad or session.snip.getaddr(RTSPAD), stacksize=args.stack, cli=args.cli, args=args.args, seglist=seglist, hostdata=hostdata, asshell=not args.detach)
        except IOError as error:
            raise SystemExit(str(error)) from None
        session.execlib.CloseLibrary(dosbase)
    except BaseException as error:
        #Nothing else was armed: the block is all a failed launch leaves, and only a link that still answers can give it back.
        if pad is not None and not isinstance(error, DebuggerLinkError):
            session.execlib.FreeMem(pad, RUNEXITBLOCK)
        session.close()
        raise
    print(f"Started {'resident ' if args.resident else ''}{'host-loaded ' if args.host else ''}{args.path}{f' with arguments {args.args!r}' if args.args else ''} as process {process:#x}, output to {outpath}. "
          + ("Resuming and letting go." if args.detach else "Resuming until it exits."), file=sys.stderr)
    if args.detach:
        #free=False keeps the snippet block, and with it the rts the program returns through.
        session.close(resume=True, free=False)
        print("Detached. The Amiga is RUNNING and nothing here is waiting for it; when the program exits nothing stops, and nothing of it is read back.", file=sys.stderr)
        if leftovers:
            print(f"Below dos 37 nothing closes its output or frees its launch block when it exits, so {outpath} stays open and that memory allocated until a reboot.", file=sys.stderr)
        return 0
    #The port stays open from the hand-back to the greeting: the exit greets once by itself, and what arrives while no port is open is lost.
    link = session.serial
    session.close(resume=True, free=False, keeplink=True)
    module = None
    try:
        hook = CallProxy(Woken(link, DEBUGGERS[args.debugger]))
        heard = hook.hear(pad + RUNEXIT_RECORD, args.timeout)
        if heard:
            code = hook.hooked[1]
            print(f"Reached its exit. Return code {code} ({'ok' if not code else 'non-zero'}).")
            if leftovers and args.cli:
                #A shell unloads what cli_Module names once the command is done, so a program that zeroed it to stay resident is kept.
                module = hook.peek32((hook.peek32(process + DosLibrary.pr_CLI) << 2) + DosLibrary.cli_Module)
                if not module:
                    print("It zeroed cli_Module, as a command that stays resident does, so it is left loaded, as a shell leaves it.")
            if leftovers and leftovers[1] and args.cli:
                #Ours to take back before dos tears the process down: the structure lives in the block reap() frees, and zero is what dos expects of a process it never gave a CLI to.
                hook.poke32(process + DosLibrary.pr_CLI, 0)
            #Lets the program finish in its own context: on v37+ dos closes its output only now.
            hook.stop()
    finally:
        link.close()
    if heard is None:
        raise SystemExit(f"{args.path} did not reach its exit within {args.timeout}s, so the Amiga is STILL RUNNING. When the program does exit the Amiga waits there until a host answers: any command with --wake finds it at that exit and lets it finish. Its output is in {outpath}.")
    if heard is False:
        raise SystemExit(f"{args.path} did not reach its exit: a debugger spoke on the line instead, so the Amiga entered one while the program ran, by a crash or a Debug() call. It is halted there; 'info' shows where. Its output is in {outpath}.")
    if not wakeable:
        raise SystemExit(f"{args.path} reached its exit, but setrbf is not resident so there is no way to ask the machine back. It is STILL RUNNING and its output is in {outpath}; read it with 'file get' once you are back in the debugger.")
    (data, session) = _readback(args, process, fh, leftovers, pad, outpath, module)
    print(f"--- {len(data)} bytes from {args.path} ---")
    print(data.decode("latin-1"), end="" if data.endswith(b"\n") else "\n")
    print(left(session), file=sys.stderr)
    return 0
