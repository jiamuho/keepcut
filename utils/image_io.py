"""
图像 IO 与 EXIF 方向校正统一工具模块 (Image IO & Auto-Orientation Helper)
彻底解决 Windows 下 OpenCV 中文路径无法读取、以及相机竖拍照片横置问题
"""

from pathlib import Path
from typing import Optional, Tuple
import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtGui import QImage, QPixmap, QImageReader
from PySide6.QtCore import Qt


class ImageIO:
    """图像读取与方向纠正统一接口"""

    @staticmethod
    def read_cv2(image_path: str | Path) -> Optional[np.ndarray]:
        """
        安全读取图片为 BGR OpenCV 格式：
        1. 兼容包含中文、空格及特殊字符的 Windows 绝对路径；
        2. 自动检测并校正 EXIF Orientation (避免相机竖拍横置)。
        """
        path = Path(image_path)
        if not path.exists():
            return None

        try:
            # 1. 使用二进制流读取，彻底解决 Windows C 库 fopen 中文路径崩溃
            img_bytes = np.fromfile(str(path), dtype=np.uint8)
            img = cv2.imdecode(img_bytes, cv2.IMREAD_COLOR)
            if img is None:
                return None

            # 2. 读取 EXIF 中的 Orientation 标签并做几何旋转
            orientation = ImageIO._get_orientation(path)
            if orientation == 3:  # 旋转 180 度
                img = cv2.rotate(img, cv2.ROTATE_180)
            elif orientation == 6:  # 顺时针旋转 90 度 (竖拍常见)
                img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
            elif orientation == 8:  # 逆时针旋转 90 度 (顺时针 270 度)
                img = cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)

            return img
        except Exception as e:
            print(f"[ImageIO] 读取图像异常 {path}: {e}")
            return None

    @staticmethod
    def read_qpixmap(
        image_path: str | Path,
        max_size: Optional[Tuple[int, int]] = None
    ) -> QPixmap:
        """
        使用 Qt 官方推荐的 QImageReader 读取并自动处理 EXIF 旋转。
        :param image_path: 图片路径
        :param max_size: (max_w, max_h) 缩放约束，提高渲染大图效率
        """
        path_str = str(Path(image_path).resolve())
        reader = QImageReader(path_str)
        # 核心关键：指示 Qt 自动依据 EXIF 旋转矩阵矫正为直立画面
        reader.setAutoTransform(True)

        if max_size:
            orig_size = reader.size()
            if orig_size.isValid() and (orig_size.width() > max_size[0] or orig_size.height() > max_size[1]):
                reader.setScaledSize(orig_size.scaled(max_size[0], max_size[1], Qt.KeepAspectRatio))

        img = reader.read()
        if img.isNull():
            return QPixmap()
        return QPixmap.fromImage(img)

    @staticmethod
    def _get_orientation(path: Path) -> int:
        """快速提取 EXIF Orientation 方向值"""
        try:
            with Image.open(path) as pil_img:
                exif = pil_img.getexif()
                if exif:
                    # 0x0112 是 EXIF 标准 Orientation 标签
                    return exif.get(0x0112, 1)
        except Exception:
            pass
        return 1
