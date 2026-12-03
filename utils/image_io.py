"""
图像 IO 与 EXIF 方向校正统一工具模块 (Image IO & Auto-Orientation Helper)
彻底解决 Windows 下 OpenCV 中文路径无法读取、以及相机竖拍照片横置问题
"""

from pathlib import Path
from typing import Optional, Tuple
from collections import OrderedDict
from threading import RLock
import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtGui import QImage, QPixmap, QImageReader, QTransform
from PySide6.QtCore import Qt


class _ImageCache(OrderedDict):
    """Byte-bounded LRU; previews must not grow with the entire album."""
    def __init__(self, limit):
        super().__init__()
        self.limit = limit
        self.bytes = 0
        self._lock = RLock()

    @staticmethod
    def _size(value):
        return value.nbytes if isinstance(value, np.ndarray) else value.width()*value.height()*4

    def get(self, key, default=None):
        with self._lock:
            if key not in self:
                return default
            self.move_to_end(key)
            return super().get(key)

    def __setitem__(self, key, value):
        with self._lock:
            if key in self:
                self.bytes -= self._size(super().pop(key))
            size = self._size(value)
            if size > self.limit:
                return
            while self and self.bytes+size > self.limit:
                _, old = super().popitem(last=False)
                self.bytes -= self._size(old)
            super().__setitem__(key, value)
            self.bytes += size

    def clear(self):
        with self._lock:
            super().clear()
            self.bytes = 0


