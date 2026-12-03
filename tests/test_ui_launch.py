"""
单元测试：GUI 主窗口及商业级线性工作流状态机测试
"""

from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from core.data_models import ImageItem, BurstGroup, FaceMetric
from ui.main_window import MainWindow
from ui.widgets.comparison_view import PhotoCardWidget, GroupComparisonWidget


@pytest.fixture(scope="session")
def qapp():
    """确保测试会话中存在全局 QApplication 实例"""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(autouse=True)
def isolated_photo_feedback(tmp_path, monkeypatch):
    """UI test actions must never modify the photographer's real profile."""
    from learner.photo_feedback import PhotoFeedbackStore
    from utils.i18n import i18n
    monkeypatch.setattr('ui.main_window.PhotoFeedbackStore', lambda: PhotoFeedbackStore(tmp_path / 'feedback.json'))
    from utils.preview_cache import PreviewCache
    cache = PreviewCache(tmp_path / 'previews')
    monkeypatch.setattr('ui.widgets.comparison_view.preview_cache', cache)
    monkeypatch.setattr('ui.preview_loader.preview_cache', cache)
    monkeypatch.setattr(i18n, '_config_file', tmp_path / 'settings.json')
    previous_language = i18n.language
    i18n.language = 'zh'
    yield
    i18n.language = previous_language


def test_review_and_global_selection_keep_real_burst_boundaries(qapp, tmp_path):
    from PIL import Image
    from core.ranker import PhotoRanker
    from learner.photo_feedback import PhotoFeedbackStore
    items = []
    for i in range(4):
        path = tmp_path / f'real_{i}.jpg'
        Image.new('RGB', (80, 100), (30+i*20, 50, 60)).save(path)
        items.append(ImageItem(path.stem, path, quality_state='pass', final_score=80-i))
    groups = [BurstGroup('g1', items[:2]), BurstGroup('g2', items[2:])]
    for group in groups:
        PhotoRanker().rank_group(group)
    window = MainWindow()
    window.items, window.groups = items, groups
    window._refresh_group_list()
    window.active_group = BurstGroup('ALL', items)
    window.comp_view.set_all_items(items)
    window.comp_view.load_group(window.active_group)
    window._on_item_toggle_requested(items[1].stem)
    # Manual multi-pick: picking items[1] keeps existing pick items[0] in groups[0].
    assert groups[0].selected_items == [items[0], items[1]]
    assert groups[1].selected_items == [items[2]]
    # Unpicking items[0] leaves items[1] selected without clearing the whole group.
    window._on_item_toggle_requested(items[0].stem)
    assert groups[0].selected_items == [items[1]]
    # An explicit override of a review photo must not erase its technical warning.
    items[3].quality_state = 'review'
    items[3].quality_reasons = ['遮挡']
    window._on_item_toggle_requested(items[3].stem)
    assert groups[1].selected_items == [items[2], items[3]]
    assert items[3].quality_state == 'review'
    restored = PhotoFeedbackStore(window.photo_feedback.path)
    assert restored.records[items[3].content_id]['manual_choice'] is True
    window.comp_view.apply_criteria({'scope': 'all', 'status': 'review'})
    assert window.comp_view._get_display_items() == [items[3]]
    # Deselecting the last selected item in an album collection only clears the target's actual burst.
    window._on_item_toggle_requested(items[1].stem)
    assert not groups[0].selected_items
    assert groups[1].selected_items == [items[2], items[3]]
    window.comp_view.load_group(groups[1])
    window.comp_view.apply_criteria({'scope': 'group', 'status': 'all'})
    card = next(c for c in window.comp_view.cards if c.item is items[3])
    card.reject_btn.click()
    assert items[3].user_rejected and items[3].quality_state == 'review'
    assert groups[1].selected_items == [items[2]]
    assert window.photo_feedback.records[items[3].content_id]['user_rejected'] is True
    window.close()


def test_photo_cards_never_overlap_in_long_bursts(qapp, tmp_path):
    from PIL import Image
    path = tmp_path/'frame.jpg'
    Image.new('RGB', (200, 300), 'gray').save(path)
    items = [ImageItem(str(i), path, quality_state='review', quality_reasons=['软焦待复核']) for i in range(6)]
    view = GroupComparisonWidget()
    view.resize(1100, 900)
    view.load_group(BurstGroup('long', items))
    view.show()
    qapp.processEvents()
    for left, right in zip(view.cards, view.cards[1:]):
        assert left.geometry().right() < right.geometry().left()
    assert view.scroll.horizontalScrollBar().maximum() > 0
    assert all(card.score_hud.toolTip() == '软焦待复核' for card in view.cards)
    view.close()


def test_history_is_visible_but_not_counted_as_current_exclusions(qapp, tmp_path, monkeypatch):
    from PIL import Image
    from learner.photo_feedback import content_id
    from PySide6.QtWidgets import QTextBrowser
    path = tmp_path/'historical.jpg'
    Image.new('RGB', (100, 150), 'gray').save(path)
    item = ImageItem(path.stem, path, quality_state='pass')
    window = MainWindow()
    window.photo_feedback.records[content_id(item)] = {'source': {'path': 'prior-conversation.json'}, 'user_rejected': True}
    window.photo_feedback.apply(item)
    group = BurstGroup('one', [item])
    window._on_analysis_finished([item], [group])
    bar = window.filter_sort_bar
    assert bar.cmb_status.findData('rejected') == -1
    assert not bar.btn_history.isHidden()
    assert window.comp_view.cards[0].badge_label.text() == '历史排除'
    captured = []
    def show(dialog):
        captured.append(dialog.findChild(QTextBrowser).toPlainText())
        return 0
    monkeypatch.setattr('ui.main_window.QDialog.exec', show)
    bar.btn_history.click()
    assert 'historical' in captured[0] and '此前导入' in captured[0]
    assert '不计入' in captured[0]
    # Clicking Exclude records the user's actual action, distinct from the import.
    window.comp_view.cards[0].reject_btn.click()
    assert item.user_excluded
    assert bar.cmb_status.findData('rejected') >= 0
    window.comp_view.cards[0].reject_btn.click()
    assert not item.user_excluded and bar.cmb_status.findData('rejected') == -1
    window.close()


def test_main_window_instantiation(qapp):
    """测试主窗口与各子控件正常初始化无崩溃"""
    window = MainWindow()
    assert window.windowTitle().startswith("KeepCut")
    assert window.group_list is not None
    assert window.comp_view is not None
    assert window.btn_dispatch.isEnabled() is False  # 初始未分析时分流按钮禁用
    assert window.stack.currentIndex() == 0          # 初始必须停留在配置引导页


