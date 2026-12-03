"""第二阶段专业摄影工作流回归测试：纯 RAW 预览与递归扫描、100% 验焦与全屏扫片、XMP 无损导出、EXIF 参数条与选片撤销栈"""
import hashlib
import io
from pathlib import Path
from PIL import Image
import pytest
from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from core.data_models import ImageItem, BurstGroup, FaceMetric, ExifMetadata
from core.dispatcher import PhotoDispatcher
from core.file_scanner import FileScanner
from core.xmp_exporter import XmpExporter
from learner.photo_feedback import PhotoFeedbackStore
from ui.main_window import MainWindow, ExportWorker
from ui.widgets.comparison_view import PhotoCardWidget
from ui.widgets.loupe_viewer import LoupeViewerDialog, format_exif_summary
from utils.image_io import ImageIO
from utils.raw_preview import extract_embedded_jpeg_bytes, get_or_extract_raw_preview


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    from utils.i18n import i18n
    from utils.preview_cache import PreviewCache
    monkeypatch.setenv("KEEPCUT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr("ui.main_window.PhotoFeedbackStore", lambda: PhotoFeedbackStore(tmp_path / "feedback.json"))
    cache = PreviewCache(tmp_path / "previews")
    monkeypatch.setattr("ui.widgets.comparison_view.preview_cache", cache)
    monkeypatch.setattr("ui.preview_loader.preview_cache", cache)
    monkeypatch.setattr(i18n, "_config_file", tmp_path / "settings.json")
    prev_lang = i18n.language
    i18n.language = "zh"
    yield
    i18n.language = prev_lang


def _make_fake_raw_with_embedded_jpeg(raw_path: Path, size=(200, 300), color=(90, 120, 150)):
    """构造含标准内嵌 JPEG 预览块的模拟 RAW 文件 (头部填充伪 TIFF 字节 + 内嵌 JPEG)"""
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG", quality=92)
    jpeg_bytes = buf.getvalue()
    raw_bytes = b"II*\x00" + b"\x00" * 512 + jpeg_bytes + b"\x00" * 256
    raw_path.write_bytes(raw_bytes)
    return raw_path


def test_pure_raw_preview_extraction_recursive_scan_and_no_double_copy(tmp_path):
    """验证纯 RAW 内嵌预览提取、子目录递归扫描(自动跳过 _精选)以及导出绝不重复复制"""
    raw_root = _make_fake_raw_with_embedded_jpeg(tmp_path / "PURE_001.ARW", (160, 240))
    sub = tmp_path / "CamB"
    sub.mkdir()
    _make_fake_raw_with_embedded_jpeg(sub / "PURE_002.CR3", (120, 180))
    ignored = tmp_path / "_精选"
    ignored.mkdir()
    Image.new("RGB", (50, 50), "gray").save(ignored / "EXPORTED.jpg")

    # 1. 非递归扫描只找到顶层纯 RAW
    top_items = FileScanner.scan_directory(tmp_path, recursive=False)
    assert [it.stem for it in top_items] == ["PURE_001"]
    assert top_items[0].jpg_path == raw_root and top_items[0].raw_path == raw_root

    # 2. 递归扫描找到子目录纯 RAW，且自动跳过 _精选
    all_items = FileScanner.scan_directory(tmp_path, recursive=True)
    assert [it.stem for it in all_items] == ["PURE_001", "PURE_002"]

    # 3. 提取内嵌高清 JPEG 并安全解码，原 RAW 哈希零变动
    before_hash = hashlib.sha256(raw_root.read_bytes()).hexdigest()
    extracted = extract_embedded_jpeg_bytes(raw_root)
    assert extracted is not None and extracted.startswith(b"\xff\xd8\xff")
    cached_jpg = get_or_extract_raw_preview(raw_root, cache_dir=tmp_path / "raw_cache")
    assert cached_jpg is not None and cached_jpg.exists()
    img = ImageIO.read_cv2(raw_root)
    assert img is not None and img.shape[:2] == (240, 160)
    assert hashlib.sha256(raw_root.read_bytes()).hexdigest() == before_hash

    # 4. 导出纯 RAW 项时只复制 1 份 RAW，不重复复制
    top_items[0].is_selected = True
    jpg_cnt, raw_cnt, dest = PhotoDispatcher.dispatch(top_items, export_jpg=True, export_raw=True)
    assert (jpg_cnt, raw_cnt) == (0, 1)
    assert (dest / "PURE_001.ARW").exists()
    assert not (dest / "PURE_001_1.ARW").exists()


def test_loupe_viewer_100_zoom_eye_anchor_and_auto_advance(qapp, tmp_path):
    """验证 100% 验焦自动居中到眼部坐标、Z 键切换缩放、P/X 键自动推进"""
    items = []
    for i in range(2):
        p = tmp_path / f"L_{i}.jpg"
        Image.new("RGB", (400, 600), (40 + i * 40, 70, 90)).save(p)
        face = FaceMetric(
            bbox=[100, 120, 260, 320],
            landmarks=[[140.0, 180.0], [220.0, 180.0], [180.0, 230.0], [150.0, 270.0], [210.0, 270.0]],
        )
        items.append(ImageItem(
            stem=p.stem,
            jpg_path=p,
            primary_face=face,
            exif=ExifMetadata(focal_length=85.0, f_number=1.4, exposure_time="1/500", iso=200),
            quality_state="pass",
            quality_reasons=["主体可见眼与局部细节通过检查"],
        ))

    dialog = LoupeViewerDialog(items, start_index=0, start_zoom_100=True)
    assert dialog.canvas.is_fit_mode is False
    # 眼部中心 (180/400=0.45, 180/600=0.30)
    assert abs(dialog.canvas._center.x() - 0.45) < 0.01
    assert abs(dialog.canvas._center.y() - 0.30) < 0.01
    assert "85mm · f/1.4 · 1/500s · ISO 200" in dialog.lbl_exif.text()

    # 按 Z 键退出 100% 回到适应屏幕
    dialog.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Z, Qt.NoModifier))
    assert dialog.canvas.is_fit_mode is True

    # 按 P 键发射 pick_toggled 并自动推进到下一张
    picked = []
    dialog.pick_toggled.connect(picked.append)
    dialog.chk_auto_advance.setChecked(True)
    dialog.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_P, Qt.NoModifier))
    assert picked == ["L_0"]
    assert dialog.current_index == 1
    dialog.close()


