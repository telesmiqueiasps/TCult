# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [
    ('resources/bibles_seed.db', 'resources'),
    ('resources/icons', 'resources/icons'),
    ('resources/templates', 'resources/templates'),
]
binaries = []
hiddenimports = [
    'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets',
]

# PyMuPDF (renderização offline de PDFs)
tmp_ret = collect_all('fitz')
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

# Módulos pesados do Qt/Python não utilizados pelo TeleLy
excludes = [
    'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebEngineCore',
    'PySide6.QtWebEngineQuick',
    'PySide6.QtWebChannel',
    'PySide6.QtPositioning',
    'PySide6.QtQml',
    'PySide6.QtQuick',
    'PySide6.QtQuickWidgets',
    'PySide6.QtQuick3D',
    'PySide6.Qt3DCore',
    'PySide6.Qt3DRender',
    'PySide6.Qt3DInput',
    'PySide6.Qt3DLogic',
    'PySide6.Qt3DExtras',
    'PySide6.Qt3DAnimation',
    'PySide6.QtCharts',
    'PySide6.QtGraphs',
    'PySide6.QtGraphsWidgets',
    'PySide6.QtPdf',
    'PySide6.QtPdfWidgets',
    'PySide6.QtBluetooth',
    'PySide6.QtNfc',
    'PySide6.QtSensors',
    'PySide6.QtSerialPort',
    'PySide6.QtSerialBus',
    'PySide6.QtSql',
    'PySide6.QtTest',
    'PySide6.QtDesigner',
    'PySide6.QtHelp',
    'PySide6.QtUiTools',
    'PySide6.QtDBus',
    'PySide6.QtRemoteObjects',
    'PySide6.QtScxml',
    'PySide6.QtStateMachine',
    'PySide6.QtSpatialAudio',
    'PySide6.QtTextToSpeech',
    'PySide6.QtHttpServer',
    'PySide6.QtWebSockets',
    'PySide6.QtXml',
    'PySide6.QtPrintSupport',
    'PySide6.QtDataVisualization',
    'PySide6.QtLocation',
    'PySide6.QtSensors',
    'tkinter',
    'pytest',
]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Remove traduções de outros idiomas do Qt (mantém apenas pt_BR / pt / en) e DLLs de software OpenGL
def _keep_data(entry):
    dest = entry[0].replace('\\', '/').lower()
    if '/translations/' in dest and dest.endswith('.qm'):
        return any(lang in dest for lang in ('_pt_br.', '_pt.', '_en.'))
    return True

def _keep_binary(entry):
    dest = entry[0].replace('\\', '/').lower()
    if dest.endswith('opengl32sw.dll') or dest.endswith('d3dcompiler_47.dll'):
        return False
    return True

a.datas = [d for d in a.datas if _keep_data(d)]
a.binaries = [b for b in a.binaries if _keep_binary(b)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='TeleLy',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/icons/logo.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='TeleLy',
)
