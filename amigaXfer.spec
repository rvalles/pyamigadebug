# -*- mode: python ; coding: utf-8 -*-
import glob
import os
#The m68k objects are package data now, found through importlib.resources, so they have to land under amigadebug/asm/out/ in the bundle rather than beside the executable.
ASMSRC = os.path.join('src', 'amigadebug', 'asm', 'out')
ASMDST = os.path.join('amigadebug', 'asm', 'out')
asmfiles = open(os.path.join(ASMSRC, 'nativeobjs.list')).read().split()
files = [(os.path.join(ASMSRC, name), ASMDST) for name in asmfiles]
for pattern in ('bootblock*.desc', 'bootblock*.dd'):
    files.extend([(path, ASMDST) for path in glob.glob(os.path.join(ASMSRC, pattern))])
files.append((os.path.join(ASMSRC, 'nativeobjs.list'), ASMDST))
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
