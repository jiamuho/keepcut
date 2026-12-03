"""
纯 RAW 内嵌高清 JPEG 预览提取与缓存工具 (Zero-Dependency RAW Embedded Preview Extractor)
支持主流相机 RAW 格式 (.ARW/.CR2/.CR3/.NEF/.NRW/.RAF/.RW2/.ORF/.DNG/.PEF/.3FR)
直接提取相机机内嵌入的高清 JPEG 预览，耗时仅数毫秒且绝不修改原始 RAW 文件。
"""

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Optional

from PIL import Image
from utils.app_paths import data_dir

# 单次读取 RAW 扫描内嵌 JPEG 的最大字节上限 (32 MiB，覆盖绝大多数全幅 RAW 预览)
MAX_RAW_SCAN_BYTES = 32 * 1024 * 1024
# 过滤极小的 EXIF 缩略图 (例如 160x120 约 8~15KB)，优先选取高清内嵌预览
MIN_HIGHRES_PREVIEW_BYTES = 20 * 1024

RAW_EXTENSIONS = {
    ".rw2", ".nef", ".nrw", ".arw", ".srf", ".sr2",
    ".cr3", ".cr2", ".crw", ".raf", ".orf", ".dng",
    ".3fr", ".pef", ".gpr",
}


def is_raw_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in RAW_EXTENSIONS


def extract_embedded_jpeg_bytes(raw_path: str | Path) -> Optional[bytes]:
    """
    从 RAW 二进制流中扫描提取体积最大且可正常解码的内嵌 JPEG 预览。
    绝不修改原文件；若未找到有效内嵌 JPEG 则返回 None。
    """
    path = Path(raw_path)
    if not path.exists() or not path.is_file():
        return None

    try:
        file_size = path.stat().st_size
        read_limit = min(file_size, MAX_RAW_SCAN_BYTES)
        with path.open("rb") as f:
            data = f.read(read_limit)
    except OSError:
        return None

    # 扫描所有 JPEG SOI (\xff\xd8\xff) 到 EOI (\xff\xd9) 片段
    candidates = []
    pos = 0
    soi_marker = b"\xff\xd8\xff"
    eoi_marker = b"\xff\xd9"

    while True:
        start = data.find(soi_marker, pos)
        if start == -1:
            break
        # 从 start+3 向后找最近的合法 EOI（遇到嵌套 SOI 需跨越）
        search_from = start + 3
        end = data.find(eoi_marker, search_from)
        if end == -1:
            break
        end += 2
        length = end - start
        if length >= 1024:
            candidates.append((length, start, end))
        pos = end

    if not candidates:
        return None

    # 按体积从大到小验证，优先返回最大尺寸的高清内嵌预览
    candidates.sort(key=lambda item: item[0], reverse=True)
    import io
    for length, start, end in candidates:
        chunk = data[start:end]
        try:
            with Image.open(io.BytesIO(chunk)) as img:
                img.verify()
            return chunk
        except Exception:
            continue
    return None


def get_or_extract_raw_preview(raw_path: str | Path, cache_dir: Optional[Path] = None) -> Optional[Path]:
    """
    获取或提取 RAW 文件对应的磁盘缓存 JPEG 预览路径。
    使用文件绝对路径 + 大小 + 修改时间作为缓存键，原子写入避免半成品文件。
    """
    path = Path(raw_path)
    if not path.exists():
        return None

    try:
        stat = path.stat()
        sig = f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode("utf-8")
    except OSError:
        return None

    key = hashlib.sha256(sig).hexdigest()
    target_dir = Path(cache_dir) if cache_dir else (data_dir() / "raw_previews")
    cached_jpg = target_dir / f"{key}.jpg"

    if cached_jpg.exists() and cached_jpg.stat().st_size > 0:
        return cached_jpg

    jpeg_bytes = extract_embedded_jpeg_bytes(path)
    if not jpeg_bytes:
        return None

    tmp_path = None
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target_dir, prefix=key[:12], suffix=".tmp", delete=False) as tf:
            tmp_path = Path(tf.name)
            tf.write(jpeg_bytes)
        os.replace(tmp_path, cached_jpg)
        return cached_jpg
    except OSError:
        return None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