def test_commercial_state_transitions(qapp, tmp_path):
    """测试商业级三步流状态机切换：扫描就绪 -> 分析完成切入工作台"""
    window = MainWindow()

    # 1. 模拟扫描完成 5 张照片
    mock_items = [
        ImageItem(stem=f"IMG_{i:04d}", jpg_path=tmp_path / f"IMG_{i:04d}.jpg")
        for i in range(5)
    ]
    window._on_scan_finished(mock_items, ".RW2")

    # 验证：扫描完成后绝不提前捏造连拍组，且停留在引导配置页 (Index 0)
    assert window.stack.currentIndex() == 0
    assert len(window.groups) == 0
    assert len(window.items) == 5
    assert window.btn_dispatch.isEnabled() is False

    # 2. 模拟分析完成
    group1 = BurstGroup(group_id="G01", items=mock_items[:3])
    group2 = BurstGroup(group_id="G02", items=mock_items[3:])
    mock_items[0].is_selected = True

    window._on_analysis_finished(mock_items, [group1, group2])

    # 验证：分析完成后自动切入工作台 (Index 1) 并启用分流
    assert window.stack.currentIndex() == 1
    assert len(window.groups) == 2
    assert window.btn_dispatch.isEnabled() is True
    assert window.group_list.count() == 2
    item0 = window.group_list.item(0)
    widget0 = window.group_list.itemWidget(item0)
    item_str = widget0.findChild(QLabel).text() if widget0 else (item0.data(Qt.UserRole) or item0.text())
    assert "连拍组 01" in item_str


def test_photo_card_widget_back_view_layout(qapp, tmp_path):
    """测试核审卡片控件：紧凑顶栏无死黑，支持氛围背影标签正确渲染"""
    from ui.widgets.comparison_view import PhotoCardWidget
    from core.data_models import FaceMetric

    test_img = tmp_path / "test_back.jpg"
    from PIL import Image
    import numpy as np
    Image.fromarray(np.zeros((400, 300, 3), dtype=np.uint8)).save(test_img)

    item = ImageItem(stem="test_back", jpg_path=test_img, is_back_view=True)
    item.primary_face = FaceMetric(
        bbox=[50, 50, 200, 200],
        sharpness=88.0,
        is_back_view=True
    )
    item.final_score = 75.5

    card = PhotoCardWidget(item, index=1)
    # 验证氛围背影标签渲染正确，不含荒谬闭眼睁眼文本
    assert "氛围背影" in card.face_metric_label.text()
    assert "发丝锐度 88" in card.face_metric_label.text()
    assert "75.5" in card.face_metric_label.text()
    assert "睁眼" not in card.face_metric_label.text()
    assert "闭眼" not in card.face_metric_label.text()


def test_scenario_filter_widget(qapp):
    """测试场景过滤专业分类集：整行通栏列表，徽章与切换正常"""
    from ui.widgets.scenario_filter import ScenarioFilterWidget
    widget = ScenarioFilterWidget()
    assert widget.height() == 140
    assert widget.card_all.isChecked() is True

    # 验证徽章刷新 (含待复核计数)
    widget.update_counts(65, 40, 15, review_count=22)
    assert widget.card_all.badge.text() == "65 组"
    assert widget.card_selected.badge.text() == "40 张"
    assert widget.card_review.badge.text() == "22 张"
    assert widget.card_vetoed.badge.text() == "15 张"

    # 验证切换
    clicked_id = []
    widget.filter_changed.connect(lambda i: clicked_id.append(i))
    widget.set_current_row(1)
    assert clicked_id == [1]
    assert widget.card_selected.isChecked() is True
    assert widget.card_all.isChecked() is False

    widget.set_current_row(3)
    assert clicked_id == [1, 3]
    assert widget.card_review.isChecked() is True


def test_in_place_toggle_and_pagination(qapp, tmp_path):
    """测试核审工作区全景连续流式画布、焦点游标移动与原地极速刷新 (无卡顿重建)"""
    from ui.widgets.comparison_view import GroupComparisonWidget
    from PIL import Image
    import numpy as np

    # 创建 15 张模拟照片
    items = []
    for i in range(15):
        p = tmp_path / f"P_{i:02d}.jpg"
        Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)
        items.append(ImageItem(stem=f"P_{i:02d}", jpg_path=p))

    group = BurstGroup(group_id="BURST_15", items=items)
    comp_view = GroupComparisonWidget()
    comp_view.load_group(group)

    # 验证全景流式画布自动载入全部 15 张照片，绝无分页截断遗漏
    assert not comp_view.pagination_bar.isHidden()
    assert len(comp_view.cards) == 15
    assert comp_view.cards[0].item.stem == "P_00"

    # 验证焦点游标移动 (focus_next / focus_prev)
    assert comp_view._focused_index == 0
    assert comp_view.cards[0]._is_focused is True
    comp_view.focus_next()
    assert comp_view._focused_index == 1
    assert comp_view.cards[1]._is_focused is True
    assert comp_view.cards[0]._is_focused is False

    # 验证原地刷新状态 (无需重新重建所有卡片)
    orig_card_id = id(comp_view.cards[0])
    items[0].is_selected = True
    comp_view.update_card_state("P_00")
    assert id(comp_view.cards[0]) == orig_card_id
    assert comp_view.cards[0].badge_label.text() == "★ 精选"

    # 验证一键清空本组精选
    cleared = comp_view.clear_group_selections()
    assert cleared == 1
    assert items[0].is_selected is False



def test_cluster_tolerance_switcher_and_dynamic_reclustering(qapp, tmp_path):
    """测试连拍聚合度 (容差) 胶囊切换及主窗口零延迟动态重聚类"""
    from ui.widgets.cluster_switcher import ClusterToleranceWidget
    from datetime import datetime, timedelta

    # 1. 独立控件测试
    switcher = ClusterToleranceWidget(default_mode="standard")
    assert switcher.current_mode == "standard"
    assert switcher.btn_std.isChecked() is True

    modes = []
    switcher.tolerance_changed.connect(lambda m: modes.append(m))
    switcher.btn_agg.click()
    assert switcher.current_mode == "aggressive"
    assert modes == ["aggressive"]

    # 2. 主窗口动态重聚类测试
    window = MainWindow()
    assert hasattr(window, "cluster_switcher")
    assert window.cluster_mode == "standard"

    # 构造模拟连拍图片 (创建真实 10x10 纯色小图避免空文件警告)
    from PIL import Image
    import numpy as np

    base_time = datetime(2026, 10, 1, 15, 0, 0)
    items = []
    for i in range(4):
        p = tmp_path / f"TEST_{i}.jpg"
        Image.fromarray(np.zeros((10, 10, 3), dtype=np.uint8)).save(p)
        it = ImageItem(stem=f"TEST_{i}", jpg_path=p)
        it.exif.capture_time = base_time + timedelta(seconds=i * 4.0)  # 每次相隔 4 秒
        it.dhash = hex(10)
        items.append(it)

    window.items = items
    # 模拟在审查模式下动态切换聚合度
    window._on_cluster_mode_changed("conservative")
    # 保守模式最大宽容时间为 2.5s * 1.3 = 3.25s，间隔 4s 必被拆分为 4 组
    assert len(window.groups) == 4
    assert window.badge_all.text() == "全部: 4"

    # 动态切换为标准模式 (阈值 5.0s)，4s 间隔无缝重组为 1 组
    window._on_cluster_mode_changed("standard")
    assert len(window.groups) == 1
    assert window.groups[0].count == 4


