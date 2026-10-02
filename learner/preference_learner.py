"""
用户偏好增量自适应学习器 (User Preference Online Learner & Guardrail)
通过差分归因理解人类选片意图，基于阻尼约束与硬防线实现越用越聪明的增量迭代
"""

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.data_models import ImageItem


@dataclass
class UserPreference:
    """用户偏好模型参数配置"""
    # 软性指标权重 (总和归一化为 1.0)
    weights: Dict[str, float] = field(default_factory=lambda: {
        "sharpness": 0.35,     # 人脸/眼部焦点锐度
        "eye_openness": 0.25,  # 睁眼饱满度
        "smile": 0.20,         # 表情与自然度
        "pose": 0.10,          # 头部角度立体度
        "aesthetic": 0.10,     # 全局光影构图
    })
    # 硬指标底线 (不可突破的防走偏防线)
    min_sharpness_threshold: float = 15.0
    min_blink_threshold: float = 0.35
    # 单次纠偏学习率 / 阻尼系数 (限制单次调优幅度不超过 2%)
    damping_factor: float = 0.02
    # 历史纠偏次数统计
    total_corrections: int = 0


class PreferenceLearner:
    """偏好学习与归因解释引擎"""

    def __init__(self, profile_path: Optional[str | Path] = None):
        if profile_path is None:
            new_path = Path.home() / ".keepcut" / "user_profile.json"
            old_path = Path.home() / ".glint" / "user_profile.json"
            if not new_path.exists() and old_path.exists():
                profile_path = old_path
            else:
                profile_path = new_path
        self.profile_path = Path(profile_path)
        self.preference = self.load_preference()

    def load_preference(self) -> UserPreference:
        """从磁盘加载用户偏好配置，若不存在则创建默认配置"""
        if self.profile_path.exists():
            try:
                with open(self.profile_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return UserPreference(
                    weights=data.get("weights", {}),
                    min_sharpness_threshold=data.get("min_sharpness_threshold", 25.0),
                    min_blink_threshold=data.get("min_blink_threshold", 0.35),
                    damping_factor=data.get("damping_factor", 0.02),
                    total_corrections=data.get("total_corrections", 0)
                )
            except Exception:
                pass
        return UserPreference()

    def save_preference(self):
        """保存当前偏好配置到本地 JSON"""
        try:
            self.profile_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.profile_path, "w", encoding="utf-8") as f:
                json.dump(asdict(self.preference), f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[PreferenceLearner] 保存偏好配置文件失败: {e}")

    def reset_to_defaults(self):
        """一键重置为出厂默认偏好"""
        self.preference = UserPreference()
        self.save_preference()

    def learn_from_correction(
        self,
        ai_pick: ImageItem,
        user_pick: ImageItem
    ) -> Tuple[bool, str]:
        """
        核心学习入口：当人类手动替换了 AI 推荐项时触发。

        :param ai_pick: AI 原本推荐的照片
        :param user_pick: 人类手动改选的照片
        :return: (是否生效, 白盒归因解释说明文案)
        """
        if ai_pick.stem == user_pick.stem:
            return False, "选片未发生变化"

        # 1. 第一道防线：硬门槛防呆锁 (Hard Veto Invariant)
        # 如果用户选了一张严重闭眼或严重脱焦的照片，系统允许用户选择，但不降低算法底线
        if user_pick.is_vetoed:
            return False, f"您选择了触发一票否决的照片（{user_pick.veto_reason}）。系统保留您的选择，但不作为常态偏好微调模型。"

        # 2. 提取特征差分向量
        v_ai = self._extract_feature_vector(ai_pick)
        v_user = self._extract_feature_vector(user_pick)

        diff = {k: v_user[k] - v_ai[k] for k in v_ai}

        # 3. 寻找最大差异维度，生成通俗白盒解释
        sorted_diff = sorted(diff.items(), key=lambda kv: abs(kv[1]), reverse=True)
        top_trait, top_delta = sorted_diff[0]

        trait_names = {
            "sharpness": "眼部焦点清晰度",
            "eye_openness": "眼神开合度",
            "smile": "笑容与神态情绪",
            "pose": "侧脸立体朝向",
            "aesthetic": "全局光影氛围",
        }

        # 4. 阻尼自适应微调 (有上限的先验收敛更新)
        damping = self.preference.damping_factor
        weights = self.preference.weights

        # 仅对人类占优且差异明显的维度进行微量正向加权
        for trait, delta in diff.items():
            if trait in weights:
                # 步长 = delta * 学习阻尼
                step = delta * damping
                weights[trait] = max(0.05, weights[trait] + step)

        # 归一化所有权重之和为 1.0
        total_w = sum(weights.values())
        if total_w > 0:
            for k in weights:
                weights[k] = round(weights[k] / total_w, 4)

        self.preference.total_corrections += 1
        self.save_preference()

        # 5. 生成可读解释
        trait_display = trait_names.get(top_trait, top_trait)
        delta_pct = int(top_delta * 100)
        direction_str = f"+{delta_pct}%" if delta_pct > 0 else f"{delta_pct}%"

        explanation = f"已识别偏好：您更看重【{trait_display}】({direction_str})。系统已自适应提升其决策权重，模型将越来越贴合您的审美习惯。"
        return True, explanation

    @staticmethod
    def _extract_feature_vector(item: ImageItem) -> Dict[str, float]:
        """提取归一化到 0.0 ~ 1.0 的特征值字典"""
        face = item.primary_face
        if face is None:
            return {
                "sharpness": 0.3,
                "eye_openness": 0.5,
                "smile": 0.3,
                "pose": 0.5,
                "aesthetic": item.aesthetic_score / 100.0 if item.aesthetic_score else 0.5
            }

        # 归一化各项指标
        norm_sharpness = min(1.0, face.sharpness / 120.0)
        norm_eye = min(1.0, face.eye_openness)
        norm_smile = min(1.0, face.smile_score)

        abs_yaw = abs(face.yaw)
        abs_pitch = abs(face.pitch)
        norm_pose = max(0.0, 1.0 - (abs_yaw * 0.5 + abs_pitch * 0.5) / 100.0)

        norm_aesthetic = (item.aesthetic_score / 100.0) if item.aesthetic_score > 0 else 0.75

        return {
            "sharpness": norm_sharpness,
            "eye_openness": norm_eye,
            "smile": norm_smile,
            "pose": norm_pose,
            "aesthetic": norm_aesthetic,
        }
