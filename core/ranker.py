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

    def evaluate_item_score(self, item: ImageItem) -> float:
        """
        计算单张照片的综合品质得分 (0.0 ~ 100.0)。
        若触发硬指标否决 (闭眼/脱焦)，最终得分归零。
        """
        if item.is_vetoed:
            item.final_score = 0.0
            return 0.0

        face = item.primary_face
        if face is None:
            # 无人脸兜底基础分 (按文件大小和全图锐度给一个中等分)
            item.final_score = 30.0
            return 30.0

        # 1. 清晰度得分 (映射到 0~100)
        # 通常眼部拉普拉斯方差 50 为基准，150 以上为极锐利
        sharpness_score = min(100.0, (face.sharpness / 120.0) * 100.0)

        # 2. 睁眼度得分 (0~100)
        eye_score = min(100.0, face.eye_openness * 100.0)

        # 3. 表情分 (0~100)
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

        # 加权求和
        w = self.weights
        total_score = (
            w.get("sharpness", 0.35) * sharpness_score +
            w.get("eye_openness", 0.25) * eye_score +
            w.get("smile", 0.20) * smile_score +
            w.get("pose", 0.10) * pose_score +
            w.get("aesthetic", 0.10) * aesthetic_score
        )

        item.final_score = round(float(total_score), 2)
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

        # 1. 计算所有照片得分
        for it in group.items:
            self.evaluate_item_score(it)

        # 2. 按综合得分从高到低排序
        sorted_items = sorted(group.items, key=lambda x: x.final_score, reverse=True)
        group.best_item = sorted_items[0]

        target_count = keep_count if keep_count is not None else self.default_keep_count

        # 3. 标记精选与备选
        for idx, it in enumerate(sorted_items):
            # 如果最高分也为 0 (整组全闭眼/脱焦)，默认保留相对清晰的一张供人工抢救
            if idx == 0:
                it.is_selected = True
                continue

            if it.final_score == 0.0:
                it.is_selected = False
                continue

            if dynamic_keep:
                # 动态模式：第 2 名与第 1 名分差在 3% 以内，且在保留数量上限内，一同精选
                score_diff_ratio = (group.best_item.final_score - it.final_score) / max(group.best_item.final_score, 1e-4)
                it.is_selected = (idx < target_count) or (score_diff_ratio <= self.dynamic_margin_ratio)
            else:
                it.is_selected = (idx < target_count)

        return group
