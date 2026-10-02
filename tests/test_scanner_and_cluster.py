"""
单元测试：文件扫描、RAW配对、EXIF解析与连拍聚类
"""

import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image
import pytest

from core.data_models import ImageItem, FaceMetric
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


def test_burst_cluster_presets_and_tolerance():
    """测试不同聚合档位 (保守、标准、激进) 对时间差与相似度的判定"""
    base_time = datetime(2026, 10, 1, 15, 0, 0)
    it1 = ImageItem(stem="P1", jpg_path=Path("P1.jpg"))
    it1.exif.capture_time = base_time
    it1.dhash = hex(100)

    it2 = ImageItem(stem="P2", jpg_path=Path("P2.jpg"))
    it2.exif.capture_time = base_time + timedelta(seconds=3.5)  # 间隔 3.5 秒
    it2.dhash = hex(104)  # 汉明距离很小

    # 保守模式阈值为 2.5s，3.5s 应拆分为 2 组
    cluster_cons = BurstCluster(mode="conservative")
    groups_cons = cluster_cons.cluster([it1, it2])
    assert len(groups_cons) == 2

    # 标准模式阈值为 5.0s，3.5s 应平滑合并为 1 组
    cluster_std = BurstCluster(mode="standard")
    groups_std = cluster_std.cluster([it1, it2])
    assert len(groups_std) == 1
    assert groups_std[0].count == 2


def test_burst_cluster_hard_invariants():
    """测试三层审美硬门禁：视角锁、景别锁、动作姿态锁"""
    base_time = datetime(2026, 10, 1, 15, 0, 0)

    # 1. 视角锁测试：正面 vs 背影绝对互斥
    it_front = ImageItem(stem="front", jpg_path=Path("front.jpg"))
    it_front.exif.capture_time = base_time
    it_front.dhash = hex(0)
    it_front.primary_face = FaceMetric(bbox=[100, 100, 200, 200], confidence=0.9, yaw=0.0)
    it_front.is_back_view = False

    it_back = ImageItem(stem="back", jpg_path=Path("back.jpg"))
    it_back.exif.capture_time = base_time + timedelta(seconds=0.5)
    it_back.dhash = hex(0)
    it_back.is_back_view = True

    # 标准模式下保持类别隔离
    cluster_std = BurstCluster(mode="standard")
    groups_std = cluster_std.cluster([it_front, it_back])
    assert len(groups_std) == 2, "标准模式下正面人像与背影不可合并"

    # 激进模式下同机位超高构图重合深度折叠
    cluster_agg = BurstCluster(mode="aggressive")
    groups_agg = cluster_agg.cluster([it_front, it_back])
    assert len(groups_agg) == 1, "激进模式下同机位超高构图重合深度折叠合并为一组"

    cluster = cluster_std

    # 2. 景别锁测试：大头特写 vs 全身远景绝对互斥
    it_closeup = ImageItem(stem="closeup", jpg_path=Path("closeup.jpg"))
    it_closeup.exif.capture_time = base_time
    it_closeup.dhash = hex(0)
    it_closeup.primary_face = FaceMetric(bbox=[100, 100, 600, 600], yaw=0.0)  # 人脸很大 (500x500 = 250000)

    it_wide = ImageItem(stem="wide", jpg_path=Path("wide.jpg"))
    it_wide.exif.capture_time = base_time + timedelta(seconds=0.5)
    it_wide.dhash = hex(0)
    it_wide.primary_face = FaceMetric(bbox=[100, 100, 150, 150], yaw=0.0)  # 人脸很小 (50x50 = 2500, 面积相差 100 倍)

    groups_scale = cluster.cluster([it_closeup, it_wide])
    assert len(groups_scale) == 2, "特写与全身照不可合并"

    # 3. 动作姿态锁测试：模特大幅度转头换动作绝对互斥
    it_pose1 = ImageItem(stem="pose1", jpg_path=Path("pose1.jpg"))
    it_pose1.exif.capture_time = base_time
    it_pose1.dhash = hex(0)
    it_pose1.primary_face = FaceMetric(bbox=[100, 100, 200, 200], yaw=-45.0)  # 侧脸回眸

    it_pose2 = ImageItem(stem="pose2", jpg_path=Path("pose2.jpg"))
    it_pose2.exif.capture_time = base_time + timedelta(seconds=0.5)
    it_pose2.dhash = hex(0)
    it_pose2.primary_face = FaceMetric(bbox=[100, 100, 200, 200], yaw=+45.0)  # 反向侧脸 (Yaw 差 90 度)

    groups_pose = cluster.cluster([it_pose1, it_pose2])
    assert len(groups_pose) == 2, "大幅度转头换动作不可合并"


