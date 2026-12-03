"""Contracts for uncertainty, subject verification and durable human decisions."""
from copy import deepcopy
import json
from pathlib import Path
import numpy as np
import pytest

from core.data_models import ImageItem, FaceMetric, BurstGroup
from core.face_analyzer import FaceAnalyzer
from core.portrait_quality import PortraitQuality, evidence_reasons, visible_eyes, subject_error
from core.ranker import PhotoRanker
from learner.photo_feedback import PhotoFeedbackStore, content_id
from tools.import_photo_feedback import import_feedback


def photo(tmp_path, name, state='pass'):
    path = tmp_path / name
    path.write_bytes(name.encode())
    return ImageItem(path.stem, path, quality_state=state, primary_face=FaceMetric(sharpness=120, eye_openness=.9))


def test_human_choice_survives_restart_rename_merge_and_split(tmp_path):
    a, b = photo(tmp_path, 'a.jpg'), photo(tmp_path, 'b.jpg')
    store = PhotoFeedbackStore(tmp_path/'profile.json')
    store.record_choice(a, True)
    store.record_choice(b, True)
    a.jpg_path.rename(tmp_path/'renamed.jpg')
    a2 = ImageItem('renamed', tmp_path/'renamed.jpg', quality_state='pass')
    b2 = ImageItem('b', b.jpg_path, quality_state='pass')
    restored = PhotoFeedbackStore(store.path)
    for item in (a2, b2):
        restored.apply(item)
    combined = BurstGroup('merged', [a2, b2])
    PhotoRanker().rank_group(combined, keep_count=3, dynamic_keep=True)
    # Explicit manual picks both survive merging into the same group; latest is best_item.
    assert combined.selected_items == [a2, b2]
    assert combined.best_item is b2
    # Splitting preserves each explicit choice independently.
    split = BurstGroup('split', [a2])
    PhotoRanker().rank_group(split)
    assert split.selected_items == [a2]


def test_clear_group_is_durable_without_labeling_every_image_bad(tmp_path):
    items = [photo(tmp_path, name) for name in ('a.jpg', 'b.jpg')]
    store = PhotoFeedbackStore(tmp_path/'profile.json')
    store.clear_group(items)
    restored = PhotoFeedbackStore(store.path)
    for item in items:
        restored.apply(item)
        assert not item.user_rejected
    group = BurstGroup('again', items)
    PhotoRanker().rank_group(group)
    assert group.selected_items == []
    store.record_choice(items[1], True)
    PhotoRanker().rank_group(group)
    assert group.selected_items == [items[1]]


def test_explicit_rejection_is_saved_without_changing_technical_quality(tmp_path):
    item = photo(tmp_path, 'good-focus-bad-pose.jpg')
    store = PhotoFeedbackStore(tmp_path/'profile.json')
    store.record_rejection(item)
    restored = photo(tmp_path, 'good-focus-bad-pose.jpg')
    PhotoFeedbackStore(store.path).apply(restored)
    group = BurstGroup('one', [restored])
    PhotoRanker().rank_group(group)
    assert restored.user_rejected and restored.quality_state == 'pass'
    assert not group.selected_items
    store.record_choice(restored, True)
    assert not restored.user_rejected and restored.user_accepted


def test_uncertain_and_rejected_photos_do_not_get_automatic_slots(tmp_path):
    uncertain = photo(tmp_path, 'soft.jpg', 'review')
    rejected = photo(tmp_path, 'pose.jpg')
    rejected.user_rejected = True
    group = BurstGroup('none', [uncertain, rejected])
    ranker = PhotoRanker()
    ranker.rank_group(group)
    assert not group.selected_items
    uncertain.manual_choice = True
    uncertain.is_vetoed = True
    ranker.rank_group(group)
    assert group.selected_items == [uncertain]
    assert uncertain.is_vetoed and uncertain.quality_state == 'review'


def test_relative_preference_only_applies_to_compared_content(tmp_path):
    a, b = photo(tmp_path, 'winner.jpg'), photo(tmp_path, 'loser.jpg')
    a.primary_face.sharpness = 70
    a.preferred_over = [content_id(b)]
    content_id(a)
    group = BurstGroup('pair', [a, b])
    PhotoRanker().rank_group(group)
    assert group.selected_items == [a]
    assert not a.user_accepted


@pytest.mark.parametrize('corrupt', [False, True])
def test_missing_or_corrupt_models_require_review(tmp_path, corrupt):
    if corrupt:
        (tmp_path/'face_landmarker.task').write_bytes(b'corrupt model')
    item = photo(tmp_path, 'a.jpg')
    engine = PortraitQuality(model_dir=tmp_path, cache_dir=tmp_path/'cache')
    result = engine.check(item, np.zeros((16, 16, 3), np.uint8), FaceMetric(bbox=[0, 0, 10, 10]))
    assert result['state'] == 'review' and not result['verified']
    assert result['evidence']['model_status'] == 'unavailable'
    assert not list((tmp_path/'cache').glob('*'))


def test_profile_eye_and_occlusion_are_separate_checks():
    assert visible_eyes({'left': {'width': 18}, 'right': {'width': 40}}, 60) == ['right']
    eyes = {'right': {'closed_median': .01, 'ear': .30, 'closed_std': .01, 'closed_range': .02}}
    semantic = {'eyes': {'right': {'hair_ratio': .9, 'hair_probability': .8, 'eye_probability': .01, 'glasses_ratio': 0}}}
    assert any('头发' in r for r in evidence_reasons(eyes, ['right'], semantic))
    # Open inferred eyelids cannot certify an eye hidden behind hair.
    points = np.array([[500, 500], [540, 550]], dtype=np.float32)
    assert subject_error(points, [10, 10, 60, 70]) > .35