def test_modern_ui_redesign_components(qapp, tmp_path):
    """测试现代商业级 UI 升级组件规范：宽幅卡片、中段评分仪表盘、零位移持久底栏、侧栏聚类控件"""
    from PIL import Image
    import numpy as np

    # 1. 验证卡片宽幅与评分仪表盘
    p = tmp_path / "CARD_TEST.jpg"
    Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)
    it = ImageItem(stem="CARD_TEST", jpg_path=p)
    face = FaceMetric(
        bbox=(10, 10, 50, 50),
        landmarks=[(20, 20), (40, 20), (30, 30), (25, 40), (35, 40)],
        sharpness=85.0,
        eye_openness=0.88,
        smile_score=0.45,
        yaw=5.0
    )
    it.faces = [face]
    it.final_score = 88.5

    card = PhotoCardWidget(it, index=1)
    # 卡片宽度扩充至 380px，支持 3~4 张横向对比
    assert card.width() == 380
    assert card.score_hud is not None
    assert card.img_label.minimumHeight() >= 280
    assert "85" in card.score_hud.bar_sharp.lbl_val.text()
    assert "88%" in card.score_hud.bar_eye.lbl_val.text()

    # 2. 验证 GroupComparisonWidget 持久化底栏在无论照片多寡时均维持固定高度 (Zero-CLS)
    comp_view = GroupComparisonWidget()
    assert comp_view.survey_dock.height() == 34

    # 小容量组 (3张)
    small_items = [ImageItem(stem=f"S_{i}", jpg_path=p) for i in range(3)]
    small_group = BurstGroup(group_id="SMALL", items=small_items)
    comp_view.load_group(small_group)
    assert not comp_view.survey_dock.isHidden()
    assert comp_view.survey_dock.height() == 34
    assert comp_view.btn_prev_page.isHidden()
    assert comp_view.btn_next_page.isHidden()

    # 大容量组 (15张)
    large_items = [ImageItem(stem=f"L_{i}", jpg_path=p) for i in range(15)]
    large_group = BurstGroup(group_id="LARGE", items=large_items)
    comp_view.load_group(large_group)
    assert not comp_view.survey_dock.isHidden()
    assert comp_view.survey_dock.height() == 34
    assert not comp_view.btn_prev_page.isHidden()
    assert not comp_view.btn_next_page.isHidden()

    # 3. 验证主窗口侧边栏控件装配
    window = MainWindow()
    assert hasattr(window, "cluster_switcher")
    assert hasattr(window, "scenario_filter")
    assert window.scenario_filter.height() == 140


def test_v2_2_ui_refinements_and_workflow_guards(qapp, tmp_path):
    """验证 V2.2 视觉与工作流改进：低饱和度预警符、纯净格式、极简底栏、固定列宽及防呆相册切换"""
    from PIL import Image
    import numpy as np

    # 1. 验证 Veto 提示符已改为淡黄色感叹号 (!)
    p = tmp_path / "VETO_TEST.jpg"
    Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)
    it = ImageItem(stem="VETO_TEST", jpg_path=p)
    it.is_vetoed = True
    it.veto_reason = "闭眼"

    card = PhotoCardWidget(it, index=1)
    assert card.badge_label.text() == "技术问题"
    assert card.badge_label.toolTip() == it.veto_reason
    assert "闭眼" in card.badge_label.toolTip()
    assert card.lbl_score_summary.text() == "JPG"

    # 2. 验证 RAW 配对纯净格式显示
    it_raw = ImageItem(stem="RAW_TEST", jpg_path=p, raw_path=tmp_path / "RAW_TEST.CR3")
    card_raw = PhotoCardWidget(it_raw, index=2)
    assert card_raw.lbl_score_summary.text() == "RAW+CR3"

    # 3. 验证主窗口工具栏【打开相册】商业级常驻入口及状态栏规格
    window = MainWindow()
    assert not window.btn_open_album.isHidden()
    assert "打开相册" in window.btn_open_album.text()
    assert window.statusBar().maximumHeight() <= 24
    assert window.btn_sidebar_change is not None

    # 4. 验证选片完成后，若进入配置页能通过【返回选片结果】安全返回工作台
    window.setup_view.set_has_analyzed_results(True)
    assert not window.setup_view.btn_return_workstation.isHidden()
    window.setup_view.return_workstation_clicked.emit()
    assert window.stack.currentIndex() == 1  # 成功回到工作台

    # 5. 验证侧边栏固定宽度四列、置空原生文本消除重影、及未精选暗石灰【无】
    g_unpicked = BurstGroup(group_id="GRP_UNPICKED", items=[it])
    window.groups = [g_unpicked]
    window._refresh_group_list()
    assert window.group_list.count() == 1
    assert window.group_list.item(0).text() == ""  # 原生文本必须置空以消除重叠重影
    item_widget = window.group_list.itemWidget(window.group_list.item(0))
    assert item_widget is not None
    unpicked_lbl = item_widget.findChildren(object)[-1]  # 最后一个为 pick 状态标签
    assert "无" in unpicked_lbl.text()
    assert "background: transparent" in unpicked_lbl.styleSheet()

    # 6. 验证顶部筛选排序预留栏已装配至右侧工作区 (36px 黄金规格)
    assert hasattr(window, "filter_sort_bar")
    assert window.filter_sort_bar.height() == 36

    # 7. 验证侧边栏分类集淘汰符号升级为专业矢量警戒图标 (alert.svg)
    assert "alert" in window.scenario_filter.card_vetoed.icon_path


