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
        基于光学 MTF 与人眼视网膜 Weber-Fechner 感知饱和定律的有效锐度压缩：
        低于 750 时锐度细节与合焦差异极其关键，如实反映；
        高于 750 (已达 2400万像素全画幅微米级睫毛毛孔真合焦) 时进行对数饱和压缩，
        彻底抑制强反差高光边缘伪方差对五官神态与光影美感的干扰。
        """
        if sharpness <= 750.0:
            return float(max(0.0, sharpness))
        return float(750.0 + 45.0 * math.log(1.0 + (sharpness - 750.0) / 40.0))

    @staticmethod
    def compute_portrait_pose_score(yaw: float, pitch: float, roll: float = 0.0) -> float:
        """
        人像摄影黄金姿态角评分：
        1. 0° ~ 36° 黄金半侧脸/正面脸 (秀出立体轮廓，得分 92~100)
        2. 36° ~ 45° 经典侧脸回眸 (得分 80~92)
        3. 45° ~ 60° 大幅度转头视线离开镜头依梯度递减 (得分 55~80)
        4. -25° ~ 5° 自然平视与微收下巴显瘦黄金区 (得分 90~100)
        5. -40° ~ -25° 唯美低头含蓄意境 (得分 80~90)
        6. > 5° 仰拍露鼻孔严厉减分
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
            secondary_faces = [f for f in item.faces if f is not face and not f.is_back_view]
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

        target_count = keep_count if keep_count is not None else self.default_keep_count

        # 3. 标记精选与备选 (被一票否决的废片严禁保送为精选)
        valid_items = [it for it in sorted_items if not it.is_vetoed and it.final_score > 0.0]

        for it in sorted_items:
            it.is_selected = False

        if valid_items:
            group.best_item = valid_items[0]
            selected_count = 0
            max_keep_cap = target_count + 1 if dynamic_keep else target_count

            for idx, it in enumerate(valid_items):
                if idx == 0:
                    it.is_selected = True
                    selected_count += 1
                elif dynamic_keep:
                    # 动态模式：第 2 名与第 1 名分差在 3% 以内，且在保留数量上限内，一同精选
                    # 但若属于同构图背影/空镜 (无微表情差异)，绝不额外多选重复照片
                    score_diff_ratio = (group.best_item.final_score - it.final_score) / max(group.best_item.final_score, 1e-4)
                    is_within_margin = score_diff_ratio <= self.dynamic_margin_ratio
                    is_under_cap = selected_count < max_keep_cap

                    # 检查是否与第 1 名构图完全重合 (dhash 汉明距离极小且均为背影无表情差异)
                    is_duplicate_back = False
                    if (it.is_back_view or (it.primary_face and it.primary_face.is_back_view)) and group.best_item.dhash and it.dhash:
                        try:
                            dh1 = int(group.best_item.dhash, 16) if isinstance(group.best_item.dhash, str) else group.best_item.dhash
                            dh2 = int(it.dhash, 16) if isinstance(it.dhash, str) else it.dhash
                            h_dist = bin(dh1 ^ dh2).count("1")
                            if h_dist <= 8:
                                is_duplicate_back = True
                        except Exception:
                            pass

                    it.is_selected = is_under_cap and is_within_margin and not is_duplicate_back
                    if it.is_selected:
                        selected_count += 1
                else:
                    it.is_selected = (idx < target_count)
        else:
            # 整组全部为淘汰废片：首项仅作为组代表缩略图，状态保持淘汰，绝不保送精选
            group.best_item = sorted_items[0]

        return group
