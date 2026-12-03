"""Build a closed-source beta on its native OS. Does not upload or publish."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from utils.app_paths import APP_VERSION
from utils.beta_guard import DEFAULT_BETA_VALID_DAYS, write_beta_stamp
from tools.release_licenses import collect
from tools.setup_portrait_models import install


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def prepare_assets(stage, beta_days=DEFAULT_BETA_VALID_DAYS):
    assets = stage / 'assets'
    shutil.copytree(ROOT / 'assets/icons', assets / 'icons')
    expiry = write_beta_stamp(assets / 'beta_stamp.json', valid_days=beta_days)
    print(f'Stamped beta expiry date: {expiry.isoformat()} ({beta_days} days)', flush=True)
    manifest_path = ROOT / 'assets/models/portrait/manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    model_dest = assets / 'models/portrait'
    model_dest.mkdir(parents=True)
    for name, spec in manifest.items():
        source = ROOT / 'assets/models/portrait' / name
        if source.stat().st_size != spec['size'] or digest(source) != spec['sha256']:
            raise ValueError('Model integrity check failed: ' + name)
        shutil.copy2(source, model_dest / name)
    shutil.copy2(manifest_path, model_dest / 'manifest.json')
    yunet = ROOT / 'assets/models/face_detection_yunet_2023mar.onnx'
    provenance = json.loads((ROOT / 'packaging/model_sources.json').read_text(encoding='utf-8'))
    expected = provenance['face_detection_yunet_2023mar.onnx']
    if digest(yunet) != expected['sha256']:
        raise ValueError('YuNet integrity check failed')
    shutil.copy2(yunet, assets / 'models' / yunet.name)
    legal = assets / 'legal'
    collect(ROOT, legal)
    shutil.copy2(ROOT / 'packaging/model_sources.json', legal / 'model_sources.json')
    # Render the repository SVG into native application icons, without stock art.
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    from PIL import Image
    app = QApplication.instance() or QApplication([])
    rendered = QImage(1024, 1024, QImage.Format_ARGB32)
    rendered.fill(0)
    painter = QPainter(rendered)
    QSvgRenderer(str(assets / 'icons/app.svg')).render(painter)
    painter.end()
    rendered.save(str(stage / 'app.png'))
    image = Image.open(stage / 'app.png')
    image.save(stage / 'app.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
    image.save(stage / 'app.icns')
    return assets


def audit(folder):
    banned_names = {'photo_feedback.json', 'user_profile.json', 'app_settings.json',
                    'face_parsing_resnet18.onnx', 'feedback-ledger.json'}
    forbidden = []
    for path in folder.rglob('*'):
        if not path.is_file():
            continue
        relative = path.relative_to(folder).as_posix()
        code_path = relative.removeprefix('_internal/')
        if '/Contents/Resources/' in code_path:
            code_path = code_path.split('/Contents/Resources/', 1)[1]
        own_source = path.suffix in ('.py', '.pyw') and (
            code_path.split('/')[0] in ('core', 'learner', 'ui', 'utils', 'tools', 'tests')
            or code_path in ('main.py', 'main.pyw'))
        if (path.name in banned_names or path.name.startswith(('P105', 'PANA'))
                or own_source
                or '/scratch/' in '/' + relative or '/.venv/' in '/' + relative
                or path.name.lower() in ('qpdf.dll', 'libqpdf.dylib', 'qt6pdf.dll')):
            forbidden.append(relative)
    if forbidden:
        raise ValueError('Release privacy/license audit failed: ' + ', '.join(forbidden[:20]))
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--download-models', action='store_true')
    parser.add_argument('--beta-days', type=int, default=DEFAULT_BETA_VALID_DAYS)
    parser.add_argument('--compile-core', action='store_true',
                        help='Compile core algorithm modules to native .pyd/.so via Nuitka/Cython before freezing')
    args = parser.parse_args()
    if sys.platform not in ('win32', 'darwin'):
        raise SystemExit('Build on Windows for Windows, or on macOS for macOS.')
    if sys.platform == 'darwin' and (platform.machine() != 'arm64' or tuple(map(int, platform.mac_ver()[0].split('.')[:1])) < (14,)):
        raise SystemExit('This macOS build requires Apple Silicon and macOS 14+. Intel is not supported by the pinned MediaPipe wheel.')
    if args.download_models:
        install()
    build_root = ROOT / 'build/release'
    build_root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='stage-', dir=build_root))
    prepare_assets(stage, beta_days=args.beta_days)
    if args.compile_core:
        from tools.compile_core_modules import compile_core_modules
        compile_core_modules(stage / 'compiled_core')
    print('Prepared assets: ' + str(stage), flush=True)
    if args.prepare_only:
        return
    target = 'Windows-x64' if sys.platform == 'win32' else 'macOS-arm64'
    frozen = (build_root / ('frozen-' + target)).resolve()
    if not frozen.is_relative_to(build_root.resolve()):
        raise ValueError('Build destination is outside the build workspace')
    env = dict(os.environ, KEEPCUT_BUILD_STAGE=str(stage))
    env.pop('KEEPCUT_BUILD_CONSOLE', None)
    if sys.platform == 'win32':
        # Do not let unrelated development tools supply a conflicting ICU DLL.
        # Qt on Windows uses the OS ICU API; a Poppler/Conda ICU with the same
        # filename can make a frozen app fail before Python can log the error.
        windows = Path(os.environ.get('SystemRoot', 'C:/Windows'))
        env['PATH'] = os.pathsep.join(map(str, [Path(sys.executable).parent,
            Path(sys.base_prefix), windows / 'System32', windows, windows / 'System32/Wbem']))
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm',
                    '--distpath', str(frozen), '--workpath', str(stage / 'work'),
                    str(ROOT / 'packaging/KeepCut.spec')], cwd=ROOT, env=env, check=True)
    app = frozen / ('KeepCut.app' if sys.platform == 'darwin' else 'KeepCut')
    audit(app)
    executable = app / ('Contents/MacOS/KeepCut' if sys.platform == 'darwin' else 'KeepCut.exe')
    report = stage / 'smoke-test.json'
    smoke_env = dict(env, KEEPCUT_DATA_DIR=str(stage / 'smoke-profile'), QT_QPA_PLATFORM='offscreen')
    # A clean profile must be empty, even when building on the developer's PC.
    subprocess.run([str(executable), '--self-test', str(report)], cwd=stage, env=smoke_env, check=True, timeout=120)
    smoke = json.loads(report.read_text(encoding='utf-8'))
    if not smoke.get('ok') or smoke.get('saved_feedback_count') or not smoke.get('default_weights'):
        raise ValueError('Frozen application smoke test failed: ' + str(smoke))
    output = ROOT / 'releases' / ('KeepCut-' + APP_VERSION + '-' + target)
    if output.exists():
        raise FileExistsError('Keep the existing release; choose another version before rebuilding: ' + str(output))
    output.mkdir(parents=True)
    if sys.platform == 'win32':
        shutil.copytree(app, output, dirs_exist_ok=True)
    else:
        shutil.copytree(app, output / 'KeepCut.app', symlinks=True)
    shutil.copy2(ROOT / 'packaging/TESTER_README.md', output / '使用说明.md')
    shutil.copy2(ROOT / 'packaging/BETA_LICENSE.txt', output / 'BETA_LICENSE.txt')
    shutil.copytree(stage / 'assets/legal', output / 'THIRD_PARTY_NOTICES')
    (output / 'release-info.json').write_text(json.dumps({
        'version': APP_VERSION, 'target': target, 'built_at': datetime.now(timezone.utc).isoformat(),
        'signed': bool(os.environ.get('MACOS_SIGNING_IDENTITY')) if sys.platform == 'darwin' else False,
        'personal_data_bundled': False, 'smoke_test': smoke}, indent=2), encoding='utf-8')
    audit(output)
    if sys.platform == 'darwin':
        archive = Path(str(output) + '.zip')
        subprocess.run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', str(output), str(archive)], check=True)
        image = Path(str(output) + '.dmg')
        os.symlink('/Applications', output / 'Applications')
        subprocess.run(['hdiutil', 'create', '-volname', 'KeepCut Beta', '-srcfolder', str(output),
                        '-format', 'UDZO', str(image)], check=True)
        archives = [archive, image]
    else:
        archive = Path(shutil.make_archive(str(output), 'zip', root_dir=output.parent, base_dir=output.name))
        archives = [archive]
    for archive in archives:
        checksum = digest(archive)
        archive.with_name(archive.name + '.sha256').write_text(checksum + '  ' + archive.name + '\n', encoding='utf-8')
        print(json.dumps({'artifact': str(archive), 'sha256': checksum, 'bytes': archive.stat().st_size}), flush=True)


if __name__ == '__main__':
    main()
