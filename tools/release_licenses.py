"""Collect upstream notices without copying private configuration or source trees."""
import html
from importlib import metadata
import json
from pathlib import Path
import shutil
import sys

from packaging.requirements import Requirement


def collect(root: Path, destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    for path in (root / 'packaging/third_party').iterdir():
        if path.is_file():
            shutil.copy2(path, destination / path.name)
    pending = ['PySide6', 'mediapipe', 'opencv-contrib-python', 'Pillow', 'numpy', 'matplotlib',
               'onnxruntime-directml' if sys.platform == 'win32' else 'onnxruntime']
    seen, packages = set(), []
    while pending:
        dist = metadata.distribution(pending.pop())
        name, version = dist.metadata['Name'], dist.version
        normalized = name.lower().replace('_', '-')
        if normalized in seen:
            continue
        seen.add(normalized)
        for raw in dist.requires or []:
            req = Requirement(raw)
            if not req.marker or req.marker.evaluate({'extra': ''}):
                pending.append(req.name)
        files = []
        for file in dist.files or []:
            parts = [p.lower() for p in file.parts]
            if not ('licenses' in parts or file.name.lower().startswith(('license', 'copying', 'notice'))):
                continue
            source = Path(dist.locate_file(file))
            if not source.is_file():
                continue
            relative = Path(*file.parts[1:])
            if '..' in relative.parts or relative.is_absolute():
                continue
            target = destination / normalized / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            files.append(target.relative_to(destination).as_posix())
        packages.append({'name': name, 'version': version, 'license_files': files})
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if python_license.exists():
        shutil.copy2(python_license, destination / 'Python-LICENSE.txt')
    (destination / 'components.json').write_text(json.dumps(packages, indent=2), encoding='utf-8')
    qt_version = metadata.version('PySide6')
    offer = f'''Qt / PySide6 LGPL corresponding source offer

This release uses unmodified Qt / PySide6 {qt_version} through dynamic libraries.
For at least three years after distribution of this release, the distributor
offers a complete machine-readable copy of the corresponding source of its
LGPL components, including any modifications (none in this release), at no more
than the reasonable cost of physically conveying the source. Request from
jiamu01@qq.com, naming the KeepCut version and operating system.
This offer does not require disclosure of KeepCut's separate proprietary code.

Upstream source and build information:
https://download.qt.io/official_releases/qt/
https://code.qt.io/cgit/pyside/pyside-setup.git/
https://doc.qt.io/qtforpython-6/building_from_source/index.html
https://doc.qt.io/qt-6/build-sources.html

Library replacement: Windows libraries are in _internal/PySide6 and
_internal/shiboken6; on macOS see KeepCut.app/Contents/Frameworks and Resources.
You may replace/relink LGPL components with ABI-compatible modified builds and
perform reverse engineering necessary to debug such modifications. This right
is not restricted by the KeepCut beta license. There is no publisher certificate
or mandatory online authorization check for replacement libraries in this beta.
On macOS a modified local app may need an ad-hoc codesign after replacement.
The Python ABI used for this release is {sys.version_info.major}.{sys.version_info.minor}.
The LGPL and GPL texts and upstream component notices accompany this release.
'''
    (destination / 'SOURCE_OFFER.txt').write_text(offer, encoding='utf-8')
    rows = ''.join('<tr><td>' + html.escape(p['name']) + '</td><td>' + html.escape(p['version']) +
                   '</td><td>' + ' '.join('<a href="' + html.escape(f, quote=True) + '">' + html.escape(Path(f).name) + '</a>' for f in p['license_files']) + '</td></tr>' for p in sorted(packages, key=lambda p:p['name'].lower()))
    page = '''<!doctype html><meta charset="utf-8"><title>KeepCut third-party notices</title>
<h2>第三方组件与许可 / Third-party notices</h2>
<p>KeepCut 使用 Qt / PySide6 动态库（LGPL-3.0）；自有应用代码保持闭源。可替换 LGPL 组件并为调试该等修改进行必要的逆向工程。</p>
<p><a href="LGPL-3.0.txt">LGPL-3.0</a> · <a href="GPL-3.0.txt">GPL-3.0</a> · <a href="SOURCE_OFFER.txt">Corresponding source offer / 源码提供与替换说明</a></p>
<p>模型：MediaPipe Face Landmarker 和 SelfieMulticlass（Apache-2.0）、OpenClosedEye（Apache-2.0）、YuNet（MIT）。未分发此前试验使用的 face-parsing ResNet18 权重。</p>
<p><a href="model_sources.json">固定模型版本、校验值与来源</a> · <a href="Apache-2.0.txt">Apache-2.0</a> · <a href="YuNet-MIT.txt">YuNet MIT</a> · <a href="OpenClosedEye-LICENSE.txt">OpenClosedEye license</a></p>
<p>以下记录列出运行依赖的上游许可。某些依赖中的可选模块未打包；版权及许可由各自权利人保留。Qt PDF 插件不随本版分发。</p>
<table cellpadding="6"><tr><th>Component</th><th>Version</th><th>Notices</th></tr>''' + rows + '</table>'
    (destination / 'THIRD_PARTY_NOTICES.html').write_text(page, encoding='utf-8')
    return packages
