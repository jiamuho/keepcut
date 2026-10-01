"""
单元测试：GUI 主窗口及组件无头渲染与信号交互测试
"""

import sys
import pytest
from PySide6.QtWidgets import QApplication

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
    assert window.face_strip is not None
    assert window.comp_view is not None
    assert window.btn_dispatch.isEnabled() is False  # 初始未分析时分流按钮禁用
