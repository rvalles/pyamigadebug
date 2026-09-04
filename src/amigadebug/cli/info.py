from ..romutils import RomUtils
from ._common import opensession
def register(subparsers):
    parser = subparsers.add_parser("info", help="Report what the Amiga is and where it stopped.")
    parser.set_defaults(run=run)
    return parser
def run(args):
    #No snippets: everything here is a handful of peeks, and bootstrapping the transport would allocate memory for nothing. Attaching disables interrupts either way, which the wire needs.
    session = opensession(args, snippets=False)
    try:
        amiga = session.amiga
        execlib = session.execlib
        print(f"debugger:  {amiga.debugger}")
        if amiga.debugger == "SAD":
            print(f"           bugged: {amiga.sadbug}, entry: {amiga.entry}")
        if amiga.debugger == "AROSSAD":
            print(f"           stub: {hex(amiga.stub) if amiga.stub else 'none'}, entry: {amiga.entry or 'no register frame'}")
        print(f"execbase:  {amiga.execbase:#x}")
        print(f"exec:      v{execlib.version}.{execlib.revision}")
        attnflags = amiga.peek16(execlib.base + execlib.AttnFlags)
        print(f"attnflags: {attnflags:#06x} {attnflags:#011b}")
        print(f"cpu:       {execlib.cputype()}")
        print(f"fpu:       {execlib.fputype() or 'none'}")
        print(f"video:     {'PAL' if execlib.is_pal() else 'NTSC'}")
        romutil = RomUtils(debugger=amiga)
        print(f"rom:       {romutil.getaddr():#x} size {romutil.getsize():#x} kickstart {romutil.getversion()}.{romutil.getrevision()}")
        if romutil.hasextrom():
            print(f"extrom:    present")
        print("machine state:")
        for (name, value) in amiga.getmachinestate().items():
            if isinstance(value, list):
                print(f"  {name}: {' '.join(f'{item:08x}' for item in value)}")
            else:
                print(f"  {name}: {value:#x}")
    finally:
        session.close()
    print("Amiga left halted, not resumed.")
    return 0
