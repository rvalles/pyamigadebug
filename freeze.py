import glob
import importlib.metadata
import os
import sys
sys.path.insert(0, "src")
import amigadebug
from cx_Freeze import setup, Executable
#The m68k objects live inside the package and are found through importlib.resources, so the frozen tree has to reproduce that layout under lib/.
ASMSRC = "src/amigadebug/asm/out"
ASMDST = "lib/amigadebug/asm/out"
asmfiles = ["crc32.o", "crc32_020.o", "debug.o", "debugloop.o", "memsend.o", "memrecv.o", "floppyxfer.o", "flashid.o", "flashprog.o", "flasherase.o", "nativeobjs.list"]
files = [(os.path.join(ASMSRC, name), os.path.join(ASMDST, name)) for name in asmfiles]
for pattern in ("bootblock*.desc", "bootblock*.dd"):
    for path in glob.glob(os.path.join(ASMSRC, pattern)):
        files.append((path, os.path.join(ASMDST, os.path.basename(path))))
#The decoders built from asm/thirdparty ship with their licences, as pyproject's license-files carries them in the wheel.
for pattern in ("LICENSE*", "COPYING"):
    for path in glob.glob(os.path.join("src/amigadebug/asm/thirdparty", "*", pattern)):
        files.append((path, os.path.join("thirdparty", os.path.basename(os.path.dirname(path)), os.path.basename(path))))
#Our licence, and those of what the build bundles from the Python it runs under, whose notices travel with every binary copy.
files.append("LICENSE")
#Python's own, where its license() looks: beside the standard library, or one level up as on Windows.
stdlib = os.path.dirname(os.__file__)
python = next(path for path in (os.path.join(where, name) for where in (stdlib, os.path.dirname(stdlib)) for name in ("LICENSE.txt", "LICENSE")) if os.path.isfile(path))
files.append((python, os.path.join("thirdparty", "Python", os.path.basename(python))))
#pyserial's and wxPython's from their installed metadata; one that lists none stops the build.
for name in ("pyserial", "wxPython"):
    dist = importlib.metadata.distribution(name)
    found = [path for path in dist.files if path.name.upper().startswith(("LICENSE", "LICENCE", "COPYING"))]
    if not found:
        raise SystemExit(f"{name}'s installed distribution lists no licence file to bundle")
    files.extend((str(dist.locate_file(path)), os.path.join("thirdparty", name, path.name)) for path in found)
files.append("docs")
build_options = {
    "packages": ["serial", "wx", "amigadebug"],
    "excludes": ["tkinter"],
    "include_files": files,
    "include_msvcr": True,
    "optimize": 2,
    }
base = "Win32GUI" if sys.platform == "win32" else None
executables = [Executable("src/amigadebug/amigaxfer/__main__.py", base=base, target_name="amigaXfer")]
setup(name="amigaXfer",
      version=amigadebug.__version__,
      description="Data transfer and tools for an Amiga on the serial port.",
      options={"build_exe": build_options},
      executables=executables)
