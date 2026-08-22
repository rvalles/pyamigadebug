# Framework for abstracting Amiga debuggers.

This project provides abstration to control an Amiga remotely using a debugger.

The APIs are not yet stable.

I include an end-user ready GUI tool based on this, amigaXfer, as a preview.

## amigadebug, the python package

Everything lives in the `amigadebug` package under `src/`. Install it, or run
from a source tree with `PYTHONPATH=src`.

    from amigadebug import RomWack, ExecLibrary, Session

`Session` opens the serial port, syncs with the debugger, and brings up
exec.library and the snippet transport, which is the preamble every script
would otherwise repeat.

A command line tool covers the basic operations:

    python -m amigadebug info
    python -m amigadebug resume
    python -m amigadebug reboot
    python -m amigadebug nmi install
    python -m amigadebug traps hook
    python -m amigadebug floppy read disk.adf
    python -m amigadebug floppy write disk.adf
    python -m amigadebug file get RAM:foo ./foo
    python -m amigadebug file put ./foo RAM:
    python -m amigadebug gdbserver

`nmi` and `traps` install the entry points the debugger is reached through, so
getting one in place no longer needs a tool sitting on an Amiga-side disk.
`nmi install` points the level-7 vector at this kickstart's debugger, which is
what lets a rig interrupt a running machine; `traps hook` points the CPU's fault
vectors at it, so a crash parks with its own frame instead of reaching Alert,
which resets the stack pointer and loses it. Both locate the entry by searching
the running kickstart for it, so they work on ROM-Wack and SAD alike, and both
refuse a vector that something else is already using:

    python -m amigadebug nmi status
    python -m amigadebug traps status
    python -m amigadebug traps unhook

`gdbserver` serves the halted machine to gdb over the remote serial protocol,
giving registers, memory, breakpoints and single stepping on real hardware:

    python -m amigadebug gdbserver
    gdb -ex 'set endian big' -ex 'target remote 127.0.0.1:2159'

The GUI is `python -m amigadebug.amigaxfer`, and needs wxPython, which the
`gui` extra pulls in.

The m68k objects the Amiga side runs are built with `make` in
`src/amigadebug/asm/`, and are loaded from there as package data.

# amigaXfer

This is a tool for data transfer between an Amiga and another computer using
the serial port. No agent required on Amiga's side, as it uses the kickstart
rom's debugger to take control of the Amiga.

There's multiple ways to get into this debugger. A simple one is through
Workbench's debug menu, present when wb is loaded using `loadwb -debug`.

Selecting the Debug, RomWack or SAD menu option in Workbench 1.x/2.x/3.x will
then enter the debugger and enable amigaXfer usage.

Alternatively, it is possible to bootstrap an Amiga for which no bootable disks
are available.

https://rvalles.net/bootstrapping-an-amiga-without-a-bootable-amiga-floppy.html

amigaXfer runs on multiple platforms. Windows binaries are provided in release
binary builds. Python 3.9+, PySerial and wxPython are required if running from
sources.

It is able to e.g. read/write/compare floppies, install bootblocks, send/receive
files and dump the kickstart rom.

Highlights:
* Uses the kickstart's serial debugger, and thus it does not require an agent.
* Supports RomWack (AmigaOS 1.x, 2.x) and SAD (AmigaOS 3.x) builtin debuggers.
* High speed transfers; 512kbps possible on basic 68000 @ 7MHz A500.
* Can be used to bootstrap an Amiga for which no bootable disks are available.
* Checksums (CRC32/ISO-HDLC) used throughout to ensure transfer integrity.
