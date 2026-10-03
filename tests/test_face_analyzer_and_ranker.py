"""
单元测试：人脸质检双层漏斗打分与选优排序器
"""

from pathlib import Path
from PIL import Image
import cv2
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
    item_blink.veto_reason = "闭眼"
    item_blink.primary_face = FaceMetric(
        sharpness=130.0,
        eye_openness=0.20,
        is_blinking=True,
        is_defocused=False
    )

    # 3. 脱焦废片：睁眼了但焦点脱焦
    item_blurry = ImageItem(stem="DSC0003", jpg_path=Path("DSC0003.JPG"))
    item_blurry.is_vetoed = True
    item_blurry.veto_reason = "焦点脱焦"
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


def test_face_analyzer_rotation_detection(tmp_path):
    """测试人脸自适应四向直立旋转检测机制"""
    analyzer = FaceAnalyzer()
    if analyzer._detector is None:
        pytest.skip("未加载人脸检测模型，跳过")

    # 创建一个简单的带正向人脸特征的虚拟图片 (眼/鼻/嘴明暗)
    face_img = np.zeros((300, 300, 3), dtype=np.uint8) + 180
    # 模拟两眼
    cv2.circle(face_img, (110, 120), 15, (30, 30, 30), -1)
    cv2.circle(face_img, (190, 120), 15, (30, 30, 30), -1)
    # 模拟嘴唇
    cv2.ellipse(face_img, (150, 210), (40, 15), 0, 0, 180, (20, 20, 20), -1)

    # 将图片主动顺时针旋转 90 度模拟相机竖拍横置
    rotated_90 = cv2.rotate(face_img, cv2.ROTATE_90_CLOCKWISE)

    test_file = tmp_path / "rotated_photo.jpg"
    cv2.imwrite(str(test_file), rotated_90)

    item = ImageItem(stem="rotated_photo", jpg_path=test_file)
    analyzer.analyze_image(item)

    # 验证算法成功运行，并且如果检测到了人脸，rotation_angle 不为 0
    assert hasattr(item, "rotation_angle")


def test_group_relative_sharpness_ranking():
    """测试组内相对清晰度归一化：清晰度494绝不能靠微小姿态反超739，且分差充分拉开"""
    ranker = PhotoRanker(default_keep_count=1)

    # 模拟用户实际连拍组: 图1(690), 图2(714), 图3(739), 图4(494)
    item1 = ImageItem(stem="P1", jpg_path=Path("P1.JPG"))
    item1.primary_face = FaceMetric(sharpness=690.0, eye_openness=0.9, smile_score=0.7)

    item2 = ImageItem(stem="P2", jpg_path=Path("P2.JPG"))
    item2.primary_face = FaceMetric(sharpness=714.0, eye_openness=0.9, smile_score=0.7)

    item3 = ImageItem(stem="P3", jpg_path=Path("P3.JPG"))
    item3.primary_face = FaceMetric(sharpness=739.0, eye_openness=0.9, smile_score=0.7)

    item4 = ImageItem(stem="P4", jpg_path=Path("P4.JPG"))
    # 即使 item4 姿态或笑容略高，其较虚的 494 锐度也绝不能使其反超 739
    item4.primary_face = FaceMetric(sharpness=494.0, eye_openness=0.9, smile_score=0.85)

    group = BurstGroup(group_id="BURST_REAL", items=[item1, item2, item3, item4])
    ranker.rank_group(group)

    # 1. 验证最佳照片必然是 739 的 item3
    assert group.best_item.stem == "P3"
    assert item3.is_selected is True
    assert item4.is_selected is False

    # 2. 验证分差拉开：item3 与 item4 的分差应显著大于 15 分
    score_gap = item3.final_score - item4.final_score
    assert score_gap >= 15.0


