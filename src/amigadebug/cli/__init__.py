import argparse
import os
from ..session import SERPERS
from . import clock, files, floppy, gdb, info, power, rom
def main(argv=None):
    parser = argparse.ArgumentParser(prog="amigadebug", description="Drive an Amiga through its kickstart ROM debugger over a serial port. The Amiga must already be halted in the debugger.")
    parser.add_argument("-s", "--serial", default=os.environ.get("AMIGADEBUG_SERIAL", "/dev/ttyUSB0"), help="Serial device. Defaults to $AMIGADEBUG_SERIAL, then /dev/ttyUSB0.")
    parser.add_argument("--debugger", choices=["romwack", "sad"], default="romwack", help="Which ROM debugger is listening. Defaults to romwack.")
    parser.add_argument("--sync-timeout", type=float, default=None, help="Seconds to wait for the debugger to answer. Defaults to 6 for romwack, 30 for sad.")
    parser.add_argument("--serper", type=int, choices=SERPERS, default=29, metavar="N", help="Serial rate for bulk snippet transfers, as a PAL serper value; the matching baud travels with it, and an NTSC machine gets its own pair. Default 29 (115200). The debugger link itself stays at its own rate.")
    parser.add_argument("--debug", action="store_true", help="Verbose debugger protocol output.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for module in (info, power, floppy, files, rom, clock, gdb):
        module.register(subparsers)
    args = parser.parse_args(argv)
    return args.run(args)
