"""
商业级专业分类集导航列表 (Pro Collection List Filter)
对标 Lightroom / Capture One 左侧相册收藏集交互标准：
整行通栏卡片排布、左右两端对齐、独立数值徽章胶囊，
彻底杜绝多字符截断问题，完美支持高 DPI 缩放与千位级照片计数。
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QButtonGroup, QFrame
)


class ScenarioCollectionItem(QPushButton):
    """单行分类集卡片 (整行通栏，左侧图标文字，右侧数值徽章)"""
    def __init__(self, icon_str: str, title: str, badge_type: str = "default", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self.badge_type = badge_type

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(6)

        prefix = f"{icon_str} " if icon_str else ""
        self.lbl_title = QLabel(f"{prefix}{title}")
        self.lbl_title.setStyleSheet("background: transparent; font-size: 12px; font-weight: 500;")
        layout.addWidget(self.lbl_title)

        layout.addStretch()

        self.badge = QLabel("0")
        self.badge.setStyleSheet("""
            background-color: #1a1e26;
            color: #94a3b8;
            font-size: 11px;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 4px;
            border: 1px solid #282e3b;
        """)
        layout.addWidget(self.badge)

        self._apply_style(False)

    def set_badge_text(self, text: str):
        self.badge.setText(text)

    def _apply_style(self, checked: bool):
        if checked:
            if self.badge_type == "success":    # 精选
                bg = "#0f231b"
                border = "#059669"
                txt_col = "#34d399"
                badge_bg = "#16382b"
                badge_col = "#6ee7b7"
                badge_border = "#059669"
            elif self.badge_type == "danger":   # 淘汰
                bg = "#221417"
                border = "#9f1239"
                txt_col = "#fca5a5"
                badge_bg = "#381a20"
                badge_col = "#fda4af"
                badge_border = "#9f1239"
            else:                              # 全部
                bg = "#121d28"
                border = "#0284c7"
                txt_col = "#38bdf8"
                badge_bg = "#1b2c3d"
                badge_col = "#7dd3fc"
                badge_border = "#0284c7"

            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    border: 1px solid {border};
                    border-radius: 6px;
                }}
            """)
            self.lbl_title.setStyleSheet(f"color: {txt_col}; font-weight: bold; font-size: 12px; background: transparent;")
            self.badge.setStyleSheet(f"""
                background-color: {badge_bg};
                color: {badge_col};
                font-weight: bold;
                font-size: 11px;
                padding: 2px 8px;
                border-radius: 4px;
                border: 1px solid {badge_border};
            """)
        else:
            self.setStyleSheet("""
                QPushButton {{
                    background-color: #14171d;
                    border: 1px solid #1f232d;
                    border-radius: 6px;
                }}
                QPushButton:hover {{
                    background-color: #1c2029;
                    border-color: #2c3240;
                }}
            """)
            self.lbl_title.setStyleSheet("color: #94a3b8; font-size: 12px; font-weight: 500; background: transparent;")
            self.badge.setStyleSheet("""
                background-color: #1a1e26;
                color: #64748b;
                font-size: 11px;
                font-weight: 500;
                padding: 2px 8px;
                border-radius: 4px;
                border: 1px solid #242936;
            """)

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._apply_style(checked)


class ScenarioFilterWidget(QWidget):
    """商业级分类集导航列表 (整行通栏纵向排布，彻底告别截断)"""
    filter_changed = Signal(int)  # 0: 全部, 1: 精选, 2: 淘汰

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(110)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(4)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.card_all = ScenarioCollectionItem("📁", "全部照片", "default", self)
        self.card_selected = ScenarioCollectionItem("★", "智能精选", "success", self)
        self.card_vetoed = ScenarioCollectionItem("❌", "淘汰照片", "danger", self)

        self.btn_group.addButton(self.card_all, 0)
        self.btn_group.addButton(self.card_selected, 1)
        self.btn_group.addButton(self.card_vetoed, 2)

        self.btn_group.idClicked.connect(self._on_button_clicked)

        main_layout.addWidget(self.card_all)
        main_layout.addWidget(self.card_selected)
        main_layout.addWidget(self.card_vetoed)

        self.card_all.setChecked(True)

    def _on_button_clicked(self, btn_id: int):
        self.card_all._apply_style(btn_id == 0)
        self.card_selected._apply_style(btn_id == 1)
        self.card_vetoed._apply_style(btn_id == 2)
        self.filter_changed.emit(btn_id)

    def set_current_row(self, row: int):
        btn = self.btn_group.button(row)
        if btn:
            btn.setChecked(True)
            self._on_button_clicked(row)

    def update_counts(self, groups_count: int, selected_count: int, vetoed_count: int):
        self.card_all.set_badge_text(f"{groups_count} 组")
        self.card_selected.set_badge_text(f"{selected_count} 张")
        self.card_vetoed.set_badge_text(f"{vetoed_count} 张")
