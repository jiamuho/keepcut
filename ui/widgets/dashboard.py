"""
看板与空状态引导控件 (Empty State & Folder Ready Dashboard)
提供直观的拖拽导入引导、无截断的高清晰度数据卡片，消除无数据时的黑色死区与控件冗余
"""

from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QComboBox
)


class EmptyStateView(QWidget):
    """状态 1: 尚未选择文件夹时的引导界面"""
    browse_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(16)

        # 核心图标与引导
        icon_label = QLabel("📷")
        icon_label.setStyleSheet("font-size: 64px; background: transparent;")
        icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon_label)

        title = QLabel("将相机照片文件夹拖入此处，或点击浏览选择")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f0f2f5; background: transparent;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("支持松下 (.RW2)、尼康 (.NEF)、索尼 (.ARW) 等相机 RAW 伴随 JPG 极速选优")
        subtitle.setStyleSheet("font-size: 13px; color: #94a3b8; background: transparent;")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        # 居中浏览按钮
        btn_browse = QPushButton("📁 浏览照片目录")
        btn_browse.setFixedSize(160, 42)
        btn_browse.setStyleSheet("""
            QPushButton {
                background-color: #2b2e37;
                border: 1px solid #3c404d;
                border-radius: 6px;
                color: #ffffff;
                font-weight: bold;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #383c48;
                border-color: #10b981;
            }
        """)
        btn_browse.clicked.connect(self.browse_clicked.emit)
        layout.addWidget(btn_browse, 0, Qt.AlignCenter)


class StatCard(QFrame):
    """单个指标数据卡片 (显式成员变量，杜绝 QSS 样式污染与文字截断)"""
    def __init__(self, icon: str, title: str, initial_value: str, color: str = "#10b981", parent=None):
        super().__init__(parent)
        self.setObjectName("stat_card")
        self.setFixedSize(240, 110)
        self.setStyleSheet("""
            #stat_card {
                background-color: #202227;
                border: 1px solid #2d3039;
                border-radius: 8px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignCenter)

        self.title_label = QLabel(f"{icon} {title}")
        self.title_label.setStyleSheet("color: #94a3b8; font-size: 13px; font-weight: 500; background: transparent; border: none;")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        self.val_label = QLabel(initial_value)
        self.val_label.setStyleSheet(f"color: {color}; font-size: 22px; font-weight: bold; background: transparent; border: none;")
        self.val_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.val_label)

    def set_value(self, text: str):
        """精准更新数值文本"""
        self.val_label.setText(text)


class FolderReadyView(QWidget):
    """状态 2: 文件夹已选定后的即时数据统计看板 (唯一操作面板)"""
    start_analysis_clicked = Signal(int, bool)  # keep_mode, dynamic_keep
    change_folder_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(28)

        # 1. 目录路径
        self.lbl_folder_path = QLabel("📁 当前相册: 尚未载入")
        self.lbl_folder_path.setStyleSheet("font-size: 15px; font-weight: 600; color: #f0f2f5; background: transparent;")
        self.lbl_folder_path.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_folder_path)

        # 2. 统计卡片横排 (大字号、饱满间距)
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(18)
        cards_layout.setAlignment(Qt.AlignCenter)

        self.card_jpg = StatCard("📸", "待筛选照片", "0 张 JPG", "#38bdf8")
        self.card_raw = StatCard("🎞️", "已配对 RAW 原片", "0 份", "#a78bfa")
        self.card_time = StatCard("⏱️", "预估分析耗时", "约 0 秒", "#34d399")

        cards_layout.addWidget(self.card_jpg)
        cards_layout.addWidget(self.card_raw)
        cards_layout.addWidget(self.card_time)
        layout.addLayout(cards_layout)

        # 3. 唯一的策略调节与大启动按钮栏
        control_panel = QHBoxLayout()
        control_panel.setSpacing(14)
        control_panel.setAlignment(Qt.AlignCenter)

        lbl_keep = QLabel("每组保留:")
        lbl_keep.setStyleSheet("font-size: 13px; color: #cbd5e1; background: transparent;")
        control_panel.addWidget(lbl_keep)

        self.cb_keep = QComboBox()
        self.cb_keep.addItems(["1 张 (最佳Top 1)", "2 张 (优选Top 2)", "动态分差 (分差<3%同时保留)"])
        self.cb_keep.setFixedWidth(210)
        self.cb_keep.setFixedHeight(38)
        control_panel.addWidget(self.cb_keep)

        btn_start = QPushButton("⚡ 立即开始智能选片")
        btn_start.setObjectName("action_btn")
        btn_start.setFixedSize(180, 38)
        btn_start.setStyleSheet("""
            QPushButton#action_btn {
                background-color: #10b981;
                border: 1px solid #059669;
                border-radius: 6px;
                color: #ffffff;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton#action_btn:hover {
                background-color: #059669;
            }
        """)
        btn_start.clicked.connect(self._on_start)
        control_panel.addWidget(btn_start)

        btn_change = QPushButton("更换目录")
        btn_change.setFixedSize(90, 38)
        btn_change.setStyleSheet("""
            QPushButton {
                background-color: #2b2e37;
                border: 1px solid #3c404d;
                border-radius: 6px;
                color: #94a3b8;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #383c48;
                color: #f0f2f5;
            }
        """)
        btn_change.clicked.connect(self.change_folder_clicked.emit)
        control_panel.addWidget(btn_change)

        layout.addLayout(control_panel)

    def update_summary(self, folder: Path, total_jpg: int, total_raw: int, raw_exts: str):
        """准确更新统计卡片数据"""
        self.lbl_folder_path.setText(f"📁 当前相册: {folder.resolve()}")
        self.card_jpg.set_value(f"{total_jpg} 张")
        ext_str = f" ({raw_exts})" if raw_exts else ""
        self.card_raw.set_value(f"{total_raw} 份{ext_str}")
        est_sec = max(2, int(total_jpg * 0.08))
        self.card_time.set_value(f"约 {est_sec} 秒")

    def _on_start(self):
        idx = self.cb_keep.currentIndex()
        keep_mode = 1 if idx == 0 else (2 if idx == 1 else 1)
        dynamic_keep = (idx == 2)
        self.start_analysis_clicked.emit(keep_mode, dynamic_keep)
