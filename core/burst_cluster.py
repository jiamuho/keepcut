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
        dhash_distance_threshold: int = 18,
    ):
        """
        :param time_threshold_seconds: 连续两张照片视为连拍的最大时间间隔 (默认2.0秒)
        :param dhash_distance_threshold: 允许的最大汉明距离 (0~64, 越小越相似, 默认18)
        """
        self.time_threshold_seconds = time_threshold_seconds
        self.dhash_distance_threshold = dhash_distance_threshold

    @staticmethod
    def compute_dhash(image_path: str | Path, hash_size: int = 8) -> int:
        """
        极速计算图片的差异哈希 (Difference Hash)。
        缩放到 9x8 灰度图，比较相邻像素明暗，耗时仅 1~2ms。
        返回 64 位整数便于快速异或计算汉明距离。
        """
        try:
            with Image.open(image_path) as img:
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

        # 3. 动态滑动窗口成组
        groups: List[BurstGroup] = []
        current_group_items: List[ImageItem] = [sorted_items[0]]
        group_counter = 1

        for i in range(1, len(sorted_items)):
            prev_item = sorted_items[i - 1]
            curr_item = sorted_items[i]
            prev_hash = hashes[i - 1]
            curr_hash = hashes[i]

            # 计算两张照片的时间差 (秒)
            time_diff = float("inf")
            if prev_item.exif.capture_time and curr_item.exif.capture_time:
                delta = curr_item.exif.capture_time - prev_item.exif.capture_time
                time_diff = abs(delta.total_seconds())

            # 计算视觉相似度 (汉明距离)
            dist = self.hamming_distance(prev_hash, curr_hash)

            # 判定条件：时间相隔近，且构图/场景差异在合理范围内
            is_burst = (time_diff <= self.time_threshold_seconds) and (dist <= self.dhash_distance_threshold)

            if is_burst:
                current_group_items.append(curr_item)
            else:
                # 结束当前组，开启新组
                group_id = f"G_{group_counter:03d}"
                self._assign_group(group_id, current_group_items)
                groups.append(self._build_group(group_id, current_group_items))
                
                group_counter += 1
                current_group_items = [curr_item]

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
