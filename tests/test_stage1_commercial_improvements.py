"""第一阶段商业化改进回归测试：人工同组多选、并发分析取消与 ETA、待复核入口、异步导出与显式撤销"""
import time
from pathlib import Path
from PIL import Image
import pytest
from PySide6.QtWidgets import QApplication

from core.analysis_worker_pool import recommended_worker_count, format_eta, PARALLEL_MIN_PHOTOS
from core.data_models import ImageItem, BurstGroup, FaceMetric
from core.dispatcher import PhotoDispatcher
from core.ranker import PhotoRanker
from learner.photo_feedback import PhotoFeedbackStore
from ui.main_window import MainWindow, AnalysisWorker, ExportWorker


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    from utils.i18n import i18n
    from utils.preview_cache import PreviewCache
    monkeypatch.setattr("ui.main_window.PhotoFeedbackStore", lambda: PhotoFeedbackStore(tmp_path / "feedback.json"))
    cache = PreviewCache(tmp_path / "previews")
    monkeypatch.setattr("ui.widgets.comparison_view.preview_cache", cache)
    monkeypatch.setattr("ui.preview_loader.preview_cache", cache)
    monkeypatch.setattr(i18n, "_config_file", tmp_path / "settings.json")
    prev_lang = i18n.language
    i18n.language = "zh"
    yield
    i18n.language = prev_lang


def _make_jpg(path: Path, color=(60, 80, 100)):
    Image.new("RGB", (60, 80), color).save(path)
    return path


def test_manual_multipick_while_ai_stays_single_pick(qapp, tmp_path):
    """AI 自动推荐每组最多 1 张；人工点击可同组多选，取消单张不影响同组其他精选"""
    items = []
    for i in range(3):
        p = _make_jpg(tmp_path / f"MP_{i}.jpg", (30 + i * 30, 50, 70))
        it = ImageItem(
            stem=p.stem,
            jpg_path=p,
            quality_state="pass",
            primary_face=FaceMetric(sharpness=100 - i * 5, eye_openness=0.9),
        )
        items.append(it)

    group = BurstGroup("G_MP", items)
    PhotoRanker().rank_group(group)
    # AI 自动推荐严格最多 1 张
    assert len(group.selected_items) == 1
    assert group.selected_items == [items[0]]

    window = MainWindow()
    window.items = items
    window.groups = [group]
    window._refresh_group_list()
    window.group_list.setCurrentRow(0)

    # 人工追加选择第 2 张：第 1 张和第 2 张同时保留
    window._on_item_toggle_requested(items[1].stem)
    assert group.selected_items == [items[0], items[1]]

    # 人工取消第 1 张：仅取消第 1 张，第 2 张依然保留
    window._on_item_toggle_requested(items[0].stem)
    assert group.selected_items == [items[1]]

    # 人工取消最后一张精选：整组归零，AI 不自动补选第 3 张
    window._on_item_toggle_requested(items[1].stem)
    assert group.selected_items == []
    window.close()


