"""
文件扫描与 RAW 配对绑定引擎 (File Scanner & RAW Pairing Engine)
"""

import os
from pathlib import Path
from typing import List, Dict, Set, Optional, Tuple
from core.data_models import ImageItem

# 支持的主流相机 RAW 扩展名 (统一小写)
SUPPORTED_RAW_EXTENSIONS: Set[str] = {
    ".rw2",  # 松下 Lumix
    ".nef", ".nrw",  # 尼康 Nikon
    ".arw", ".srf", ".sr2",  # 索尼 Sony
    ".cr3", ".cr2", ".crw",  # 佳能 Canon
    ".raf",  # 富士 Fujifilm
    ".orf",  # 奥林巴斯 Olympus / OM
    ".dng",  # 通用 DNG / 徕卡 Leica / 宾得 Pentax
    ".3fr",  # 哈苏 Hasselblad
    ".pef",  # 宾得 Pentax
    ".gpr",  # GoPro RAW
}

SUPPORTED_JPG_EXTENSIONS: Set[str] = {".jpg", ".jpeg"}


class FileScanner:
    """负责目录内 JPG 扫描及同名 RAW 文件的极速配对绑定"""

    @staticmethod
    def scan_directory(
        directory: str | Path,
        recursive: bool = False
    ) -> List[ImageItem]:
        """
        扫描指定目录，查找所有 JPG 图片并自动关联同名 RAW 文件。
        
        :param directory: 目标目录路径
        :param recursive: 是否递归子目录 (默认仅扫描当前层)
        :return: 扫描到的 ImageItem 列表
        """
        target_dir = Path(directory)
        if not target_dir.exists() or not target_dir.is_dir():
            raise FileNotFoundError(f"目录不存在或不是有效文件夹: {target_dir}")

        # 1. 预先建立 RAW 文件索引字典: { lower_stem: raw_path }
        raw_index: Dict[str, Path] = {}
        # 收集所有 JPG 路径与文件大小 (使用 os.scandir 批量获取文件属性，杜绝 SMB 网络千次 RPC 往返)
        jpg_entries: List[Tuple[Path, int]] = []

        try:
            with os.scandir(str(target_dir)) as it:
                for entry in it:
                    try:
                        if not entry.is_file():
                            continue
                        name = entry.name
                        # 快速提取后缀与主文件名
                        dot_idx = name.rfind(".")
                        if dot_idx == -1:
                            continue
                        ext = name[dot_idx:].lower()
                        stem = name[:dot_idx]
                        stem_key = stem.lower()

                        if ext in SUPPORTED_RAW_EXTENSIONS:
                            if stem_key not in raw_index:
                                raw_index[stem_key] = Path(entry.path)
                        elif ext in SUPPORTED_JPG_EXTENSIONS:
                            size = entry.stat().st_size
                            jpg_entries.append((Path(entry.path), size))
                    except (PermissionError, OSError):
                        continue
        except Exception as e:
            raise OSError(f"读取目录失败: {e}")

        # 2. 组装 ImageItem 列表并绑定对应 RAW
        items: List[ImageItem] = []
        for jpg_path, size_bytes in jpg_entries:
            stem_key = jpg_path.stem.lower()
            paired_raw = raw_index.get(stem_key)

            item = ImageItem(
                stem=jpg_path.stem,
                jpg_path=jpg_path,
                raw_path=paired_raw,
                file_size_bytes=size_bytes,
            )
            items.append(item)

        items.sort(key=lambda x: x.stem)
        return items
