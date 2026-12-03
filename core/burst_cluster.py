"""
连拍与相似照片多维语义聚类分组引擎 (Multi-Dimensional Semantic Burst Cluster Engine)
结合拍摄时间戳、高速感知哈希 (dHash) 以及人脸姿态/景别/朝向三层审美硬门禁，
实现既能智能合并连续微表情与微动作，又绝不误伤不同景别与不同动作姿态的商业级精准聚类。
"""

import math
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
from PIL import Image
import numpy as np

from core.data_models import ImageItem, BurstGroup


# 聚类激进程度预设档位配置 (对标 Aftershoot / Narrative Select 商业级规范)
CLUSTER_PRESETS: Dict[str, Dict[str, Any]] = {
    "conservative": {
        "name": "轻度去重",
        "desc": "连拍分得更细，稍有微动即建新组，多留表情变化，防止漏片",
        "time_threshold_seconds": 2.5,
        "max_group_duration_seconds": 10.0,
        "dhash_distance_threshold": 12,
        "dhash_anchor_threshold": 14,
        "max_yaw_delta": 25.0,
        "max_pitch_delta": 25.0,
        "max_scale_ratio": 1.8,
    },
    "standard": {
        "name": "标准",
        "desc": "兼顾动作与表情，人像客片日常平衡推荐",
        "time_threshold_seconds": 12.0,
        "max_group_duration_seconds": 55.0,
        "dhash_distance_threshold": 22,
        "dhash_anchor_threshold": 26,
        "max_yaw_delta": 45.0,
        "max_pitch_delta": 35.0,
        "max_scale_ratio": 2.0,
    },
    "aggressive": {
        "name": "强力去重",
        "desc": "同机位动作深度合并，快速去重，只挑顶尖大片",
        "time_threshold_seconds": 15.0,
        "max_group_duration_seconds": 120.0,
        "dhash_distance_threshold": 28,
        "dhash_anchor_threshold": 32,
        "max_yaw_delta": 60.0,
        "max_pitch_delta": 45.0,
        "max_scale_ratio": 3.8,
    },
}


