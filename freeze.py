import glob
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