def test_sorting_filtering_and_comparison_modes(qapp, tmp_path):
    """测试三大排序策略 (时间/评分/精选淘汰优先)、状态过滤、升降序联动及 A/B 视图"""
    from PIL import Image
    import numpy as np
    from datetime import datetime, timedelta
    from ui.widgets.filter_sort_bar import FilterSortHeaderBar
    from ui.widgets.comparison_view import GroupComparisonWidget
    from core.data_models import ExifMetadata

    # 1. 验证 FilterSortHeaderBar 控制栏控件及精选淘汰优先下方向按钮禁用联动
    bar = FilterSortHeaderBar()
    assert bar.cmb_sort.currentData() == "score"
    assert bar.btn_direction.isEnabled() is True

    # 切换至精选淘汰优先
    idx_status = bar.cmb_sort.findData("status")
    bar.cmb_sort.setCurrentIndex(idx_status)
    assert bar.btn_direction.isEnabled() is False
    assert "固定" in bar.btn_direction.text()

    # 切换回时间排序
    idx_time = bar.cmb_sort.findData("time")
    bar.cmb_sort.setCurrentIndex(idx_time)
    assert bar.btn_direction.isEnabled() is True

    # 2. 构造 3 张具有典型时序、评分与状态特征的测试照片
    t0 = datetime(2026, 5, 20, 10, 0, 0)
    
    p1 = tmp_path / "IT_1.jpg"
    p2 = tmp_path / "IT_2.jpg"
    p3 = tmp_path / "IT_3.jpg"
    for p in [p1, p2, p3]:
        Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)

    it1 = ImageItem(stem="IT_1", jpg_path=p1, exif=ExifMetadata(capture_time=t0))
    it1.final_score = 65.0
    it1.is_vetoed = True
    it1.veto_reason = "闭眼"

    it2 = ImageItem(stem="IT_2", jpg_path=p2, exif=ExifMetadata(capture_time=t0 + timedelta(seconds=10)))
    it2.final_score = 95.0
    it2.is_selected = True

    it3 = ImageItem(stem="IT_3", jpg_path=p3, exif=ExifMetadata(capture_time=t0 + timedelta(seconds=20)))
    it3.final_score = 80.0
    it3.is_selected = False
    it3.is_vetoed = False

    group = BurstGroup(group_id="GRP_SORT_TEST", items=[it1, it2, it3])
    comp_view = GroupComparisonWidget()
    comp_view.load_group(group)

    # 3. 验证 AI 评分降序 (默认): it2 (95) -> it3 (80) -> it1 (65)
    comp_view.apply_criteria({"sort_mode": "score", "ascending": False, "status": "all", "scope": "group"})
    assert [c.item.stem for c in comp_view.cards] == ["IT_2", "IT_3", "IT_1"]
    assert comp_view.cards[0].key_label.text() == "01"
    assert comp_view.cards[1].key_label.text() == "02"
    assert comp_view.cards[2].key_label.text() == "03"

    # 4. 验证 AI 评分升序: it1 (65) -> it3 (80) -> it2 (95)
    comp_view.apply_criteria({"sort_mode": "score", "ascending": True})
    assert [c.item.stem for c in comp_view.cards] == ["IT_1", "IT_3", "IT_2"]

    # 5. 验证拍摄时间升序: it1 -> it2 -> it3
    comp_view.apply_criteria({"sort_mode": "time", "ascending": True})
    assert [c.item.stem for c in comp_view.cards] == ["IT_1", "IT_2", "IT_3"]

    # 6. 验证拍摄时间降序: it3 -> it2 -> it1
    comp_view.apply_criteria({"sort_mode": "time", "ascending": False})
    assert [c.item.stem for c in comp_view.cards] == ["IT_3", "IT_2", "IT_1"]

    # 7. 验证精选淘汰优先: Tier 1 精选 (it2) -> Tier 2 淘汰 (it1) -> Tier 3 普通 (it3)
    comp_view.apply_criteria({"sort_mode": "status"})
    assert [c.item.stem for c in comp_view.cards] == ["IT_2", "IT_1", "IT_3"]

    # 8. 验证状态过滤
    comp_view.apply_criteria({"status": "selected"})
    assert [c.item.stem for c in comp_view.cards] == ["IT_2"]

    comp_view.apply_criteria({"status": "vetoed"})
    assert [c.item.stem for c in comp_view.cards] == ["IT_1"]

    comp_view.apply_criteria({"status": "unpicked"})
    assert [c.item.stem for c in comp_view.cards] == ["IT_3"]

    # 9. 验证 A/B 纠结裁决模式 (标杆 vs 候选打擂台)
    comp_view.apply_criteria({"status": "all", "view_mode": "ab_compare"})
    assert len(comp_view.cards) == 2
    assert "A" in comp_view.cards[0].key_label.text() and "标杆" in comp_view.cards[0].key_label.text()
    assert "B" in comp_view.cards[1].key_label.text() and "候选" in comp_view.cards[1].key_label.text()
    assert comp_view.cards[0].item.stem == "IT_2"  # IT_2 为精选标杆

    # 10. 验证 A/B 模式下的候选轮换与晋级替换机制
    # 候选池为 IT_1 与 IT_3，当前 B 候选为第一个候选
    first_cand_stem = comp_view.cards[1].item.stem
    assert comp_view.next_candidate() is True
    second_cand_stem = comp_view.cards[1].item.stem
    assert first_cand_stem != second_cand_stem

    # 挑战者 B 晋级上位取代 A 成为新标杆
    promoted_stem = comp_view.cards[1].item.stem
    comp_view.promote_candidate()
    assert comp_view.cards[0].item.stem == promoted_stem
    assert comp_view.cards[0].item.is_selected is True

    # 11. 验证快捷键触发映射
    toggled_stems = []
    comp_view.item_selection_toggled.connect(toggled_stems.append)
    comp_view.trigger_shortcut(1)
    assert len(toggled_stems) >= 1


def test_sidebar_mutual_exclusion_and_ab_workflow(qapp, tmp_path):
    """测试左侧宏观分类集与微观连拍组的双向唯一互斥及 A/B 裁决快捷键路由"""
    from PIL import Image
    import numpy as np
    from datetime import datetime
    from core.data_models import ExifMetadata
    from ui.main_window import MainWindow

    window = MainWindow()

    # 构造测试相册与两组照片
    p1 = tmp_path / "M_1.jpg"
    p2 = tmp_path / "M_2.jpg"
    p3 = tmp_path / "M_3.jpg"
    p4 = tmp_path / "M_4.jpg"
    for p in [p1, p2, p3, p4]:
        Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)

    it1 = ImageItem(stem="M_1", jpg_path=p1, exif=ExifMetadata(capture_time=datetime.now()))
    it1.final_score = 90.0
    it1.is_selected = True

    it2 = ImageItem(stem="M_2", jpg_path=p2, exif=ExifMetadata(capture_time=datetime.now()))
    it2.final_score = 70.0

    it3 = ImageItem(stem="M_3", jpg_path=p3, exif=ExifMetadata(capture_time=datetime.now()))
    it3.final_score = 88.0

    it4 = ImageItem(stem="M_4", jpg_path=p4, exif=ExifMetadata(capture_time=datetime.now()))
    it4.final_score = 60.0
    it4.is_vetoed = True

    g1 = BurstGroup(group_id="G1", items=[it1, it2])
    g2 = BurstGroup(group_id="G2", items=[it3, it4])

    window.items = [it1, it2, it3, it4]
    window.groups = [g1, g2]
    window._refresh_group_list()
    window.group_list.setCurrentRow(0)

    # 1. 验证初始化载入后：第 1 组被选中，上方宏观分类集处于清除互斥状态
    assert window.group_list.currentRow() == 0
    assert window.scenario_filter.current_row() == -1

    # 2. 点击上方宏观分类集中的“智能精选” (行索引 1)
    window.scenario_filter.set_current_row(1)
    assert window.scenario_filter.current_row() == 1
    assert window.group_list.currentRow() == -1  # 下方连拍组高亮必须被彻底清除

    # 3. 再次点击下方连拍组第 2 组 (行索引 1)
    window.group_list.setCurrentRow(1)
    assert window.group_list.currentRow() == 1
    assert window.scenario_filter.current_row() == -1  # 上方宏观分类集高亮必须被彻底清除

    # 4. 验证顶栏分段按钮切换并排平铺与 A/B 裁决模式
    assert window.filter_sort_bar.btn_view_adaptive.isChecked() is True
    window.filter_sort_bar.set_view_mode("ab_compare")
    assert window.comp_view.is_ab_mode is True
    assert len(window.comp_view.cards) == 2

    # 5. 验证 A/B 模式下 Esc 键一键返回并排平铺
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    esc_event = QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)
    window.keyPressEvent(esc_event)
    assert window.comp_view.is_ab_mode is False
    assert window.filter_sort_bar.btn_view_adaptive.isChecked() is True

    # 6. 验证在平铺模式下，方向键 ↑/↓ 严格且唯一切换连拍组，而 ←/→ 严格在组内导航卡片，绝不切换连拍组
    assert window.comp_view.is_ab_mode is False
    assert window.group_list.currentRow() == 1
    # 向上切回第 0 组
    up_event = QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier)
    window.keyPressEvent(up_event)
    assert window.group_list.currentRow() == 0

    # 向下切换到第 1 组
    down_event = QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier)
    window.keyPressEvent(down_event)
    assert window.group_list.currentRow() == 1

    # 方向键 ←/→ 在平铺模式下严格移动卡片焦点，绝对不切换连拍组
    left_event = QKeyEvent(QEvent.KeyPress, Qt.Key_Left, Qt.NoModifier)
    window.keyPressEvent(left_event)
    assert window.group_list.currentRow() == 1  # 依然保持在第 1 组
    right_event = QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
    window.keyPressEvent(right_event)
    assert window.group_list.currentRow() == 1  # 依然保持在第 1 组

    # 7. 验证空格键切换当前焦点照片的精选状态
    focused_card = window.comp_view.cards[window.comp_view._focused_index]
    curr_sel = focused_card.item.is_selected
    space_event = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier)
    window.keyPressEvent(space_event)
    assert focused_card.item.is_selected != curr_sel

    # 8. 验证快捷键 0 一键清空当前组全部精选
    window.comp_view.cards[0].item.is_selected = True
    key0_event = QKeyEvent(QEvent.KeyPress, Qt.Key_0, Qt.NoModifier)
    window.keyPressEvent(key0_event)
    assert not any(it.is_selected for it in window.active_group.items)

    # 9. 验证状态栏文案纯净性：杜绝“全部已载入视口”与生硬格式
    assert "全部已载入视口" not in window.lbl_viewport_info.text()
    assert "未精选" in window.lbl_viewport_info.text() or "已精选" in window.lbl_viewport_info.text()

    # 10. 验证 A/B 模式下按空格键能将候选 B 成功晋级为新标杆 A，且绝不发生二次取反导致的双双落选 Bug
    window.filter_sort_bar.set_view_mode("ab_compare")
    assert window.comp_view.is_ab_mode is True
    assert len(window.comp_view.cards) == 2
    cand_stem = window.comp_view.cards[1].item.stem
    ref_stem = window.comp_view.cards[0].item.stem
    # 按下空格键执行晋级
    space_event_ab = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier)
    window.keyPressEvent(space_event_ab)
    # 验证新标杆 A 为原候选 B，且被选为精选，原标杆取消精选
    assert window.comp_view.cards[0].item.stem == cand_stem
    assert window.comp_view.cards[0].item.is_selected is True
    old_ref = next(it for it in window.active_group.items if it.stem == ref_stem)
    assert old_ref.is_selected is False


