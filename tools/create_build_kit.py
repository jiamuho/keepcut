"""Prepare an owner-only macOS build project, never a tester application."""
import hashlib
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from utils.app_paths import APP_VERSION


def main():
    files = [ROOT / name for name in (
        'main.py', 'requirements.txt', '.gitignore', '.github/workflows/build-beta.yml',
        'tools/setup_portrait_models.py', 'tools/build_release.py',
        'tools/release_licenses.py', 'tools/create_build_kit.py',
        'assets/models/portrait/manifest.json', 'assets/models/portrait/README.md',
        'assets/models/face_detection_yunet_2023mar.onnx', 'docs/测试版发布说明.md')]
    for name in ('core', 'learner', 'ui', 'utils'):
        files += sorted((ROOT / name).rglob('*.py'))
    files += sorted((ROOT / 'assets/icons').glob('*.svg'))
    files += [p for p in (ROOT / 'packaging').rglob('*') if p.is_file() and
              not any(part in ('__pycache__', 'staging') for part in p.parts)]
    files = sorted(set(files))
    output = ROOT / 'releases' / f'KeepCut-{APP_VERSION}-macOS-build-config-PRIVATE.zip'
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(output)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr('OWNER_ONLY.txt',
            'This archive contains the private application source and macOS build configuration.\n'
            'It is NOT a macOS app or a tester download. Keep it private.\n'
            'Build on an Apple Silicon Mac (macOS 14+) using bash packaging/build_macos.sh,\n'
            'or use the supplied workflow in your private GitHub repository.\n'
            'No private photos, judgments, profiles, caches or experiment reports are included.\n')
        for path in files:
            relative = path.relative_to(ROOT).as_posix()
            if any(part in ('scratch', '.venv', '.keepcut', '.glint') for part in path.relative_to(ROOT).parts):
                raise ValueError('Private source path: ' + relative)
            archive.write(path, relative)
    checksum = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_name(output.name + '.sha256').write_text(checksum + '  ' + output.name + '\n', encoding='utf-8')
    print(f'{output}\n{len(files)} source/configuration files; {output.stat().st_size} bytes\nSHA256 {checksum}')


if __name__ == '__main__':
    main()
