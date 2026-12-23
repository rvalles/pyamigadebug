import glob
import importlib.metadata
import os
import re
import sys
sys.path.insert(0, "src")
import amigadebug
from cx_Freeze import setup, Executable
#The m68k objects live inside the package and are found through importlib.resources, so the frozen tree has to reproduce that layout under lib/.
ASMSRC = "src/amigadebug/asm/out"
ASMDST = "lib/amigadebug/asm/out"
asmfiles = open(os.path.join(ASMSRC, "nativeobjs.list")).read().split() + ["nativeobjs.list"]
files = [(os.path.join(ASMSRC, name), os.path.join(ASMDST, name)) for name in asmfiles]
for pattern in ("bootblock*.desc", "bootblock*.dd"):
    for path in glob.glob(os.path.join(ASMSRC, pattern)):
        files.append((path, os.path.join(ASMDST, os.path.basename(path))))
#The relocation tables softkick takes when given none, package data beside asm/out.
for path in glob.glob("src/amigadebug/asm/kicktables/*.RTB"):
    files.append((path, os.path.join("lib/amigadebug/asm/kicktables", os.path.basename(path))))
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
#Only the wxPython DLLs wx._core imports ship (base, net, core), kept by name so one a later wheel adds stays out until wxWidgets-notices.txt covers it; the rest serve modules amigaXfer never imports, cairo and the web view among them.
wxunused = [path.name.lower() for path in importlib.metadata.distribution("wxPython").files if path.suffix.lower() == ".dll" and not re.match(r"wx(base\d+u(_net)?|msw\d+u_core)_(vc|gcc)", path.name, re.I)]
files.append(("wxWidgets-notices.txt", os.path.join("thirdparty", "wxPython", "wxWidgets-notices.txt")))
files.append("docs")
build_options = {
    "packages": ["serial", "wx", "amigadebug"],
    "excludes": ["tkinter"],
    "bin_excludes": wxunused,
    "include_files": files,
    "include_msvcr": True,
    "optimize": 2,
    }
base = "Win32GUI" if sys.platform == "win32" else None
#The CLI beside the GUI, as a console program.
executables = [Executable("src/amigadebug/amigaxfer/__main__.py", base=base, target_name="amigaXfer"), Executable("src/amigadebug/__main__.py", target_name="amigadebug")]
setup(name="amigaXfer",
      version=amigadebug.__version__,
      description="Data transfer and tools for an Amiga on the serial port.",
      options={"build_exe": build_options},
      executables=executables)