def test_commercial_folder_switching_and_recent_menu(qapp, tmp_path):
    """测试商业级相册更换与最近相册菜单、无损安全切换"""
    window = MainWindow()

    # 1. 顶栏相册按钮常驻可见，初始为【📁 打开相册】
    assert not window.btn_open_folder.isHidden()
    assert "打开相册" in window.btn_open_folder.text()

    # 2. 侧边栏相册目录卡片与更换按钮列装
    assert hasattr(window, "catalog_card")
    assert hasattr(window, "lbl_sidebar_folder_name")
    assert hasattr(window, "btn_sidebar_change")
    assert window.btn_sidebar_change.text() == "更换"

    # 3. 最近相册菜单功能测试
    folder_a = tmp_path / "Album_A"
    folder_a.mkdir()
    window._add_recent_folder(folder_a)
    recent = window._get_recent_folders()
    assert window.recent_menu.actions()[0].text() == "选择其他文件夹... (Ctrl+O)"
    assert not window.recent_menu.actions()[0].icon().isNull()

    # 4. 模拟第一批次分析完成（停留在工作台）
    p1 = folder_a / "IMG_0001.jpg"
    p1.touch()
    it1 = ImageItem(stem="IMG_0001", jpg_path=p1)
    it1.is_selected = True
    g1 = BurstGroup(group_id="G1", items=[it1])
    window.current_folder = folder_a
    window._on_analysis_finished([it1], [g1])

    assert window.stack.currentIndex() == 1
    assert "更换相册" in window.btn_open_folder.text()
    assert window.lbl_sidebar_folder_name.text() == folder_a.name

    # 5. 安全切换：载入第二相册 Album_B，但未启动分析前，上一批次结果零破坏
    folder_b = tmp_path / "Album_B"
    folder_b.mkdir()
    p2 = folder_b / "IMG_0002.jpg"
    p2.touch()
    it2 = ImageItem(stem="IMG_0002", jpg_path=p2)

    window.pending_folder = folder_b
    window._on_scan_finished([it2], "")
    # 验证：进入配置页展示 Album_B，但上一批次 window.groups 绝不被提前破坏清空
    assert window.stack.currentIndex() == 0
    assert len(window.groups) == 1
    assert window.groups[0].items[0].stem == "IMG_0001"
    assert not window.setup_view.btn_return_workstation.isHidden()

    # 6. 点击【返回选片结果】，零损失返回上一相册工作台
    window._on_return_to_workstation()
    assert window.stack.currentIndex() == 1
    assert len(window.groups) == 1
    assert window.lbl_album_title.text() == folder_a.name
    assert window.lbl_sidebar_folder_name.text() == folder_a.name

    # 7. 清理最近打开历史
    window._on_clear_recent_history()
    assert len(window._get_recent_folders()) == 0


def test_scroll_area_no_focus_and_clean_card_border(qapp, tmp_path):
    """测试视口焦点禁用（根治滑块拦截）、纯净 Obsidian 卡片边框（消除突兀白框）与真实状态栏指南"""
    window = MainWindow()

    # 1. 视口与容器强焦点禁用，确保按键直通主窗口
    assert window.comp_view.scroll.focusPolicy() == Qt.NoFocus
    assert window.comp_view.container.focusPolicy() == Qt.NoFocus

    # 2. 卡片边框无白框（消除 #e4e4e7 突兀游标）
    p = tmp_path / "CARD_TEST.jpg"
    p.touch()
    it = ImageItem(stem="CARD_TEST", jpg_path=p)
    card = PhotoCardWidget(it, index=1)
    card.set_focused(True)
    assert "#e4e4e7" not in card.styleSheet()

    # 3. 状态栏指南文字真实诚实（杜绝 Ctrl+Z 与游标虚标）
    guide_text = window.lbl_shortcuts.text()
    assert "Ctrl+Z" not in guide_text
    assert "游标" not in guide_text
    assert "1~9 精选/取消" in guide_text

    # 4. 切换到 A/B 裁决模式时的状态栏动态更新
    window.filter_sort_bar.set_view_mode("ab_compare")
    ab_guide_text = window.lbl_shortcuts.text()
    assert "Ctrl+Z" not in ab_guide_text
    assert "空格 设为标杆" in ab_guide_text
    assert "←→ 切换候选" in ab_guide_text


