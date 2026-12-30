# amigadebug

Instrument and control an Amiga over serial, through its kickstart ROM's debugger.

For convenience, a CLI and a GUI tool (amigaXfer) are included.

Features (non-exhaustive):
* Uses the kickstart's serial debugger; does not require running an amiga-side server first.
* Supports the debuggers built into kickstart ROMs: RomWack (AmigaOS 1.x, 2.x, 3.1.4, 3.2), SAD (AmigaOS 3.0, 3.1, 3.5, 3.9) and AROSSAD (AROS).
* High speed transfers; 512kbps even on basic 68000@7MHz A500 on its default video mode (hires 4-color).
* Can be used to bootstrap (crashstrap) an Amiga where no bootable disks are available.
* Checksums (CRC32/ISO-HDLC) used throughout to ensure transfer integrity.
* First attach sets up a call proxy that will handle most operations quickly, leaving the debugger as fallback.
* Instantly take over a running Amiga, once `setrbf` has run.
* Run programs on the Amiga, from its disks or uploaded straight to RAM.
* Floppy: read, write, rescue (damaged), bootblock. Amiga 880K and PC 720K formats.
* HDD: partition, format, backup, restore, NBD server.
* AmigaDOS: get, put, list, delete, assigns, mounts, residents.
* Screens: list, move, dump as PNG.
* Debugging: gdb server, NMI and exception hooks.
* Kickstarts: dump, softkick (run a kickstart in RAM), resident modules.
* Python API: memory, registers, breakpoints, and calls into exec, dos, intuition and others.
* Inject keyboard and mouse input.
* Control a Gotek/HxC/FlashFloppy (HxC Direct Access).
* Program A500Flash EEPROM.


## Installation and usage

Everything lives in the `amigadebug` package under `src/`. Install it, or run
from a source tree with `PYTHONPATH=src`:

    pipx install "amigadebug[gui]"

That brings two commands, `amigadebug` and `amigaxfer`, with the m68k objects
already built. Without `[gui]`, wxPython is left out, which only amigaXfer
needs. `pipx install amigaxfer` brings amigaXfer alone. Inside a virtual
environment, `pip install` does the same.

Tested on Linux, macOS and Windows, with Python 3.9 and newer. On Linux, pip has
a ready-made wxPython only for x86_64, from Ubuntu 24.04 and Debian 13 on.
Elsewhere, install the distribution's wxPython, and then:

    python3 -m venv --system-site-packages amigaxfer
    amigaxfer/bin/pip install amigaxfer

From Python:

    from amigadebug import RomWack, ExecLibrary, Session

`Session` opens the serial port, syncs with the debugger, and brings up
exec.library and the snippet transport, which is the preamble every script
would otherwise repeat.

A command line tool, `amigadebug` once installed, covers many operations, like:

    python -m amigadebug --help
    python -m amigadebug floppy --help
    python -m amigadebug floppy read --help
    python -m amigadebug info
    python -m amigadebug poke 0xdff180 0x0f00 --size 16
    python -m amigadebug reg pc
    python -m amigadebug resume
    python -m amigadebug reboot
    python -m amigadebug nmi install
    python -m amigadebug traps hook
    python -m amigadebug hxcda identify
    python -m amigadebug rom dump kick.rom
    python -m amigadebug screen dump screen.png
    python -m amigadebug softkick kick kick.rom --reset
    python -m amigadebug floppy write disk.adf
    python -m amigadebug floppy bootblock write --format src/amigadebug/asm/out/bootblock_debug.dd
    python -m amigadebug file ls
    python -m amigadebug file get RAM:foo ./foo
    python -m amigadebug file put bar moo RAM:
    python -m amigadebug assign list
    python -m amigadebug assign set WORK: DH0:work
    python -m amigadebug mount RAD:
    python -m amigadebug disk list

`gdbserver` serves the halted machine to gdb over the remote serial protocol,
giving registers, memory, breakpoints and single stepping on real hardware:

    python -m amigadebug gdbserver
    gdb -ex 'set endian big' -ex 'target remote 127.0.0.1:2159'

`disk serve` offers a partition, or a whole disk, over NBD. It is read-only
unless `--write` is given. To mount the Amiga's DH0 on Linux:

    python -m amigadebug disk serve --partition DH0
    sudo modprobe nbd
    sudo nbd-client 127.0.0.1 /dev/nbd0
    sudo mount -t affs -o ro,setuid=$(id -u) /dev/nbd0 /mnt

And when done, before stopping the server with Ctrl-C:

    sudo umount /mnt
    sudo nbd-client -d /dev/nbd0

The GUI is `amigaxfer`, or `python -m amigadebug.amigaxfer` from a source tree,
and needs wxPython, which the `gui` extra pulls in.

