"""
图像 IO 与 EXIF 方向校正统一工具模块 (Image IO & Auto-Orientation Helper)
彻底解决 Windows 下 OpenCV 中文路径无法读取、以及相机竖拍照片横置问题
"""

from pathlib import Path
from typing import Optional, Tuple
import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtGui import QImage, QPixmap, QImageReader, QTransform
from PySide6.QtCore import Qt


class ImageIO:
    """图像读取与方向纠正统一接口，集成高性能内存 Pixmap 缓存池"""

    _FACE_PIXMAP_CACHE: dict = {}
    _FULL_PIXMAP_CACHE: dict = {}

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
    def clear_cache(cls):
        """清空内存图片缓存"""
        cls._FACE_PIXMAP_CACHE.clear()
        cls._FULL_PIXMAP_CACHE.clear()

    @staticmethod
    def read_cv2(image_path: str | Path) -> Optional[np.ndarray]:
        """
        安全读取图片为 BGR OpenCV 格式：
        1. 兼容包含中文、空格及网络 SMB 路径 (\\\\192.168.1.188\\...)；
        2. 基于 PIL ImageOps.exif_transpose 自动执行原生硬件级 EXIF 旋转；
        3. 安全兜底采用二进制流从内存解码。
        """
        path_str = str(Path(image_path))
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
        path_str = str(Path(image_path))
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