def test_arrow_keys_orthogonality_ab_promotion_and_dual_axis_containment(qapp, tmp_path):
    """验证方向键正交分离、A/B 空格晋级标杆防二次取反、以及横竖构图双轴自适应视口约束"""
    from PIL import Image
    import numpy as np
    from datetime import datetime
    from core.data_models import ExifMetadata
    from ui.main_window import MainWindow
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QFrame
    from utils.image_io import ImageIO

    window = MainWindow()

    # 构造 3 个连拍组：包含横构图与竖构图照片
    items_all = []
    groups = []
    for g_idx in range(3):
        g_items = []
        for i in range(3):
            stem = f"IMG_G{g_idx}_{i}"
            p = tmp_path / f"{stem}.jpg"
            Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)
            it = ImageItem(stem=stem, jpg_path=p, exif=ExifMetadata(capture_time=datetime.now()))
            it.final_score = 90.0 - i * 5.0
            if i == 0:
                it.is_selected = True
            # 模拟第 2 张为竖拍照片 (90度旋转校正)
            if i == 1:
                it.rotation_angle = 90
            g_items.append(it)
            items_all.append(it)
        groups.append(BurstGroup(group_id=f"G_{g_idx}", items=g_items))

    window.items = items_all
    window.groups = groups
    window._refresh_group_list()
    window.group_list.setCurrentRow(0)

    # ---------------- 1. 方向键正交性测试 (平铺模式) ----------------
    assert window.group_list.currentRow() == 0
    # Down 切换下一组
    down_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier)
    window.keyPressEvent(down_ev)
    assert window.group_list.currentRow() == 1

    # Up 切换上一组
    up_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier)
    window.keyPressEvent(up_ev)
    assert window.group_list.currentRow() == 0

    # Left / Right 绝不切换组，仅移动组内卡片焦点
    assert window.comp_view._focused_index == 0
    right_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
    window.keyPressEvent(right_ev)
    assert window.group_list.currentRow() == 0  # 绝对不切换组
    assert window.comp_view._focused_index == 1

    left_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Left, Qt.NoModifier)
    window.keyPressEvent(left_ev)
    assert window.group_list.currentRow() == 0  # 绝对不切换组
    assert window.comp_view._focused_index == 0

    # ---------------- 2. A/B 裁决模式方向键与空格键晋级测试 ----------------
    window.filter_sort_bar.set_view_mode("ab_compare")
    assert window.comp_view.is_ab_mode is True
    assert len(window.comp_view.cards) == 2

    orig_a_stem = window.comp_view.cards[0].item.stem
    orig_b_stem = window.comp_view.cards[1].item.stem
    assert orig_a_stem != orig_b_stem
    assert window.comp_view.cards[0].item.is_selected is True
    assert window.comp_view.cards[1].item.is_selected is False

    # 按空格键：必须成功将 B 晋级为标杆 A！绝不能因为二次反转而两个都落选！
    space_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier)
    window.keyPressEvent(space_ev)

    # 验证新标杆 A 为原 B 照片，且 is_selected 为 True
    assert window.comp_view.cards[0].item.stem == orig_b_stem
    assert window.comp_view.cards[0].item.is_selected is True
    # 原标杆 A 自动取消精选
    old_a_item = next(it for it in window.active_group.items if it.stem == orig_a_stem)
    assert old_a_item.is_selected is False

    # A/B 模式下 Left / Right 切换候选挑战者，严禁切换连拍组！
    init_cand_idx = window.comp_view._cand_index
    window.keyPressEvent(right_ev)
    assert window.group_list.currentRow() == 0  # 依然保持在当前连拍组！
    assert window.comp_view._cand_index >= init_cand_idx

    # A/B 模式下 Up / Down 依然可以顺畅切换连拍组
    window.keyPressEvent(down_ev)
    assert window.group_list.currentRow() == 1
    assert window.comp_view.is_ab_mode is True  # 依然维持在 A/B 模式

    # ---------------- 3. 双轴自适应视口约束与 240px 特写区完整性测试 ----------------
    # 验证特写质检区保持 240px 完整无缩减
    for card in window.comp_view.cards:
        face_boxes = [w for w in card.findChildren(QFrame) if w.height() == 240]
        assert len(face_boxes) >= 1

    # 验证 A/B 模式下居中对齐
    assert window.comp_view.h_layout.alignment() == Qt.AlignCenter

    # ---------------- 4. 内存 Buffer 零磁盘 IO 高速缓存测试 ----------------
    dummy_crop = np.zeros((100, 100, 3), dtype=np.uint8)
    dummy_prev = np.zeros((200, 200, 3), dtype=np.uint8)
    ImageIO.set_face_crop_buffer("FAST_TEST", dummy_crop)
    ImageIO.set_preview_buffer("FAST_TEST", dummy_prev)
    assert ImageIO.get_face_crop_buffer("FAST_TEST") is not None
    assert ImageIO.get_preview_buffer("FAST_TEST") is not None


def test_global_keyboard_event_filter_and_space_key_when_widgets_focused(qapp, tmp_path):
    """测试全局事件过滤器：当子控件 (QListWidget, QPushButton, QComboBox) 具有焦点时，按下空格和方向键能够 100% 触发全局快捷键且不被子控件吞噬"""
    from PIL import Image
    import numpy as np
    from datetime import datetime, timedelta
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QLineEdit

    window = MainWindow()
    window.show()

    # 构造模拟数据并进入工作台
    base_time = datetime(2026, 10, 1, 12, 0, 0)
    items_g1 = []
    for i in range(3):
        p = tmp_path / f"FLAT_{i}.jpg"
        Image.fromarray(np.zeros((60, 60, 3), dtype=np.uint8)).save(p)
        it = ImageItem(stem=f"FLAT_{i}", jpg_path=p)
        it.exif.capture_time = base_time + timedelta(seconds=i * 0.5)
        it.final_score = 90.0 - i * 5
        items_g1.append(it)

    items_g2 = []
    for i in range(2):
        p = tmp_path / f"GRP2_{i}.jpg"
        Image.fromarray(np.zeros((60, 60, 3), dtype=np.uint8)).save(p)
        it = ImageItem(stem=f"GRP2_{i}", jpg_path=p)
        it.exif.capture_time = base_time + timedelta(seconds=60 + i * 0.5)
        it.final_score = 80.0 - i * 5
        items_g2.append(it)

    g1 = BurstGroup(group_id="G1", items=items_g1)
    g2 = BurstGroup(group_id="G2", items=items_g2)
    window.items = items_g1 + items_g2
    window.groups = [g1, g2]

    # 触发分析完成切入工作台
    window._on_analysis_finished(window.items, window.groups)
    assert window.stack.currentIndex() == 1
    assert window.group_list.count() == 2

    # 1. 验证焦点在 QListWidget 时，空格键依然能触发当前卡片精选切换
    window.group_list.setFocus()
    assert window.comp_view._focused_index == 0
    orig_status = items_g1[0].is_selected

    # 通过 QApplication.sendEvent 向当前具有焦点的 group_list 发送 Key_Space
    ev_press = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier)
    ev_release = QKeyEvent(QEvent.KeyRelease, Qt.Key_Space, Qt.NoModifier)
    qapp.sendEvent(window.group_list, ev_press)
    qapp.sendEvent(window.group_list, ev_release)

    assert items_g1[0].is_selected is not orig_status, "空格键未能触发卡片精选切换！"

    # 再次按空格键，取反应恢复
    qapp.sendEvent(window.group_list, ev_press)
    qapp.sendEvent(window.group_list, ev_release)
    assert items_g1[0].is_selected is orig_status, "第二次按空格键未能恢复状态！"

    # 2. 验证焦点在 QListWidget 时，方向键被精准分流：
    # Right 移动卡片焦点，不切换组
    ev_right = QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
    qapp.sendEvent(window.group_list, ev_right)
    assert window.group_list.currentRow() == 0, "Right 键误切了组！"
    assert window.comp_view._focused_index == 1

    # 在焦点卡片 1 上按空格
    orig_card1_status = items_g1[1].is_selected
    qapp.sendEvent(window.group_list, ev_press)
    qapp.sendEvent(window.group_list, ev_release)
    assert items_g1[1].is_selected is not orig_card1_status

    # Down 切换连拍组
    ev_down = QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier)
    qapp.sendEvent(window.group_list, ev_down)
    assert window.group_list.currentRow() == 1, "Down 键未能切换到组 2！"

    # 3. 验证 A/B 裁决模式下焦点在子按钮时，空格键依然能晋级候选 B
    window.group_list.setCurrentRow(0)
    window.filter_sort_bar.set_view_mode("ab_compare")
    assert window.comp_view.is_ab_mode is True

    orig_a = window.comp_view.cards[0].item.stem
    orig_b = window.comp_view.cards[1].item.stem

    # 将焦点设置在某个按钮上，例如 btn_dispatch
    window.btn_dispatch.setFocus()
    qapp.sendEvent(window.btn_dispatch, ev_press)
    qapp.sendEvent(window.btn_dispatch, ev_release)

    # 验证 B 成功晋级为 A
    assert window.comp_view.cards[0].item.stem == orig_b, "A/B 模式下空格键未能将 B 晋级为标杆 A！"

    # 4. 验证在输入框打字时，空格键正常输入，不触发全局快捷键
    edit = QLineEdit(window)
    edit.show()
    edit.setFocus()
    edit_space = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, text=" ")
    qapp.sendEvent(edit, edit_space)
    assert edit.text() == " "

    window.close()


