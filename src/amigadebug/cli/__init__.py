import argparse
import os
import sys
import signal
from .. import __version__
from ..arossad import NoFrame
from ..berry84 import Berry84Error
from ..callproxy import ProxyMismatch
from ..session import DEBUGGERS
from ..softkick import Refused
from ._common import NotAttached
from . import a500flash, assign, berry, boot, breakcmd, clock, crashstrap, disk, dshell, files, hxcda, floppy, gdb, info, inputcmd, kickfile, memory, mount, nmi, power, regs, resident, rom, run, screen, screenshot, softkick, traps
def hangup(signum, frame):
    #Once: a shell passes the terminal's hangup on to its jobs, and a second would cut short the close the first began.
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    #What that close says has nowhere to go, and a write to a terminal that has gone would raise in the middle of it.
    sys.stdout = sys.stderr = open(os.devnull, "w")
    raise KeyboardInterrupt
def main(argv=None):
    #As Ctrl-C, so a kill or a timeout still runs the finally that closes the session instead of leaving a call half done in the frame.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    #A closed terminal too, where the platform has the signal and nothing has it ignored, as nohup does.
    if hasattr(signal, "SIGHUP") and signal.getsignal(signal.SIGHUP) is not signal.SIG_IGN:
        signal.signal(signal.SIGHUP, hangup)
    #A line at a time even into a pipe, so a reader taking both streams together sees them in the order written.
    sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(prog="amigadebug", description="Drive an Amiga through its kickstart ROM debugger over a serial port. The Amiga must already be halted in the debugger, which is what crashstrap is for when nothing else can put it there.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}", help="Print the version and exit.")
    #No fallback device: with two adapters plugged in, /dev/ttyUSB0 can be another machine's console.
    parser.add_argument("-s", "--serial", default=os.environ.get("AMIGADEBUG_SERIAL"), help="Serial device, or an rfc2217:// or socket:// URL. Defaults to $AMIGADEBUG_SERIAL; every group but berry and kickfile needs one of the two.")
    parser.add_argument("--debugger", choices=sorted(DEBUGGERS), default="romwack", help="Which debugger is listening. romwack and sad are the Commodore ROMs; arossad is AROS's own, which is unrelated and runs at 115200. Defaults to romwack.")
    parser.add_argument("--sync-timeout", type=float, default=None, help="Seconds to wait for the debugger to answer. Defaults to whatever the chosen debugger asks for. Where none answers in that time, a host that died may have left the Amiga in the call proxy: F is sent to end one, and where a debugger answers them the attach is made once more.")
    #30, not 29, whose 118229 baud a CP2102 turns into 128000.
    parser.add_argument("--serper", type=int, default=int(os.environ.get("AMIGADEBUG_SERPER", 30)), metavar="N", help="SERPER for bulk snippet transfers. The host is set to the bitrate it actually produces, clock/(N+1) for the machine's own PAL or NTSC clock, so the two ends match exactly. Defaults to $AMIGADEBUG_SERPER, then 30. The debugger link itself stays at its own rate.")
    parser.add_argument("--rate", type=int, metavar="BAUD", help="Pick the SERPER closest to this bitrate instead of naming one. Overrides --serper.")
    parser.add_argument("--berry84-url", default=os.environ.get("BERRY84_URL"), help="84berry rig to drive the Amiga's bus lines through, e.g. http://localhost:8084/api/. Defaults to $BERRY84_URL.")
    parser.add_argument("--noproxy", dest="proxy", action="store_false", help="Make each library call and memory access a debugger round trip, instead of a frame to callproxy.o at the snippet rate, which is the default. A verb that needs no snippets uses the proxy a --wake finds and installs none itself; reg, resume, debug, reboot, gdbserver, crashstrap, plain info and a break without --cli need the debugger and never use it.")
    parser.add_argument("--wake", action="store_true", help="The Amiga is running with setrbf resident: send its magic byte to take the machine for this command, and leave it running afterwards; debug leaves it halted in its debugger instead. Once a session with the proxy has run, setrbf hands the byte straight to the proxy and no debugger is attached at all. Where nothing answers the byte, F is sent to end a call proxy that a host which died may have left, and the byte once more.")
    parser.add_argument("--rejoin", action="store_true", help="A host died while a --wake session held the Amiga in the call proxy, which no longer answers the magic byte: take that proxy over for this command, found at the snippet rate --serper or --rate gives, and leave the machine running afterwards, as --wake does; where none answers at that rate, go on as --wake. A proxy launched from a debugger is sent back to that debugger and the machine left halted, since what it interrupted went with its host.")
    parser.add_argument("--nosettime", dest="settime", action="store_false", help="Leave the Amiga's system time as the session left it, stopped for as long as the session held the machine. By default a session that lets the machine run again, through the call proxy, sets it from the battery-backed clock, or else to the host's time at the Amiga's own offset from it.")
    parser.add_argument("--verbose", action="store_true", help="Also show what a session finds and sets up: the video standard, the transfer rate, the snippets, the system time. These go to stderr, with every note and warning, so stdout holds a command's answer alone.")
    parser.add_argument("--debug", action="store_true", help="Verbose debugger protocol output.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for module in (info, memory, regs, resident, boot, assign, mount, breakcmd, inputcmd, screenshot, screen, power, crashstrap, nmi, traps, floppy, hxcda, files, disk, rom, run, dshell, softkick, kickfile, clock, gdb, a500flash, berry):
        module.register(subparsers)
    args = parser.parse_args(argv)
    if args.serial is None and args.command not in ("berry", "kickfile"):
        parser.error("no serial port: give -s, or set AMIGADEBUG_SERIAL")
    try:
        return args.run(args)
    except (Berry84Error, NoFrame, NotAttached, ProxyMismatch, Refused) as error:
        raise SystemExit(str(error)) from None
