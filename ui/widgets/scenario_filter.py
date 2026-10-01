"""
商业级场景过滤分段导航卡片组 (Scenario Filter Segment Widget)
对标 Aftershoot / Lightroom 左侧过滤器：
100% 完整常驻展开、自适应无滚动条截断，高对比红绿灰统计胶囊
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QButtonGroup
)


class ScenarioFilterItem(QPushButton):
    """单条场景过滤卡片按钮"""
    def __init__(self, icon_str: str, title: str, badge_text: str, badge_type: str = "default", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(38)
        self.setCursor(Qt.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(8)

        self.lbl_title = QLabel(f"{icon_str}  <b>{title}</b>")
        self.lbl_title.setStyleSheet("background: transparent; color: #e2e8f0; font-size: 12px;")
        layout.addWidget(self.lbl_title)

        layout.addStretch()

        self.badge = QLabel(badge_text)
        self.badge_type = badge_type
        self._apply_badge_style()
        layout.addWidget(self.badge)

        self._apply_button_style(False)

    def set_badge_text(self, text: str):
        self.badge.setText(text)

    def _apply_badge_style(self):
        if self.badge_type == "success":  # 精选
            self.badge.setStyleSheet("""
                background-color: #14532d;
                color: #4ade80;
                font-weight: bold;
                font-size: 11px;
                padding: 2px 7px;
                border-radius: 4px;
            """)
        elif self.badge_type == "danger":  # 淘汰废片
            self.badge.setStyleSheet("""
                background-color: #451a1a;
                color: #f87171;
                font-weight: bold;
                font-size: 11px;
                padding: 2px 7px;
                border-radius: 4px;
            """)
        else:  # 全部
            self.badge.setStyleSheet("""
                background-color: #1e2430;
                color: #94a3b8;
                font-weight: 500;
                font-size: 11px;
                padding: 2px 7px;
                border-radius: 4px;
            """)

    def _apply_button_style(self, checked: bool):
        if checked:
            if self.badge_type == "success":
                border_col = "#10b981"
                bg_col = "#132b21"
            elif self.badge_type == "danger":
                border_col = "#ef4444"
                bg_col = "#2a1618"
            else:
                border_col = "#38bdf8"
                bg_col = "#1a2533"

            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg_col};
                    border: 1px solid {border_col};
                    border-radius: 6px;
                    text-align: left;
                }}
            """)
        else:
            self.setStyleSheet("""
                QPushButton {{
                    background-color: #1a1d24;
                    border: 1px solid #282c37;
                    border-radius: 6px;
                    text-align: left;
                }}
                QPushButton:hover {{
                    background-color: #232731;
                    border-color: #3b4252;
                }}
            """)

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._apply_button_style(checked)


class ScenarioFilterWidget(QWidget):
    """场景过滤聚合组件 (常驻展开，3个卡片绝对可见，0滚动条)"""
    filter_changed = Signal(int)  # 0: 全部, 1: 精选, 2: 淘汰

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.card_all = ScenarioFilterItem("🖼️", "全部连拍组", "0 组", "default", self)
        self.card_selected = ScenarioFilterItem("★", "推荐精选", "0 张", "success", self)
        self.card_vetoed = ScenarioFilterItem("❌", "淘汰废片", "0 张", "danger", self)

        self.btn_group.addButton(self.card_all, 0)
        self.btn_group.addButton(self.card_selected, 1)
        self.btn_group.addButton(self.card_vetoed, 2)

        self.btn_group.idClicked.connect(self._on_button_clicked)

        layout.addWidget(self.card_all)
        layout.addWidget(self.card_selected)
        layout.addWidget(self.card_vetoed)

        self.card_all.setChecked(True)
        self.setFixedHeight(126)  # 38*3 + 6*2 = 126px

    def _on_button_clicked(self, btn_id: int):
        self.card_all._apply_button_style(btn_id == 0)
        self.card_selected._apply_button_style(btn_id == 1)
        self.card_vetoed._apply_button_style(btn_id == 2)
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
