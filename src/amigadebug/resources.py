from importlib import resources
def _asm():
    #Every build product lands in asm/out, sources and includes stay beside it, so one root serves every lookup here.
    return resources.files(__package__) / "asm" / "out"
def asmdata(name):
    return (_asm() / name).read_bytes()
def asmtext(name):
    return (_asm() / name).read_text()
def asmnames(suffix):
    return sorted(entry.name for entry in _asm().iterdir() if entry.name.endswith(suffix))
def asmpresent(name):
    return (_asm() / name).is_file()
def kicktables():
    #The directory of relocation tables shipped with the package, in SKick's .RTB format: each is what helpers/heurreloc.py writes for its kickstart image, from the image alone. Not build products, so they lie beside asm/out.
    return str(resources.files(__package__) / "asm" / "kicktables")
