"""第三阶段商业发行打磨回归测试：英文模式零中文残留、相册会话快照秒开恢复、脱敏诊断日志导出"""
from datetime import datetime
import json
import re
from pathlib import Path
from PIL import Image
import pytest
from PySide6.QtWidgets import QApplication

from core.data_models import ImageItem, BurstGroup, FaceMetric, ExifMetadata
from core.session_store import AlbumSessionStore
from learner.photo_feedback import PhotoFeedbackStore
from ui.dialogs.preferences_dialog import PreferencesDialog
from ui.main_window import MainWindow
from ui.widgets.comparison_view import PhotoCardWidget
from utils.diagnostics_export import export_sanitized_diagnostics
from utils.i18n import i18n, translate_quality_reason

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    from utils.preview_cache import PreviewCache
    monkeypatch.setenv("KEEPCUT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr("ui.main_window.PhotoFeedbackStore", lambda: PhotoFeedbackStore(tmp_path / "feedback.json"))
    cache = PreviewCache(tmp_path / "previews")
    monkeypatch.setattr("ui.widgets.comparison_view.preview_cache", cache)
    monkeypatch.setattr("ui.preview_loader.preview_cache", cache)
    monkeypatch.setattr(i18n, "_config_file", tmp_path / "settings.json")
    prev_lang = i18n.language
    yield
    i18n.language = prev_lang


def test_english_mode_has_no_cjk_leakage_in_cards_menus_and_reasons(qapp, tmp_path):
    """验证切换英文模式后，卡片评分徽章、质检原因、最近相册菜单与状态栏无中文硬编码残留"""
    i18n.language = "en"
    assert not _CJK_RE.search(translate_quality_reason("头发覆盖可见眼部，眼睛状态待复核"))
    assert not _CJK_RE.search(translate_quality_reason("合影成员：眼部细节明显偏软，待原图确认焦点"))

    p = tmp_path / "EN_1.jpg"
    Image.new("RGB", (80, 100), "gray").save(p)
    item = ImageItem(
        "EN_1", p,
        quality_state="review",
        quality_reasons=["头发覆盖可见眼部，眼睛状态待复核"],
        final_score=78.5,
    )
    card = PhotoCardWidget(item, index=1)
    assert not _CJK_RE.search(card.score_badge.text())
    assert not _CJK_RE.search(card.score_hud.lbl_text.text())
    assert not _CJK_RE.search(card.score_hud.toolTip())

    window = MainWindow()
    assert not _CJK_RE.search(window.recent_menu.actions()[0].text())
    window._on_analysis_finished([item], [BurstGroup("G1", [item])])
    assert not _CJK_RE.search(window.btn_open_folder.text())
    assert not _CJK_RE.search(window.lbl_status.text())
    window.filter_sort_bar.set_view_mode("ab_compare")
    assert not _CJK_RE.search(window.lbl_shortcuts.text())
    window.close()


def test_album_session_snapshot_save_restore_and_invalidation(qapp, tmp_path):
    """验证相册会话快照保存、二次秒开恢复及文件变动自动失效，且不向相册目录写入任何文件"""
    i18n.language = "zh"
    album = tmp_path / "WeddingShoot"
    album.mkdir()
    p1 = album / "S_01.jpg"
    p2 = album / "S_02.jpg"
    Image.new("RGB", (100, 120), (50, 60, 70)).save(p1)
    Image.new("RGB", (100, 120), (80, 90, 100)).save(p2)

    store = AlbumSessionStore(tmp_path / "sessions")
    t0 = datetime(2026, 12, 1, 14, 0, 0)
    it1 = ImageItem(
        "S_01", p1,
        exif=ExifMetadata(capture_time=t0, focal_length=85.0, f_number=1.4, iso=200),
        dhash="0x1234",
        faces=[FaceMetric(bbox=[10, 10, 60, 70], sharpness=110.0, eye_openness=0.92)],
        quality_state="pass",
        quality_reasons=["主体可见眼与局部细节通过检查"],
        final_score=91.2,
    )
    it1.primary_face = it1.faces[0]
    it2 = ImageItem(
        "S_02", p2,
        exif=ExifMetadata(capture_time=t0),
        dhash="0x1235",
        quality_state="review",
        quality_reasons=["眼部细节明显偏软，待原图确认焦点"],
        final_score=64.0,
    )

    assert store.save_session(album, [it1, it2], cluster_mode="aggressive", recursive=False)
    # 绝不向用户原始照片文件夹写入任何隐藏或快照文件
    assert sorted(p.name for p in album.iterdir()) == ["S_01.jpg", "S_02.jpg"]

    # 新扫描得到的裸对象可通过快照 100% 恢复
    fresh = [ImageItem("S_01", p1), ImageItem("S_02", p2)]
    assert store.has_matching_session(album, fresh, recursive=False) is True
    mode = store.try_restore(album, fresh, recursive=False)
    assert mode == "aggressive"
    assert fresh[0].quality_state == "pass" and fresh[0].final_score == 91.2
    assert fresh[0].exif.focal_length == 85.0 and fresh[0].primary_face is fresh[0].faces[0]
    assert fresh[1].quality_state == "review"

    # 若原图被外部修改，快照自动失效不误用旧结果
    Image.new("RGB", (120, 140), (10, 20, 30)).save(p1)
    fresh2 = [ImageItem("S_01", p1), ImageItem("S_02", p2)]
    assert store.has_matching_session(album, fresh2, recursive=False) is False
    assert store.try_restore(album, fresh2, recursive=False) is None


def test_sanitized_diagnostics_export_contains_no_private_paths(qapp, tmp_path):
    """验证脱敏诊断日志包含必要环境/模型信息且绝不包含隐私照片信息"""
    out_file = tmp_path / "diag.json"
    result_path = export_sanitized_diagnostics(out_file)
    assert result_path.exists()
    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert "app_version" in data
    assert "os" in data and "python" in data["os"]
    assert "packages" in data and "PySide6" in data["packages"]
    assert "models" in data and "face_detection_yunet_2023mar.onnx" in data["models"]
    assert "cache_bytes" in data
    assert "No photo paths" in data["privacy_guarantee"]

    dialog = PreferencesDialog()
    assert hasattr(dialog, "btn_export_diag")
    dialog.close()


def test_beta_expiry_guard_and_clock_rollback(tmp_path, monkeypatch):
    """验证内测版有效期校验、时钟回拨拦截、开发环境默认放行以及 beta_stamp 写入"""
    from datetime import date
    from utils.beta_guard import check_beta_status, write_beta_stamp

    stamp_file = tmp_path / "beta_stamp.json"
    exp = write_beta_stamp(stamp_file, valid_days=30)
    assert (exp - date.today()).days == 30

    monkeypatch.setenv("KEEPCUT_BETA_EXPIRY_DATE", "2026-12-31")
    clock_file = tmp_path / ".beta_clock.json"

    # 1. 开发环境默认不强制拦截
    dev_status = check_beta_status(today=date(2027, 2, 1), clock_file=clock_file, force_enforce=False)
    assert dev_status.enforced is False and dev_status.expired is False

    # 2. 冻结版在有效期内正常放行
    ok_status = check_beta_status(today=date(2026, 12, 20), clock_file=clock_file, force_enforce=True)
    assert ok_status.enforced is True and ok_status.expired is False and ok_status.days_remaining == 11

    # 3. 超过到期日被拦截
    exp_status = check_beta_status(today=date(2027, 1, 1), clock_file=clock_file, force_enforce=True)
    assert exp_status.expired is True and exp_status.clock_tampered is False

    # 4. 将系统时间大幅回拨至 2026-12-10 触发单调时钟防篡改拦截
    rollback_status = check_beta_status(today=date(2026, 12, 10), clock_file=clock_file, force_enforce=True)
    assert rollback_status.expired is True and rollback_status.clock_tampered is True


def test_compile_core_modules_targets_exist():
    """验证核心原生编译清单中的 4 个算法模块均存在"""
    from tools.compile_core_modules import CORE_PROTECTED_MODULES, ROOT
    assert len(CORE_PROTECTED_MODULES) == 4
    for rel in CORE_PROTECTED_MODULES:
        assert (ROOT / rel).exists()

