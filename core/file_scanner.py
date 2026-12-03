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

# 递归扫描时自动跳过的系统/导出子目录，避免把已导出精选重复扫入
IGNORED_SUBDIR_NAMES: Set[str] = {
    "_精选", "_keepcut_picks", ".git", ".keepcut", ".glint", "__pycache__",
}


class FileScanner:
    """负责目录内 JPG 与纯 RAW 扫描及同名 RAW 文件的极速配对绑定"""

    @staticmethod
    def scan_directory(
        directory: str | Path,
        recursive: bool = False
    ) -> List[ImageItem]:
        """
        扫描指定目录，查找所有 JPG 图片并自动关联同名 RAW 文件；
        同时支持无配对 JPG 的纯 RAW 文件独立入库。
        
        :param directory: 目标目录路径
        :param recursive: 是否递归扫描子目录 (默认仅扫描当前层)
        :return: 扫描到的 ImageItem 列表
        """
        target_dir = Path(directory)
        if not target_dir.exists() or not target_dir.is_dir():
            raise FileNotFoundError(f"目录不存在或不是有效文件夹: {target_dir}")

        dirs_to_scan: List[Path] = [target_dir]
        items: List[ImageItem] = []

        while dirs_to_scan:
            current_dir = dirs_to_scan.pop(0)
            raw_index: Dict[str, Tuple[Path, int]] = {}
            jpg_entries: List[Tuple[Path, int]] = []

            try:
                with os.scandir(str(current_dir)) as it:
                    for entry in it:
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if recursive and entry.name.lower() not in IGNORED_SUBDIR_NAMES:
                                    dirs_to_scan.append(Path(entry.path))
                                continue
                            if not entry.is_file():
                                continue
                            name = entry.name
                            dot_idx = name.rfind(".")
                            if dot_idx == -1:
                                continue
                            ext = name[dot_idx:].lower()
                            stem = name[:dot_idx]
                            stem_key = stem.lower()

                            if ext in SUPPORTED_RAW_EXTENSIONS:
                                if stem_key not in raw_index:
                                    raw_index[stem_key] = (Path(entry.path), entry.stat().st_size)
                            elif ext in SUPPORTED_JPG_EXTENSIONS:
                                size = entry.stat().st_size
                                jpg_entries.append((Path(entry.path), size))
                        except (PermissionError, OSError):
                            continue
            except Exception as e:
                if current_dir == target_dir:
                    raise OSError(f"读取目录失败: {e}")
                continue

            matched_raw_keys: Set[str] = set()
            for jpg_path, size_bytes in jpg_entries:
                stem_key = jpg_path.stem.lower()
                raw_entry = raw_index.get(stem_key)
                paired_raw = raw_entry[0] if raw_entry else None
                if raw_entry:
                    matched_raw_keys.add(stem_key)

                items.append(ImageItem(
                    stem=jpg_path.stem,
                    jpg_path=jpg_path,
                    raw_path=paired_raw,
                    file_size_bytes=size_bytes,
                ))

            # 支持纯 RAW 相册：未配对到 JPG 的 RAW 文件独立生成 ImageItem
            for stem_key, (raw_path, raw_size) in raw_index.items():
                if stem_key not in matched_raw_keys:
                    items.append(ImageItem(
                        stem=raw_path.stem,
                        jpg_path=raw_path,
                        raw_path=raw_path,
                        file_size_bytes=raw_size,
                    ))

        items.sort(key=lambda x: (x.stem, str(x.jpg_path)))
        return items
