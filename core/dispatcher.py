"""
非破坏性文件分流与安全归档执行器 (Photo Dispatcher & Archive Engine)
负责将选中的 JPG 及其配对的 RAW 文件批量归档至 _精选 目录，并生成防误操作的撤销清单
"""

import json
import hashlib
import shutil
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Callable

from core.data_models import ImageItem


class DispatchMode(str, Enum):
    MOVE = "move"  # 仅供显式请求移动的调用者使用
    COPY = "copy"  # 复制 (保留原文件完全不动)


class PhotoDispatcher:
    """照片分流归档执行器"""

    @staticmethod
    def dispatch(
        items: List[ImageItem],
        target_dir: Optional[str | Path] = None,
        mode: DispatchMode = DispatchMode.COPY,
        folder_name: str = "_精选",
        export_jpg: bool = True,
        export_raw: bool = True,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> Tuple[int, int, Path]:
        """
        执行精选照片及其配对 RAW 文件的归档分流。

        :param items: 已分析并标记 is_selected 的照片列表
        :param target_dir: 目标父目录 (若为 None，则取首张照片所在目录)
        :param mode: 移动或复制
        :param folder_name: 精选子文件夹名称 (为空字符串时直接写入 target_dir)
        :param export_jpg: 是否导出 JPG 照片 (默认 True)
        :param export_raw: 是否导出 RAW 底片 (默认 True)
        :param progress_callback: 可选进度回调 (current_idx, total_count, stem)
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

        dest_dir = (base_dir / folder_name) if folder_name else base_dir
        dest_dir.mkdir(parents=True, exist_ok=True)

        manifest_entries: List[Dict[str, str]] = []
        jpg_count = 0
        raw_count = 0
        total_selected = len(selected_items)

        for idx, it in enumerate(selected_items, start=1):
            manifest_entry = {
                "stem": it.stem,
                "original_jpg": "",
                "target_jpg": "",
                "original_raw": "",
                "target_raw": "",
                "mode": mode.value
            }

            is_raw_only = bool(it.raw_path and it.jpg_path and it.jpg_path.resolve() == it.raw_path.resolve())

            # 1. 处理 JPG 文件 (若开启 export_jpg 且非纯 RAW 条目)
            if not is_raw_only and export_jpg and it.jpg_path and it.jpg_path.exists():
                src_jpg = it.jpg_path
                dst_jpg = dest_dir / src_jpg.name
                dst_jpg = PhotoDispatcher._resolve_duplicate_name(dst_jpg)

                manifest_entry["original_jpg"] = str(src_jpg.resolve())
                manifest_entry["target_jpg"] = str(dst_jpg.resolve())

                if mode == DispatchMode.MOVE:
                    shutil.move(src_jpg, dst_jpg)
                else:
                    shutil.copy2(src_jpg, dst_jpg)

                if mode == DispatchMode.MOVE:
                    it.jpg_path = dst_jpg
                else:
                    manifest_entry['sha256_jpg'] = PhotoDispatcher._sha256(dst_jpg)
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

                if mode == DispatchMode.MOVE:
                    it.raw_path = dst_raw
                else:
                    manifest_entry['sha256_raw'] = PhotoDispatcher._sha256(dst_raw)
                raw_count += 1

            if manifest_entry["original_jpg"] or manifest_entry["original_raw"]:
                manifest_entries.append(manifest_entry)

            if progress_callback is not None:
                try:
                    progress_callback(idx, total_selected, it.stem)
                except Exception:
                    pass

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

        operations = []
        for entry in data.get("entries", []):
            mode = entry.get('mode', data.get('mode', 'move'))
            if mode not in ('copy', 'move'):
                raise ValueError('不支持的撤销记录类型')
            for kind in ('jpg', 'raw'):
                if not entry.get('target_' + kind):
                    continue
                target = Path(entry['target_' + kind])
                original = Path(entry['original_' + kind])
                # A manifest must never authorize deleting unrelated files.
                if (target.is_symlink() or target.resolve().parent != target_path.resolve()
                        or target.resolve() == original.resolve()):
                    raise ValueError('撤销记录的文件位置无效')
                if not target.exists():
                    continue
                if mode == 'copy':
                    checksum = entry.get('sha256_' + kind)
                    if not checksum or PhotoDispatcher._sha256(target) != checksum:
                        raise ValueError('导出副本已修改，已保留；请手动处理：' + target.name)
                elif original.exists():
                    raise FileExistsError('原位置已有文件，已停止撤销以避免覆盖：' + original.name)
                operations.append((kind, mode, target, original))
        # Validate every entry before changing any files.
        for kind, mode, target, original in operations:
            if mode == 'copy':
                target.unlink()
            else:
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(target, original)
            restored_jpg += kind == 'jpg'
            restored_raw += kind == 'raw'

        # 清除清单文件
        manifest_path.unlink(missing_ok=True)
        return restored_jpg, restored_raw

    @staticmethod
    def _sha256(path: Path) -> str:
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()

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
