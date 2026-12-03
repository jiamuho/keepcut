"""
相册分析会话快照持久化存储 (Album Session Snapshot Store)
将已分析相册的 EXIF、质检状态、人脸指标与 dHash 保存至应用私有数据目录，
二次打开同一相册且文件未变更时，可直接秒级恢复选片工作台，无需重复分析。
绝不向用户原始照片文件夹写入任何隐藏文件。
"""

from dataclasses import asdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Dict, List, Optional, Tuple

from core.data_models import ExifMetadata, FaceMetric, ImageItem
from utils.app_paths import data_dir

SESSION_VERSION = 1


class AlbumSessionStore:
    """按目录签名存储与恢复相册分析结果快照"""

    def __init__(self, directory: Optional[Path] = None):
        self.directory = Path(directory) if directory else (data_dir() / "sessions")

    @staticmethod
    def _session_key(folder: Path, recursive: bool) -> str:
        raw = f"{SESSION_VERSION}|{folder.resolve()}|{int(bool(recursive))}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _session_path(self, folder: Path, recursive: bool) -> Path:
        return self.directory / f"{self._session_key(folder, recursive)}.json"

    @staticmethod
    def _file_signature(path: Path) -> Tuple[int, int]:
        st = path.stat()
        return (st.st_size, st.st_mtime_ns)

    @staticmethod
    def _serialize_item(item: ImageItem, folder: Path) -> Optional[dict]:
        try:
            rel = str(item.jpg_path.resolve().relative_to(folder.resolve()))
            size, mtime_ns = AlbumSessionStore._file_signature(item.jpg_path)
        except Exception:
            return None

        exif_dict = asdict(item.exif) if item.exif else {}
        if isinstance(exif_dict.get("capture_time"), datetime):
            exif_dict["capture_time"] = exif_dict["capture_time"].isoformat()

        faces_list = [asdict(f) for f in item.faces]
        primary_idx = -1
        if item.primary_face is not None:
            for idx, f in enumerate(item.faces):
                if f is item.primary_face:
                    primary_idx = idx
                    break

        return {
            "rel_path": rel,
            "size": size,
            "mtime_ns": mtime_ns,
            "exif": exif_dict,
            "dhash": item.dhash,
            "faces": faces_list,
            "primary_idx": primary_idx,
            "primary_face": asdict(item.primary_face) if (item.primary_face and primary_idx == -1) else None,
            "is_back_view": item.is_back_view,
            "is_group_photo": item.is_group_photo,
            "global_sharpness": item.global_sharpness,
            "aesthetic_score": item.aesthetic_score,
            "is_vetoed": item.is_vetoed,
            "veto_reason": item.veto_reason,
            "final_score": item.final_score,
            "rotation_angle": item.rotation_angle,
            "quality_state": item.quality_state,
            "quality_reasons": list(item.quality_reasons),
            "quality_evidence": dict(item.quality_evidence),
            "content_id": item.content_id,
            "display_size": list(item.display_size),
        }

    def save_session(self, folder: Path, items: List[ImageItem], cluster_mode: str = "standard", recursive: bool = False) -> bool:
        """原子保存相册分析快照 (写入失败静默降级，不影响主流程)"""
        entries: Dict[str, dict] = {}
        for it in items:
            record = self._serialize_item(it, folder)
            if record is not None:
                entries[record["rel_path"]] = record

        payload = {
            "version": SESSION_VERSION,
            "cluster_mode": cluster_mode,
            "recursive": bool(recursive),
            "saved_at": datetime.now().isoformat(),
            "entries": entries,
        }

        target = self._session_path(folder, recursive)
        tmp_path = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.directory,
                prefix=target.stem[:12], suffix=".tmp", delete=False
            ) as tf:
                tmp_path = Path(tf.name)
                json.dump(payload, tf, ensure_ascii=False)
            os.replace(tmp_path, target)
            return True
        except OSError:
            return False
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def try_restore(self, folder: Path, items: List[ImageItem], recursive: bool = False) -> Optional[str]:
        """
        检查是否存在与当前扫描文件 100% 匹配的会话快照。
        若完全匹配，将缓存的分析指标回填至 items 并返回上次使用的 cluster_mode；否则返回 None。
        """
        if not items:
            return None
        target = self._session_path(folder, recursive)
        if not target.exists():
            return None
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != SESSION_VERSION:
                return None
            entries = data.get("entries", {})
            if not isinstance(entries, dict) or len(entries) < len(items):
                return None

            matched: List[Tuple[ImageItem, dict]] = []
            for it in items:
                rel = str(it.jpg_path.resolve().relative_to(folder.resolve()))
                rec = entries.get(rel)
                if not isinstance(rec, dict):
                    return None
                size, mtime_ns = self._file_signature(it.jpg_path)
                if rec.get("size") != size or rec.get("mtime_ns") != mtime_ns:
                    return None
                matched.append((it, rec))

            # 所有照片均严格命中，回填分析结果
            for it, rec in matched:
                exif_raw = rec.get("exif") or {}
                ct = exif_raw.get("capture_time")
                capture_dt = datetime.fromisoformat(ct) if isinstance(ct, str) and ct else None
                it.exif = ExifMetadata(
                    capture_time=capture_dt,
                    subsecond=int(exif_raw.get("subsecond", 0)),
                    camera_make=str(exif_raw.get("camera_make", "")),
                    camera_model=str(exif_raw.get("camera_model", "")),
                    lens_model=str(exif_raw.get("lens_model", "")),
                    iso=exif_raw.get("iso"),
                    focal_length=exif_raw.get("focal_length"),
                    exposure_time=exif_raw.get("exposure_time"),
                    f_number=exif_raw.get("f_number"),
                )
                it.dhash = rec.get("dhash")
                it.faces = [FaceMetric(**f) for f in (rec.get("faces") or [])]
                p_idx = rec.get("primary_idx", -1)
                if 0 <= p_idx < len(it.faces):
                    it.primary_face = it.faces[p_idx]
                elif rec.get("primary_face"):
                    it.primary_face = FaceMetric(**rec["primary_face"])
                else:
                    it.primary_face = None
                it.is_back_view = bool(rec.get("is_back_view", False))
                it.is_group_photo = bool(rec.get("is_group_photo", False))
                it.global_sharpness = float(rec.get("global_sharpness", 0.0))
                it.aesthetic_score = float(rec.get("aesthetic_score", 0.0))
                it.is_vetoed = bool(rec.get("is_vetoed", False))
                it.veto_reason = str(rec.get("veto_reason", ""))
                it.final_score = float(rec.get("final_score", 0.0))
                it.rotation_angle = int(rec.get("rotation_angle", 0))
                it.quality_state = str(rec.get("quality_state", "unassessed"))
                it.quality_reasons = list(rec.get("quality_reasons") or [])
                it.quality_evidence = dict(rec.get("quality_evidence") or {})
                it.content_id = str(rec.get("content_id", ""))
                it.display_size = list(rec.get("display_size") or [])

            return str(data.get("cluster_mode", "standard"))
        except Exception:
            return None

    def has_matching_session(self, folder: Path, items: List[ImageItem], recursive: bool = False) -> bool:
        """快速检查当前扫描目录是否命中有效会话快照 (不修改 items)"""
        if not items:
            return False
        target = self._session_path(folder, recursive)
        if not target.exists():
            return False
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            entries = data.get("entries", {})
            if data.get("version") != SESSION_VERSION or not isinstance(entries, dict) or len(entries) < len(items):
                return False
            for it in items:
                rel = str(it.jpg_path.resolve().relative_to(folder.resolve()))
                rec = entries.get(rel)
                if not isinstance(rec, dict):
                    return False
                size, mtime_ns = self._file_signature(it.jpg_path)
                if rec.get("size") != size or rec.get("mtime_ns") != mtime_ns:
                    return False
            return True
        except Exception:
            return False
