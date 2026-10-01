"""
单元测试：用户偏好学习器与防走偏机制
"""

import tempfile
from pathlib import Path
import pytest

from core.data_models import ImageItem, FaceMetric
from learner.preference_learner import PreferenceLearner


def test_preference_learning_adaptation():
    """测试人类偏好表情大于锐度时的阻尼微调与归因输出"""
    with tempfile.TemporaryDirectory() as tmpdir:
        profile_file = Path(tmpdir) / "test_profile.json"
        learner = PreferenceLearner(profile_path=profile_file)

        initial_smile_weight = learner.preference.weights["smile"]

        # AI 推荐的照片：极度锐利，但几乎没有笑容 (严肃)
        ai_pick = ImageItem(stem="AI_01", jpg_path=Path("AI_01.JPG"))
        ai_pick.primary_face = FaceMetric(sharpness=120.0, eye_openness=0.9, smile_score=0.1)

        # 人类改选的照片：微表情生动开心，虽然锐度略逊一筹
        user_pick = ImageItem(stem="USER_01", jpg_path=Path("USER_01.JPG"))
        user_pick.primary_face = FaceMetric(sharpness=90.0, eye_openness=0.9, smile_score=0.95)

        ok, explanation = learner.learn_from_correction(ai_pick, user_pick)

        assert ok is True
        # 验证归因输出提到笑容
        assert "笑容与神态情绪" in explanation

        # 验证笑容权重确实受到正向激励，且微调幅度处于安全阻尼区间
        new_smile_weight = learner.preference.weights["smile"]
        assert new_smile_weight > initial_smile_weight
        assert abs(new_smile_weight - initial_smile_weight) < 0.05  # 阻尼约束单次变动不大

        # 验证所有权重和依然归一化为 1.0 附近
        assert round(sum(learner.preference.weights.values()), 2) == 1.0


def test_veto_guardrail_prevents_model_degradation():
    """测试人类选择闭眼废片时，防走偏安全阀拒绝学习恶化底线"""
    with tempfile.TemporaryDirectory() as tmpdir:
        profile_file = Path(tmpdir) / "test_profile.json"
        learner = PreferenceLearner(profile_path=profile_file)

        ai_pick = ImageItem(stem="GOOD", jpg_path=Path("GOOD.JPG"))
        ai_pick.primary_face = FaceMetric(sharpness=100.0, eye_openness=0.9, is_blinking=False)

        # 人类偶然挑选了闭眼废片
        bad_pick = ImageItem(stem="BAD", jpg_path=Path("BAD.JPG"), is_vetoed=True, veto_reason="闭眼或半闭眼")
        bad_pick.primary_face = FaceMetric(sharpness=100.0, eye_openness=0.1, is_blinking=True)

        ok, explanation = learner.learn_from_correction(ai_pick, bad_pick)

        # 验证系统识别到一票否决并拒绝更新常态偏好
        assert ok is False
        assert "一票否决" in explanation