def test_xmp_sidecar_export_preserves_existing_edits_and_runs_async(qapp, tmp_path):
    """验证 XMP Sidecar 无损导出：正确写入星标与旗标、保留原有 LR 调色参数、原片零改动"""
    jpg = tmp_path / "DSC0001.jpg"
    raw = tmp_path / "DSC0001.ARW"
    Image.new("RGB", (60, 80), "gray").save(jpg)
    raw.write_bytes(b"ORIGINAL_RAW")

    # 预先放一个带有 Lightroom 曝光调色的旧 XMP，验证合并更新不破坏原调色
    existing_xmp = tmp_path / "DSC0001.xmp"
    existing_xmp.write_text(
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" crs:Exposure2012="+0.65" xmp:Rating="0"/>'
        '</rdf:RDF></x:xmpmeta>',
        encoding="utf-8",
    )

    jpg_rej = tmp_path / "DSC0002.jpg"
    Image.new("RGB", (60, 80), "black").save(jpg_rej)

    it_pick = ImageItem("DSC0001", jpg, raw_path=raw, is_selected=True)
    it_rej = ImageItem("DSC0002", jpg_rej, user_excluded=True)

    done = []
    worker = ExportWorker([it_pick, it_rej], xmp_only=True)
    worker.finished_export.connect(lambda p, r, d: done.append((p, r, d)))
    worker.run()

    assert done == [(1, 1, None)]
    pick_xml = existing_xmp.read_text(encoding="utf-8")
    assert 'crs:Exposure2012="+0.65"' in pick_xml
    assert 'xmp:Rating="5"' in pick_xml
    assert 'xmp:Label="Green"' in pick_xml
    assert 'xmpDM:pick="1"' in pick_xml

    rej_xmp = tmp_path / "DSC0002.xmp"
    assert rej_xmp.exists()
    rej_xml = rej_xmp.read_text(encoding="utf-8")
    assert 'xmp:Rating="1"' in rej_xml and 'xmpDM:pick="-1"' in rej_xml
    assert raw.read_bytes() == b"ORIGINAL_RAW"


def test_card_exif_strip_and_selection_undo_stack(qapp, tmp_path):
    """验证卡片 EXIF 拍摄参数微条、P/X 快捷键及 Ctrl+Z 选片操作级撤销栈"""
    p1 = tmp_path / "EX_1.jpg"
    p2 = tmp_path / "EX_2.jpg"
    Image.new("RGB", (80, 100), (60, 60, 60)).save(p1)
    Image.new("RGB", (80, 100), (90, 90, 90)).save(p2)

    it1 = ImageItem(
        "EX_1", p1, quality_state="pass", is_selected=True, final_score=92.0,
        exif=ExifMetadata(focal_length=50.0, f_number=1.8, exposure_time="1/1000", iso=100),
    )
    it2 = ImageItem("EX_2", p2, quality_state="pass", is_selected=False, final_score=85.0)

    card = PhotoCardWidget(it1, index=1)
    assert card.lbl_exif_strip.text() == "50mm · f/1.8 · 1/1000s · ISO 100"
    assert not card.lbl_exif_strip.isHidden()

    window = MainWindow()
    group = BurstGroup("G_EX", [it1, it2])
    window._on_analysis_finished([it1, it2], [group])

    # 移动焦点到第 2 张，按 P 键追加精选，再按 Ctrl+Z 撤销
    window.comp_view.focus_next()
    window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_P, Qt.NoModifier))
    assert it2.is_selected is True and it1.is_selected is True

    window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Z, Qt.ControlModifier))
    assert it2.is_selected is False and it1.is_selected is True

    # 按 X 键排除第 2 张，再按 Ctrl+Z 撤销排除
    window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_X, Qt.NoModifier))
    assert it2.user_excluded is True

    window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Z, Qt.ControlModifier))
    assert it2.user_excluded is False
    window.close()