class ImageIO:
    """图像读取与方向纠正统一接口，集成高性能内存 Pixmap 缓存池"""

    _FACE_PIXMAP_CACHE = _ImageCache(16*1024**2)
    _FULL_PIXMAP_CACHE = _ImageCache(64*1024**2)
    _FACE_BUFFER_CACHE = _ImageCache(16*1024**2)
    _PREVIEW_BUFFER_CACHE = _ImageCache(64*1024**2)

    @classmethod
    def get_face_pixmap(cls, stem: str) -> Optional[QPixmap]:
        return cls._FACE_PIXMAP_CACHE.get(stem)

    @classmethod
    def set_face_pixmap(cls, stem: str, pix: QPixmap):
        cls._FACE_PIXMAP_CACHE[stem] = pix

    @classmethod
    def get_full_pixmap(cls, stem: str) -> Optional[QPixmap]:
        return cls._FULL_PIXMAP_CACHE.get(stem)

    @classmethod
    def set_full_pixmap(cls, stem: str, pix: QPixmap):
        cls._FULL_PIXMAP_CACHE[stem] = pix

    @classmethod
    def get_face_crop_buffer(cls, stem: str) -> Optional[np.ndarray]:
        return cls._FACE_BUFFER_CACHE.get(stem)

    @classmethod
    def set_face_crop_buffer(cls, stem: str, arr: np.ndarray):
        cls._FACE_BUFFER_CACHE[stem] = arr

    @classmethod
    def get_preview_buffer(cls, stem: str) -> Optional[np.ndarray]:
        return cls._PREVIEW_BUFFER_CACHE.get(stem)

    @classmethod
    def set_preview_buffer(cls, stem: str, arr: np.ndarray):
        cls._PREVIEW_BUFFER_CACHE[stem] = arr

    @classmethod
    def get_image_orientation(cls, item) -> str:
        """
        判断照片展示方向：'portrait' (竖构图) 或 'landscape' (横构图)
        结合内存缩略图缓存、旋转角与 EXIF 综合判定
        """
        # 1. 优先从内存缩略图获取宽高比
        buf = cls.get_preview_buffer(item.stem)
        if buf is not None:
            bh, bw = buf.shape[:2]
            return "portrait" if bh > bw else "landscape"

        pix = cls.get_full_pixmap(item.stem)
        if pix is not None and not pix.isNull():
            return "portrait" if pix.height() > pix.width() else "landscape"

        # 2. 检查人脸直立旋转校正角度 (90° 或 270° 代表被纠正为竖构图)
        if getattr(item, "rotation_angle", 0) in (90, 270):
            return "portrait"

        # 3. 兜底使用 QImageReader 轻量读取原始宽高 (含 EXIF auto transform)
        try:
            reader = QImageReader(str(item.jpg_path))
            reader.setAutoTransform(True)
            sz = reader.size()
            if sz.isValid():
                return "portrait" if sz.height() > sz.width() else "landscape"
        except Exception:
            pass

        return "landscape"

    @classmethod
    def clear_cache(cls):
        """清空内存图片缓存"""
        cls._FACE_PIXMAP_CACHE.clear()
        cls._FULL_PIXMAP_CACHE.clear()
        cls._FACE_BUFFER_CACHE.clear()
        cls._PREVIEW_BUFFER_CACHE.clear()

    @staticmethod
    def read_cv2(image_path: str | Path) -> Optional[np.ndarray]:
        """
        安全读取图片为 BGR OpenCV 格式：
        1. 支持纯 RAW 文件透明提取内嵌高清 JPEG 预览；
        2. 兼容包含中文、空格及网络 SMB 路径 (\\\\192.168.1.188\\...)；
        3. 基于 PIL ImageOps.exif_transpose 自动执行原生硬件级 EXIF 旋转；
        4. 安全兜底采用二进制流从内存解码。
        """
        from utils.raw_preview import is_raw_file, get_or_extract_raw_preview, extract_embedded_jpeg_bytes
        target = Path(image_path)
        if is_raw_file(target):
            preview = get_or_extract_raw_preview(target)
            if preview is not None:
                target = preview
            else:
                # 磁盘缓存不可写时，直接从内存解码内嵌 JPEG 预览
                jpeg_bytes = extract_embedded_jpeg_bytes(target)
                if not jpeg_bytes:
                    return None
                arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
                return cv2.imdecode(arr, cv2.IMREAD_COLOR)
        path_str = str(target)
        try:
            # 优先使用 Pillow 的 ImageOps.exif_transpose 完美处理包括松下 Lumix 在内的所有厂商 EXIF 竖拍标记
            with Image.open(path_str) as pil_img:
                transposed = ImageOps.exif_transpose(pil_img)
                rgb_arr = np.array(transposed)
                if len(rgb_arr.shape) == 2:  # 灰度图转 BGR
                    return cv2.cvtColor(rgb_arr, cv2.COLOR_GRAY2BGR)
                elif rgb_arr.shape[2] == 4:  # RGBA 转 BGR
                    return cv2.cvtColor(rgb_arr, cv2.COLOR_RGBA2BGR)
                else:
                    return cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)
        except Exception:
            pass

        # 兜底降级方案：二进制流解码
        try:
            img_bytes = np.fromfile(path_str, dtype=np.uint8)
            img = cv2.imdecode(img_bytes, cv2.IMREAD_COLOR)
            return img
        except Exception as e:
            print(f"[ImageIO] 读取图像异常 {path_str}: {e}")
            return None

    @staticmethod
    def read_qpixmap(
        image_path: str | Path,
        rotation_angle: int = 0,
        max_size: Optional[Tuple[int, int]] = None
    ) -> QPixmap:
        """
        使用 Qt 官方推荐的 QImageReader 读取并自动处理 EXIF 旋转。
        支持叠加传入人脸自适应纠正的 rotation_angle (0, 90, 180, 270)。
        """
        from utils.raw_preview import is_raw_file, get_or_extract_raw_preview, extract_embedded_jpeg_bytes
        target = Path(image_path)
        if is_raw_file(target):
            preview = get_or_extract_raw_preview(target)
            if preview is not None:
                target = preview
            else:
                jpeg_bytes = extract_embedded_jpeg_bytes(target)
                if not jpeg_bytes:
                    return QPixmap()
                pix = QPixmap()
                pix.loadFromData(jpeg_bytes, "JPEG")
                if rotation_angle != 0 and not pix.isNull():
                    pix = pix.transformed(QTransform().rotate(rotation_angle), Qt.SmoothTransformation)
                return pix
        path_str = str(target)
        reader = QImageReader(path_str)
        reader.setAutoTransform(True)

        if max_size:
            orig_size = reader.size()
            if orig_size.isValid() and (orig_size.width() > max_size[0] or orig_size.height() > max_size[1]):
                reader.setScaledSize(orig_size.scaled(max_size[0], max_size[1], Qt.KeepAspectRatio))

        img = reader.read()
        if img.isNull():
            # 兜底通过 read_cv2 转换
            cv_img = ImageIO.read_cv2(image_path)
            if cv_img is None:
                return QPixmap()
            ch, cw = cv_img.shape[:2]
            rgb = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
            qimg = QImage(rgb.data, cw, ch, 3 * cw, QImage.Format_RGB888)
            pix = QPixmap.fromImage(qimg)
        else:
            pix = QPixmap.fromImage(img)

        # 如果人脸自适应识别出额外的旋转补偿角度，执行 QTransform 几何旋转
        if rotation_angle != 0 and not pix.isNull():
            t = QTransform().rotate(rotation_angle)
            pix = pix.transformed(t, Qt.SmoothTransformation)

        return pix
