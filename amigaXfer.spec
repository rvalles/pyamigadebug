# -*- mode: python ; coding: utf-8 -*-
import glob
import importlib.metadata
import os
import re
import sys
sys.path.insert(0, 'src')
import amigadebug
#The m68k objects are package data now, found through importlib.resources, so they have to land under amigadebug/asm/out/ in the bundle rather than beside the executable.
ASMSRC = os.path.join('src', 'amigadebug', 'asm', 'out')
ASMDST = os.path.join('amigadebug', 'asm', 'out')
asmfiles = open(os.path.join(ASMSRC, 'nativeobjs.list')).read().split()
files = [(os.path.join(ASMSRC, name), ASMDST) for name in asmfiles]
for pattern in ('bootblock*.desc', 'bootblock*.dd'):
    files.extend([(path, ASMDST) for path in glob.glob(os.path.join(ASMSRC, pattern))])
files.append((os.path.join(ASMSRC, 'nativeobjs.list'), ASMDST))
#The relocation tables softkick takes when given none, package data beside asm/out.
files.extend([(path, os.path.join('amigadebug', 'asm', 'kicktables')) for path in glob.glob(os.path.join('src', 'amigadebug', 'asm', 'kicktables', '*.RTB'))])
#The decoders built from asm/thirdparty ship with their licences, as pyproject's license-files carries them in the wheel.
THIRDPARTY = os.path.join('src', 'amigadebug', 'asm', 'thirdparty')
for pattern in ('LICENSE*', 'COPYING'):
    files.extend([(path, os.path.join('thirdparty', os.path.basename(os.path.dirname(path)))) for path in glob.glob(os.path.join(THIRDPARTY, '*', pattern))])
#Our licence, and those of what the build bundles from the Python it runs under, whose notices travel with every binary copy.
files.append(('LICENSE', '.'))
#Python's own, where its license() looks: beside the standard library, or one level up as on Windows.
stdlib = os.path.dirname(os.__file__)
python = next(path for path in (os.path.join(where, name) for where in (stdlib, os.path.dirname(stdlib)) for name in ('LICENSE.txt', 'LICENSE')) if os.path.isfile(path))
files.append((python, os.path.join('thirdparty', 'Python')))
#pyserial's and wxPython's from their installed metadata; one that lists none stops the build.
for name in ('pyserial', 'wxPython'):
    dist = importlib.metadata.distribution(name)
    found = [path for path in dist.files if path.name.upper().startswith(('LICENSE', 'LICENCE', 'COPYING'))]
    if not found:
        raise SystemExit(f"{name}'s installed distribution lists no licence file to bundle")
    files.extend((str(dist.locate_file(path)), os.path.join('thirdparty', name)) for path in found)
#Only the wxPython DLLs wx._core imports ship (base, net, core), kept by name so one a later wheel adds stays out until wxWidgets-notices.txt covers it; the rest serve modules amigaXfer never imports, cairo and the web view among them.
wxunused = [path.name.lower() for path in importlib.metadata.distribution('wxPython').files if path.suffix.lower() == '.dll' and not re.match(r'wx(base\d+u(_net)?|msw\d+u_core)_(vc|gcc)', path.name, re.I)]
files.append(('wxWidgets-notices.txt', os.path.join('thirdparty', 'wxPython')))
files.append(('docs', 'docs'))
#serial_for_url imports a URL's handler by its name at run time, where the analysis does not see it.
URLHANDLERS = ['serial.urlhandler.protocol_socket', 'serial.urlhandler.protocol_rfc2217']
#What Windows shows of a program under Properties.
def details(name, what):
    if sys.platform != 'win32':
        return None
    from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo
    version = amigadebug.__version__
    numbers = tuple((list(map(int, re.findall(r'\d+', version))) + [0] * 4)[:4])
    owner = 'Roc Vallès i Domènech'
    fields = {'CompanyName': owner, 'FileDescription': what, 'FileVersion': version, 'InternalName': name, 'LegalCopyright': f'(C) 2021-2026 {owner}', 'OriginalFilename': f'{name}.exe', 'ProductName': 'amigaXfer', 'ProductVersion': version}
    #US English, Unicode.
    return VSVersionInfo(ffi=FixedFileInfo(filevers=numbers, prodvers=numbers), kids=[StringFileInfo([StringTable('040904B0', [StringStruct(*field) for field in fields.items()])]), VarFileInfo([VarStruct('Translation', [0x409, 1200])])])
block_cipher = None
a = Analysis([os.path.join('src', 'amigadebug', 'amigaxfer', '__main__.py')],
             pathex=['src'],
             binaries=[],
             datas=files,
             hiddenimports=URLHANDLERS,
             hookspath=[],
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
a.binaries = [entry for entry in a.binaries if os.path.basename(entry[0]).lower() not in wxunused]
pyz = PYZ(a.pure, a.zipped_data,
             cipher=block_cipher)
exe = EXE(pyz,
          a.scripts,
          [],
          exclude_binaries=True,
          name='amigaXfer',
          debug=False,
          bootloader_ignore_signals=False,
          strip=False,
          upx=True,
          version=details('amigaXfer', 'Data transfer and tools for an Amiga on the serial port'),
          console=False )
#The CLI beside the GUI, as a console program sharing its files.
cli = Analysis([os.path.join('src', 'amigadebug', '__main__.py')],
             pathex=['src'],
             binaries=[],
             datas=[],
             hiddenimports=URLHANDLERS,
             hookspath=[],
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
clipyz = PYZ(cli.pure, cli.zipped_data,
             cipher=block_cipher)
cliexe = EXE(clipyz,
          cli.scripts,
          [],
          exclude_binaries=True,
          name='amigadebug',
          debug=False,
          bootloader_ignore_signals=False,
          strip=False,
          upx=True,
          version=details('amigadebug', 'Drives an Amiga through its kickstart ROM debugger'),
          console=True )
coll = COLLECT(exe,
               a.binaries,
               a.zipfiles,
               a.datas,
               cliexe,
               cli.binaries,
               cli.zipfiles,
               cli.datas,
               strip=False,
               upx=True,
               upx_exclude=[],
               name='amigaXfer')
