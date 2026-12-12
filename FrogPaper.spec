# -*- mode: python ; coding: utf-8 -*-
import sys
import os
import re

# Add current directory to path so modules can be found
sys.path.insert(0, os.getcwd())


def _version_info_file():
    """Write a PyInstaller version-resource script for APP_VERSION.

    Without this the EXE carries no FileVersion/ProductVersion, so tools
    (and Inno Setup's file-version comparison) fall back to timestamps.
    """
    src = open('app.py', encoding='utf-8').read()
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', src)
    ver = m.group(1) if m else '0.0.0'
    nums = [int(p) for p in re.findall(r'\d+', ver)][:4]
    while len(nums) < 4:
        nums.append(0)
    fv = ','.join(str(n) for n in nums)
    content = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({fv}), prodvers=({fv}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)),
  kids=[
    StringFileInfo([StringTable('040904b0', [
      StringStruct('CompanyName', 'FrogPaper'),
      StringStruct('FileDescription', 'FrogPaper - AI wallpaper studio'),
      StringStruct('FileVersion', '{ver}'),
      StringStruct('InternalName', 'FrogPaper'),
      StringStruct('LegalCopyright', 'FrogPaper'),
      StringStruct('OriginalFilename', 'FrogPaper.exe'),
      StringStruct('ProductName', 'FrogPaper'),
      StringStruct('ProductVersion', '{ver}')
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    os.makedirs('build', exist_ok=True)
    path = os.path.join('build', 'frogpaper_version_info.txt')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    return os.path.abspath(path)

# Modules are covered by hiddenimports below.  Do NOT glob *.py into datas:
# that shipped the whole source tree plus debug scripts (check_dial.py deletes
# config.json) into {app}\.

a = Analysis(
    ['app.py'],
    pathex=[os.getcwd()],
    binaries=[],
    datas=[('sounds', 'sounds'), ('frogpaper.ico', '.'), ('FrogPaperLogo.png', '.'), ('FrogPaperLogo.bmp', '.'), ('FrogPaperSmall.bmp', '.'), ('sidebar_logo.png', '.'), ('config.template.json', '.'), ('keywords.json', '.'), ('christmas_pack.json', '.'), ('presets.json', '.'), ('negative_presets.json', '.'), ('recipes.json', '.'), ('prompt_library.json', '.'), ('templates.json', '.'), ('user_thesaurus.json', '.')],
    # SECURITY: 'config.json' is intentionally NOT bundled here. It may contain
    # the developer's real HuggingFace / Google / Dropbox / OneDrive secrets.
    # A clean 'config.template.json' is bundled instead and seeded to
    # 'config.json' beside the EXE on first launch by utils.seed_bundled_files().
    hiddenimports=['PIL', 'PIL.Image', 'PIL.ImageTk', 'PIL._tkinter_finder', 'theme_mixer', 'prompt_builder', 'slideshow', 'keyword_expander', 'gallery_manager', 'preset_manager', 'utils', 'setup_scheduler', 'session_manager', 'tray_manager', 'tutorial_manager', 'settings_tab', 'prompt_tab', 'gallery_tab', 'set_wallpaper', 'database', 'icons', 'negative_manager', 'prompt_validator', 'style_transfer', 'wallpaper_generator', 'ui_effects', 'cloud_providers', 'googleapiclient', 'google_auth_oauthlib', 'msal', 'dropbox'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'torchaudio', 'torchvision', 'transformers', 'sentence_transformers', 'nltk', 'tokenizers', 'safetensors'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

splash = Splash(
    'splash.png',
    binaries=a.binaries,
    datas=a.datas,
    text_pos=None,
    text_size=12,
    minify_script=True,
    always_on_top=True,
)

exe = EXE(
    pyz,
    a.scripts,
    splash,
    [],
    exclude_binaries=True,
    name='FrogPaper',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['frogpaper.ico'],
    version=_version_info_file(),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    splash.binaries,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='FrogPaper',
)