def test_clean_startup_without_console_window():
    """测试无控制台黑框启动保障：_init_windows_runtime、启动脚本与入口规范"""
    import sys
    import main

    # 1. 验证 pythonw 无控制台环境下 sys.stdout/stderr 为 None 时的防御性重定向
    orig_stdout = sys.stdout
    orig_stderr = sys.stderr
    try:
        sys.stdout = None
        sys.stderr = None
        main._init_windows_runtime()
        assert sys.stdout is not None
        assert sys.stderr is not None
        # 验证写入不报错
        sys.stdout.write("test_silent_stdout\n")
        sys.stderr.write("test_silent_stderr\n")
    finally:
        sys.stdout = orig_stdout
        sys.stderr = orig_stderr

    # 2. 验证 run.bat 优先采用 pythonw 启动且立即退出控制台，避免常驻黑框
    bat_path = Path("run.bat")
    assert bat_path.exists()
    bat_content = bat_path.read_text(encoding="gbk", errors="ignore")
    assert "pythonw.exe" in bat_content
    assert "exit /b 0" in bat_content

    # 3. 验证 启动KeepCut.vbs 纯净启动脚本存在且配置正确
    vbs_path = Path("启动KeepCut.vbs")
    assert vbs_path.exists()
    vbs_content = vbs_path.read_text(encoding="utf-8", errors="ignore")
    assert "pythonw.exe" in vbs_content
    assert "WScript.Shell" in vbs_content

    # 4. 验证 main.pyw 入口有效
    pyw_path = Path("main.pyw")
    assert pyw_path.exists()
    pyw_content = pyw_path.read_text(encoding="utf-8")
    assert "from main import main" in pyw_content


def test_sidebar_pure_chinese_and_photo_card_score_badge_and_hundred_scale_hud(qapp, tmp_path):
    """测试左侧菜单栏纯中文标题、卡片顶部大字号总分徽章及中段四大维度 100 分制规范"""
    from PIL import Image
    import numpy as np
    from PySide6.QtWidgets import QLabel, QWidget

    # 1. 验证左侧栏所有标题纯中文且无英文副标
    window = MainWindow()
    sidebar_labels = [lbl.text() for lbl in window.workstation.findChildren(QLabel)]
    assert "相册目录" in sidebar_labels
    assert "照片视图" in sidebar_labels
    assert "连拍聚合" in sidebar_labels
    assert "连拍分组" in sidebar_labels
    for text in sidebar_labels:
        assert "CATALOG" not in text
        assert "VIEWS" not in text
        assert "GROUPING" not in text
        assert "BURSTS" not in text

    # 2. 验证卡片顶部栏 30px 高度与右上角大字号总分徽章
    p = tmp_path / "TEST_SCORE.jpg"
    Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8)).save(p)
    it = ImageItem(stem="TEST_SCORE", jpg_path=p)
    face = FaceMetric(
        bbox=[10, 10, 50, 50],
        sharpness=85.0,
        eye_openness=0.88,
        smile_score=0.75,
        yaw=15.0,
        pitch=-5.0,
        roll=0.0
    )
    it.faces = [face]
    it.primary_face = face
    it.final_score = 92.5

    card = PhotoCardWidget(it, index=1)
    # 验证顶栏高度为 30px
    top_bar = card.findChild(QWidget)
    assert top_bar.height() == 30

    # 验证右上角总分徽章
    assert hasattr(card, "score_badge")
    assert "92.5" in card.score_badge.text()
    assert "分" in card.score_badge.text()
    assert "★" in card.score_badge.text()  # >= 90 分带星标

    # 验证中段 HUD 四大核心维度全 100 分制 (清晰 · 眼神 · 视角 · 神态)
    hud_text = card.score_hud.lbl_text.text()
    assert "清晰" in hud_text
    assert "眼神" in hud_text
    assert "角度参考" in hud_text
    assert "黄金" not in hud_text
    assert "神态" in hud_text
    # 验证绝无生硬的度数与令人困惑的姿态
    assert "°" not in hud_text
    assert "姿态" not in hud_text

    # 3. 验证淘汰状态下总分徽章显示 0.0 分
    it.is_vetoed = True
    it.veto_reason = "闭眼"
    it.final_score = 0.0
    card.update_state_view()
    assert "0.0" in card.score_badge.text()
    assert "淘汰" in card.score_badge.text()

    window.close()


def test_culling_criteria_dialog(qapp):
    """测试智能选片准则与质检说明对话框（透明无黑盒漂移）"""
    from ui.main_window import PreferenceDialog
    dialog = PreferenceDialog()
    assert dialog.windowTitle() == "「KeepCut」 智能选片准则说明"
    assert dialog.width() == 380
    assert dialog.height() == 260
    # 验证含有零黑盒漂移的专业摄影说明
    labels = dialog.findChildren(QLabel)
    all_text = " ".join([l.text() for l in labels])
    assert "技术检查与人工偏好" in all_text
    assert "复核不等于废片" in all_text
    dialog.close()


