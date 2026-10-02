"""
非破坏性文件分流与安全归档执行器 (Photo Dispatcher & Archive Engine)
负责将选中的 JPG 及其配对的 RAW 文件批量归档至 _精选 目录，并生成防误操作的撤销清单
"""

import json
import shutil
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import List, Dict, Optional, Tuple

from core.data_models import ImageItem


class DispatchMode(str, Enum):
    MOVE = "move"  # 移动 (默认，不占用多余硬盘空间)
    COPY = "copy"  # 复制 (保留原文件完全不动)


class PhotoDispatcher:
    """照片分流归档执行器"""

    @staticmethod
    def dispatch(
        items: List[ImageItem],
        target_dir: Optional[str | Path] = None,
        mode: DispatchMode = DispatchMode.MOVE,
        folder_name: str = "_精选",
        export_jpg: bool = True,
        export_raw: bool = True
    ) -> Tuple[int, int, Path]:
        """
        执行精选照片及其配对 RAW 文件的归档分流。

        :param items: 已分析并标记 is_selected 的照片列表
        :param target_dir: 目标父目录 (若为 None，则取首张照片所在目录)
        :param mode: 移动或复制
        :param folder_name: 精选子文件夹名称
        :param export_jpg: 是否导出 JPG 照片 (默认 True)
        :param export_raw: 是否导出 RAW 底片 (默认 True)
        :return: (精选JPG数量, 联动RAW数量, 精选文件夹路径)
        """
        selected_items = [it for it in items if it.is_selected]
        if not selected_items:
            return 0, 0, Path()

        # 确定目标目录
        if target_dir is None:
            base_dir = selected_items[0].jpg_path.parent
        else:
            base_dir = Path(target_dir)

        dest_dir = base_dir / folder_name
        dest_dir.mkdir(parents=True, exist_ok=True)

        manifest_entries: List[Dict[str, str]] = []
        jpg_count = 0
        raw_count = 0

        for it in selected_items:
            manifest_entry = {
                "stem": it.stem,
                "original_jpg": "",
                "target_jpg": "",
                "original_raw": "",
                "target_raw": "",
                "mode": mode.value
            }

            # 1. 处理 JPG 文件 (若开启 export_jpg)
            if export_jpg and it.jpg_path and it.jpg_path.exists():
                src_jpg = it.jpg_path
                dst_jpg = dest_dir / src_jpg.name
                dst_jpg = PhotoDispatcher._resolve_duplicate_name(dst_jpg)

                manifest_entry["original_jpg"] = str(src_jpg.resolve())
                manifest_entry["target_jpg"] = str(dst_jpg.resolve())

                if mode == DispatchMode.MOVE:
                    shutil.move(src_jpg, dst_jpg)
                else:
                    shutil.copy2(src_jpg, dst_jpg)

                it.jpg_path = dst_jpg
                jpg_count += 1

            # 2. 联动处理配对 RAW 文件 (若开启 export_raw)
            if export_raw and it.raw_path and it.raw_path.exists():
                src_raw = it.raw_path
                dst_raw = dest_dir / src_raw.name
                dst_raw = PhotoDispatcher._resolve_duplicate_name(dst_raw)

                manifest_entry["original_raw"] = str(src_raw.resolve())
                manifest_entry["target_raw"] = str(dst_raw.resolve())

                if mode == DispatchMode.MOVE:
                    shutil.move(src_raw, dst_raw)
                else:
                    shutil.copy2(src_raw, dst_raw)

                it.raw_path = dst_raw
                raw_count += 1

            if manifest_entry["original_jpg"] or manifest_entry["original_raw"]:
                manifest_entries.append(manifest_entry)

        # 3. 写入撤销清单 (Undo Manifest)，保障数据安全
        manifest_path = dest_dir / ".keepcut_undo_manifest.json"
        manifest_data = {
            "created_at": datetime.now().isoformat(),
            "mode": mode.value,
            "total_jpg": jpg_count,
            "total_raw": raw_count,
            "entries": manifest_entries
        }
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, ensure_ascii=False, indent=2)

        return jpg_count, raw_count, dest_dir

    @staticmethod
    def undo(dest_dir: str | Path) -> Tuple[int, int]:
        """
        一键撤回分流：依据清单文件将所有移入 _精选 的 JPG 与 RAW 文件原路还原。
        """
        target_path = Path(dest_dir)
        manifest_path = target_path / ".keepcut_undo_manifest.json"
        if not manifest_path.exists():
            # 兼容旧版本清单文件
            manifest_path = target_path / ".glint_undo_manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"未找到归档撤销清单: {manifest_path}")

        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        restored_jpg = 0
        restored_raw = 0

        for entry in data.get("entries", []):
            if entry.get("target_jpg"):
                tgt_jpg = Path(entry["target_jpg"])
                orig_jpg = Path(entry["original_jpg"])
                if tgt_jpg.exists():
                    orig_jpg.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(tgt_jpg, orig_jpg)
                    restored_jpg += 1

            if entry.get("target_raw"):
                tgt_raw = Path(entry["target_raw"])
                orig_raw = Path(entry["original_raw"])
                if tgt_raw.exists():
                    orig_raw.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(tgt_raw, orig_raw)
                    restored_raw += 1

        # 清除清单文件
        manifest_path.unlink(missing_ok=True)
        return restored_jpg, restored_raw

    @staticmethod
    def _resolve_duplicate_name(target_path: Path) -> Path:
        """如果目标路径已存在，自动添加 _1, _2 后缀防冲突"""
        if not target_path.exists():
            return target_path

        stem = target_path.stem
        suffix = target_path.suffix
        parent = target_path.parent
        counter = 1

        while True:
            candidate = parent / f"{stem}_{counter}{suffix}"
            if not candidate.exists():
                return candidate
            counter += 1
