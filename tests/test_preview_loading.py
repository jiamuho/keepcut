"""Preview latency contracts, cancellation, persistent caching and provenance."""
import hashlib
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

from core.data_models import ImageItem, FaceMetric, BurstGroup
from learner.photo_feedback import PhotoFeedbackStore, content_id
from utils.image_io import ImageIO
from utils.preview_cache import PreviewCache, PreviewSpec
from ui.widgets.comparison_view import GroupComparisonWidget
from ui.widgets.filter_sort_bar import FilterSortHeaderBar


@pytest.fixture(scope='session')
def qapp():
    return QApplication.instance() or QApplication([])


def wait_for(app, predicate, timeout=4):
    deadline = time.perf_counter()+timeout
    while time.perf_counter() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(.005)
    assert predicate(), 'background preview did not finish'


def make_photo(tmp_path, name):
    path = tmp_path/name
    Image.new('RGB', (120, 180), (40, 80, 130)).save(path)
    return ImageItem(path.stem, path)


def test_disk_preview_reopens_without_original_decode_and_preserves_face(tmp_path, qapp, monkeypatch):
    item = make_photo(tmp_path, 'a.jpg')
    original = hashlib.sha256(item.jpg_path.read_bytes()).hexdigest()
    cache = PreviewCache(tmp_path/'cache')
    spec = PreviewSpec.from_item(item)
    full = np.full((90, 60, 3), [40, 80, 130], np.uint8)
    face = np.arange(30*20*3, dtype=np.uint8).reshape(30, 20, 3)
    cache.store(spec, full, face)
    ImageIO.clear_cache()
    monkeypatch.setattr(ImageIO, 'read_cv2', lambda *a: pytest.fail('persistent preview must not decode the original'))
    result = cache.resolve(spec)
    assert result[0].width() == 60 and result[1].width() == 20
    assert result[1].pixelColor(5, 7).getRgb()[:3] == tuple(face[7, 5])
    assert hashlib.sha256(item.jpg_path.read_bytes()).hexdigest() == original


def test_preview_key_invalidates_rotation_crop_and_modified_file(tmp_path):
    item = make_photo(tmp_path, 'a.jpg')
    keys = [PreviewSpec.from_item(item).key]
    item.rotation_angle = 90
    keys.append(PreviewSpec.from_item(item).key)
    item.primary_face = FaceMetric(bbox=[10, 10, 50, 70])
    keys.append(PreviewSpec.from_item(item).key)
    item.jpg_path.write_bytes(b'changed bytes')
    keys.append(PreviewSpec.from_item(item).key)
    assert len(set(keys)) == 4


def test_preview_eviction_only_removes_owned_cache_files(tmp_path, qapp):
    cache = PreviewCache(tmp_path/'cache', disk_limit=1)
    cache.directory.mkdir()
    unrelated = cache.directory/'notes.preview'
    unrelated.write_text('keep this', encoding='utf-8')
    item = make_photo(tmp_path, 'a.jpg')
    spec = PreviewSpec.from_item(item)
    cache.store(spec, np.zeros((30, 20, 3), np.uint8), None)
    assert not (cache.directory/(spec.key+'.preview')).exists()
    assert unrelated.read_text(encoding='utf-8') == 'keep this'
    assert item.jpg_path.exists()


def test_analysis_warms_matching_disk_previews_before_browsing(tmp_path, qapp, monkeypatch):
    from core.face_analyzer import FaceAnalyzer
    import utils.preview_cache as module
    cache = PreviewCache(tmp_path/'cache')
    monkeypatch.setattr(module, 'preview_cache', cache)
    item = make_photo(tmp_path, 'a.jpg')
    item.primary_face = FaceMetric(bbox=[20, 30, 70, 90])
    analyzer = FaceAnalyzer.__new__(FaceAnalyzer)
    analyzer._cache_image_buffers(item, np.full((180, 120, 3), 90, np.uint8))
    spec = PreviewSpec.from_item(item)
    assert item.content_id
    ImageIO.clear_cache()
    result = cache.load(spec)
    assert result is not None and not result[1].isNull()


