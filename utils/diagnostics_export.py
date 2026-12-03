"""
脱敏诊断报告导出工具 (Sanitized Diagnostics Exporter)
用于商业售后与内测排障：仅收集软件版本、操作系统、依赖库版本、CPU 核心数、
模型完整性状态及缓存占用体积，严禁包含任何照片路径、文件名、人脸数据或个人评价。
"""

from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys

from utils.app_paths import APP_VERSION, data_dir, resource_path


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def collect_sanitized_diagnostics() -> dict:
    """收集完全脱敏的运行环境与模型健康状态字典"""
    packages = {}
    for pkg in ("PySide6", "opencv-contrib-python", "mediapipe", "onnxruntime", "onnxruntime-directml", "Pillow", "numpy", "exifread"):
        try:
            packages[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            packages[pkg] = "not-installed"

    manifest_path = resource_path("assets", "models", "portrait", "manifest.json")
    models_status = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for name, spec in manifest.items():
                m_path = manifest_path.parent / name
                models_status[name] = {
                    "present": m_path.exists(),
                    "size_match": m_path.exists() and m_path.stat().st_size == spec.get("size"),
                }
        except Exception as exc:
            models_status["manifest_error"] = type(exc).__name__
    else:
        models_status["manifest_present"] = False

    yunet = resource_path("assets", "models", "face_detection_yunet_2023mar.onnx")
    models_status["face_detection_yunet_2023mar.onnx"] = {"present": yunet.exists()}

    root_data = data_dir()
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "app_version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
        },
        "packages": packages,
        "models": models_status,
        "cache_bytes": {
            "preview_cache": _dir_size_bytes(root_data / "preview_cache"),
            "quality_cache": _dir_size_bytes(root_data / "quality_cache"),
            "raw_previews": _dir_size_bytes(root_data / "raw_previews"),
            "sessions": _dir_size_bytes(root_data / "sessions"),
        },
        "privacy_guarantee": "No photo paths, filenames, images, or user feedback are included.",
    }


def export_sanitized_diagnostics(dest_path: str | Path) -> Path:
    """将脱敏诊断报告写入目标 JSON 文件"""
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    report = collect_sanitized_diagnostics()
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