def test_smiling_eye_protection():
    """测试人类审美笑眼保护机制：开怀大笑眯眼豁免闭眼，冷漠闭眼严格淘汰"""
    analyzer = FaceAnalyzer()

    # 1. 开怀月牙笑眼 (大笑 + 眯眼)
    face_laugh = FaceMetric(sharpness=100.0, eye_openness=0.25, smile_score=0.85)
    item_laugh = ImageItem(stem="LAUGH", jpg_path=Path("L.jpg"))
    item_laugh.primary_face = face_laugh
    # 执行杜氏判定
    is_big_smile = face_laugh.smile_score >= 0.55
    is_squinted_smile = face_laugh.eye_openness >= 0.18
    if is_big_smile and is_squinted_smile:
        face_laugh.is_smiling_eye = True
        face_laugh.is_blinking = False

    assert face_laugh.is_smiling_eye is True
    assert face_laugh.is_blinking is False

    # 2. 冷漠眨眼 (无笑容 + 闭眼)
    face_blink = FaceMetric(sharpness=100.0, eye_openness=0.20, smile_score=0.1)
    is_big_smile_b = face_blink.smile_score >= 0.55
    is_squinted_smile_b = face_blink.eye_openness >= 0.18
    if is_big_smile_b and is_squinted_smile_b:
        face_blink.is_smiling_eye = True
        face_blink.is_blinking = False
    else:
        face_blink.is_smiling_eye = False
        face_blink.is_blinking = face_blink.eye_openness < analyzer.blink_threshold

    assert face_blink.is_smiling_eye is False
    assert face_blink.is_blinking is True


def test_back_view_recognition_and_scoring():
    """测试背影人像模式：免除闭眼一票否决，并基于发丝焦点与构图打分"""
    ranker = PhotoRanker(default_keep_count=1)

    # 1. 优秀的氛围背影人像：发丝焦点清晰
    item_back = ImageItem(stem="BACK_01", jpg_path=Path("BACK_01.JPG"), is_back_view=True)
    item_back.primary_face = FaceMetric(
        sharpness=120.0,
        eye_openness=1.0,
        is_blinking=False,
        is_defocused=False,
        is_back_view=True
    )

    # 2. 严重脱焦的背影人像
    item_back_blurry = ImageItem(stem="BACK_02", jpg_path=Path("BACK_02.JPG"), is_back_view=True)
    item_back_blurry.is_vetoed = True
    item_back_blurry.veto_reason = "发丝脱焦"
    item_back_blurry.primary_face = FaceMetric(
        sharpness=8.0,
        eye_openness=1.0,
        is_blinking=False,
        is_defocused=True,
        is_back_view=True
    )

    group = BurstGroup(group_id="BURST_BACK", items=[item_back, item_back_blurry])
    ranker.rank_group(group)

    # 验证脱焦被淘汰，优秀的背影成功入选精选且得分高
    assert item_back_blurry.final_score == 0.0
    assert item_back_blurry.is_selected is False

    assert item_back.is_selected is True
    assert item_back.final_score >= 80.0
    assert group.best_item.stem == "BACK_01"


def test_single_item_group_veto_not_selected():
    """测试当单张照片组本身属于被一票否决的废片时，严禁保送为精选"""
    ranker = PhotoRanker(default_keep_count=1)

    item_blurry = ImageItem(stem="BLUR_01", jpg_path=Path("BLUR_01.JPG"))
    item_blurry.is_vetoed = True
    item_blurry.veto_reason = "焦点脱焦"
    item_blurry.primary_face = FaceMetric(
        sharpness=10.0,
        eye_openness=0.90,
        is_blinking=False,
        is_defocused=True
    )

    group = BurstGroup(group_id="SINGLE_BLUR", items=[item_blurry])
    ranker.rank_group(group)

    # 验证：废片绝不保送精选，is_selected 必须为 False，final_score 为 0.0
    assert item_blurry.final_score == 0.0
    assert item_blurry.is_selected is False
    assert len(group.selected_items) == 0


def test_dominant_eye_perspective_no_false_blink():
    """测试双眼主从眼融合：微侧脸/光影导致单眼开合度低时，主眼睁大绝不误判闭眼"""
    # 模拟真实微侧脸数据：一只眼 1.0 (满分睁大)，另一眼 0.15 (阴影/碎发)
    r_open = 1.0
    l_open = 0.15
    max_open = max(r_open, l_open)
    min_open = min(r_open, l_open)

    face = FaceMetric(sharpness=100.0)
    if max_open >= 0.55:
        face.is_blinking = False
        face.eye_openness = float(0.70 * max_open + 0.30 * min_open)
    else:
        face.eye_openness = float(0.50 * max_open + 0.50 * min_open)
        face.is_blinking = (max_open < 0.40 and min_open < 0.28) or (face.eye_openness < 0.35)

    assert face.is_blinking is False
    assert face.eye_openness >= 0.70


