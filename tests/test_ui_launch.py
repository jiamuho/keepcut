"""
单元测试：GUI 主窗口及商业级线性工作流状态机测试
"""

from pathlib import Path
import pytest
from PySide6.QtWidgets import QApplication

from core.data_models import ImageItem, BurstGroup
from ui.main_window import MainWindow


@pytest.fixture(scope="session")
def qapp():
    """确保测试会话中存在全局 QApplication 实例"""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_main_window_instantiation(qapp):
    """测试主窗口与各子控件正常初始化无崩溃"""
    window = MainWindow()
    assert window.windowTitle().startswith("眸选 (Glint)")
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
    assert "连拍组 01" in window.group_list.item(0).text()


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
    """测试场景过滤水平分段胶囊：34px 紧凑一体化，徽章与切换正常"""
    from ui.widgets.scenario_filter import ScenarioFilterWidget
    widget = ScenarioFilterWidget()
    assert widget.height() == 34
    assert widget.card_all.isChecked() is True

    # 验证徽章刷新
    widget.update_counts(65, 40, 15)
    assert widget.card_all.badge.text() == "65 组"
    assert widget.card_selected.badge.text() == "40 张"
    assert widget.card_vetoed.badge.text() == "15 张"

    # 验证切换
    clicked_id = []
    widget.filter_changed.connect(lambda i: clicked_id.append(i))
    widget.set_current_row(1)
    assert clicked_id == [1]
    assert widget.card_selected.isChecked() is True
    assert widget.card_all.isChecked() is False


def test_in_place_toggle_and_pagination(qapp, tmp_path):
    """测试核审工作区流式分页与原地极速刷新 (无卡顿重建)"""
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

    # 验证大容量分页自动唤起，且当前页最多渲染 10 张
    assert not comp_view.pagination_bar.isHidden()
    assert len(comp_view.cards) == 10
    assert comp_view.cards[0].item.stem == "P_00"

    # 验证原地刷新状态 (无需重新重建所有卡片)
    orig_card_id = id(comp_view.cards[0])
    items[0].is_selected = True
    comp_view.update_card_state("P_00")
    assert id(comp_view.cards[0]) == orig_card_id
    assert "★ 已精选" in comp_view.cards[0].badge_label.text()

    # 验证下一页切换
    comp_view._on_next_page()
    assert len(comp_view.cards) == 5
    assert comp_view.cards[0].item.stem == "P_10"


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

