"""
看板与空状态引导控件 (Empty State & Folder Ready Dashboard)
提供直观的拖拽导入引导、即时文件扫描反馈卡片，消除无数据时的黑色死区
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
        icon_label.setStyleSheet("font-size: 64px;")
        icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon_label)

        title = QLabel("将相机照片文件夹拖入此处，或点击浏览选择")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f0f2f5;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("支持松下 (.RW2)、尼康 (.NEF)、索尼 (.ARW) 等相机 RAW 伴随 JPG 极速选优")
        subtitle.setStyleSheet("font-size: 13px; color: #94a3b8;")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        # 居中浏览按钮
        btn_browse = QPushButton("📁 浏览照片目录")
        btn_browse.setFixedSize(160, 40)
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
    """单个指标数据卡片"""
    def __init__(self, icon: str, title: str, value: str, color: str = "#10b981", parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: #202227;
                border: 1px solid #2d3039;
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        self.setFixedSize(220, 110)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        header = QLabel(f"{icon} {title}")
        header.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(header)

        val_label = QLabel(value)
        val_label.setStyleSheet(f"color: {color}; font-size: 22px; font-weight: bold;")
        layout.addWidget(val_label)


class FolderReadyView(QWidget):
    """状态 2: 文件夹已选定后的即时数据统计看板"""
    start_analysis_clicked = Signal(int, bool)  # keep_mode, dynamic_keep
    change_folder_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(24)

        # 1. 目录路径
        self.lbl_folder_path = QLabel("目录已载入: D:/...")
        self.lbl_folder_path.setStyleSheet("font-size: 16px; font-weight: bold; color: #f0f2f5;")
        self.lbl_folder_path.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_folder_path)

        # 2. 统计卡片横排
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(16)
        cards_layout.setAlignment(Qt.AlignCenter)

        self.card_jpg = StatCard("📸", "待筛选照片", "0 张 JPG", "#38bdf8")
        self.card_raw = StatCard("🎞️", "已配对 RAW", "0 份", "#a78bfa")
        self.card_time = StatCard("⏱️", "预估耗时", "约 0 秒", "#34d399")

        cards_layout.addWidget(self.card_jpg)
        cards_layout.addWidget(self.card_raw)
        cards_layout.addWidget(self.card_time)
        layout.addLayout(cards_layout)

        # 3. 策略调节与大启动按钮
        control_panel = QHBoxLayout()
        control_panel.setSpacing(12)
        control_panel.setAlignment(Qt.AlignCenter)

        control_panel.addWidget(QLabel("每组保留:"))
        self.cb_keep = QComboBox()
        self.cb_keep.addItems(["1 张 (最佳Top 1)", "2 张 (优选Top 2)", "动态分差 (分差<3%同时保留)"])
        self.cb_keep.setFixedWidth(200)
        control_panel.addWidget(self.cb_keep)

        btn_start = QPushButton("⚡ 立即开始智能选片")
        btn_start.setObjectName("action_btn")
        btn_start.setFixedSize(180, 40)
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
        btn_change.setFixedSize(100, 40)
        btn_change.clicked.connect(self.change_folder_clicked.emit)
        control_panel.addWidget(btn_change)

        layout.addLayout(control_panel)

    def update_summary(self, folder: Path, total_jpg: int, total_raw: int, raw_exts: str):
        """更新统计卡片数据"""
        self.lbl_folder_path.setText(f"📁 当前相册: {folder.resolve()}")
        self.card_jpg.findChild(QLabel, "").setText(f"{total_jpg} 张 JPG")
        # 查找 StatCard 中的数值标签
        for c in (self.card_jpg, self.card_raw, self.card_time):
            labels = c.findChildren(QLabel)
            if len(labels) >= 2:
                if c == self.card_jpg:
                    labels[1].setText(f"{total_jpg} 张")
                elif c == self.card_raw:
                    ext_str = f" ({raw_exts})" if raw_exts else ""
                    labels[1].setText(f"{total_raw} 份{ext_str}")
                elif c == self.card_time:
                    # 预估 0.08 秒/张
                    est_sec = max(2, int(total_jpg * 0.08))
                    labels[1].setText(f"约 {est_sec} 秒")

    def _on_start(self):
        idx = self.cb_keep.currentIndex()
        keep_mode = 1 if idx == 0 else (2 if idx == 1 else 1)
        dynamic_keep = (idx == 2)
        self.start_analysis_clicked.emit(keep_mode, dynamic_keep)
