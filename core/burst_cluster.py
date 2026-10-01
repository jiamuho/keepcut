"""
连拍与相似照片聚类分组引擎 (Burst & Similarity Cluster Engine)
结合毫秒级拍摄时间戳与高速感知差异哈希 (dHash)，实现高精度无感连拍切分
"""

from datetime import datetime
from pathlib import Path
from typing import List, Optional
from PIL import Image
import numpy as np

from core.data_models import ImageItem, BurstGroup


class BurstCluster:
    """连拍聚类分析器"""

    def __init__(
        self,
        time_threshold_seconds: float = 2.0,
        max_group_duration_seconds: float = 3.5,
        dhash_distance_threshold: int = 14,
        dhash_anchor_threshold: int = 16,
    ):
        """
        :param time_threshold_seconds: 连续两张照片视为连拍的最大时间间隔 (默认2.0秒)
        :param max_group_duration_seconds: 单组连拍的最大持续总时长 (防止无限串联，默认3.5秒)
        :param dhash_distance_threshold: 相邻照片允许的最大汉明距离 (0~64, 默认14)
        :param dhash_anchor_threshold: 与组内起始基准照片允许的最大汉明距离 (防止景别漂移，默认16)
        """
        self.time_threshold_seconds = time_threshold_seconds
        self.max_group_duration_seconds = max_group_duration_seconds
        self.dhash_distance_threshold = dhash_distance_threshold
        self.dhash_anchor_threshold = dhash_anchor_threshold

    @staticmethod
    def compute_dhash(image_path: str | Path, hash_size: int = 8) -> int:
        """
        极速计算图片的差异哈希 (Difference Hash)。
        缩放到 9x8 灰度图，比较相邻像素明暗，耗时仅 1~2ms。
        返回 64 位整数便于快速异或计算汉明距离。
        """
        try:
            with Image.open(image_path) as img:
                try:
                    img.draft("L", (32, 32))
                except Exception:
                    pass
                # 调整为 (width=hash_size + 1, height=hash_size)，转灰度
                resized = img.convert("L").resize(
                    (hash_size + 1, hash_size),
                    Image.Resampling.BILINEAR
                )
                pixels = np.asarray(resized, dtype=np.int32)
                # 比较相邻列：若前列大于后列为 1，否则为 0
                diff = pixels[:, :-1] > pixels[:, 1:]
                # 扁平化转 64 位整型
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

    def cluster(self, items: List[ImageItem]) -> List[BurstGroup]:
        """
        对已扫描的照片列表进行连拍与相似度分组。
        
        :param items: 已解析 EXIF 的 ImageItem 列表
        :return: 分组完成的 BurstGroup 列表
        """
        if not items:
            return []

        # 1. 确保所有图片具有时间戳并排序
        sorted_items = sorted(
            items,
            key=lambda x: (
                x.exif.capture_time if x.exif.capture_time else datetime.min,
                x.exif.subsecond
            )
        )

        # 2. 预先计算并缓存每张图的 dHash
        hashes: List[int] = []
        for item in sorted_items:
            h = self.compute_dhash(item.jpg_path)
            item.dhash = hex(h)
            hashes.append(h)

        # 3. 动态滑动窗口成组 (引入基准锚点与总时长约束，根治景别长程漂移与无限串联)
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

            # 判定条件：
            # 1. 与上一张时间相隔极近 (<= time_threshold_seconds)
            # 2. 与上一张构图接近 (<= dhash_distance_threshold)
            # 3. 与组起始锚点时间未超长 (<= max_group_duration_seconds)
            # 4. 与组起始锚点构图未严重漂移 (<= dhash_anchor_threshold)
            is_burst = (
                (time_diff <= self.time_threshold_seconds) and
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
