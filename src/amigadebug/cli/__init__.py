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
from . import a500flash, assign, berry, boot, breakcmd, clock, crashstrap, disk, dshell, files, hxcda, floppy, gdb, info, inputcmd, kickfile, memory, mount, nmi, power, regs, resident, rom, run, screen, softkick, traps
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
    parser = argparse.ArgumentParser(prog="amigadebug", description="Drive an Amiga over serial, through its kickstart ROM's debugger. The Amiga must be halted in it, or setrbf set up (see --wake).")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}", help="Print the version and exit.")
    #No fallback device: with two adapters plugged in, /dev/ttyUSB0 can be another machine's console.
    parser.add_argument("-s", "--serial", default=os.environ.get("AMIGADEBUG_SERIAL"), help="Serial device, or an rfc2217:// or socket:// URL. Defaults to $AMIGADEBUG_SERIAL.")
    parser.add_argument("--debugger", choices=sorted(DEBUGGERS), default="romwack", help="The ROM's debugger: romwack (up to 2.x, and 3.1.4+), sad (3.0 and 3.1) or arossad (AROS). Defaults to romwack.")
    parser.add_argument("--synctimeout", type=float, default=None, help="Seconds to wait for the debugger to answer. The default depends on the debugger.")
    #30, not 29, whose 118229 baud a CP2102 turns into 128000.
    parser.add_argument("--serper", type=int, default=int(os.environ.get("AMIGADEBUG_SERPER", 30)), metavar="N", help="SERPER for fast transfers; the host takes the matching bitrate. Defaults to $AMIGADEBUG_SERPER, else 30 (115200).")
    parser.add_argument("--rate", type=int, metavar="BAUD", help="Pick the SERPER closest to this bitrate. Overrides --serper.")
    parser.add_argument("--berry84url", default=os.environ.get("BERRY84_URL"), help="84berry to drive the Amiga's bus lines with, e.g. http://localhost:8084/api/. Defaults to $BERRY84_URL.")
    parser.add_argument("--noproxy", dest="proxy", action="store_false", help="Go through the ROM debugger for every call and memory access, instead of the much faster call proxy.")
    parser.add_argument("--wake", action="store_true", help="Take a running Amiga that has setrbf resident, and let it run on afterwards.")
    parser.add_argument("--rejoin", action="store_true", help="Like --wake, for an Amiga left frozen by a session that died.")
    parser.add_argument("--nosettime", dest="settime", action="store_false", help="Don't set the system time afterwards. It stops while a session holds the Amiga, so it's set from the battery-backed clock or the host.")
    parser.add_argument("--verbose", action="store_true", help="Also show what a session finds and sets up. (on stderr)")
    parser.add_argument("--debug", action="store_true", help="Verbose debugger protocol output.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for module in (info, memory, regs, resident, boot, assign, mount, breakcmd, inputcmd, screen, power, crashstrap, nmi, traps, floppy, hxcda, files, disk, rom, run, dshell, softkick, kickfile, clock, gdb, a500flash, berry):
        module.register(subparsers)
    args = parser.parse_args(argv)
    if args.serial is None and args.command not in ("berry", "kickfile"):
        parser.error("no serial port: give -s, or set AMIGADEBUG_SERIAL")
    try:
        return args.run(args)
    except (Berry84Error, NoFrame, NotAttached, ProxyMismatch, Refused) as error:
        raise SystemExit(str(error)) from None
