"""Measure production view switching without running inference or changing photos."""
import argparse
from dataclasses import fields
from datetime import datetime
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtCore import QCoreApplication, QEvent
from core.data_models import ImageItem, FaceMetric, ExifMetadata, BurstGroup
from ui.widgets.comparison_view import GroupComparisonWidget
from utils.image_io import ImageIO
from utils.preview_cache import PreviewCache
import ui.widgets.comparison_view as comparison
import ui.preview_loader as loader


def read_report(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    allowed = {f.name for f in fields(ImageItem)}
    items = {}
    for uid, saved in data['photos'].items():
        p = {k: v for k, v in saved.items() if k in allowed}
        p['jpg_path'] = Path(p['jpg_path'])
        p['raw_path'] = Path(p['raw_path']) if p.get('raw_path') else None
        p['faces'] = [FaceMetric(**f) for f in p.get('faces', [])]
        primary = p.get('primary_face')
        p['primary_face'] = next((f for f in p['faces'] if primary and f.bbox == primary['bbox']), None)
        exif = p['exif']
        if exif.get('capture_time'):
            exif['capture_time'] = datetime.fromisoformat(exif['capture_time'])
        p['exif'] = ExifMetadata(**exif)
        items[uid] = ImageItem(**p)
    groups = []
    for g in data['modes']['standard']:
        group = BurstGroup(g['id'], [items[uid] for uid in g['items']])
        for item in group.items:
            item.is_selected = item.stem in g['selected']
            item.final_score = g.get('scores', {}).get(item.content_id, item.final_score)
        groups.append(group)
    return list(items.values()), groups


def benchmark(report, output, album_report=None):
    app = QApplication.instance() or QApplication([])
    font_path = Path('C:/Windows/Fonts/msyh.ttc')
    if font_path.exists():
        QFontDatabase.addApplicationFont(str(font_path))
        app.setFont(QFont('Microsoft YaHei', 9))
    items, groups = read_report(report)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    cache = PreviewCache(output.parent/('previews-'+str(time.time_ns())))
    comparison.preview_cache = loader.preview_cache = cache
    ImageIO.clear_cache()
    gui_thread = threading.get_ident()
    reads = []
    original = ImageIO.read_cv2
    def read(path):
        on_gui = threading.get_ident() == gui_thread
        reads.append(on_gui)
        return original(path)
    ImageIO.read_cv2 = staticmethod(read)
    view = GroupComparisonWidget()
    view.resize(1400, 950)
    view.show()
    app.processEvents()
    large = max(groups, key=lambda g: g.count)
    other = next(g for g in groups if g is not large and g.count > 1)
    results = []
    for name, group in [('cold', large), ('warm', large), ('other_cold', other), ('return', large), ('disk_after_ram_clear', large)]:
        if name == 'disk_after_ram_clear':
            ImageIO.clear_cache()
        before = len(reads)
        started = time.perf_counter()
        view.load_group(group)
        handler = time.perf_counter()-started
        first = None
        deadline = started+20
        while time.perf_counter() < deadline:
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            if any(c._images_loaded for c in view.cards) and first is None:
                first = time.perf_counter()-started
            if not view.preview_loader._running and not view.preview_loader._pending:
                break
            time.sleep(.002)
        result = {'case': name, 'photos': group.count, 'handler_ms': round(handler*1000, 2),
                  'first_preview_ms': round(first*1000, 2) if first is not None else None,
                  'reads_on_gui': sum(reads[before:]), 'background_decodes': len(reads)-before,
                  'live_cards': len(view.cards)}
        results.append(result)
        print(json.dumps(result), flush=True)
    rapid = []
    for i in range(40):
        start = time.perf_counter()
        view.load_group(groups[i % len(groups)])
        rapid.append((time.perf_counter()-start)*1000)
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    if album_report:
        album_items, _ = read_report(album_report)
        start = time.perf_counter()
        view.load_group(BurstGroup('ALL', album_items))
        all_ms = (time.perf_counter()-start)*1000
        app.processEvents()
        album = {'photos': len(album_items), 'handler_ms': round(all_ms, 2), 'live_cards': len(view.cards)}
    else:
        album = None
    results = {'cases': results, 'rapid_switch_median_ms': round(sorted(rapid)[len(rapid)//2], 2),
               'rapid_switch_p95_ms': round(sorted(rapid)[int(len(rapid)*.95)-1], 2),
               'gui_decodes_total': sum(reads), 'album': album, 'preview_directory': str(cache.directory)}
    view.close()
    # Finish bounded running reads before QApplication teardown.
    deadline = time.perf_counter()+20
    while view.preview_loader._running and time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(.005)
    assert results['gui_decodes_total'] == 0
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--album-report', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    benchmark(args.report, args.output, args.album_report)