The m68k objects the Amiga side runs are built with `make` in
`src/amigadebug/asm/`, land in its `out/` directory, and are loaded from there
as package data.


## Amiga-side tools and bootblocks

None of these is needed to connect, but they help. They are in the release's
`copy_to_amiga`, and in the package's `asm/out`.

Each `set` command has its `unset`, a `status`, and a silent `check` for scripts,
such as `unsetrbf`, `rbfstatus` and `checkrbf`.

* `setrbf`: lets the serial port take over the Amiga anytime. (`--wake`, or Wake in amigaXfer)
* `setnmi`: an NMI enters the debugger.
* `settrap`: a crash enters the debugger instead of showing a guru.
* `setvbr`: moves the vector table to fast RAM. (68010+)
* `debug`: enters the debugger.
* `maybedebug`: enters debugger if -1 found at RAM $0, e.g. left by bootblock, for startup-sequence.
* `softkick`: boots another kickstart from RAM, and/or loads resident modules.
* `romfix`: our own fixes for bugs in kickstarts 1.2 to 3.1. Run it instead of SetPatch.
* `softreset`, `hardreset`: reboot. The latter also kills anything reset-resident.
* `wbdepth`, `wbmono`: set bitplane depth of Workbench screen, set 1 (add21k-like).
* `checkcpu`: tells a script whether the CPU meets 68010 or 68020.

The bootblocks are written with amigaXfer's Bootblock tool, which has them built
in and describes each, or with the CLI's `floppy bootblock write`:

* `debug`: just enters the debugger. Enough to get started with a blank disk.
* `debugstrap`: enters the debugger first, and boots on request.
* `optdebug`: boots normally, or enters the debugger if the right mouse button is held or there's serial input.
* `dos`: a standard AmigaDOS bootblock.
* `noboot`: the same, but not bootable.
* `strapexit`, `warmdos`: curiosities. They make strap exit; the latter then starts DOS. (1.x)

## Third-party code

Three of the m68k objects hold decoders written by others, which unpack data sent
packed to the Amiga. Their sources are kept unchanged under
`src/amigadebug/asm/thirdparty/`, each with its licence, and the licences ship
with the package:

* lz4-68k, an LZ4 block decoder by Arnaud Carré, under the MIT licence.
  https://github.com/arnaud-carre/lz4-68k
* unzx0_68000, a ZX0 decoder by Emmanuel Marty, in Chris Hodges' faster form,
  under the zlib licence. https://git.platon42.de/chrisly42/unzx0_68000
* inflate, a DEFLATE decoder by Keir Fraser, in the public domain by the
  Unlicense. https://github.com/keirf/Amiga-Stuff


# amigaXfer

This is a GUI for data transfer between an Amiga and another computer using
the serial port. No agent required on Amiga's side, as it uses the kickstart
rom's debugger to take control of the Amiga.

There's multiple ways to get into this debugger. A simple one is through
Workbench's debug menu, present when wb is loaded using `loadwb -debug`.

Selecting the Debug, RomWack or SAD menu option in Workbench 1.x/2.x/3.x will
then enter the debugger and enable amigaXfer usage.

Alternatively, it is possible to bootstrap an Amiga for which no bootable disks
are available.

https://rvalles.net/bootstrapping-an-amiga-without-a-bootable-amiga-floppy.html

amigaXfer runs on multiple platforms. Windows binaries, for Windows 10 and up,
are provided in release binary builds. Anywhere else, `pipx install amigaxfer`.
Python 3.9+, PySerial and wxPython are required if running from sources.

It reads, writes and compares floppies, installs bootblocks, sends and receives
files, dumps the kickstart rom, saves the Amiga's screen as a PNG, looks at hard
disks and backs up their partitions, and boots kickstart images from RAM.

An Amiga that is running can be taken over from the host: run `setrbf` on it
once, from the release's `copy_to_amiga`, and tick Wake.

If amigaXfer, or the computer it runs on, dies while it is connected, the Amiga
is left waiting, and the next Connect recovers it by itself. A reset of the
Amiga is needed if it died with the floppy tool open, or at a transfer rate of
9600, where `python -m amigadebug --serper 372 --rejoin info` may recover it.


## Videos

Videos of amigaXfer at work. Thank you for these!

- [Using amigaXfer tool to write floopy discs using a laptop/pc on my a500](https://www.youtube.com/watch?v=4lHLAqXXH_Q), by Gareth Parkman (English)
- [Nagrywanie obrazów dyskietek adf z PC na Amidze przez AmigaXfer](https://www.youtube.com/watch?v=Lt4QQbxOVQg), by ADAMSTRAD (Polish)
- [Nagrywanie adf z PC na dyskietki Amigi w ~minutę!](https://www.youtube.com/watch?v=TlgxFizKbg4), by ADAMSTRAD (Polish)