def test_cache_reuses_evidence_but_invalidates_content_config_and_confidence(tmp_path, monkeypatch):
    engine = PortraitQuality(model_dir=tmp_path, cache_dir=tmp_path/'cache')
    engine.error = None
    monkeypatch.setattr(engine, '_initialize', lambda: None)
    calls = []
    def evaluate(*args):
        calls.append(True)
        return {'state': 'pass', 'verified': True, 'reasons': ['checked'], 'evidence': {}}
    monkeypatch.setattr(engine, '_evaluate', evaluate)
    item = photo(tmp_path, 'a.jpg')
    face = FaceMetric(bbox=[0, 0, 10, 10], confidence=.9)
    image = np.zeros((16, 16, 3), np.uint8)
    engine.check(item, image, face)
    engine.check(item, image, face)
    assert len(calls) == 1 and engine.stats['cache_hits'] == 1
    cached = next((tmp_path/'cache').glob('*.json'))
    cached.write_text(json.dumps({'version': engine.version, 'state': 'pass'}), encoding='utf-8')
    engine.check(item, image, face)
    assert len(calls) == 2
    item.jpg_path.write_bytes(b'changed photograph')
    engine.check(item, image, face)
    face.confidence = .7
    engine.check(item, image, face)
    engine.version = 'new-config'
    engine.check(item, image, face)
    assert len(calls) == 5


@pytest.mark.parametrize('secondary_verified', [False, True])
def test_only_verified_comparable_subjects_affect_group_quality(tmp_path, monkeypatch, secondary_verified):
    main = FaceMetric(bbox=[100, 100, 400, 450], confidence=.99)
    secondary = FaceMetric(bbox=[600, 100, 900, 450], confidence=.65)
    background = FaceMetric(bbox=[700, 600, 750, 670], confidence=.8)
    calls = []
    class Engine:
        def check(self, item, image, face):
            calls.append(face)
            return {'state': 'pass' if face is main else 'review', 'verified': face is main or secondary_verified,
                    'reasons': ['局部检查'], 'evidence': {}}
        def close(self):
            pass
    analyzer = FaceAnalyzer(quality_engine=Engine())
    monkeypatch.setattr('core.face_analyzer.ImageIO.read_cv2', lambda p: np.zeros((1000, 1000, 3), np.uint8))
    monkeypatch.setattr(analyzer, '_detect_faces', lambda *a: [main, secondary, background])
    monkeypatch.setattr(analyzer, '_check_is_back_view', lambda *a: False)
    monkeypatch.setattr(analyzer, '_evaluate_face_details', lambda *a: None)
    monkeypatch.setattr(analyzer, '_cache_image_buffers', lambda *a: None)
    item = photo(tmp_path, 'a.jpg')
    analyzer.analyze_image(item)
    assert calls == [main, secondary]
    assert item.is_group_photo is secondary_verified
    assert item.quality_state == ('review' if secondary_verified else 'pass')
    assert not item.is_vetoed
    assert background.role == 'background'


def test_feedback_import_does_not_turn_context_or_losers_into_rejects(tmp_path):
    a, b = photo(tmp_path, 'a.jpg'), photo(tmp_path, 'b.jpg')
    ids = [content_id(p)[:20] for p in (a, b)]
    source = tmp_path/'experiment.json'
    source.write_text(json.dumps({'photos': {uid: {'path': str(p.jpg_path), 'name': p.jpg_path.name,
        'user_preferred': p is a} for uid, p in zip(ids, (a, b))},
        'group_aesthetic_cautions': [{'context_ids': ids}]}), encoding='utf-8')
    (tmp_path/'feedback-ledger.json').write_text(json.dumps({'pairwise_preferences': [{'winner': ids[0], 'loser': ids[1]}]}), encoding='utf-8')
    store = PhotoFeedbackStore(tmp_path/'profile.json')
    import_feedback(source, store)
    for item in (a, b):
        store.apply(item)
        assert item.user_review_required and not item.user_rejected and not item.user_accepted
    assert a.preferred_over == [b.content_id]


def test_failed_save_keeps_original_and_current_choice(tmp_path, monkeypatch):
    store = PhotoFeedbackStore(tmp_path/'profile.json')
    store.save()
    original = store.path.read_bytes()
    item = photo(tmp_path, 'a.jpg')
    monkeypatch.setattr('learner.photo_feedback.os.replace', lambda *a: (_ for _ in ()).throw(OSError('locked')))
    with pytest.raises(OSError):
        store.record_choice(item, True)
    assert item.manual_choice is True
    assert store.path.read_bytes() == original
    assert not list(tmp_path.glob('*.tmp'))


@pytest.mark.parametrize('contents', ['{bad JSON', '[]'])
def test_corrupt_profile_is_preserved(tmp_path, contents):
    path = tmp_path/'profile.json'
    path.write_text(contents, encoding='utf-8')
    with pytest.raises(ValueError):
        PhotoFeedbackStore(path)
    assert path.read_text(encoding='utf-8') == contents


def test_equal_exif_timestamps_have_deterministic_group_boundaries(tmp_path):
    from datetime import datetime
    from core.burst_cluster import BurstCluster
    items = [photo(tmp_path, f'{i}.jpg') for i in range(4)]
    for item, yaw in zip(items, (0, 20, 60, 65)):
        item.exif.capture_time = datetime(2026, 4, 5, 16, 25, 30)
        item.dhash = '0x1111'
        item.primary_face.yaw = yaw
        item.primary_face.bbox = [100, 100, 300, 350]
    def boundaries(values):
        return [[it.stem for it in g.items] for g in BurstCluster('conservative').cluster(values)]
    assert boundaries(items) == boundaries([items[2], items[0], items[3], items[1]])
    assert boundaries(items) == [['0', '1'], ['2', '3']]
