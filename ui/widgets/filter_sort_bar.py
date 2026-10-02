"""
顶部筛选与排序控制栏 (Filter & Sort Header Bar) - Obsidian Neutral Studio 专业版
放置于核审主工作区顶部，高度 36px，承载多维筛选、排序引擎与视图模式槽位。
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QWidget, QPushButton
)


class FilterSortHeaderBar(QFrame):
    """主核审区顶部筛选与排序控制栏 (36px 黄金工具栏规格)"""
    filter_changed = Signal(dict)
    sort_changed = Signal(str, bool)
    view_mode_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setObjectName("filter_sort_bar")
        self.setStyleSheet("""
            QFrame#filter_sort_bar {
                background-color: #141417;
                border: none;
                border-bottom: 1px solid #1e1e22;
            }
        """)
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(12)

        # 1. 左侧槽位：多维筛选过滤器容器 (Filter Slots)
        self.filter_container = QWidget()
        filter_layout = QHBoxLayout(self.filter_container)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setSpacing(6)

        lbl_filter_tag = QLabel("筛选")
        lbl_filter_tag.setStyleSheet("color: #71717a; font-size: 11px; font-weight: 600; letter-spacing: 0.5px;")
        filter_layout.addWidget(lbl_filter_tag)

        # 预留筛选占位指示
        self.filter_placeholder = QLabel("全部照片")
        self.filter_placeholder.setStyleSheet("""
            color: #a1a1aa;
            font-size: 11px;
            background-color: #1a1a1f;
            border: 1px solid #28282e;
            border-radius: 3px;
            padding: 2px 8px;
        """)
        filter_layout.addWidget(self.filter_placeholder)
        layout.addWidget(self.filter_container)

        # 分割微线
        sep1 = QFrame()
        sep1.setFrameShape(QFrame.VLine)
        sep1.setStyleSheet("background-color: #242429; max-width: 1px; border: none; margin: 8px 2px;")
        layout.addWidget(sep1)

        # 2. 中间槽位：排序引擎容器 (Sort Slots)
        self.sort_container = QWidget()
        sort_layout = QHBoxLayout(self.sort_container)
        sort_layout.setContentsMargins(0, 0, 0, 0)
        sort_layout.setSpacing(6)

        lbl_sort_tag = QLabel("排序")
        lbl_sort_tag.setStyleSheet("color: #71717a; font-size: 11px; font-weight: 600; letter-spacing: 0.5px;")
        sort_layout.addWidget(lbl_sort_tag)

        # 预留排序占位指示
        self.sort_placeholder = QLabel("智能评分 ▾")
        self.sort_placeholder.setStyleSheet("""
            color: #a1a1aa;
            font-size: 11px;
            background-color: #1a1a1f;
            border: 1px solid #28282e;
            border-radius: 3px;
            padding: 2px 8px;
        """)
        sort_layout.addWidget(self.sort_placeholder)
        layout.addWidget(self.sort_container)

        layout.addStretch()

        # 3. 右侧槽位：视图模式与密度切换 (View Slots)
        self.view_container = QWidget()
        view_layout = QHBoxLayout(self.view_container)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.setSpacing(6)

        self.lbl_view_mode = QLabel("并排对比")
        self.lbl_view_mode.setStyleSheet("color: #71717a; font-size: 11px;")
        view_layout.addWidget(self.lbl_view_mode)
        layout.addWidget(self.view_container)
