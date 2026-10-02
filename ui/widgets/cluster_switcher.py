"""
连拍聚合程度 (相似度容差) 3 段式微胶囊切换控件 (Cluster Tolerance Switcher)
专为左侧栏定制的商业级分段控制器，提供 [🍃 保守] [✨ 标准 (推荐)] [⚡ 激进] 零延迟即时重聚类切换
采用低饱和度暗色调与微光边框，完美契合 Obsidian Studio Pro 规范
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QButtonGroup, QFrame
)


class ClusterModeButton(QPushButton):
    """单枚聚合模式按钮"""
    def __init__(self, icon_str: str, title: str, mode_key: str, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(26)
        self.setCursor(Qt.PointingHandCursor)
        self.mode_key = mode_key

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignCenter)

        prefix = f"{icon_str} " if icon_str else ""
        self.lbl_title = QLabel(f"{prefix}{title}")
        self.lbl_title.setStyleSheet("background: transparent; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.lbl_title)

        self._apply_style(False)

    def _apply_style(self, checked: bool):
        if checked:
            if self.mode_key == "conservative":
                bg = "#0f231b"
                border = "#059669"
                txt_col = "#34d399"
            elif self.mode_key == "aggressive":
                bg = "#221417"
                border = "#9f1239"
                txt_col = "#fda4af"
            else:  # standard
                bg = "#211a13"
                border = "#d97706"
                txt_col = "#fcd34d"

            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    border: 1px solid {border};
                    border-radius: 4px;
                }}
            """)
            self.lbl_title.setStyleSheet(f"color: {txt_col}; font-weight: bold; font-size: 11px; background: transparent;")
        else:
            self.setStyleSheet("""
                QPushButton {{
                    background-color: transparent;
                    border: none;
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    background-color: #1a1e27;
                }}
            """)
            self.lbl_title.setStyleSheet("color: #8492a6; font-size: 11px; background: transparent;")

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._apply_style(checked)


class ClusterToleranceWidget(QWidget):
    """三段式聚类容差胶囊切换控件 (左侧栏紧凑分段布局)"""
    tolerance_changed = Signal(str)  # "conservative", "standard", "aggressive"

    def __init__(self, default_mode: str = "standard", parent=None):
        super().__init__(parent)
        self.current_mode = default_mode
        self.setFixedHeight(32)
        self._init_ui()

    def _init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 胶囊轨道容器
        self.track_frame = QFrame(self)
        self.track_frame.setFixedHeight(32)
        self.track_frame.setStyleSheet("""
            QFrame {
                background-color: #121419;
                border: 1px solid #1e222b;
                border-radius: 6px;
            }
        """)

        track_layout = QHBoxLayout(self.track_frame)
        track_layout.setContentsMargins(2, 2, 2, 2)
        track_layout.setSpacing(2)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.btn_cons = ClusterModeButton("🍃", "保守", "conservative", self)
        self.btn_cons.setToolTip("细致抓拍模式：连拍间隔紧凑，对微表情极敏感，适合多表情保留")

        self.btn_std = ClusterModeButton("✨", "标准", "standard", self)
        self.btn_std.setToolTip("标准平衡模式 (推荐)：同景别同姿态智能收敛，人像写真黄金标准")

        self.btn_agg = ClusterModeButton("⚡", "激进", "aggressive", self)
        self.btn_agg.setToolTip("深度去重模式：强力缩减总组数，同机位同动作深度折叠出片")

        self.btn_group.addButton(self.btn_cons, 0)
        self.btn_group.addButton(self.btn_std, 1)
        self.btn_group.addButton(self.btn_agg, 2)

        self.btn_group.idClicked.connect(self._on_button_clicked)

        # 均分三等份宽度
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
