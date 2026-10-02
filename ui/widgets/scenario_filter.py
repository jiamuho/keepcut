"""
商业级专业分类集导航列表 (Pro Collection List Filter) - V2 纯中性黑灰版
对标 Capture One 目录收藏集与 Lightroom 交互规范：
1. 废除青色发光边框与粗边框，采用平整深灰选区色块 (#242428) 与 2px 极细左侧指示线；
2. 右侧数值纯净平铺，无多余药丸外框与阴影；
3. 彻底杜绝文字截断，完美兼容高 DPI 缩放。
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QButtonGroup
)


class ScenarioCollectionItem(QPushButton):
    """单行分类集卡片 (平整深灰选区 + 左侧极细指示线 + 右侧纯净数值)"""
    def __init__(self, prefix_symbol: str, title: str, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(30)
        self.setCursor(Qt.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(6)

        self.prefix_symbol = prefix_symbol
        self.raw_title = title
        if prefix_symbol == "!":
            prefix = "<font color='#fde047'><b>!</b></font> "
        elif prefix_symbol == "★":
            prefix = "<font color='#94a3b8'>★</font> "
        elif prefix_symbol:
            prefix = f"{prefix_symbol} "
        else:
            prefix = ""

        self.lbl_title = QLabel(f"{prefix}{title}")
        self.lbl_title.setStyleSheet("background: transparent; font-size: 12px; font-weight: 400; border: none; color: #a1a1aa;")
        layout.addWidget(self.lbl_title)

        layout.addStretch()

        self.badge = QLabel("0")
        self.badge.setStyleSheet("background: transparent; color: #71717a; font-size: 11px; font-weight: 400; border: none;")
        layout.addWidget(self.badge)

        self._apply_style(False)

    def set_badge_text(self, text: str):
        self.badge.setText(text)

    def _apply_style(self, checked: bool):
        if checked:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #242428;
                    border: none;
                    border-left: 2px solid #e4e4e7;
                    border-radius: 2px;
                }
            """)
            self.lbl_title.setStyleSheet("color: #ffffff; font-weight: 600; font-size: 12px; background: transparent; border: none;")
            self.badge.setStyleSheet("color: #a1a1aa; font-weight: 500; font-size: 11px; background: transparent; border: none;")
        else:
            self.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    border: none;
                    border-left: 2px solid transparent;
                    border-radius: 2px;
                }
                QPushButton:hover {
                    background-color: #1a1a1f;
                }
            """)
            self.lbl_title.setStyleSheet("color: #a1a1aa; font-size: 12px; font-weight: 400; background: transparent; border: none;")
            self.badge.setStyleSheet("color: #52525b; font-size: 11px; font-weight: 400; background: transparent; border: none;")

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._apply_style(checked)


class ScenarioFilterWidget(QWidget):
    """商业级分类集导航列表 (整行通栏纯中性黑灰排布)"""
    filter_changed = Signal(int)  # 0: 全部, 1: 精选, 2: 淘汰

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(110)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(3)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.card_all = ScenarioCollectionItem("", "全部照片", self)
        self.card_selected = ScenarioCollectionItem("★", "智能精选", self)
        self.card_vetoed = ScenarioCollectionItem("!", "淘汰照片", self)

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

    def clear_selection(self):
        """清除所有宏观分类集的选中状态 (用于与下方连拍组列表互斥)"""
        self.btn_group.setExclusive(False)
        self.card_all.setChecked(False)
        self.card_selected.setChecked(False)
        self.card_vetoed.setChecked(False)
        self.card_all._apply_style(False)
        self.card_selected._apply_style(False)
        self.card_vetoed._apply_style(False)
        self.btn_group.setExclusive(True)

    def current_row(self) -> int:
        """获取当前激活的宏观筛选行索引 (若未选中返回 -1)"""
        for r, btn in enumerate((self.card_all, self.card_selected, self.card_vetoed)):
            if btn.isChecked():
                return r
        return -1

    def set_current_row(self, row: int, emit_signal: bool = True):
        self.btn_group.setExclusive(False)
        for r, btn in enumerate((self.card_all, self.card_selected, self.card_vetoed)):
            is_active = (r == row)
            btn.setChecked(is_active)
            btn._apply_style(is_active)
        self.btn_group.setExclusive(True)
        if emit_signal:
            self.filter_changed.emit(row)

    def update_counts(self, groups_count: int, selected_count: int, vetoed_count: int):
        self.card_all.set_badge_text(f"{groups_count} 组")
        self.card_selected.set_badge_text(f"{selected_count} 张")
        self.card_vetoed.set_badge_text(f"{vetoed_count} 张")

