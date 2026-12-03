"""Release regressions: empty personal state, original-file safety and occlusion."""
import json
from pathlib import Path

import pytest

from core.data_models import ImageItem
from core.dispatcher import PhotoDispatcher
from core.portrait_quality import evidence_reasons
from learner.photo_feedback import PhotoFeedbackStore
from learner.preference_learner import PreferenceLearner, UserPreference


def test_public_profile_does_not_migrate_author_judgments(tmp_path, monkeypatch):
    home, clean = tmp_path / 'home', tmp_path / 'public'
    for name in ('.keepcut', '.glint'):
        old = home / name
        old.mkdir(parents=True)
        (old / 'user_profile.json').write_text(json.dumps({'weights': {'smile': 1.0}}))
        (old / 'photo_feedback.json').write_text(json.dumps({'version': 1, 'photos': {'a'*64: {'user_rejected': True}}}))
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: home))
    monkeypatch.setenv('KEEPCUT_DATA_DIR', str(clean))
    learner, feedback = PreferenceLearner(), PhotoFeedbackStore()
    assert learner.preference == UserPreference()
    assert feedback.records == {}
    assert learner.profile_path.parent == clean
    assert feedback.path.parent == clean
    # The private archives are preserved, not reset or deleted.
    assert json.loads((home / '.keepcut/user_profile.json').read_text())['weights'] == {'smile': 1.0}


def test_copy_export_keeps_original_paths_and_undo_preserves_edits(tmp_path):
    original, raw = tmp_path / 'portrait.jpg', tmp_path / 'portrait.rw2'
    original.write_bytes(b'original JPEG')
    raw.write_bytes(b'original RAW')
    item = ImageItem('portrait', original, raw_path=raw, is_selected=True)
    jpg_count, raw_count, exported = PhotoDispatcher.dispatch([item])
    assert (jpg_count, raw_count) == (1, 1)
    assert item.jpg_path == original and item.raw_path == raw
    assert original.read_bytes() == b'original JPEG'
    original.write_bytes(b'edited original')
    assert PhotoDispatcher.undo(exported) == (1, 1)
    assert original.read_bytes() == b'edited original'
    assert raw.read_bytes() == b'original RAW'
    assert not (exported / original.name).exists()


def test_modified_copy_or_tampered_manifest_is_never_deleted(tmp_path):
    original = tmp_path / 'portrait.jpg'
    original.write_bytes(b'original')
    _, _, exported = PhotoDispatcher.dispatch([ImageItem('portrait', original, is_selected=True)])
    copy = exported / original.name
    copy.write_bytes(b'retouched copy')
    with pytest.raises(ValueError, match='已修改'):
        PhotoDispatcher.undo(exported)
    assert copy.read_bytes() == b'retouched copy'
    manifest = exported / '.keepcut_undo_manifest.json'
    data = json.loads(manifest.read_text(encoding='utf-8'))
    data['entries'][0]['target_jpg'] = str(original)
    manifest.write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(ValueError, match='位置无效'):
        PhotoDispatcher.undo(exported)
    assert original.read_bytes() == b'original'


def test_face_skin_is_not_treated_as_evidence_of_open_eyes():
    eyes = {'right': {'closed_median': .95, 'ear': .15, 'closed_std': .01, 'closed_range': .02}}
    semantic = {'backend': 'selfie_multiclass', 'eyes': {'right': {
        'hair_ratio': 0., 'hair_probability': 0., 'face_probability': .99, 'accessory_ratio': 0.}}}
    assert any('闭合' in reason for reason in evidence_reasons(eyes, ['right'], semantic))
    eyes['right'].update(closed_median=.01, ear=.3)
    semantic['eyes']['right'].update(hair_ratio=.9, hair_probability=.9)
    assert any('头发' in reason for reason in evidence_reasons(eyes, ['right'], semantic))


def test_release_audit_rejects_private_feedback_and_experimental_model(tmp_path):
    from tools.build_release import audit
    for name in ('photo_feedback.json', 'face_parsing_resnet18.onnx'):
        target = tmp_path / name
        target.write_bytes(b'not for public distribution')
        with pytest.raises(ValueError, match='audit failed'):
            audit(tmp_path)
        target.unlink()
    assert audit(tmp_path)