class BurstCluster:
    """连拍聚类分析器 (支持多维审美硬门禁与三档聚合容差调节)"""

    def __init__(
        self,
        mode: str = "standard",
        time_threshold_seconds: Optional[float] = None,
        max_group_duration_seconds: Optional[float] = None,
        dhash_distance_threshold: Optional[int] = None,
        dhash_anchor_threshold: Optional[int] = None,
        max_yaw_delta: Optional[float] = None,
        max_pitch_delta: Optional[float] = None,
        max_scale_ratio: Optional[float] = None,
    ):
        """
        :param mode: 聚类模式 ("conservative", "standard", "aggressive")
        :param time_threshold_seconds: 连续两张照片视为连拍的最大时间间隔
        :param max_group_duration_seconds: 单组连拍的最大持续总时长 (防止景别长程漂移)
        :param dhash_distance_threshold: 相邻照片允许的最大汉明距离 (0~64)
        :param dhash_anchor_threshold: 与组内起始基准照片允许的最大汉明距离
        :param max_yaw_delta: 头部左右偏航角允许的最大变化幅度 (度)
        :param max_pitch_delta: 头部俯仰角允许的最大变化幅度 (度)
        :param max_scale_ratio: 人脸景别缩放倍率允许的最大变化 (特写 vs 全身硬锁)
        """
        self.mode = mode if mode in CLUSTER_PRESETS else "standard"
        preset = CLUSTER_PRESETS[self.mode]

        self.time_threshold_seconds = time_threshold_seconds if time_threshold_seconds is not None else preset["time_threshold_seconds"]
        self.max_group_duration_seconds = max_group_duration_seconds if max_group_duration_seconds is not None else preset["max_group_duration_seconds"]
        self.dhash_distance_threshold = dhash_distance_threshold if dhash_distance_threshold is not None else preset["dhash_distance_threshold"]
        self.dhash_anchor_threshold = dhash_anchor_threshold if dhash_anchor_threshold is not None else preset["dhash_anchor_threshold"]
        self.max_yaw_delta = max_yaw_delta if max_yaw_delta is not None else preset["max_yaw_delta"]
        self.max_pitch_delta = max_pitch_delta if max_pitch_delta is not None else preset["max_pitch_delta"]
        self.max_scale_ratio = max_scale_ratio if max_scale_ratio is not None else preset["max_scale_ratio"]
        self._custom_time_threshold = (time_threshold_seconds is not None)

    @staticmethod
    def compute_dhash(image_path: str | Path, hash_size: int = 8) -> int:
        """
        极速计算图片的差异哈希 (Difference Hash)。
        缩放到 9x8 灰度图，比较相邻像素明暗，耗时仅 1~2ms。
        返回 64 位整数便于快速异或计算汉明距离。
        """
        try:
            from utils.raw_preview import is_raw_file, get_or_extract_raw_preview
            target = Path(image_path)
            if is_raw_file(target):
                preview = get_or_extract_raw_preview(target)
                if preview is None:
                    return 0
                target = preview
            with Image.open(target) as img:
                try:
                    img.draft("L", (32, 32))
                except Exception:
                    pass
                resized = img.convert("L").resize(
                    (hash_size + 1, hash_size),
                    Image.Resampling.BILINEAR
                )
                pixels = np.asarray(resized, dtype=np.int32)
                diff = pixels[:, :-1] > pixels[:, 1:]
                hash_int = 0
                for bit in diff.flatten():
                    hash_int = (hash_int << 1) | int(bit)
                return hash_int
        except Exception:
            return 0

    @staticmethod
    def hamming_distance(hash1: int, hash2: int) -> int:
        """计算两个 64 位哈希值的汉明距离 (二进制不同位的个数)"""
        return bin(hash1 ^ hash2).count("1")

    # ================== 三大审美硬门禁 (Invariants) ==================

    @staticmethod
    def _check_view_orientation_invariant(it1: ImageItem, it2: ImageItem, mode: str = "standard", dist: int = 999) -> bool:
        """
        硬门禁 1: 视角与朝向一致性锁。
        正面人像、背影氛围照与空镜环境照类别隔离。
        在激进模式 (aggressive) 下，若同机位超高构图重合 (dist <= 10)，允许回眸转身微动作深度折叠，
        彻底将同机位转身连拍收敛为 1 组，并挑选最美元气正脸。
        """
        if mode == "aggressive" and dist <= 10:
            return True

        has_face_1 = it1.primary_face is not None and not it1.is_back_view
        has_face_2 = it2.primary_face is not None and not it2.is_back_view
        
        # 正面五官人像与背影/无正脸氛围照绝对互斥
        if has_face_1 != has_face_2:
            return False
            
        if (it1.is_back_view and has_face_2) or (it2.is_back_view and has_face_1):
            return False
        return True

    @staticmethod
    def _check_scale_framing_invariant(it1: ImageItem, it2: ImageItem, max_ratio: float) -> bool:
        """
        硬门禁 2: 景别尺度一致性锁。
        防止摄影师走近/变焦时，特写与全身照被错误合并导致全身照被淘汰。
        """
        # 若任一照片为背影氛围照或无正脸，跳过人脸框尺度门禁
        if it1.is_back_view or it2.is_back_view or it1.primary_face is None or it2.primary_face is None:
            return True
        f1 = it1.primary_face
        f2 = it2.primary_face
        if f1.bbox and f2.bbox:
            a1 = (f1.bbox[2] - f1.bbox[0]) * (f1.bbox[3] - f1.bbox[1])
            a2 = (f2.bbox[2] - f2.bbox[0]) * (f2.bbox[3] - f2.bbox[1])
            if a1 > 0 and a2 > 0:
                # 若两框中心位置跨度巨大且其中之一面积极小，属于路人/背景噪点误检而非主体景别缩放
                c1_x = (f1.bbox[0] + f1.bbox[2]) * 0.5
                c1_y = (f1.bbox[1] + f1.bbox[3]) * 0.5
                c2_x = (f2.bbox[0] + f2.bbox[2]) * 0.5
                c2_y = (f2.bbox[1] + f2.bbox[3]) * 0.5
                dist_center = math.hypot(c1_x - c2_x, c1_y - c2_y)
                if min(a1, a2) < 15000 and dist_center > 600.0:
                    return True
                scale_ratio = max(a1, a2) / min(a1, a2)
                if scale_ratio > max_ratio:
                    return False
        return True

    @staticmethod
    def _check_pose_yaw_pitch_invariant(
        it1: ImageItem,
        it2: ImageItem,
        max_yaw: float,
        max_pitch: float,
        mode: str = "standard",
        dist: int = 999,
    ) -> bool:
        """
        硬门禁 3: 核心动作姿态锁。
        通过头部偏航角 Yaw 与俯仰角 Pitch 变化检测动作重构。
        当模特发生大幅度转头换动作时，绝不合并。
        在激进模式下，若同机位超高构图重合 (dist <= 10)，放宽姿态角至 85度/60度，允许连续回眸动作折叠。
        """
        # 若任一照片为背影氛围照或无正脸，跳过五官姿态角门禁
        if it1.is_back_view or it2.is_back_view or it1.primary_face is None or it2.primary_face is None:
            return True

        if mode == "aggressive":
            if dist <= 10:
                max_yaw = 85.0
                max_pitch = 60.0
            else:
                max_yaw = 60.0
                max_pitch = 45.0

        f1 = it1.primary_face
        f2 = it2.primary_face
        dyaw = abs(f1.yaw - f2.yaw)
        dpitch = abs(f1.pitch - f2.pitch)
        # 侧脸视角下，由于 5 关键点共线，cv2.solvePnP 俯仰角容易产生欧拉角奇点跳跃 (Gimbal Flip)
        # 若两人脸朝向同一侧侧脸，大幅放宽俯仰角容差，避免同机位同方向侧脸连拍被误拆分
        if (abs(f1.yaw) > 35.0 or abs(f2.yaw) > 35.0) and (f1.yaw * f2.yaw > 0):
            if dyaw > max_yaw or dpitch > max_pitch * 2.5:
                return False
        else:
            if dyaw > max_yaw or dpitch > max_pitch:
                return False
        return True

    def cluster(self, items: List[ImageItem]) -> List[BurstGroup]:
        """
        对已解析 EXIF (及可选 AI 人脸指标) 的照片列表进行智能语义分组。
        
        :param items: ImageItem 列表
        :return: 分组完成的 BurstGroup 列表
        """
        if not items:
            return []

        # 1. 确保所有图片具有时间戳并排序
        sorted_items = sorted(
            items,
            key=lambda x: (
                x.exif.capture_time if x.exif.capture_time else datetime.min,
                x.exif.subsecond,
                x.stem.casefold(),
                str(x.jpg_path)
            )
        )

        # 2. 预先计算并缓存每张图的 dHash (若未预计算)
        hashes: List[int] = []
        for item in sorted_items:
            if item.dhash:
                try:
                    h = int(item.dhash, 16)
                except Exception:
                    h = self.compute_dhash(item.jpg_path)
                    item.dhash = hex(h)
            else:
                h = self.compute_dhash(item.jpg_path)
                item.dhash = hex(h)
            hashes.append(h)

        # 3. 动态滑动窗口成组 (结合三层审美硬门禁与弹性时间核)
        groups: List[BurstGroup] = []
        current_group_items: List[ImageItem] = [sorted_items[0]]
        anchor_index = 0
        group_counter = 1

        for i in range(1, len(sorted_items)):
            prev_item = sorted_items[i - 1]
            curr_item = sorted_items[i]
            anchor_item = sorted_items[anchor_index]

            prev_hash = hashes[i - 1]
            curr_hash = hashes[i]
            anchor_hash = hashes[anchor_index]

            # 计算两张相邻照片的时间差 (秒)
            time_diff = float("inf")
            if prev_item.exif.capture_time and curr_item.exif.capture_time:
                delta = curr_item.exif.capture_time - prev_item.exif.capture_time
                time_diff = abs(delta.total_seconds())

            # 计算距离本组首张锚点照片的累计总时长 (秒)
            span_from_anchor = 0.0
            if anchor_item.exif.capture_time and curr_item.exif.capture_time:
                span_delta = curr_item.exif.capture_time - anchor_item.exif.capture_time
                span_from_anchor = abs(span_delta.total_seconds())

            # 计算视觉相似度 (汉明距离)
            dist_prev = self.hamming_distance(prev_hash, curr_hash)
            dist_anchor = self.hamming_distance(anchor_hash, curr_hash)

            # --- 校验三层审美硬门禁 ---
            # 1. 视角朝向锁 (支持激进模式同机位深度折叠)
            view_ok = self._check_view_orientation_invariant(prev_item, curr_item, mode=self.mode, dist=dist_prev)
            # 2. 景别尺度锁 (相邻与锚点双重约束)
            scale_ok = (
                self._check_scale_framing_invariant(prev_item, curr_item, self.max_scale_ratio) and
                self._check_scale_framing_invariant(anchor_item, curr_item, self.max_scale_ratio * 1.35)
            )
            # 3. 动作姿态锁 (相邻与锚点双重约束)
            pose_ok = (
                self._check_pose_yaw_pitch_invariant(prev_item, curr_item, self.max_yaw_delta, self.max_pitch_delta, mode=self.mode, dist=dist_prev) and
                self._check_pose_yaw_pitch_invariant(anchor_item, curr_item, self.max_yaw_delta * 1.3, self.max_pitch_delta * 1.3, mode=self.mode, dist=dist_anchor)
            )

            # 超高相似度微动作弹性时间奖励与同场景停顿接续 (Scene Stitching)
            effective_time_threshold = self.time_threshold_seconds
            if (not self._custom_time_threshold) and self.mode != "conservative" and dist_prev <= 18 and scale_ok and pose_ok:
                # 同机位同景别模特调整姿态或交流暂停 (45秒以内同景别无缝接续)
                effective_time_threshold = min(self.max_group_duration_seconds, 45.0)
            elif dist_prev <= 4 and pose_ok and scale_ok:
                effective_time_threshold = self.time_threshold_seconds * 1.25

            # 综合判定连拍合并：
            # 1. 守住三层硬门禁 (视角、景别、姿态)
            # 2. 满足相邻与锚点感知相似度
            # 3. 满足弹性时间窗口与总时长防漂移约束
            is_burst = (
                view_ok and
                scale_ok and
                pose_ok and
                (time_diff <= effective_time_threshold) and
                (dist_prev <= self.dhash_distance_threshold) and
                (span_from_anchor <= self.max_group_duration_seconds) and
                (dist_anchor <= self.dhash_anchor_threshold)
            )

            if is_burst:
                current_group_items.append(curr_item)
            else:
                # 结束当前组，开启新组
                group_id = f"G_{group_counter:03d}"
                self._assign_group(group_id, current_group_items)
                groups.append(self._build_group(group_id, current_group_items))
                
                group_counter += 1
                current_group_items = [curr_item]
                anchor_index = i

        # 结算最后一组
        if current_group_items:
            group_id = f"G_{group_counter:03d}"
            self._assign_group(group_id, current_group_items)
            groups.append(self._build_group(group_id, current_group_items))

        return groups

    @staticmethod
    def _assign_group(group_id: str, items: List[ImageItem]):
        for it in items:
            it.group_id = group_id

    @staticmethod
    def _build_group(group_id: str, items: List[ImageItem]) -> BurstGroup:
        st = items[0].exif.capture_time
        et = items[-1].exif.capture_time
        return BurstGroup(
            group_id=group_id,
            items=items,
            start_time=st,
            end_time=et
        )
