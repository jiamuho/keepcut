"""
多维度双层漏斗打分与选优决策器 (Multi-Stage Ranker & Selection Engine)
通过技术检查后，以人工选择、相对偏好及组内参考分决定推荐，每组最多一张。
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
        :param default_keep_count: 兼容旧调用；当前始终最多一张
        :param dynamic_margin_ratio: 兼容旧调用，不再自动多选
        """
        self.weights = weights or {
            "sharpness": 0.32,     # 人脸/眼部清晰度
            "eye_openness": 0.24,  # 睁眼饱满度与眼神光 (眼睛是心灵的窗户)
            "lighting": 0.15,      # 面部光影与通透质感 (摄影是光的艺术)
            "pose": 0.15,          # 头部角度立体度与体态
            "smile": 0.14,         # 表情与自然度
        }
        self.default_keep_count = default_keep_count
        self.dynamic_margin_ratio = dynamic_margin_ratio

    @staticmethod
    def _effective_sharpness(sharpness: float) -> float:
        """
        旧版锐度压缩参考曲线，抑制高反差边缘主导排序。
        数值受图像分辨率和区域影响，不代表相机解析力或合焦认证。
        """
        if sharpness <= 750.0:
            return float(max(0.0, sharpness))
        return float(750.0 + 45.0 * math.log(1.0 + (sharpness - 750.0) / 40.0))

    @staticmethod
    def compute_portrait_pose_score(yaw: float, pitch: float, roll: float = 0.0) -> float:
        """
        保留旧版头部角度参考项，用于兼容现有个人权重。
        它无法衡量全身动作、自然神态或构图，也不作为技术合格门槛。
        """
        abs_yaw = abs(yaw)
        if abs_yaw <= 36.0:
            yaw_score = 100.0 - (abs_yaw / 36.0) * 8.0
        elif abs_yaw <= 45.0:
            yaw_score = 92.0 - ((abs_yaw - 36.0) / 9.0) * 12.0
        elif abs_yaw <= 60.0:
            yaw_score = 80.0 - ((abs_yaw - 45.0) / 15.0) * 25.0
        else:
            yaw_score = max(20.0, 55.0 - (abs_yaw - 60.0) * 1.5)

        if -25.0 <= pitch <= 5.0:
            pitch_score = 100.0 - abs(pitch - (-8.0)) * 0.5
        elif -40.0 <= pitch < -25.0:
            pitch_score = 91.5 - abs(pitch - (-25.0)) * 0.8
        elif pitch > 5.0:
            pitch_score = max(20.0, 93.5 - (pitch - 5.0) * 2.5)
        else:
            pitch_score = max(20.0, 79.5 - abs(pitch - (-40.0)) * 1.5)

        abs_roll = abs(roll)
        roll_score = 100.0 if abs_roll <= 12.0 else max(50.0, 100.0 - (abs_roll - 12.0) * 1.5)
        total_pose = yaw_score * 0.50 + pitch_score * 0.35 + roll_score * 0.15
        return float(min(100.0, max(20.0, total_pose)))

    @staticmethod
    def _compute_eye_openness_score(openness: float, is_smiling_eye: bool) -> float:
        """
        生理与审美双重眼神饱满度打分：
        1. 杜氏微笑 (月牙笑眼) 保护机制：真诚笑脸免除微闭眼扣分
        2. 眼神光充足饱满 (openness >= 0.75): 得分 85 ~ 100
        3. 正常自然睁眼 (0.55 <= openness < 0.75): 得分 55 ~ 85
        4. 耷拉无神/迷离闭眼 (openness < 0.55): 加速衰减
        """
        if is_smiling_eye:
            return min(100.0, max(88.0, openness * 100.0 + 20.0))
        if openness >= 0.75:
            return 85.0 + (openness - 0.75) / 0.25 * 15.0
        elif openness >= 0.55:
            return 55.0 + (openness - 0.55) / 0.20 * 30.0
        else:
            return max(0.0, (openness / 0.55) * 55.0)

    def evaluate_item_score(self, item: ImageItem, max_group_sharpness: Optional[float] = None) -> float:
        """
        计算单张照片的综合品质得分 (0.0 ~ 100.0)。
        若触发硬指标否决 (闭眼/脱焦)，最终得分归零。
        """
        if item.is_vetoed:
            item.final_score = 0.0
            return 0.0

        face = item.primary_face
        if face is None:
            # 优质空镜/无正脸背影大片 (已通过画质质检)
            g_sh = getattr(item, "global_sharpness", 0.0)
            if g_sh <= 0.0:
                item.final_score = round(float(item.aesthetic_score if item.aesthetic_score > 0 else 75.0), 1)
                return item.final_score

            # 使用全图清晰度相对组内锚点打分，彻底打破同组背影/空镜 75.0 平分僵局
            max_s = max(max_group_sharpness or 120.0, 1.0)
            eff_s = self._effective_sharpness(g_sh)
            eff_max = self._effective_sharpness(max_s)
            rel_sharpness = min(1.0, eff_s / eff_max)
            sharpness_score = float(100.0 * (rel_sharpness ** 2))
            aesthetic_val = item.aesthetic_score if item.aesthetic_score > 0 else 75.0
            total_score = 0.50 * sharpness_score + 0.50 * aesthetic_val
            item.final_score = round(float(total_score), 1)
            return item.final_score

        # 氛围背影/侧背人像评分模式：免除睁眼与表情惩罚，综合评估主体发丝焦点与构图
        if face.is_back_view or item.is_back_view:
            max_s = max(max_group_sharpness or 120.0, 1.0)
            eff_s = self._effective_sharpness(face.sharpness)
            eff_max = self._effective_sharpness(max_s)
            rel_sharpness = min(1.0, eff_s / eff_max)
            sharpness_score = float(100.0 * (rel_sharpness ** 2))
            lighting_val = getattr(face, "lighting_score", 75.0)
            aesthetic_val = item.aesthetic_score if item.aesthetic_score > 0 else 75.0
            total_score = (
                0.45 * sharpness_score +
                0.30 * lighting_val +
                0.25 * aesthetic_val
            )
            item.final_score = round(float(total_score), 1)
            return item.final_score

        # 1. 组内相对清晰度得分 (Weber-Fechner 感知饱和与组内相对锚点结合)
        max_s = max(max_group_sharpness or 120.0, 1.0)
        eff_s = self._effective_sharpness(face.sharpness)
        eff_max = self._effective_sharpness(max_s)
        rel_sharpness = min(1.0, eff_s / eff_max)
        sharpness_score = float(100.0 * (rel_sharpness ** 2))

        # 2. 睁眼度得分 (支持月牙笑眼审美保护与非线性眼神光感知曲线)
        eye_score = self._compute_eye_openness_score(face.eye_openness, face.is_smiling_eye)

        # 3. 表情与神态分 (解耦表情评分：微笑高分 + 沉静自然不惩罚 + 怪表情扣分)
        naturalness = getattr(face, "expression_naturalness", 0.5)
        if face.is_smiling_eye:
            # 杜氏笑眼：直接给予高分
            expression_score = min(100.0, max(88.0, face.smile_score * 100.0 + 10.0))
        elif face.smile_score >= 0.40:
            # 明确微笑：笑容分主导
            expression_score = min(100.0, face.smile_score * 100.0 + naturalness * 10.0)
        elif naturalness >= 0.45:
            # 沉静自然/冷艳/松弛：给予合理中高基础分，不惩罚
            expression_score = float(50.0 + naturalness * 35.0)
        else:
            # 怪表情/讲话崩坏：严厉惩罚
            expression_score = float(max(10.0, naturalness * 80.0))

        # 4. 姿态角得分 (黄金视角分析)
        pose_score = self.compute_portrait_pose_score(face.yaw, face.pitch, face.roll)

        # 5. 面部光影质感与曝光分 (兼容全局美学分)
        lighting_score = getattr(face, "lighting_score", item.aesthetic_score if item.aesthetic_score > 0 else 75.0)

        # 加权求和 (兼容旧 'smile' 权重键名)
        w = self.weights
        expression_weight = w.get("expression", w.get("smile", 0.14))
        total_score = (
            w.get("sharpness", 0.32) * sharpness_score +
            w.get("eye_openness", 0.24) * eye_score +
            expression_weight * expression_score +
            w.get("pose", 0.15) * pose_score +
            w.get("lighting", w.get("aesthetic", 0.15)) * lighting_score
        )

        # 多人合影联合评分修正：综合所有前景人脸的眼神与表情状态
        if getattr(item, "is_group_photo", False) and item.faces:
            secondary_faces = [f for f in item.faces if f is not face and not f.is_back_view
                               and (f.role == 'group_member' or item.quality_state == 'unassessed')]
            if secondary_faces:
                sec_scores = []
                for sf in secondary_faces:
                    s_eye = self._compute_eye_openness_score(sf.eye_openness, sf.is_smiling_eye)
                    s_nat = getattr(sf, "expression_naturalness", 0.5)
                    s_smile = sf.smile_score
                    if sf.is_smiling_eye:
                        s_expr = min(100.0, max(88.0, s_smile * 100.0 + 10.0))
                    elif s_smile >= 0.40:
                        s_expr = min(100.0, s_smile * 100.0 + s_nat * 10.0)
                    elif s_nat >= 0.45:
                        s_expr = float(50.0 + s_nat * 35.0)
                    else:
                        s_expr = float(max(10.0, s_nat * 80.0))
                    sec_scores.append(0.60 * s_eye + 0.40 * s_expr)
                # 合影整体分 = 主脸分 * 0.65 + min(副脸分) * 0.20 + mean(副脸分) * 0.15
                min_sec = min(sec_scores)
                mean_sec = sum(sec_scores) / len(sec_scores)
                total_score = total_score * 0.65 + min_sec * 0.20 + mean_sec * 0.15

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

        # 1. 寻找组内未被一票否决的人脸或全图最大清晰度作为组内 100 分基准锚点
        valid_sharpness = [
            it.primary_face.sharpness
            for it in group.items
            if it.primary_face and not it.is_vetoed
        ]
        if not valid_sharpness:
            valid_sharpness = [
                getattr(it, "global_sharpness", 75.0)
                for it in group.items
                if not it.is_vetoed
            ]
        max_sharpness = max(valid_sharpness) if valid_sharpness else 120.0

        # 2. 计算所有照片得分 (传入组内相对基准)
        for it in group.items:
            self.evaluate_item_score(it, max_group_sharpness=max_sharpness)

        # 按综合得分从高到低排序
        sorted_items = sorted(group.items, key=lambda x: x.final_score, reverse=True)
        group.best_item = sorted_items[0]

        # Persist explicit human choices even across regrouping. Legacy in-memory
        # corrections are migrated once; ranking itself never creates a human label.
        for it in group.items:
            if it.manual_choice is None and it.is_manually_modified:
                it.manual_choice = bool(it.is_selected)

        explicit = [it for it in group.items if it.manual_choice is True]
        automatic = [it for it in sorted_items
                     if not it.is_vetoed and it.quality_state in ('pass', 'unassessed')
                     and not it.user_rejected and not it.user_review_required
                     and it.manual_choice is not False and it.final_score > 0]
        # Directed comparisons apply only when the compared image is in this group.
        # A relative winner is not silently turned into an absolute beauty label.
        ids = {it.content_id for it in automatic if it.content_id}
        wins = {it.content_id: len(set(it.preferred_over) & ids) for it in automatic}
        losses = {uid: sum(uid in it.preferred_over for it in automatic) for uid in ids}
        automatic.sort(key=lambda it: (wins.get(it.content_id, 0)-losses.get(it.content_id, 0),
                                        it.user_preferred, it.user_accepted, it.final_score), reverse=True)
        if explicit:
            # AI automatic recommendation stays at most 1 per group,
            # while explicit human selections allow keeping multiple photos in the same burst.
            explicit_ids = {id(it) for it in explicit}
            for it in group.items:
                it.is_selected = id(it) in explicit_ids
            group.best_item = max(explicit, key=lambda it: it.manual_choice_order)
        else:
            chosen = automatic[0] if automatic else None
            for it in group.items:
                it.is_selected = it is chosen
            if chosen:
                group.best_item = chosen
        return group
