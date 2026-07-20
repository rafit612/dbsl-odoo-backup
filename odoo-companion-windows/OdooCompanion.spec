# PyInstaller spec for Odoo Companion (Windows).
# Build with:  pyinstaller OdooCompanion.spec
from PyInstaller.utils.hooks import collect_all

datas = [
    ("odoo_companion_win/odoo-companion.png", "odoo_companion_win"),
    ("odoo_companion_win/odoo-companion.ico", "odoo_companion_win"),
]
binaries = []
hiddenimports = ["keyring.backends.Windows", "win32ctypes.core"]

# tzdata ships the timezone database used by zoneinfo (no system tz on Windows).
for pkg in ("tzdata",):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h


a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)

# One-folder build (recommended for an *installed* app: fast startup, the Inno
# Setup installer packages the whole dist\OdooCompanion\ folder).
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OdooCompanion",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,                      # no console window (GUI app)
    icon="odoo_companion_win/odoo-companion.ico",
    version="version_info.txt",         # embeds Company/Product/Developer into the exe
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="OdooCompanion",
)