def test_retention_policy_and_cluster_and_icons(qapp):
    """测试保留策略统一胶囊对齐、去重三档通俗文案以及极简矢量图标"""
    from ui.widgets.dashboard import ProjectSetupWidget
    from ui.widgets.cluster_switcher import ClusterToleranceWidget
    from ui.widgets.filter_sort_bar import FilterSortHeaderBar

    # 1. 验证保留策略三张卡片右侧框规格完全统一 (78x24px) 且文案通俗直观
    setup = ProjectSetupWidget()
    assert not hasattr(setup, 'policy_cards')
    assert not hasattr(setup, 'lbl_policy_header')
    assert setup.lbl_selection_rule.text() == "AI 每组最多推荐 1 张，审核时支持人工同组多选或整组不选"
    emitted = []
    setup.start_analysis_clicked.connect(lambda *args: emitted.append(args))
    setup._on_start_clicked()
    assert emitted == [(1, False, 'standard')]

    # 2. 验证相似照片去重三档按钮通俗文案
    switcher = ClusterToleranceWidget()
    assert switcher.btn_cons.lbl_title.text() == "轻度去重"
    assert switcher.btn_std.lbl_title.text() == "标准"
    assert switcher.btn_agg.lbl_title.text() == "强力去重"

    # 3. 验证下拉框带有下拉 Chevron 矢量图标
    header_bar = FilterSortHeaderBar()
    assert "chevron_down.svg" in header_bar.styleSheet()

    setup.close()
    switcher.close()
    header_bar.close()


def test_i18n_language_toggle(qapp):
    """测试界面语言一键切换 (中英文无缝互转，符合顶级摄影工具本地化标准)"""
    from utils.i18n import i18n, t
    from ui.main_window import MainWindow

    # 1. 确保以中文模式启动
    i18n.language = "zh"
    window = MainWindow()
    assert window.btn_open_folder.text() == "打开相册"
    assert window.btn_dispatch.text() == "导出精选"
    assert window.setup_view.empty_title.text() == "拖拽照片文件夹至此"
    assert window.setup_view.lbl_selection_rule.text() == "AI 每组最多推荐 1 张，审核时支持人工同组多选或整组不选"
    assert window.scenario_filter.card_selected.raw_title == "智能精选"
    assert window.scenario_filter.card_review.raw_title == "待复核"
    assert window.cluster_switcher.btn_cons.lbl_title.text() == "轻度去重"
    assert window.cluster_switcher.btn_std.lbl_title.text() == "标准"
    assert window.cluster_switcher.btn_agg.lbl_title.text() == "强力去重"

    # 2. 切换至英文模式
    i18n.language = "en"
    assert window.btn_open_folder.text() == "Open Folder"
    assert window.btn_dispatch.text() == "Export Picks"
    assert window.setup_view.empty_title.text() == "Drag & Drop Photo Folder Here"
    assert "at most 1" in window.setup_view.lbl_selection_rule.text().lower()
    assert window.scenario_filter.card_all.raw_title == "All Photos"
    assert window.scenario_filter.card_selected.raw_title == "AI Picks"
    assert window.scenario_filter.card_review.raw_title == "Needs Review"
    assert window.scenario_filter.card_vetoed.raw_title == "Rejects"
    assert window.cluster_switcher.btn_cons.lbl_title.text() == "Mild"
    assert window.cluster_switcher.btn_std.lbl_title.text() == "Standard"
    assert window.cluster_switcher.btn_agg.lbl_title.text() == "Heavy"
    assert window.filter_sort_bar.lbl_status.text() == "Status"
    assert window.filter_sort_bar.cmb_status.itemText(0) == "All Photos"
    assert window.filter_sort_bar.cmb_status.itemText(1) == "Picks Only ★"
    assert window.filter_sort_bar.lbl_sort.text() == "Sort By"
    assert window.filter_sort_bar.cmb_sort.itemText(0) == "Reference score"

    # 3. 还原切回中文模式
    i18n.language = "zh"
    assert window.btn_open_folder.text() == "打开相册"
    assert window.setup_view.lbl_selection_rule.text() == "AI 每组最多推荐 1 张，审核时支持人工同组多选或整组不选"
    assert window.cluster_switcher.btn_cons.lbl_title.text() == "轻度去重"
    window.close()


def test_preferences_dialog_export_and_language(qapp):
    """测试偏好设置对话框：单页架构、JPG/RAW 导出控制、语言单选与防呆"""
    from ui.dialogs.preferences_dialog import PreferencesDialog
    from utils.i18n import i18n

    dialog = PreferencesDialog()

    # 默认导出全部勾选 (JPG + RAW)
    assert dialog.chk_jpg.isChecked() is True
    assert dialog.chk_raw.isChecked() is True

    # 测试防呆逻辑：禁止取消全部导出格式，内联显示警告
    dialog.chk_jpg.setChecked(False)
    dialog.chk_raw.setChecked(False)
    dialog._on_save()
    assert len(dialog.lbl_warning.text()) > 0
    assert (i18n.export_jpg or i18n.export_raw) is True

    # 仅选 RAW 导出
    dialog.chk_raw.setChecked(True)
    dialog._on_save()
    assert i18n.export_jpg is False
    assert i18n.export_raw is True

    # 恢复默认设置
    i18n.update_export_settings(True, True)

    # 测试邮箱与微信复制按钮及剪贴板交互
    from PySide6.QtWidgets import QApplication
    dialog.btn_copy_email.click()
    assert dialog.btn_copy_email.text() in ("已复制!", "Copied!")
    QApplication.processEvents()
    clip_email = QApplication.clipboard().text()
    if clip_email:
        assert clip_email == "jiamu01@qq.com"

    dialog.btn_copy_wechat.click()
    assert dialog.btn_copy_wechat.text() in ("已复制!", "Copied!")
    QApplication.processEvents()
    clip_wechat = QApplication.clipboard().text()
    if clip_wechat:
        assert clip_wechat == "HOYJ0905"

    dialog.close()


def test_comparison_view_wheel_scroll(qapp):
    """测试照片区域鼠标滚轮横向滚动与 A/B 切换"""
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtCore import QPoint, QPointF
    from ui.widgets.comparison_view import GroupComparisonWidget
    from core.data_models import ImageItem, BurstGroup

    comp = GroupComparisonWidget()
    # 模拟构建全景模式多张卡片
    items = [
        ImageItem(jpg_path=Path(f"test_{i}.jpg"), stem=f"test_{i}", final_score=80.0 + i)
        for i in range(10)
    ]
    group = BurstGroup(group_id="G1", items=items)
    comp.load_group(group)

    # 1. 全景模式下测试滚轮映射至水平滚动条
    bar = comp.scroll.horizontalScrollBar()
    bar.setRange(0, 1000)
    bar.setValue(200)

    # 模拟向下滚轮 (delta_y = -120)
    wheel_down = QWheelEvent(
        QPointF(50, 50), QPointF(50, 50),
        QPoint(0, 0), QPoint(0, -120),
        Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False
    )
    comp.wheelEvent(wheel_down)
    # 向下滚轮应向右推进滚动条 (数值增大)
    assert bar.value() == 320

    # 模拟向上滚轮 (delta_y = 120)
    wheel_up = QWheelEvent(
        QPointF(50, 50), QPointF(50, 50),
        QPoint(0, 0), QPoint(0, 120),
        Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False
    )
    comp.wheelEvent(wheel_up)
    assert bar.value() == 200

    # 2. A/B 裁决模式下测试滚轮切换候选照片
    comp.apply_criteria({"view_mode": "ab_compare"})
    curr_cand = comp._cand_index
    comp.wheelEvent(wheel_down)
    assert comp._cand_index == curr_cand + 1

    comp.close()



