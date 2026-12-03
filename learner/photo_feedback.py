"""Content-addressed human decisions, independent of technical scores and weights."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

from core.data_models import ImageItem
from utils.app_paths import data_dir


def content_id(item: ImageItem) -> str:
    stat = item.jpg_path.stat()
    signature = (stat.st_size, stat.st_mtime_ns)
    if not item.content_id or getattr(item, '_content_stat', None) != signature:
        h = hashlib.sha256()
        with item.jpg_path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
        item.content_id = h.hexdigest()
        item._content_stat = signature
    return item.content_id


class PhotoFeedbackStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else data_dir() / 'photo_feedback.json'
        self.records = {}
        self.load()

    def load(self):
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('photos'), dict):
                raise ValueError('照片评价文件格式不支持；原文件已保留')
            for uid, record in data['photos'].items():
                if len(uid) != 64 or any(c not in '0123456789abcdef' for c in uid) or not isinstance(record, dict):
                    raise ValueError('照片评价记录损坏；原文件已保留')
                if not isinstance(record.get('manual_choice_order', 0), int):
                    raise ValueError('人工选择时间格式错误；原文件已保留')
            self.records = data['photos']

    def save(self):
        if self.path is None:
            raise OSError('评价文件暂不可写，原文件已保留')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent,
                                             prefix=self.path.name, suffix='.tmp', delete=False) as f:
                temporary = Path(f.name)
                json.dump({'version': 1, 'photos': self.records}, f, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()

    def apply(self, item):
        record = self.records.get(content_id(item), {})
        for key in ('user_preferred', 'user_accepted', 'user_rejected', 'user_review_required'):
            setattr(item, key, record.get(key) is True)
        item.manual_choice = record.get('manual_choice') if isinstance(record.get('manual_choice'), bool) else None
        item.manual_choice_order = int(record.get('manual_choice_order', 0))
        item.preferred_over = list(record.get('preferred_over', []))
        item.is_manually_modified = item.manual_choice is not None
        interactive_rejection = record.get('rejection_origin') == 'interactive' or any(
            e.get('kind') == 'explicit_rejection' for e in record.get('history', []))
        item.user_excluded = item.user_rejected and interactive_rejection
        item.has_imported_feedback = bool(record.get('source'))
        item.feedback_origin = ('interactive' if record.get('decision_origin') == 'interactive' or item.manual_choice is not None
                                else 'history' if item.has_imported_feedback else 'none')

    def record_choice(self, item, selected):
        uid = content_id(item)
        record = self.records.setdefault(uid, {})
        # Windows wall clocks may return identical values for successive clicks.
        order = max(time.time_ns(), max((v.get('manual_choice_order', 0) for v in self.records.values()), default=0)+1)
        record.update(manual_choice=bool(selected), manual_choice_order=order)
        record['decision_origin'] = 'interactive'
        if selected:
            record.update(user_rejected=False, user_accepted=True, user_preferred=True)
        record.setdefault('history', []).append({'kind': 'manual_choice', 'selected': bool(selected),
                                                'at_ns': record['manual_choice_order']})
        self.apply(item)
        self.save()

    def clear_group(self, items):
        for item in items:
            record = self.records.setdefault(content_id(item), {})
            record.update(manual_choice=False, manual_choice_order=time.time_ns(), user_review_required=True)
            record['decision_origin'] = 'interactive'
        for item in items:
            self.apply(item)
        self.save()

    def record_rejection(self, item, rejected=True):
        record = self.records.setdefault(content_id(item), {})
        record['user_rejected'] = bool(rejected)
        record['rejection_origin'] = 'interactive'
        record['decision_origin'] = 'interactive'
        record['manual_choice'] = False if rejected else None
        if rejected:
            record.update(user_accepted=False, user_preferred=False)
        record.setdefault('history', []).append({'kind': 'explicit_rejection', 'rejected': bool(rejected), 'at_ns': time.time_ns()})
        self.apply(item)
        self.save()
