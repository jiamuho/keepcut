"""
单元测试：ImageIO 中文路径支持与 EXIF 旋转检测
"""

import tempfile
from pathlib import Path
from PIL import Image
import numpy as np
import pytest

from PySide6.QtWidgets import QApplication
from utils.image_io import ImageIO


def test_preview_cache_is_byte_bounded_and_keeps_recent_images():
    from utils.image_io import _ImageCache
    cache = _ImageCache(600)
    image = np.zeros((10, 10, 3), np.uint8)
    cache['a'] = image
    cache['b'] = image
    assert cache.get('a') is image
    cache['c'] = image
    assert cache.get('b') is None
    assert cache.get('a') is image and cache.get('c') is image
    assert cache.bytes == 600
    cache['huge'] = np.zeros((30, 30, 3), np.uint8)
    assert cache.get('huge') is None and cache.bytes == 600
    cache.clear()
    assert cache.bytes == 0


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_image_io_chinese_path(qapp):
    """测试包含复杂中文、特殊空格路径下的正常读取"""
    with tempfile.TemporaryDirectory() as tmpdir:
        # 创建带有中文和空格的深层目录
        chinese_dir = Path(tmpdir) / "测试 照片 目录_海边写真"
        chinese_dir.mkdir(parents=True)
        img_file = chinese_dir / "照片_001.jpg"

        # 生成 100x100 RGB 图像
        img = Image.new("RGB", (100, 100), color=(200, 120, 50))
        img.save(img_file, "JPEG")

        # 1. 验证 cv2 二进制读取成功
        cv_img = ImageIO.read_cv2(img_file)
        assert cv_img is not None
        assert cv_img.shape == (100, 100, 3)

        # 2. 验证 QPixmap 读取成功
        pix = ImageIO.read_qpixmap(img_file)
        assert not pix.isNull()
        assert pix.width() == 100
        assert pix.height() == 100
