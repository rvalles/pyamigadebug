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