def test_side_profile_gimbal_flip_cluster_merge():
    """测试同侧侧脸拍摄时，即使 solvePnP 产生欧拉角俯仰跳跃 (Gimbal Flip) 也智能合并为 1 组"""
    base_time = datetime(2026, 10, 1, 16, 30, 50)
    it1 = ImageItem(stem="P1053275", jpg_path=Path("P1053275.jpg"))
    it1.exif.capture_time = base_time
    it1.dhash = hex(10)
    it1.primary_face = FaceMetric(bbox=[2000, 2000, 2500, 2700], yaw=-63.0, pitch=4.0)

    it2 = ImageItem(stem="P1053276", jpg_path=Path("P1053276.jpg"))
    it2.exif.capture_time = base_time
    it2.dhash = hex(11)  # 汉明距离 1
    it2.primary_face = FaceMetric(bbox=[2000, 2000, 2500, 2700], yaw=-82.0, pitch=-65.0)  # PnP 奇点导致 Pitch 跳变 69 度

    cluster = BurstCluster(mode="standard")
    groups = cluster.cluster([it1, it2])
    assert len(groups) == 1, "同侧侧脸同一秒连拍必须合并为 1 组"
    assert groups[0].count == 2


def test_passerby_scale_guard_cluster_merge():
    """测试当照片中误选中远景路人小人脸时，景别硬门禁识别出坐标跨度与面积特征，不误割裂连拍"""
    base_time = datetime(2026, 10, 1, 16, 35, 0)
    # 第一张检测到前景模特
    it1 = ImageItem(stem="M_01", jpg_path=Path("M_01.jpg"))
    it1.exif.capture_time = base_time
    it1.dhash = hex(10)
    it1.primary_face = FaceMetric(bbox=[2500, 3700, 2700, 3950])  # 主体人脸，面积约 50000

    # 第二张主体微侧漏检，仅检出画面极左侧远景路人
    it2 = ImageItem(stem="M_02", jpg_path=Path("M_02.jpg"))
    it2.exif.capture_time = base_time + timedelta(seconds=0.8)
    it2.dhash = hex(12)  # 背景几乎一致
    it2.primary_face = FaceMetric(bbox=[1200, 4000, 1260, 4080])  # 远景路人，面积仅 4800，横坐标偏离 1300px

    cluster = BurstCluster(mode="standard")
    groups = cluster.cluster([it1, it2])
    assert len(groups) == 1, "远景路人噪点不应割裂连续连拍"
    assert groups[0].count == 2


def test_scene_continuation_and_scale_transition():
    """测试构图景别骤变分割与同景别停顿接续 (Scene Stitching)"""
    base_time = datetime(2026, 10, 1, 16, 24, 30)

    # 1. 远景全身照
    it_wide = ImageItem(stem="WIDE", jpg_path=Path("WIDE.jpg"))
    it_wide.exif.capture_time = base_time
    it_wide.dhash = hex(10)
    it_wide.primary_face = FaceMetric(bbox=[1000, 1000, 1280, 1370])  # 面积约 103600

    # 2. 4秒后，摄影师突进推进到中近景特写，人脸面积翻倍 (214000)
    it_close1 = ImageItem(stem="CLOSE_1", jpg_path=Path("CLOSE_1.jpg"))
    it_close1.exif.capture_time = base_time + timedelta(seconds=4.0)
    it_close1.dhash = hex(40)  # 构图有变动 (距离 21)
    it_close1.primary_face = FaceMetric(bbox=[1000, 1000, 1400, 1530])  # 面积约 212000，scale_ratio > 2.0

    # 3. 40秒后，同一机位同一中近景特写连拍接续
    it_close2 = ImageItem(stem="CLOSE_2", jpg_path=Path("CLOSE_2.jpg"))
    it_close2.exif.capture_time = base_time + timedelta(seconds=44.0)
    it_close2.dhash = hex(42)  # 与 CLOSE_1 构图基本一致 (距离 1)
    it_close2.primary_face = FaceMetric(bbox=[1000, 1000, 1380, 1500])  # 面积相似

    cluster = BurstCluster(mode="standard")
    groups = cluster.cluster([it_wide, it_close1, it_close2])

    assert len(groups) == 2, "远景全身与中近景特写应分割，特写停顿接续应合并"
    assert [it.stem for it in groups[0].items] == ["WIDE"]
    assert [it.stem for it in groups[1].items] == ["CLOSE_1", "CLOSE_2"]