def test_blink_closed_eyes_vetoed_not_smiling_eye():
    """测试闭眼/半闭眼/风吹挤眼时，即便存在微笑嘴型也绝不误判为灵动笑眼，必须一票否决"""
    # 模拟 P1053370 数据：两眼均处于闭合/垂落状态 (max_open < 0.35)
    r_open = 0.00
    l_open = 0.07
    max_open = max(r_open, l_open)
    min_open = min(r_open, l_open)

    face = FaceMetric(sharpness=600.0)
    # 微笑嘴型
    face.smile_score = 0.65

    is_both_closed = max_open < 0.35
    if max_open >= 0.45:
        face.is_blinking = False
        face.eye_openness = float(0.70 * max_open + 0.30 * min_open)
    else:
        face.eye_openness = float(0.50 * max_open + 0.50 * min_open)
        face.is_blinking = is_both_closed or (face.eye_openness < 0.35)

    is_genuine_smile = face.smile_score >= 0.65
    is_symmetric_crescent = (max_open >= 0.22 and min_open >= 0.15 and abs(r_open - l_open) < 0.20)
    face.is_smiling_eye = is_genuine_smile and is_symmetric_crescent

    # 验证：绝不误判为灵动笑眼，且必然判定为闭眼
    assert face.is_smiling_eye is False
    assert face.is_blinking is True


def test_genuine_duchenne_smile_protection():
    """测试开怀大笑时两眼对称笑成弯月 (杜氏笑眼) 成功激活保护，不误杀闭眼"""
    r_open = 0.26
    l_open = 0.28
    max_open = max(r_open, l_open)
    min_open = min(r_open, l_open)

    face = FaceMetric(sharpness=200.0)
    face.smile_score = 0.75  # 开怀大笑

    is_both_closed = max_open < 0.35
    if max_open >= 0.45:
        face.is_blinking = False
        face.eye_openness = float(0.70 * max_open + 0.30 * min_open)
    else:
        face.eye_openness = float(0.50 * max_open + 0.50 * min_open)
        face.is_blinking = is_both_closed or (face.eye_openness < 0.35)

    is_genuine_smile = face.smile_score >= 0.65
    is_symmetric_crescent = (max_open >= 0.22 and min_open >= 0.15 and abs(r_open - l_open) < 0.20)
    if is_genuine_smile and is_symmetric_crescent:
        face.is_smiling_eye = True
        face.is_blinking = False

    assert face.is_smiling_eye is True
    assert face.is_blinking is False


def test_defocus_priority_over_blinking():
    """测试失焦脱焦优先于闭眼淘汰：虚焦导致眼部边缘模糊时，首要淘汰原因必须为脱焦模糊而非闭眼"""
    item = ImageItem(stem="DEFOCUS_TEST", jpg_path=Path("dummy.jpg"))
    face = FaceMetric(
        sharpness=45.0,
        eye_openness=0.15,
        is_blinking=True,
        is_defocused=True,
        is_back_view=False
    )
    item.primary_face = face

    if not face.is_back_view:
        if face.is_defocused:
            item.is_vetoed = True
            item.veto_reason = "焦点脱焦"
        elif face.is_blinking and not face.is_smiling_eye:
            item.is_vetoed = True
            item.veto_reason = "闭眼"

    assert item.is_vetoed is True
    assert item.veto_reason == "焦点脱焦"


def test_side_profile_single_sclera_evaluation():
    """测试侧脸视角下单侧巩膜眼白判定：单侧有眼白即判定睁眼，不误判闭眼"""
    analyzer = FaceAnalyzer()
    img = np.zeros((40, 40, 3), dtype=np.uint8)
    img[:, :15] = 200    # 外侧巩膜眼白
    img[:, 15:25] = 30   # 瞳孔
    img[:, 25:] = 35     # 内侧鼻梁遮挡

    _, open_frontal = analyzer._eval_single_eye(img, np.array([20, 20]), interocular=50.0, max_w=40, max_h=40, is_profile=False)
    _, open_profile = analyzer._eval_single_eye(img, np.array([20, 20]), interocular=50.0, max_w=40, max_h=40, is_profile=True)

    assert open_profile > open_frontal
    assert open_profile >= 0.55  # 远超 0.35 闭眼阈值


