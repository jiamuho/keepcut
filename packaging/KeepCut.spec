# Build with tools/build_release.py; source directories and personal files are not data.
import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs, copy_metadata

root = Path(SPECPATH).parent
stage = Path(os.environ['KEEPCUT_BUILD_STAGE'])
mp_datas, mp_bins, mp_hidden = collect_all(
    'mediapipe', include_py_files=False,
    filter_submodules=lambda name: not any(part.startswith('test') or part.endswith('_test') for part in name.split('.')),
    exclude_datas=['**/testdata/**', '**/tests/**'])
datas = [(str(stage / 'assets'), 'assets')] + mp_datas
for name in ('mediapipe', 'numpy', 'opencv-contrib-python',
             'onnxruntime-directml' if sys.platform == 'win32' else 'onnxruntime'):
    datas += copy_metadata(name)

compiled_core = stage / 'compiled_core' / 'core'
compiled_bins = []
compiled_excludes = []
if compiled_core.exists():
    for ext in ('*.pyd', '*.so'):
        for mod_bin in compiled_core.glob(ext):
            compiled_bins.append((str(mod_bin), 'core'))
            mod_name = mod_bin.name.split('.', 1)[0]
            compiled_excludes.append(f'core.{mod_name}')

a = Analysis(
    [str(root / 'main.py')], pathex=[str(root)],
    binaries=mp_bins + collect_dynamic_libs('onnxruntime') + compiled_bins, datas=datas,
    hiddenimports=mp_hidden + [
        'PySide6.QtSvg', 'exifread', 'onnxruntime',
        'utils.raw_preview', 'utils.beta_guard', 'utils.diagnostics_export',
        'core.xmp_exporter', 'core.session_store', 'core.analysis_worker_pool',
    ],
    hookspath=[], hooksconfig={'matplotlib': {'backends': ['Agg']}}, runtime_hooks=[],
    excludes=['pytest', 'sklearn', 'scipy', 'sympy', 'tkinter',
              'IPython', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets'] + compiled_excludes,
    noarchive=False, optimize=1)
# QtGui's image plugin discovery can pull in the GPL-only PDF component.
# JPEG photo review does not use it; exclude both the plugin and its library.
a.binaries = [entry for entry in a.binaries if not (
    Path(entry[0]).name.lower() in ('qpdf.dll', 'libqpdf.dylib', 'qt6pdf.dll')
    or 'QtPdf.framework/' in entry[0]
    or sys.platform == 'win32' and Path(entry[0]).name.lower() in ('icuuc.dll', 'icuin.dll', 'icudt.dll'))]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='KeepCut',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=bool(os.environ.get('KEEPCUT_BUILD_CONSOLE')), icon=str(stage / ('app.icns' if sys.platform == 'darwin' else 'app.ico')),
          target_arch='arm64' if sys.platform == 'darwin' else None,
          codesign_identity=os.environ.get('MACOS_SIGNING_IDENTITY') or None,
          entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='KeepCut')
if sys.platform == 'darwin':
    app = BUNDLE(coll, name='KeepCut.app', icon=str(stage / 'app.icns'),
                 bundle_identifier='studio.keepcut.beta',
                 version='0.1.0', info_plist={
                     'CFBundleDisplayName': 'KeepCut Beta',
                     'CFBundleShortVersionString': '0.1.0',
                     'CFBundleVersion': '1',
                     'LSMinimumSystemVersion': '14.0',
                     'NSHighResolutionCapable': True})
