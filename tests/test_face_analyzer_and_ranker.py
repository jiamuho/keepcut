"""
单元测试：人脸质检双层漏斗打分与选优排序器
"""

from pathlib import Path
from PIL import Image
import numpy as np
import pytest

from core.data_models import ImageItem, BurstGroup, FaceMetric
from core.ranker import PhotoRanker
from core.face_analyzer import FaceAnalyzer


def test_photo_ranker_veto_and_scoring():
    """测试硬指标一票否决与软性加权积分排序"""
    ranker = PhotoRanker(default_keep_count=1)

    # 1. 优秀人像：高清晰度、眼神明亮、微笑、黄金姿态
    item_perfect = ImageItem(stem="DSC0001", jpg_path=Path("DSC0001.JPG"))
    item_perfect.primary_face = FaceMetric(
        sharpness=120.0,
        eye_openness=0.95,
        is_blinking=False,
        is_defocused=False,
        smile_score=0.85,
        yaw=15.0,
        pitch=5.0
    )

    # 2. 闭眼废片：虽然构图锐度好，但闭眼
    item_blink = ImageItem(stem="DSC0002", jpg_path=Path("DSC0002.JPG"))
    item_blink.is_vetoed = True
    item_blink.veto_reason = "闭眼或半闭眼"
    item_blink.primary_face = FaceMetric(
        sharpness=130.0,
        eye_openness=0.20,
        is_blinking=True,
        is_defocused=False
    )

    # 3. 脱焦废片：睁眼了但焦点脱焦
    item_blurry = ImageItem(stem="DSC0003", jpg_path=Path("DSC0003.JPG"))
    item_blurry.is_vetoed = True
    item_blurry.veto_reason = "眼部焦点脱焦模糊"
    item_blurry.primary_face = FaceMetric(
        sharpness=15.0,
        eye_openness=0.90,
        is_blinking=False,
        is_defocused=True
    )

    # 4. 普通合格片：略微严肃、锐度一般
    item_ok = ImageItem(stem="DSC0004", jpg_path=Path("DSC0004.JPG"))
    item_ok.primary_face = FaceMetric(
        sharpness=60.0,
        eye_openness=0.80,
        is_blinking=False,
        is_defocused=False,
        smile_score=0.20,
        yaw=0.0,
        pitch=0.0
    )

    group = BurstGroup(
        group_id="G_001",
        items=[item_perfect, item_blink, item_blurry, item_ok]
    )

    ranker.rank_group(group, keep_count=1)

    # 验证评分与选优
    assert item_blink.final_score == 0.0
    assert item_blurry.final_score == 0.0
    assert item_perfect.final_score > item_ok.final_score
    assert item_perfect.final_score > 70.0

    # 验证精选标记
    assert group.best_item.stem == "DSC0001"
    assert item_perfect.is_selected is True
    assert item_blink.is_selected is False
    assert item_blurry.is_selected is False
    assert item_ok.is_selected is False


def test_dynamic_keep_count():
    """测试动态分差保留逻辑 (两张都很优秀时同时精选)"""
    ranker = PhotoRanker(dynamic_margin_ratio=0.05)

    item1 = ImageItem(stem="A", jpg_path=Path("A.JPG"))
    item1.primary_face = FaceMetric(sharpness=110.0, eye_openness=0.90, smile_score=0.80)

    item2 = ImageItem(stem="B", jpg_path=Path("B.JPG"))
    # 分数与 item1 极度接近 (分差 < 5%)
    item2.primary_face = FaceMetric(sharpness=108.0, eye_openness=0.90, smile_score=0.79)

    group = BurstGroup(group_id="G_002", items=[item1, item2])
    ranker.rank_group(group, keep_count=1, dynamic_keep=True)

    # 虽指定 keep_count=1，但因分差极小，两张应均被标记为精选
    assert item1.is_selected is True
    assert item2.is_selected is True
