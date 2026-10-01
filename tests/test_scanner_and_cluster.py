"""
单元测试：文件扫描、RAW配对、EXIF解析与连拍聚类
"""

import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image
import pytest

from core.data_models import ImageItem
from core.file_scanner import FileScanner
from core.burst_cluster import BurstCluster
from core.exif_parser import ExifParser


@pytest.fixture
def sample_photo_dir():
    """创建一个包含测试 JPG 和各类相机 RAW 虚拟文件的临时目录"""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)

        # 模拟松下相机拍摄的一组连拍: DSC01001 ~ DSC01004
        # 配对格式包括: .RW2, .rw2, .NEF, .arw, 以及无 RAW 的纯 JPG
        file_specs = [
            ("DSC01001.JPG", "DSC01001.RW2"),  # 松下大写
            ("DSC01002.jpg", "DSC01002.rw2"),  # 松下小写
            ("DSC01003.JPG", "DSC01003.nef"),  # 尼康
            ("DSC01004.JPEG", None),           # 无 RAW 的纯 JPG
            ("DSC02001.jpg", "DSC02001.ARW"),  # 另一组非连拍单张
        ]

        for jpg_name, raw_name in file_specs:
            # 创建真实有效的小尺寸图片
            img = Image.new("RGB", (64, 64), color=(100, 150, 200))
            img.save(tmp_path / jpg_name, "JPEG")
            
            if raw_name:
                # 创设空的模拟 RAW 文件
                (tmp_path / raw_name).write_bytes(b"MOCK_RAW_HEADER_DATA")

        yield tmp_path


def test_file_scanner_and_raw_pairing(sample_photo_dir):
    """测试 JPG 扫描和多格式 RAW 大小写不敏感配对"""
    items = FileScanner.scan_directory(sample_photo_dir)
    assert len(items) == 5

    item_dict = {it.stem.upper(): it for it in items}

    # 验证配对
    assert item_dict["DSC01001"].raw_path is not None
    assert item_dict["DSC01001"].raw_path.suffix.upper() == ".RW2"

    assert item_dict["DSC01002"].raw_path is not None
    assert item_dict["DSC01002"].raw_path.suffix.lower() == ".rw2"

    assert item_dict["DSC01003"].raw_path is not None
    assert item_dict["DSC01003"].raw_path.suffix.lower() == ".nef"

    assert item_dict["DSC01004"].raw_path is None  # 无 RAW

    assert item_dict["DSC02001"].raw_path is not None
    assert item_dict["DSC02001"].raw_path.suffix.upper() == ".ARW"


def test_exif_fallback_on_mock_images(sample_photo_dir):
    """测试缺少 EXIF 时的优雅容错降级"""
    items = FileScanner.scan_directory(sample_photo_dir)
    for it in items:
        meta = ExifParser.parse(it.jpg_path)
        assert meta.capture_time is not None  # 应回退到系统时间，不报错


def test_exif_parser_with_datetime(tmp_path):
    """测试带有真实 EXIF DateTimeOriginal 标签的解析"""
    test_img = tmp_path / "exif_test.jpg"
    img = Image.new("RGB", (64, 64), color=(200, 100, 100))
    exif = img.getexif()
    # 0x9003 is DateTimeOriginal, 0x0132 is DateTime
    exif[0x9003] = "2026:07:21 16:45:30"
    img.save(test_img, "JPEG", exif=exif)

    meta = ExifParser.parse(test_img)
    assert meta.capture_time == datetime(2026, 7, 21, 16, 45, 30)


def test_burst_cluster(sample_photo_dir):
    """测试连拍分组逻辑"""
    items = FileScanner.scan_directory(sample_photo_dir)
    
    # 手动注入时间戳模拟连拍：
    # 前3张相隔 0.5s (连拍组 1)
    # 第4张与第3张相隔 10s (独立单张 2)
    # 第5张与第4张相隔 20s (独立单张 3)
    base_time = datetime(2026, 10, 1, 14, 0, 0)
    items[0].exif.capture_time = base_time
    items[1].exif.capture_time = base_time + timedelta(seconds=0.5)
    items[2].exif.capture_time = base_time + timedelta(seconds=1.0)
    items[3].exif.capture_time = base_time + timedelta(seconds=15.0)
    items[4].exif.capture_time = base_time + timedelta(seconds=40.0)

    cluster = BurstCluster(time_threshold_seconds=2.0)
    groups = cluster.cluster(items)

    assert len(groups) == 3
    # 第一组应为 3 张连拍
    assert groups[0].count == 3
    assert groups[0].items[0].stem == items[0].stem
    assert groups[0].items[2].stem == items[2].stem
    # 第二组和第三组各自 1 张
    assert groups[1].count == 1
    assert groups[2].count == 1


def test_burst_cluster_chaining_prevention():
    """测试当一组照片持续时间过长时，即使相邻相差很短也自动拆分成新组 (防无限串联)"""
    items = []
    base_time = datetime(2026, 10, 1, 15, 0, 0)

    # 模拟 10 张连续拍摄的照片，每张间隔 0.6 秒 (总时长 6 秒，超过 3.5 秒上限)
    for i in range(10):
        it = ImageItem(stem=f"PANA_{i:04d}", jpg_path=Path(f"PANA_{i:04d}.jpg"))
        it.exif.capture_time = base_time + timedelta(seconds=i * 0.6)
        items.append(it)

    cluster = BurstCluster(
        time_threshold_seconds=1.0,
        max_group_duration_seconds=3.0,
        dhash_distance_threshold=64,  # 放开哈希仅测时间跨度切断
        dhash_anchor_threshold=64
    )
    # mock dHash
    cluster.compute_dhash = lambda path, hash_size=8: 0

    groups = cluster.cluster(items)

    # 10 张照片在 3.0s 上限下应该被拆分成至少 2 组甚至 3 组，而不是串成一整个 10 张的大组
    assert len(groups) >= 2
    for g in groups:
        # 每组时长均不超过 3.0 秒
        span = (g.items[-1].exif.capture_time - g.items[0].exif.capture_time).total_seconds()
        assert span <= 3.0