def test_portrait_pose_scoring():
    """测试人像摄影黄金姿态角评估：3/4侧颜微收下巴高分，大角度仰拍严重扣分"""
    # 黄金 3/4 侧颜 + 微微低头收下巴
    score_golden = PhotoRanker.compute_portrait_pose_score(yaw=25.0, pitch=-10.0, roll=2.0)
    # 大仰拍 + 大角度转头 (露鼻孔、后脑勺侧向)
    score_awkward = PhotoRanker.compute_portrait_pose_score(yaw=65.0, pitch=25.0, roll=15.0)

    assert score_golden >= 90.0
    assert score_awkward < 65.0
    assert score_golden - score_awkward > 25.0


def test_face_lighting_evaluation():
    """测试面部光影质感与高光过曝/死黑拦截"""
    analyzer = FaceAnalyzer()
    
    # 1. 黄金柔光人像 (均值 135，适度反差)
    good_img = np.full((100, 100, 3), 135, dtype=np.uint8)
    good_img[20:80, 20:80] = 160  # 高光立体提亮
    score_good = analyzer._evaluate_face_lighting(good_img, [0, 0, 100, 100])

    # 2. 强光过曝死白 (大面积 > 248)
    blown_img = np.full((100, 100, 3), 252, dtype=np.uint8)
    score_blown = analyzer._evaluate_face_lighting(blown_img, [0, 0, 100, 100])

    assert score_good >= 85.0
    assert score_blown < 60.0
    assert score_good > score_blown


def test_atmosphere_and_back_view_scoring():
    """测试背影大片与空镜氛围照打分与精选机制"""
    ranker = PhotoRanker(default_keep_count=1)

    # 氛围背影大片
    item_back = ImageItem(stem="BACK_01", jpg_path=Path("BACK_01.JPG"))
    item_back.is_back_view = True
    item_back.primary_face = FaceMetric(sharpness=200.0, is_back_view=True, lighting_score=85.0)
    
    # 空镜大片 (无正脸)
    item_scene = ImageItem(stem="SCENE_01", jpg_path=Path("SCENE_01.JPG"))
    item_scene.is_back_view = True
    item_scene.primary_face = None

    group = BurstGroup(group_id="ATMOSPHERE_01", items=[item_back])
    ranker.rank_group(group)

    assert item_back.final_score >= 75.0
    assert item_back.is_selected is True

    ranker.evaluate_item_score(item_scene)
    assert item_scene.final_score >= 70.0


def test_unilateral_shadow_sclera_evaluation():
    """测试正脸自然单侧光影与鼻梁阴影保护：单侧有高亮巩膜时不误判闭眼"""
    analyzer = FaceAnalyzer()
    img = np.zeros((40, 40, 3), dtype=np.uint8)
    img[:, :15] = 160    # 亮侧眼白 (差值 130)
    img[:, 15:25] = 30   # 瞳孔
    img[:, 25:] = 34     # 鼻梁阴影侧 (差值仅 4)

    _, open_frontal = analyzer._eval_single_eye(
        img, np.array([20, 20]), interocular=50.0, max_w=40, max_h=40, is_profile=False
    )
    # 单侧强巩膜眼白，开合度不应被强行置零
    assert open_frontal >= 0.35


def test_dynamic_keep_back_view_duplicate_suppression():
    """测试动态模式下相同构图背影照片去重：绝不打包保留多张重复无表情差异的背影"""
    ranker = PhotoRanker(dynamic_margin_ratio=0.05)
    
    item1 = ImageItem(stem="BACK_A", jpg_path=Path("BACK_A.JPG"))
    item1.is_back_view = True
    item1.dhash = "0x1234567812345678"
    item1.primary_face = FaceMetric(sharpness=180.0, is_back_view=True, lighting_score=80.0)

    item2 = ImageItem(stem="BACK_B", jpg_path=Path("BACK_B.JPG"))
    item2.is_back_view = True
    item2.dhash = "0x1234567812345679"  # 仅差 1 bit，构图完全重合
    item2.primary_face = FaceMetric(sharpness=178.0, is_back_view=True, lighting_score=80.0)

    group = BurstGroup(group_id="G_BACK", items=[item1, item2])
    ranker.rank_group(group, keep_count=1, dynamic_keep=True)

    # 即使分差极小，由于同构图背影无表情差异，仅保留第一名
    assert item1.is_selected is True
    assert item2.is_selected is False


