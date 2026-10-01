"""
多维度双层漏斗打分与选优决策器 (Multi-Stage Ranker & Selection Engine)
根据硬指标门槛与软性美感加权，自动评选出连拍组中最优的一到两张
"""

import math
from typing import List, Dict, Optional
from core.data_models import ImageItem, BurstGroup


class PhotoRanker:
    """连拍选优排序器"""

    def __init__(
        self,
        weights: Optional[Dict[str, float]] = None,
        default_keep_count: int = 1,
        dynamic_margin_ratio: float = 0.03,  # 动态分差阈值 3%
    ):
        """
        :param weights: 软性指标权重字典 (总和应接近 1.0)
        :param default_keep_count: 每组默认保留数量 (1 ~ 3)
        :param dynamic_margin_ratio: 动态模式下，与第一名差距小于此比例时一同保留
        """
        self.weights = weights or {
            "sharpness": 0.35,     # 人脸/眼部清晰度
            "eye_openness": 0.25,  # 睁眼饱满度
            "smile": 0.20,         # 表情与自然度
            "pose": 0.10,          # 头部角度立体度
            "aesthetic": 0.10,     # 全局光影构图
        }
        self.default_keep_count = default_keep_count
        self.dynamic_margin_ratio = dynamic_margin_ratio

    def evaluate_item_score(self, item: ImageItem, max_group_sharpness: Optional[float] = None) -> float:
        """
        计算单张照片的综合品质得分 (0.0 ~ 100.0)。
        若触发硬指标否决 (闭眼/脱焦)，最终得分归零。
        采用组内相对最大清晰度归一化 (S / S_max)^2，彻底拉开分差，杜绝微虚反超。
        """
        if item.is_vetoed:
            item.final_score = 0.0
            return 0.0

        face = item.primary_face
        if face is None:
            item.final_score = 30.0
            return 30.0

        # 氛围背影/侧背人像评分模式：免除睁眼与表情惩罚，综合评估主体发丝焦点与构图
        if face.is_back_view or item.is_back_view:
            max_s = max(max_group_sharpness or 120.0, 1.0)
            rel_sharpness = min(1.0, face.sharpness / max_s)
            sharpness_score = float(100.0 * (rel_sharpness ** 2))
            aesthetic_val = item.aesthetic_score if item.aesthetic_score > 0 else 75.0
            total_score = (
                0.50 * sharpness_score +
                0.30 * 85.0 +
                0.20 * aesthetic_val
            )
            item.final_score = round(float(total_score), 1)
            return item.final_score

        # 1. 组内相对清晰度得分 (以当前连拍组最高锐度为锚点 100 分，非线性平方加速衰减)
        max_s = max(max_group_sharpness or 120.0, 1.0)
        rel_sharpness = min(1.0, face.sharpness / max_s)
        sharpness_score = float(100.0 * (rel_sharpness ** 2))

        # 2. 睁眼度得分 (支持月牙笑眼审美保护)
        if face.is_smiling_eye:
            eye_score = min(100.0, max(85.0, face.eye_openness * 100.0 + 20.0))
        else:
            eye_score = min(100.0, face.eye_openness * 100.0)

        # 3. 表情与神态分
        if face.is_smiling_eye:
            smile_score = min(100.0, max(88.0, face.smile_score * 100.0 + 10.0))
        else:
            smile_score = min(100.0, face.smile_score * 100.0)

        # 4. 姿态角得分 (正脸或微侧脸 10~25度 得高分，极端侧脸或俯仰扣分)
        abs_yaw = abs(face.yaw)
        abs_pitch = abs(face.pitch)
        if abs_yaw <= 30 and abs_pitch <= 20:
            pose_score = 100.0 - (abs_yaw * 0.5 + abs_pitch * 0.5)
        else:
            pose_score = max(20.0, 100.0 - (abs_yaw * 1.5 + abs_pitch * 1.5))

        # 5. 全局美学分 (预留接口，默认 75.0，接入 LAION 模型后更新)
        aesthetic_score = item.aesthetic_score if item.aesthetic_score > 0 else 75.0

        # 加权求和 (提高清晰度权重至 40%，确保焦点最锐者统治组内)
        w = self.weights
        total_score = (
            w.get("sharpness", 0.40) * sharpness_score +
            w.get("eye_openness", 0.25) * eye_score +
            w.get("smile", 0.20) * smile_score +
            w.get("pose", 0.10) * pose_score +
            w.get("aesthetic", 0.05) * aesthetic_score
        )

        item.final_score = round(float(total_score), 1)
        return item.final_score

    def rank_group(
        self,
        group: BurstGroup,
        keep_count: Optional[int] = None,
        dynamic_keep: bool = False
    ) -> BurstGroup:
        """
        对连拍组内的照片进行评分、排序并决定精选保留项。
        """
        if not group.items:
            return group

        # 1. 寻找组内未被一票否决的人脸最大清晰度作为组内 100 分基准锚点
        valid_sharpness = [
            it.primary_face.sharpness
            for it in group.items
            if it.primary_face and not it.is_vetoed
        ]
        max_sharpness = max(valid_sharpness) if valid_sharpness else 120.0

        # 2. 计算所有照片得分 (传入组内相对基准)
        for it in group.items:
            self.evaluate_item_score(it, max_group_sharpness=max_sharpness)

        # 2. 按综合得分从高到低排序
        sorted_items = sorted(group.items, key=lambda x: x.final_score, reverse=True)
        group.best_item = sorted_items[0]

        target_count = keep_count if keep_count is not None else self.default_keep_count

        # 3. 标记精选与备选 (被一票否决的废片严禁保送为精选)
        valid_items = [it for it in sorted_items if not it.is_vetoed and it.final_score > 0.0]

        for it in sorted_items:
            it.is_selected = False

        if valid_items:
            group.best_item = valid_items[0]
            for idx, it in enumerate(valid_items):
                if dynamic_keep:
                    # 动态模式：第 2 名与第 1 名分差在 3% 以内，且在保留数量上限内，一同精选
                    score_diff_ratio = (group.best_item.final_score - it.final_score) / max(group.best_item.final_score, 1e-4)
                    it.is_selected = (idx < target_count) or (score_diff_ratio <= self.dynamic_margin_ratio)
                else:
                    it.is_selected = (idx < target_count)
        else:
            # 整组全部为淘汰废片：首项仅作为组代表缩略图，状态保持淘汰，绝不保送精选
            group.best_item = sorted_items[0]

        return group