def test_quick_switch_discards_obsolete_work_and_never_decodes_in_gui(tmp_path, qapp, monkeypatch):
    import ui.widgets.comparison_view as module
    release = threading.Event()
    started = threading.Event()
    main_thread = threading.get_ident()
    calls = []
    class ControlledCache:
        def __init__(self):
            self.values = {}
        def peek(self, spec):
            return self.values.get(spec.key)
        def resolve(self, spec):
            assert threading.get_ident() != main_thread
            calls.append(spec.path.name)
            if spec.path.name.startswith('old'):
                started.set()
                release.wait(3)
            image = QImage(20, 30, QImage.Format_RGB32)
            image.fill(QColor('red' if spec.path.name.startswith('old') else 'blue'))
            self.values[spec.key] = (image, QImage())
            return self.values[spec.key]
    cache = ControlledCache()
    monkeypatch.setattr(module, 'preview_cache', cache)
    view = GroupComparisonWidget()
    view.preview_loader.cache = cache
    view.resize(1000, 900)
    view.show()
    old = [make_photo(tmp_path, f'old{i}.jpg') for i in range(2)]
    view.load_group(BurstGroup('old', old))
    assert started.wait(1)
    for i in range(20):
        new = make_photo(tmp_path, f'new{i}.jpg')
        view.load_group(BurstGroup(str(i), [new]))
    assert view.cards[0].item is new
    assert not view.cards[0]._images_loaded  # UI switched before either blocked read completed.
    release.set()
    wait_for(qapp, lambda: view.cards[0]._images_loaded)
    assert view.cards[0]._raw_full_pixmap.toImage().pixelColor(0, 0) == QColor('blue')
    assert len(calls) <= 3  # two running old reads, then only the latest request
    assert not any(name.startswith('new') and name != 'new19.jpg' for name in calls)
    view.close()


def test_album_virtualizes_cards_and_keyboard_reaches_last_photo(tmp_path, qapp, monkeypatch):
    import ui.widgets.comparison_view as module
    cache = PreviewCache(tmp_path/'cache')
    monkeypatch.setattr(module, 'preview_cache', cache)
    item = make_photo(tmp_path, 'a.jpg')
    items = [ImageItem(str(i), item.jpg_path) for i in range(881)]
    view = GroupComparisonWidget()
    view.preview_loader.cache = cache
    view.resize(1200, 950)
    view.show()
    view.load_group(BurstGroup('ALL', items))
    qapp.processEvents()
    assert len(view.cards) <= 9
    view._focused_index = 880
    view._update_card_focus()
    qapp.processEvents()
    assert 880 in view._cards_by_index
    assert view._cards_by_index[880].item is items[-1]
    assert len(view.cards) <= 9
    for left, right in zip(view.cards, view.cards[1:]):
        assert left.geometry().right() < right.geometry().left()
    view.close()


def test_imported_rejections_do_not_create_interactive_exclusion_category(tmp_path, qapp):
    store = PhotoFeedbackStore(tmp_path/'feedback.json')
    item = make_photo(tmp_path, 'a.jpg')
    store.records[content_id(item)] = {'user_rejected': True, 'source': {'path': 'historical.json'}}
    store.apply(item)
    assert item.user_rejected and not item.user_excluded and item.feedback_origin == 'history'
    bar = FilterSortHeaderBar()
    bar.set_feedback_counts(0, 1)
    assert bar.cmb_status.findData('rejected') == -1
    assert not bar.btn_history.isHidden()
    store.record_rejection(item, True)
    assert item.user_excluded and item.feedback_origin == 'interactive'
    bar.set_feedback_counts(1, 0)
    assert bar.cmb_status.findData('rejected') >= 0
    store.record_rejection(item, False)
    bar.set_feedback_counts(0, 0)
    assert bar.cmb_status.findData('rejected') == -1
    assert bar.btn_history.isHidden()
    bar.close()