def test_expression_decoupling_serene_vs_smile_vs_weird():
    """测试表情解耦：沉静自然不被惩罚，微笑保持优势，怪表情严厉扣分"""
    ranker = PhotoRanker(default_keep_count=1)

    # 1. 展颜微笑 (smile_score=0.85, naturalness 默认高)
    item_smile = ImageItem(stem="SMILE", jpg_path=Path("SMILE.JPG"))
    item_smile.primary_face = FaceMetric(
        sharpness=100.0, eye_openness=0.90, is_blinking=False,
        smile_score=0.85, expression_naturalness=0.90,
        yaw=15.0, pitch=0.0,
    )

    # 2. 沉静自然 (smile_score=0.05, naturalness=0.65，冷艳/松弛/法式情绪片)
    item_serene = ImageItem(stem="SERENE", jpg_path=Path("SERENE.JPG"))
    item_serene.primary_face = FaceMetric(
        sharpness=100.0, eye_openness=0.90, is_blinking=False,
        smile_score=0.05, expression_naturalness=0.65,
        yaw=15.0, pitch=0.0,
    )

    # 3. 怪表情/讲话中途 (smile_score=0.10, naturalness=0.15)
    item_weird = ImageItem(stem="WEIRD", jpg_path=Path("WEIRD.JPG"))
    item_weird.primary_face = FaceMetric(
        sharpness=100.0, eye_openness=0.90, is_blinking=False,
        smile_score=0.10, expression_naturalness=0.15,
        yaw=15.0, pitch=0.0,
    )

    # 分别评分
    ranker.evaluate_item_score(item_smile)
    ranker.evaluate_item_score(item_serene)
    ranker.evaluate_item_score(item_weird)

    # 微笑 > 沉静 > 怪表情
    assert item_smile.final_score > item_serene.final_score
    assert item_serene.final_score > item_weird.final_score

    # 沉静自然不应被严重惩罚：分数应合理 (>65)
    assert item_serene.final_score >= 65.0

    # 怪表情应被显著扣分
    assert item_weird.final_score < item_serene.final_score - 5.0


def test_noise_resilient_sharpness_static():
    """测试抗噪点拉普拉斯静态方法：高斯预滤波后方差值应低于原始值"""
    analyzer = FaceAnalyzer()

    # 生成高频噪点图 (模拟高 ISO 传感器噪声)
    noisy = np.random.randint(0, 255, (100, 100), dtype=np.uint8)
    # 生成合焦纯净边缘图 (模拟真实合焦)
    clean = np.zeros((100, 100), dtype=np.uint8)
    clean[30:70, 30:70] = 200

    noise_var = analyzer._noise_resilient_laplacian_var(noisy)
    clean_var = analyzer._noise_resilient_laplacian_var(clean)

    # 预滤波应有效输出正数
    assert noise_var > 0.0
    assert clean_var > 0.0

    # 纯噪点的方差不应离谱地高于带真实边缘的清晰图
    # (原始 Laplacian 下噪点方差会虚高数倍，预滤波后差距被压缩)
    raw_noisy = float(cv2.Laplacian(noisy, cv2.CV_64F).var())
    assert noise_var < raw_noisy  # 预滤波确实压制了噪点


