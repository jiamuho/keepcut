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
