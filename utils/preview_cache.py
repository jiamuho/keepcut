"""Disk-backed display previews, separate from technical inference and originals."""
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import tempfile
from threading import RLock

import cv2
import numpy as np
from PIL import Image
from PySide6.QtGui import QImage

from utils.image_io import ImageIO

PREVIEW_VERSION = 1


@dataclass(frozen=True)
class PreviewSpec:
    key: str
    path: Path
    rotation: int
    bbox: tuple

    @classmethod
    def from_item(cls, item):
        path = Path(item.jpg_path)
        try:
            stat = path.stat()
            signature = [stat.st_size, stat.st_mtime_ns]
        except OSError:
            signature = ['missing']
        face = item.primary_face or (item.faces[0] if item.faces else None)
        bbox = tuple(face.bbox) if face and face.bbox else ()
        identity = item.content_id or str(path.resolve())
        key = hashlib.sha256(json.dumps([PREVIEW_VERSION, identity, signature, item.rotation_angle, bbox]).encode()).hexdigest()
        return cls(key, path, item.rotation_angle, bbox)


def build_previews(bgr, bbox):
    """Input is already upright. Preserve native face detail before downsizing."""
    h, w = bgr.shape[:2]
    factor = min(1., 1200/max(h, w))
    small = cv2.resize(bgr, (max(1, int(w*factor)), max(1, int(h*factor))), interpolation=cv2.INTER_AREA) if factor < 1 else bgr
    full = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
    face = None
    if len(bbox) == 4:
        x1, y1, x2, y2 = bbox
        size = max(x2-x1, y2-y1)
        side = size*1.35
        cx, cy = (x1+x2)/2, (y1+y2)/2-size*.05
        crop = bgr[max(0, int(cy-side/2)):min(h, int(cy+side/2)),
                   max(0, int(cx-side/2)):min(w, int(cx+side/2))]
        if crop.size:
            factor = min(1., 720/crop.shape[1], 480/crop.shape[0])
            if factor < 1:
                crop = cv2.resize(crop, (max(1, int(crop.shape[1]*factor)), max(1, int(crop.shape[0]*factor))), interpolation=cv2.INTER_AREA)
            face = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    return full, face


def qimage(rgb):
    if rgb is None:
        return QImage()
    rgb = np.ascontiguousarray(rgb)
    h, w = rgb.shape[:2]
    return QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888).copy()


class PreviewCache:
    def __init__(self, directory=None, disk_limit=512*1024**2):
        from utils.app_paths import data_dir
        self.directory = Path(directory) if directory else data_dir() / 'preview_cache'
        self.disk_limit = disk_limit
        self._writes = 0
        self._lock = RLock()

    def peek(self, spec):
        full = ImageIO.get_preview_buffer(spec.key)
        face = ImageIO.get_face_crop_buffer(spec.key)
        if isinstance(full, QImage) and (not spec.bbox or isinstance(face, QImage)):
            return full, face if face is not None else QImage()
        return None

    def _remember(self, spec, full, face):
        ImageIO.set_preview_buffer(spec.key, full)
        ImageIO.set_face_crop_buffer(spec.key, face)
        return full, face

    def load(self, spec):
        cached = self.peek(spec)
        if cached is not None:
            return cached
        try:
            path = self.directory/(spec.key+'.preview')
            with path.open('rb') as stream:
                header = stream.read(12)
                magic, full_size, face_size = struct.unpack('<4sII', header)
                if magic != b'KCP1' or full_size+face_size > 16*1024**2:
                    return None
                full = QImage.fromData(stream.read(full_size), 'JPEG')
                face_data = stream.read(face_size)
                if len(face_data) != face_size:
                    return None
                face = QImage.fromData(face_data, 'PNG') if face_size else QImage()
                if full.isNull() or (face_size and face.isNull()):
                    return None
            try:
                os.utime(path, None)
            except OSError:
                pass
            return self._remember(spec, full, face)
        except (OSError, ValueError, struct.error):
            return None

    def store(self, spec, full_rgb, face_rgb):
        full, face = qimage(full_rgb), qimage(face_rgb)
        self._remember(spec, full, face)
        temporary = None
        try:
            full_bytes, face_bytes = io.BytesIO(), io.BytesIO()
            Image.fromarray(full_rgb).save(full_bytes, format='JPEG', quality=93)
            if face_rgb is not None:
                Image.fromarray(face_rgb).save(face_bytes, format='PNG')
            a, b = full_bytes.getvalue(), face_bytes.getvalue()
            self.directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.directory, delete=False, suffix='.tmp') as stream:
                temporary = Path(stream.name)
                stream.write(struct.pack('<4sII', b'KCP1', len(a), len(b)))
                stream.write(a)
                stream.write(b)
            os.replace(temporary, self.directory/(spec.key+'.preview'))
            with self._lock:
                self._writes += 1
                if self._writes == 1 or self._writes % 32 == 0:
                    self.trim()
        except OSError:
            # Display still succeeds when disk caching is unavailable.
            pass
        finally:
            if temporary and temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    pass
        return full, face

    def resolve(self, spec):
        cached = self.load(spec)
        if cached is not None:
            return cached
        bgr = ImageIO.read_cv2(spec.path)
        if bgr is None:
            raise OSError('无法读取图片')
        if spec.rotation:
            bgr = np.rot90(bgr, k=-(spec.rotation//90)).copy()
        return self.store(spec, *build_previews(bgr, spec.bbox))

    def trim(self):
        """Only remove this cache's own hashed files inside its resolved directory."""
        root = self.directory.resolve()
        files = []
        for path in root.glob('*.preview'):
            if len(path.stem) == 64 and all(c in '0123456789abcdef' for c in path.stem) and path.parent.resolve() == root:
                try:
                    stat = path.stat()
                    files.append((stat.st_mtime_ns, stat.st_size, path))
                except OSError:
                    pass
        total = sum(size for _, size, _ in files)
        for _, size, path in sorted(files):
            if total <= self.disk_limit:
                break
            try:
                path.unlink()
                total -= size
            except OSError:
                pass


preview_cache = PreviewCache()
