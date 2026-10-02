"""
连拍聚合程度 (相似度容差) 3 段式单色工业微分段控制器 (Cluster Tolerance Switcher)
专为左侧栏定制的单色极简分段控制器，对标 macOS / Capture One 原生控件规范：
1. 彻底去除所有幼稚 Emoji (🍃、✨、⚡) 与红绿刺眼边框；
2. 采用纯净中性深灰底色 (#2c2c32) 指示激活状态，微圆角 3px，浑然一体。
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QButtonGroup, QFrame
)


class ClusterModeButton(QPushButton):
    """单枚聚合模式按钮 (单色极简)"""
    def __init__(self, title: str, mode_key: str, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(22)
        self.setCursor(Qt.PointingHandCursor)
        self.mode_key = mode_key

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)

        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("background: transparent; font-size: 11px; font-weight: 400;")
        layout.addWidget(self.lbl_title)

        self._apply_style(False)

    def _apply_style(self, checked: bool):
        if checked:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #2c2c32;
                    border: none;
                    border-radius: 2px;
                }
            """)
            self.lbl_title.setStyleSheet("color: #ffffff; font-weight: 600; font-size: 11px; background: transparent; border: none;")
        else:
            self.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    border: none;
                    border-radius: 2px;
                }
                QPushButton:hover {
                    background-color: #1e1e24;
                }
            """)
            self.lbl_title.setStyleSheet("color: #8e8e93; font-size: 11px; font-weight: 400; background: transparent; border: none;")

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._apply_style(checked)


class ClusterToleranceWidget(QWidget):
    """三段式聚类容差分段切换控件 (左侧栏单色极简工业设计)"""
    tolerance_changed = Signal(str)  # "conservative", "standard", "aggressive"

    def __init__(self, default_mode: str = "standard", parent=None):
        super().__init__(parent)
        self.current_mode = default_mode
        self.setFixedHeight(26)
        self._init_ui()

    def _init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 胶囊轨道容器
        self.track_frame = QFrame(self)
        self.track_frame.setFixedHeight(26)
        self.track_frame.setStyleSheet("""
            QFrame {
                background-color: #141418;
                border: 1px solid #202026;
                border-radius: 3px;
            }
        """)

        track_layout = QHBoxLayout(self.track_frame)
        track_layout.setContentsMargins(1, 1, 1, 1)
        track_layout.setSpacing(1)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.btn_cons = ClusterModeButton("轻度去重", "conservative", self)
        self.btn_cons.setToolTip("轻度去重：连拍分得更细，稍有微动即建新组，多留表情变化，防止漏片")

        self.btn_std = ClusterModeButton("标准", "standard", self)
        self.btn_std.setToolTip("标准去重 (推荐)：兼顾动作与表情，人像客片日常平衡推荐")

        self.btn_agg = ClusterModeButton("强力去重", "aggressive", self)
        self.btn_agg.setToolTip("强力去重：同机位动作深度合并，快速去重，只挑顶尖大片")

        self.btn_group.addButton(self.btn_cons, 0)
        self.btn_group.addButton(self.btn_std, 1)
        self.btn_group.addButton(self.btn_agg, 2)

        self.btn_group.idClicked.connect(self._on_button_clicked)

        track_layout.addWidget(self.btn_cons, 1)
        track_layout.addWidget(self.btn_std, 1)
        track_layout.addWidget(self.btn_agg, 1)

        main_layout.addWidget(self.track_frame)

        self.set_mode(self.current_mode)

    def _on_button_clicked(self, btn_id: int):
        mode_map = {0: "conservative", 1: "standard", 2: "aggressive"}
        mode = mode_map.get(btn_id, "standard")
        self.set_mode(mode)
        self.tolerance_changed.emit(mode)

    def set_mode(self, mode: str):
        self.current_mode = mode
        self.btn_cons.setChecked(mode == "conservative")
        self.btn_std.setChecked(mode == "standard")
        self.btn_agg.setChecked(mode == "aggressive")
