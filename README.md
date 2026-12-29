# Framework for abstracting Amiga debuggers.

This project provides abstration to control an Amiga remotely using a debugger.

The APIs are not yet stable.

I include an end-user ready GUI tool based on this, amigaXfer.

## amigadebug, the python package

Everything lives in the `amigadebug` package under `src/`. Install it, or run
from a source tree with `PYTHONPATH=src`.

    from amigadebug import RomWack, ExecLibrary, Session

`Session` opens the serial port, syncs with the debugger, and brings up
exec.library and the snippet transport, which is the preamble every script
would otherwise repeat.

A command line tool covers the basic operations:

    python -m amigadebug info
    python -m amigadebug peek 0x4
    python -m amigadebug poke $dff180 0x0f00 --size 16
    python -m amigadebug reg pc
    python -m amigadebug resume
    python -m amigadebug reboot
    python -m amigadebug nmi install
    python -m amigadebug traps hook
    python -m amigadebug crashstrap
    python -m amigadebug berry status
    python -m amigadebug hxcda identify
    python -m amigadebug floppy read disk.adf
    python -m amigadebug floppy write disk.adf
    python -m amigadebug file ls
    python -m amigadebug file ls RAM:
    python -m amigadebug file get RAM:foo ./foo
    python -m amigadebug file put ./foo RAM:
    python -m amigadebug assign list
    python -m amigadebug assign set WORK: DH0:work
    python -m amigadebug assign unset WORK:
    python -m amigadebug mount RAD:
    python -m amigadebug disk list
    python -m amigadebug disk show
    python -m amigadebug disk serve --partition DH0
    python -m amigadebug dshell send "echo >RAM:x hello"
    python -m amigadebug gdbserver

`peek`, `poke` and `reg` are there for one-offs and crude shell scripts: they
print one value per line and nothing else, after the session has closed, so the
value a script wants is the last line whatever the debugger said on the way in.

`file ls` with a path lists a directory; with none it prints what DOS itself
knows about, its devices, volumes and assigns, which is peeks only and so
answers even where dos.library cannot be called at all. `assign list` shows
where each assign points.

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

Under AROS, `nmi install` puts in a stub of our own, which is also what lets the
host make calls from a plain Debug() entry. AROS's own C:SetPatch moves VBR to
fast RAM on a 68010 or later and AROS's debugger leaves it there, so the stub,
setrbf, `debug` and `maybedebug` zero VBR around Debug() and put it back
afterwards, which the host's calls need.

`crashstrap` is the last resort, for an Amiga with no bootable disk at all: it
takes the machine over through a deliberate bus error. Leave the drive without a
bootable disk, touch BERR to GND for an instant, and the contact's own bounce
faults exec's alert handler and reboots the machine; the command breaks in over
serial while that happens, plants `CoolCapture` so the next boot calls the
debugger, reboots, takes `strap` out of the resident walk so it runs to its end,
and hands back a clean session. With `--sendberr` an 84berry, found through
`--berry84-url` or `$BERRY84_URL`, makes the contact instead of a human. From
that session a debug bootblock can go onto a blank disk, after which none of
this is needed again:

    python -m amigadebug floppy bootblock write --format src/amigadebug/asm/out/bootblock_debug.dd

`berry` drives an 84berry rig, an ATtiny84A wired into the A500's side expansion
connector that can assert and read the bus lines: reset, NMI, BERR, halt, int6,
and reset+halt together. It is the one group that talks to no Amiga at all, so
it needs neither a serial port nor a machine sitting in the debugger, only
`--berry84-url` or `$BERRY84_URL`. With it an NMI or a crash can be provoked
from the host, the lines read back, the rig's own button reprogrammed, and its
reset and halt events watched as they happen:

    python -m amigadebug berry pulse nmi
    python -m amigadebug berry status
    python -m amigadebug berry events --follow

FC2 duty in `berry status` is the cheapest liveness check there is: roughly
85-98% while the machine idles normally, 100% in supervisor code or halted, and
a few percent for a user-mode spin or a dead end.

`hxcda` talks to a Gotek through HxC Direct Access, the in-band command
channel it exposes on a cylinder past the end of the disk. That track sits at
cylinder 255, past the end of any real disk, so before going near it `identify`
works out whether the drive is emulated at all: it stops the motor, starts it
again and reads the ready line straight away. A real drive needs hundreds of
milliseconds of spin-up before it answers; an emulator has no motor and answers
at once. `--slow-probe` decides by stepping instead, 90 cylinders in and back
out again, which needs nothing but STEP and TRK0: an emulator counts pulses and
returns the same number, while a real drive's head stops around cylinder 80 and
loses the rest. `status` then reads the firmware's own status sector. It
defaults to unit 1, since unit 0 is usually the real internal drive:

    python -m amigadebug hxcda identify --unit 1
    python -m amigadebug hxcda status --unit 1
    python -m amigadebug hxcda select --name work001.adf

`select` mounts a different image, by name or by slot number, and `nop` sends the
command that does nothing, which is the smallest check that the write path works
at all. Prefer the name: the numbers `--index` takes are the firmware's own
filtered and sorted view of the folder it is showing, which cannot be predicted
from outside, and a folder name steps into that folder rather than mounting
anything. A name that matches nothing is reported as a success, so every
selection is confirmed by asking the device which image it actually mounted
rather than by trusting the status it returns.

Reading it needs no seek of trackdisk's own, which refuses any track past its
disk: trackdisk only steps when the track asked for differs from the one it
thinks it is on, so the head is moved over the CIAs and it is then asked for the
track it already believes it is on. The move is a snippet that pulses STEP the
whole range in one direction, since the firmware refuses a step that would carry
the cylinder past its end: that lands on cylinder 255, and stepping the range
back out lands on 0 again, so trackdisk's idea of where the head is stays true.

`gdbserver` serves the halted machine to gdb over the remote serial protocol,
giving registers, memory, breakpoints and single stepping on real hardware:

    python -m amigadebug gdbserver
    gdb -ex 'set endian big' -ex 'target remote 127.0.0.1:2159'

The GUI is `python -m amigadebug.amigaxfer`, and needs wxPython, which the
`gui` extra pulls in.

The m68k objects the Amiga side runs are built with `make` in
`src/amigadebug/asm/`, land in its `out/` directory, and are loaded from there
as package data.

## Third-party code

Three of those objects hold decoders written by others, which unpack data sent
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

If amigaXfer, or the computer it runs on, dies while it is connected, the Amiga
is left waiting for it, and the next Connect takes it back by itself. A reset of
the Amiga is needed instead when it died with the floppy tool open, or at a
transfer rate of 9600, where `python -m amigadebug --serper 372 --rejoin info`
also takes it back.

Highlights:
* Uses the kickstart's serial debugger, and thus it does not require an agent.
* Supports RomWack (AmigaOS 1.x, 2.x, 3.1.4, 3.2) and SAD (AmigaOS 3.0, 3.1) builtin debuggers.
* High speed transfers; 512kbps possible on basic 68000 @ 7MHz A500.
* Can be used to bootstrap an Amiga for which no bootable disks are available.
* Checksums (CRC32/ISO-HDLC) used throughout to ensure transfer integrity.