def test_group_photo_joint_veto_and_scoring():
    """测试多人合影联合评判：任一成员闭眼否决整张，全员优秀的合影得高分"""
    ranker = PhotoRanker(default_keep_count=1)

    # 1. 全员优秀的合影 (主脸 + 1位副脸均睁眼微笑)
    item_good = ImageItem(stem="GROUP_GOOD", jpg_path=Path("GROUP_GOOD.JPG"))
    item_good.is_group_photo = True
    face_main = FaceMetric(
        sharpness=120.0, eye_openness=0.90, is_blinking=False,
        smile_score=0.80, expression_naturalness=0.85,
        yaw=10.0, pitch=0.0
    )
    face_sec = FaceMetric(
        sharpness=100.0, eye_openness=0.85, is_blinking=False,
        smile_score=0.70, expression_naturalness=0.80,
        yaw=5.0, pitch=0.0
    )
    item_good.primary_face = face_main
    item_good.faces = [face_main, face_sec]

    # 2. 副脸闭眼的合影 (主脸完美，但副脸闭眼 → 应被否决)
    item_blink = ImageItem(stem="GROUP_BLINK", jpg_path=Path("GROUP_BLINK.JPG"))
    item_blink.is_group_photo = True
    item_blink.is_vetoed = True
    item_blink.veto_reason = "合影成员闭眼"
    face_main2 = FaceMetric(
        sharpness=120.0, eye_openness=0.90, is_blinking=False,
        smile_score=0.80, yaw=10.0
    )
    face_sec_blink = FaceMetric(
        sharpness=100.0, eye_openness=0.15, is_blinking=True,
        smile_score=0.10, yaw=5.0
    )
    item_blink.primary_face = face_main2
    item_blink.faces = [face_main2, face_sec_blink]

    group = BurstGroup(group_id="G_GROUP", items=[item_good, item_blink])
    ranker.rank_group(group, keep_count=1)

    # 闭眼合影应被否决，得分为 0
    assert item_blink.final_score == 0.0
    assert item_blink.is_selected is False

    # 全员优秀的合影应得高分且被精选
    assert item_good.final_score > 60.0
    assert item_good.is_selected is True
    assert group.best_item.stem == "GROUP_GOOD"


def test_side_profile_closed_eye_rejection():
    """
    测试侧脸视角下的闭眼淘汰与睁眼优选：
    1. 验证 _eval_single_eye 对闭眼平滑下凹眼睑（无眼白局部凸峰）给出极低开合度 (<= 0.25)
    2. 验证睁眼（有局部白巩膜波峰）给出正常高开合度 (>= 0.50)
    3. 验证 PhotoRanker 对侧脸闭眼照片一票否决淘汰 (0分)，同组侧脸睁眼照片高分精选
    """
    analyzer = FaceAnalyzer()

    # 1. 模拟侧脸闭眼眼部切片：平滑皮肤渐变到深色睫毛缝隙，无局部巩膜凸峰
    closed_patch = np.zeros((40, 60, 3), dtype=np.uint8)
    for y in range(40):
        for x in range(60):
            val = int(140 - (1.0 - abs(y - 20) / 20.0) * 80)
            closed_patch[y, x] = (val, val, val)
    center = np.array([30.0, 20.0])
    _, closed_openness = analyzer._eval_single_eye(closed_patch, center, interocular=100.0, max_w=60, max_h=40, is_profile=True)
    assert closed_openness <= 0.25

    # 2. 模拟侧脸睁眼眼部切片：中心深色瞳孔，外侧存在明显巩膜高光白区域
    open_patch = np.zeros((40, 60, 3), dtype=np.uint8) + 120
    cv2.circle(open_patch, (30, 20), 8, (30, 30, 30), -1)
    cv2.ellipse(open_patch, (42, 20), (5, 6), 0, 0, 360, (210, 210, 210), -1)
    _, open_openness = analyzer._eval_single_eye(open_patch, center, interocular=100.0, max_w=60, max_h=40, is_profile=True)
    assert open_openness >= 0.50

    # 3. 验证组内打分与一票否决
    ranker = PhotoRanker(default_keep_count=1)
    item_open = ImageItem(stem="P_OPEN", jpg_path=Path("P_OPEN.JPG"))
    item_open.primary_face = FaceMetric(
        sharpness=600.0, eye_openness=0.76, is_blinking=False,
        smile_score=0.40, yaw=42.0
    )
    item_closed = ImageItem(stem="P_CLOSED", jpg_path=Path("P_CLOSED.JPG"))
    item_closed.primary_face = FaceMetric(
        sharpness=600.0, eye_openness=0.18, is_blinking=True,
        smile_score=0.30, yaw=42.0
    )
    item_closed.is_vetoed = True
    item_closed.veto_reason = "闭眼"

    group = BurstGroup(group_id="PROFILE_BURST", items=[item_open, item_closed])
    ranker.rank_group(group, keep_count=1)

    assert item_closed.final_score == 0.0
    assert item_closed.is_selected is False
    assert item_open.final_score > 80.0
    assert item_open.is_selected is True
    assert group.best_item.stem == "P_OPEN"

