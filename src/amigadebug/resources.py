from importlib import resources
def _asm():
    return resources.files(__package__) / "asm"
def asmdata(name):
    return (_asm() / name).read_bytes()
def asmtext(name):
    return (_asm() / name).read_text()
def asmnames(suffix):
    return sorted(entry.name for entry in _asm().iterdir() if entry.name.endswith(suffix))
def asmpresent(name):
    return (_asm() / name).is_file()
