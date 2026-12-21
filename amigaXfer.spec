# -*- mode: python ; coding: utf-8 -*-
import glob
import importlib.metadata
import os
#The m68k objects are package data now, found through importlib.resources, so they have to land under amigadebug/asm/out/ in the bundle rather than beside the executable.
ASMSRC = os.path.join('src', 'amigadebug', 'asm', 'out')
ASMDST = os.path.join('amigadebug', 'asm', 'out')
asmfiles = open(os.path.join(ASMSRC, 'nativeobjs.list')).read().split()
files = [(os.path.join(ASMSRC, name), ASMDST) for name in asmfiles]
for pattern in ('bootblock*.desc', 'bootblock*.dd'):
    files.extend([(path, ASMDST) for path in glob.glob(os.path.join(ASMSRC, pattern))])
files.append((os.path.join(ASMSRC, 'nativeobjs.list'), ASMDST))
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
files.append(('docs', 'docs'))
block_cipher = None
a = Analysis([os.path.join('src', 'amigadebug', 'amigaxfer', '__main__.py')],
             pathex=['src'],
             binaries=[],
             datas=files,
             hiddenimports=[],
             hookspath=[],
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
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
          console=False )
coll = COLLECT(exe,
               a.binaries,
               a.zipfiles,
               a.datas,
               strip=False,
               upx=True,
               upx_exclude=[],
               name='amigaXfer')
