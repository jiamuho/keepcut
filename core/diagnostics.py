"""Local release smoke test; never uploads data or needs private photographs."""
import json
import os
import hashlib
import platform
from pathlib import Path
import sys
import tempfile
import traceback


def run(output):
    result = {'ok': False, 'system': platform.system(), 'architecture': platform.machine()}
    try:
        import cv2
        import numpy as np
        from PySide6.QtCore import QTimer, qVersion
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
        from core.face_analyzer import FaceAnalyzer
        from core.data_models import ImageItem
        from learner.photo_feedback import PhotoFeedbackStore
        from learner.preference_learner import PreferenceLearner, UserPreference
        from utils.app_paths import APP_VERSION, resource_path
        from ui.main_window import MainWindow
        from PIL import Image

        result['version'] = APP_VERSION
        result['qt'] = qVersion()
        result['frozen'] = bool(getattr(sys, 'frozen', False))
        result['saved_feedback_count'] = len(PhotoFeedbackStore().records)
        result['default_weights'] = PreferenceLearner().preference.weights == UserPreference().weights
        app = QApplication.instance() or QApplication([])
        if QIcon(str(resource_path('assets/icons/star.svg'))).isNull():
            raise RuntimeError('SVG assets unavailable')
        analyzer = FaceAnalyzer()
        items, groups = [], []
        try:
            if analyzer._detector is None:
                raise RuntimeError('Face detector unavailable')
            engine = analyzer.quality_engine
            engine._initialize()
            if engine.error:
                raise RuntimeError(engine.error)
            blank = np.zeros((256, 256, 3), np.uint8)
            segment = engine.parser.segment(engine.mp.Image(image_format=engine.mp.ImageFormat.SRGB, data=blank))
            if len(segment.confidence_masks) != 6:
                raise RuntimeError('Unexpected segmentation output')
            prediction = engine.classifier.run(None, {engine.classifier.get_inputs()[0].name: np.zeros((1, 3, 32, 32), np.float32)})
            if prediction[0].size != 2:
                raise RuntimeError('Unexpected eye classifier output')
            with tempfile.TemporaryDirectory(prefix='keepcut-selftest-') as tmp:
                photo = Path(tmp) / 'synthetic.jpg'
                Image.fromarray(blank).save(photo)
                item = analyzer.analyze_image(ImageItem('synthetic', photo))
                if item.quality_state != 'review':
                    raise RuntimeError('A blank image must not be certified')
            result['models'] = 'ready'
            result['segmentation_classes'] = len(segment.confidence_masks)
            result['synthetic_photo_state'] = item.quality_state
            album = os.environ.get('KEEPCUT_DIAGNOSTIC_ALBUM')
            if album:
                from core.file_scanner import FileScanner
                from core.exif_parser import ExifParser
                from core.burst_cluster import BurstCluster
                from core.ranker import PhotoRanker
                from collections import Counter
                items = FileScanner.scan_directory(album)
                def checksums():
                    hashes = {}
                    for photo in items:
                        with photo.jpg_path.open('rb') as stream:
                            hashes[photo.stem] = hashlib.file_digest(stream, 'sha256').hexdigest()
                    return hashes
                before = checksums()
                for photo in items:
                    photo.exif = ExifParser.parse(photo.jpg_path)
                    analyzer.analyze_image(photo)
                groups = BurstCluster(mode='standard').cluster(items)
                for group in groups:
                    PhotoRanker().rank_group(group)
                if checksums() != before:
                    raise RuntimeError('Original photo hashes changed')
                result['album'] = {'photos': len(items), 'groups': len(groups),
                    'states': dict(Counter(photo.quality_state for photo in items)),
                    'picks': [photo.stem for photo in items if photo.is_selected],
                    'original_hashes_unchanged': True}
        finally:
            analyzer.close()
        window = MainWindow()
        if items:
            window.current_folder = Path(os.environ['KEEPCUT_DIAGNOSTIC_ALBUM'])
            window._on_analysis_finished(items, groups)
        window.show()
        if os.environ.get('KEEPCUT_DIAGNOSTIC_SCREENSHOT'):
            QTimer.singleShot(1600, lambda: window.grab().save(os.environ['KEEPCUT_DIAGNOSTIC_SCREENSHOT']))
        QTimer.singleShot(2000 if items else 400, app.quit)
        app.exec()
        window.close()
        result['gui'] = 'ready'
        result['ok'] = True
    except Exception:
        result['error'] = traceback.format_exc()
    Path(output).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if result['ok'] else 1
