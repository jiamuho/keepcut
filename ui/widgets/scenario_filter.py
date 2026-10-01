"""
商业级水平分段胶囊视图过滤器 (Horizontal Segmented Capsule Filter)
对标 Lightroom / macOS Pro App 顶部分类胶囊栏：
34px 一体化水平胶囊条、冷调优雅配色、告别突兀大红块、极大释放垂直空间
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QButtonGroup, QFrame
)


class ScenarioCapsuleButton(QPushButton):
    """单枚胶囊按钮"""
    def __init__(self, icon_str: str, title: str, badge_type: str = "default", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(28)
        self.setCursor(Qt.PointingHandCursor)
        self.badge_type = badge_type

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(3)
        layout.setAlignment(Qt.AlignCenter)

        prefix = f"{icon_str} " if icon_str else ""
        self.lbl_title = QLabel(f"{prefix}{title}")
        self.lbl_title.setStyleSheet("background: transparent; font-size: 11px;")
        layout.addWidget(self.lbl_title)

        self.badge = QLabel("0")
        self.badge.setStyleSheet("background: transparent; font-size: 11px;")
        layout.addWidget(self.badge)

        self._apply_style(False)

    def set_badge_text(self, text: str):
        self.badge.setText(text)

    def _apply_style(self, checked: bool):
        if checked:
            if self.badge_type == "success":    # 精选
                bg = "#122a20"
                border = "#10b981"
                txt_col = "#34d399"
                badge_col = "#6ee7b7"
            elif self.badge_type == "danger":   # 淘汰 (优雅冷玫瑰色，绝不突兀)
                bg = "#241619"
                border = "#881337"
                txt_col = "#fca5a5"
                badge_col = "#f87171"
            else:                              # 全部
                bg = "#182434"
                border = "#0284c7"
                txt_col = "#38bdf8"
                badge_col = "#7dd3fc"

            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    border: 1px solid {border};
                    border-radius: 4px;
                }}
            """)
            self.lbl_title.setStyleSheet(f"color: {txt_col}; font-weight: bold; font-size: 11px; background: transparent;")
            self.badge.setStyleSheet(f"color: {badge_col}; font-weight: bold; font-size: 11px; background: transparent;")
        else:
            self.setStyleSheet("""
                QPushButton {{
                    background-color: transparent;
                    border: none;
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    background-color: #1e222b;
                }}
            """)
            self.lbl_title.setStyleSheet("color: #8492a6; font-size: 11px; background: transparent;")
            self.badge.setStyleSheet("color: #64748b; font-size: 11px; background: transparent;")

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._apply_style(checked)


class ScenarioFilterWidget(QWidget):
    """水平三段式胶囊过滤栏 (34px 一体化嵌入)"""
    filter_changed = Signal(int)  # 0: 全部, 1: 精选, 2: 淘汰

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        self._init_ui()

    def _init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 外层胶囊轨道容器
        self.track_frame = QFrame(self)
        self.track_frame.setFixedHeight(34)
        self.track_frame.setStyleSheet("""
            QFrame {
                background-color: #13151a;
                border: 1px solid #232732;
                border-radius: 6px;
            }
        """)

        track_layout = QHBoxLayout(self.track_frame)
        track_layout.setContentsMargins(2, 2, 2, 2)
        track_layout.setSpacing(2)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.card_all = ScenarioCapsuleButton("", "全部", "default", self)
        self.card_selected = ScenarioCapsuleButton("★", "精选", "success", self)
        self.card_vetoed = ScenarioCapsuleButton("❌", "淘汰", "danger", self)

        self.btn_group.addButton(self.card_all, 0)
        self.btn_group.addButton(self.card_selected, 1)
        self.btn_group.addButton(self.card_vetoed, 2)

        self.btn_group.idClicked.connect(self._on_button_clicked)

        track_layout.addWidget(self.card_all)
        track_layout.addWidget(self.card_selected)
        track_layout.addWidget(self.card_vetoed)

        main_layout.addWidget(self.track_frame)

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
