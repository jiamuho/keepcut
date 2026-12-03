"""Import reviewed photo decisions by verified content hash, without changing images."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from learner.photo_feedback import PhotoFeedbackStore


def import_feedback(source, store, album=None):
    source = Path(source)
    data = json.loads(source.read_text(encoding='utf-8'))
    absolute = source.with_name('absolute-labels.json')
    accepted = set(json.loads(absolute.read_text(encoding='utf-8')).get('positive_ids', [])) if absolute.exists() else set()
    contexts = {uid for group in data.get('group_aesthetic_cautions', []) for uid in group['context_ids']}
    ledger = source.with_name('feedback-ledger.json')
    pairs = json.loads(ledger.read_text(encoding='utf-8')).get('pairwise_preferences', []) if ledger.exists() else []
    pair_ids = {r[key] for r in pairs for key in ('winner', 'loser')}
    digests = {}
    pending = copy.deepcopy(store.records)
    lookup = {}
    if album:
        for path in Path(album).rglob('*'):
            if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg'):
                lookup.setdefault(path.name.lower(), []).append(path)
    fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()
    imported = 0
    for uid, photo in data['photos'].items():
        flags = {'user_preferred': bool(photo.get('user_preferred')),
                 'user_accepted': bool(photo.get('user_accepted') or uid in accepted),
                 'user_rejected': bool(photo.get('user_rejected')),
                 'user_review_required': uid in contexts or bool(photo.get('user_aesthetic_caution'))}
        if not any(flags.values()) and uid not in pair_ids:
            continue
        paths = [Path(photo['path'])] + lookup.get(photo['name'].lower(), [])
        digest = None
        for path in dict.fromkeys(paths):
            if path.exists():
                value = hashlib.sha256(path.read_bytes()).hexdigest()
                if value.startswith(uid):
                    digest = value
                    break
        if not digest:
            raise ValueError(f"找不到内容匹配的原图：{photo['name']}；尚未写入评价文件")
        digests[uid] = digest
        record = pending.setdefault(digest, {})
        # A newer interactive choice takes precedence over an imported historical judgment.
        if record.get('manual_choice_order'):
            continue
        record.update(flags)
        record['source'] = {'path': str(source.resolve()), 'sha256': fingerprint, 'photo_id': uid}
        record['notes'] = {k: photo[k] for k in ('user_rejection', 'user_preference', 'user_aesthetic_caution', 'user_acceptance') if photo.get(k)}
        imported += 1
    for pair in pairs:
        winner, loser = digests[pair['winner']], digests[pair['loser']]
        record = pending[winner]
        record['preferred_over'] = sorted(set(record.get('preferred_over', [])) | {loser})
        record.setdefault('relative_sources', {})[loser] = pair
    store.records = pending
    store.save()
    return imported


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--album', type=Path)
    parser.add_argument('--profile', type=Path)
    args = parser.parse_args()
    print(f'Imported {import_feedback(args.source, PhotoFeedbackStore(args.profile), args.album)} content-verified decisions')
