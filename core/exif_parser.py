"""
高性能 EXIF 拍摄元数据解析引擎
优先使用 Pillow 的 C 级高效解析，提取毫秒级时间戳用于连拍精细分组
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Optional
from PIL import Image, ExifTags

from core.data_models import ExifMetadata


class ExifParser:
    """EXIF 快速解析器"""

    # 预加载常用 TAG 映射以加快查询
    _TAGS = {v: k for k, v in ExifTags.TAGS.items()}
    _TAG_DATE_TIME_ORIG = _TAGS.get("DateTimeOriginal")
    _TAG_SUBSEC_TIME_ORIG = _TAGS.get("SubSecTimeOriginal")
    _TAG_MAKE = _TAGS.get("Make")
    _TAG_MODEL = _TAGS.get("Model")
    _TAG_LENS_MODEL = _TAGS.get("LensModel")
    _TAG_ISO = _TAGS.get("ISOSpeedRatings")
    _TAG_FOCAL = _TAGS.get("FocalLength")
    _TAG_EXPOSURE = _TAGS.get("ExposureTime")
    _TAG_F_NUMBER = _TAGS.get("FNumber")

    @classmethod
    def parse(cls, image_path: str | Path) -> ExifMetadata:
        """
        快速解析单张 JPG 图片的 EXIF 元数据。
        如果 EXIF 缺失或损坏，安全降级回退到文件系统时间。
        """
        meta = ExifMetadata()
        path = Path(image_path)

        try:
            with Image.open(path) as img:
                exif_raw = img.getexif()
                if not exif_raw:
                    return cls._fallback_file_time(path, meta)

                # 部分扩展 EXIF 信息存储在 0x8769 子块中 (Exif SubIFD)
                exif_sub = {}
                if 0x8769 in exif_raw:
                    try:
                        exif_sub = exif_raw.get_ifd(0x8769)
                    except Exception:
                        pass

                # 1. 拍摄时间解析
                date_str = exif_sub.get(cls._TAG_DATE_TIME_ORIG) or exif_raw.get(cls._TAG_DATE_TIME_ORIG)
                subsec_str = exif_sub.get(cls._TAG_SUBSEC_TIME_ORIG) or exif_raw.get(cls._TAG_SUBSEC_TIME_ORIG)

                if date_str and isinstance(date_str, str):
                    try:
                        # 格式通常为 "YYYY:MM:DD HH:MM:SS"
                        base_dt = datetime.strptime(date_str.strip()[:19], "%Y:%M:%d %H:%M:%S")
                        sub_micro = 0
                        if subsec_str and isinstance(subsec_str, str):
                            # 提取前 6 位微秒
                            clean_sub = "".join(filter(str.isdigit, subsec_str))[:6]
                            if clean_sub:
                                sub_micro = int(clean_sub.ljust(6, '0'))
                        meta.capture_time = base_dt.replace(microsecond=sub_micro)
                        meta.subsecond = sub_micro
                    except Exception:
                        cls._fallback_file_time(path, meta)
                else:
                    cls._fallback_file_time(path, meta)

                # 2. 设备与镜头
                meta.camera_make = str(exif_raw.get(cls._TAG_MAKE, "")).strip()
                meta.camera_model = str(exif_raw.get(cls._TAG_MODEL, "")).strip()
                meta.lens_model = str(exif_sub.get(cls._TAG_LENS_MODEL, "")).strip()

                # 3. 曝光三要素
                meta.iso = exif_sub.get(cls._TAG_ISO) or exif_raw.get(cls._TAG_ISO)
                f_num = exif_sub.get(cls._TAG_F_NUMBER) or exif_raw.get(cls._TAG_F_NUMBER)
                if f_num:
                    try:
                        meta.f_number = float(f_num)
                    except (ValueError, TypeError):
                        pass

                focal = exif_sub.get(cls._TAG_FOCAL) or exif_raw.get(cls._TAG_FOCAL)
                if focal:
                    try:
                        meta.focal_length = float(focal)
                    except (ValueError, TypeError):
                        pass

                exp = exif_sub.get(cls._TAG_EXPOSURE) or exif_raw.get(cls._TAG_EXPOSURE)
                if exp:
                    meta.exposure_time = str(exp)

        except Exception:
            cls._fallback_file_time(path, meta)

        return meta

    @staticmethod
    def _fallback_file_time(path: Path, meta: ExifMetadata) -> ExifMetadata:
        """从文件系统获取最后修改时间作为托底"""
        try:
            mtime = os.path.getmtime(path)
            meta.capture_time = datetime.fromtimestamp(mtime)
        except Exception:
            meta.capture_time = datetime.now()
        return meta
