"""
多进程并发分析工作池工具 (Parallel Analysis Worker Pool)
供 GUI 后台线程安全调用，在多核 CPU 上将大相册质检吞吐提升 2.5~3.5 倍。
"""

import atexit
import os
from typing import Optional

from core.data_models import ImageItem
from core.exif_parser import ExifParser
from core.face_analyzer import FaceAnalyzer
from utils.image_io import ImageIO

_WORKER_ANALYZER: Optional[FaceAnalyzer] = None

# 低于该张数时跳过多进程启动开销，直接在后台单线程完成
PARALLEL_MIN_PHOTOS = 12
# 限制最大并发进程数，避免内存与 CPU 过载
MAX_ANALYSIS_WORKERS = 4


def recommended_worker_count(total_photos: int) -> int:
    """根据照片数量与 CPU 核心数决定安全并发进程数"""
    if total_photos < PARALLEL_MIN_PHOTOS:
        return 1
    cpu = os.cpu_count() or 2
    return max(1, min(MAX_ANALYSIS_WORKERS, cpu - 1))


def _shutdown_worker():
    global _WORKER_ANALYZER
    if _WORKER_ANALYZER is not None:
        try:
            _WORKER_ANALYZER.close()
        except Exception:
            pass
        _WORKER_ANALYZER = None


def init_analysis_worker():
    """子进程初始化：每个进程复用单个 FaceAnalyzer 实例并限制 OpenCV 内部线程争抢"""
    global _WORKER_ANALYZER
    import cv2
    cv2.setNumThreads(1)
    _WORKER_ANALYZER = FaceAnalyzer()
    atexit.register(_shutdown_worker)


def analyze_photo_task(item: ImageItem) -> ImageItem:
    """单张照片分析任务 (EXIF + 人脸/多模型质检 + 磁盘预览预热)"""
    global _WORKER_ANALYZER
    if _WORKER_ANALYZER is None:
        init_analysis_worker()
    item.exif = ExifParser.parse(item.jpg_path)
    _WORKER_ANALYZER.analyze_image(item)
    # 预览已由 _cache_image_buffers 落盘，清空子进程内存缓存防止常驻膨胀
    ImageIO.clear_cache()
    return item


def format_eta(seconds: float) -> str:
    """将剩余秒数格式化为简洁易读的时间字符串"""
    if seconds < 0:
        return "--:--"
    total = int(round(seconds))
    if total < 1:
        return "<1s"
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"
