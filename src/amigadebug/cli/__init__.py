import argparse
import os
from . import a500flash, berry, clock, crashstrap, files, hxcda, floppy, gdb, info, nmi, power, rom, traps
def main(argv=None):
    parser = argparse.ArgumentParser(prog="amigadebug", description="Drive an Amiga through its kickstart ROM debugger over a serial port. The Amiga must already be halted in the debugger, which is what crashstrap is for when nothing else can put it there.")
    parser.add_argument("-s", "--serial", default=os.environ.get("AMIGADEBUG_SERIAL", "/dev/ttyUSB0"), help="Serial device. Defaults to $AMIGADEBUG_SERIAL, then /dev/ttyUSB0.")
    parser.add_argument("--debugger", choices=["romwack", "sad"], default="romwack", help="Which ROM debugger is listening. Defaults to romwack.")
    parser.add_argument("--sync-timeout", type=float, default=None, help="Seconds to wait for the debugger to answer. Defaults to 6 for romwack, 30 for sad.")
    parser.add_argument("--serper", type=int, default=29, metavar="N", help="SERPER for bulk snippet transfers. The host is set to the bitrate it actually produces, clock/(N+1) for the machine's own PAL or NTSC clock, so the two ends match exactly. Default 29. The debugger link itself stays at its own rate.")
    parser.add_argument("--rate", type=int, metavar="BAUD", help="Pick the SERPER closest to this bitrate instead of naming one. Overrides --serper.")
    parser.add_argument("--berry84-url", default=os.environ.get("BERRY84_URL"), help="84berry rig to drive the Amiga's bus lines through, e.g. http://localhost:8084/api/. Defaults to $BERRY84_URL.")
    parser.add_argument("--debug", action="store_true", help="Verbose debugger protocol output.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for module in (info, power, crashstrap, nmi, traps, floppy, hxcda, files, rom, clock, gdb, a500flash, berry):
        module.register(subparsers)
    args = parser.parse_args(argv)
    return args.run(args)