def test_parallel_pool_helpers_and_analysis_cancel(qapp, tmp_path):
    """验证并发进程数边界、ETA 格式化以及分析取消按钮状态"""
    assert recommended_worker_count(1) == 1
    assert recommended_worker_count(PARALLEL_MIN_PHOTOS - 1) == 1
    assert 1 <= recommended_worker_count(500) <= 4

    assert format_eta(-1) == "--:--"
    assert format_eta(0.2) == "<1s"
    assert format_eta(84) == "01:24"
    assert format_eta(3665) == "1:01:05"

    window = MainWindow()
    window.setup_view.set_analyzing(True, "正在分析 10/100 · 预计剩余 00:45", 15, allow_cancel=True)
    assert not window.setup_view.btn_cancel_analysis.isHidden()
    assert window.setup_view.lbl_progress_desc.text() == "正在分析 10/100 · 预计剩余 00:45"

    cancelled_signals = []
    window.setup_view.cancel_analysis_clicked.connect(lambda: cancelled_signals.append(True))
    window.setup_view.btn_cancel_analysis.click()
    assert cancelled_signals == [True]
    assert not window.setup_view.btn_cancel_analysis.isEnabled()

    # 模拟取消完成回调，界面恢复就绪
    window._on_analysis_cancelled()
    assert window.setup_view.btn_cancel_analysis.isHidden()
    assert window.setup_view.btn_start.isEnabled()

    # 验证 AnalysisWorker 预设取消后立即发射 cancelled 而不产出 finished
    p = _make_jpg(tmp_path / "C_0.jpg")
    worker = AnalysisWorker([ImageItem("C_0", p)], keep_mode=1, dynamic_keep=False)
    worker.cancel()
    fired = []
    worker.cancelled.connect(lambda: fired.append("cancelled"))
    worker.finished_analysis.connect(lambda *a: fired.append("finished"))
    worker.run()
    assert fired == ["cancelled"]
    window.close()


def test_sidebar_review_bucket_and_top_badge(qapp, tmp_path):
    """验证侧边栏“待复核”一级入口与顶栏 badge_review 同步及筛选正确"""
    p_pass = _make_jpg(tmp_path / "R_PASS.jpg")
    p_rev = _make_jpg(tmp_path / "R_REV.jpg")
    p_fail = _make_jpg(tmp_path / "R_FAIL.jpg")

    it_pass = ImageItem("R_PASS", p_pass, quality_state="pass", is_selected=True, final_score=90.0)
    it_rev = ImageItem("R_REV", p_rev, quality_state="review", quality_reasons=["发丝遮眼"], final_score=70.0)
    it_fail = ImageItem("R_FAIL", p_fail, quality_state="failed", is_vetoed=True, veto_reason="坏损文件", final_score=0.0)

    window = MainWindow()
    group = BurstGroup("G1", [it_pass, it_rev, it_fail])
    window._on_analysis_finished([it_pass, it_rev, it_fail], [group])

    assert window.badge_review.text() == "待复核: 1"
    assert window.scenario_filter.card_review.badge.text() == "1 张"
    assert window.scenario_filter.card_vetoed.badge.text() == "1 张"

    # 点击侧边栏“待复核” (id=3)
    window.scenario_filter.set_current_row(3)
    assert window.current_filter_mode == "review"
    assert [c.item.stem for c in window.comp_view.cards] == ["R_REV"]
    window.close()


def test_async_export_worker_custom_dir_and_undo_button(qapp, tmp_path):
    """验证后台 ExportWorker 异步导出、自定义目标目录、进度回调及撤销按钮显隐"""
    src = _make_jpg(tmp_path / "EXP_1.jpg")
    raw = tmp_path / "EXP_1.ARW"
    raw.write_bytes(b"RAWDATA")
    item = ImageItem("EXP_1", src, raw_path=raw, is_selected=True)

    custom_dest = tmp_path / "CustomOut"
    progress_events = []
    finished_events = []

    worker = ExportWorker([item], target_dir=custom_dest, folder_name="", export_jpg=True, export_raw=True)
    worker.progress.connect(lambda c, t, s: progress_events.append((c, t, s)))
    worker.finished_export.connect(lambda j, r, d: finished_events.append((j, r, d)))
    worker.run()

    assert progress_events == [(1, 1, "EXP_1")]
    assert len(finished_events) == 1
    jpg_cnt, raw_cnt, dest_dir = finished_events[0]
    assert (jpg_cnt, raw_cnt) == (1, 1)
    assert dest_dir == custom_dest
    assert (custom_dest / "EXP_1.jpg").exists()
    assert (custom_dest / "EXP_1.ARW").exists()
    assert src.exists() and raw.exists()

    # 校验可安全撤销自定义目录导出
    assert PhotoDispatcher.undo(custom_dest) == (1, 1)
    assert not (custom_dest / "EXP_1.jpg").exists()
    assert src.exists()
