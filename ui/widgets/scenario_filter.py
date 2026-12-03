"""
商业级专业分类集导航列表 (Pro Collection List Filter) - V2 纯中性黑灰版
对标 Capture One 目录收藏集与 Lightroom 交互规范：
1. 废除 Emoji/字符前缀，采用精致 13x13 矢量 SVG 图标 (全部照片/智能精选/淘汰废片)；
2. 规范 16px 固定宽度图标槽位，确保全部分类集标题文本 100% 绝对水平对齐；
3. 平整深灰选区色块 (#242428) 与 2px 极细左侧指示线；
4. 右侧数值纯净平铺，完美兼容高 DPI 缩放。
"""

from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QButtonGroup
)
from utils.i18n import t

_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "icons"


class ScenarioCollectionItem(QPushButton):
    """单行分类集卡片 (固定图标槽位 + 文字严密对齐 + 平整深灰选区)"""
    def __init__(self, icon_path: str, title: str, parent=None, prefix_symbol: str = ""):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(30)
        self.setCursor(Qt.PointingHandCursor)
        self.icon_path = icon_path
        self.prefix_symbol = prefix_symbol
        self.raw_title = title

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(8)

        # 1. 恒定 16x16 图标槽位 (彻底消除由于字符有无造成的缩进不对齐)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(16, 16)
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setStyleSheet("background: transparent; border: none;")
        self._load_icon(icon_path)
        layout.addWidget(self.icon_label)

        # 2. 纯净分类标题 (对齐起点严格恒定一致)
        self.lbl_title = QLabel()
        self.set_title(title)
        self.lbl_title.setStyleSheet("background: transparent; font-size: 12px; font-weight: 400; border: none; color: #a1a1aa;")
        layout.addWidget(self.lbl_title)

        layout.addStretch()

        # 3. 右侧纯净数值标签
        self.badge = QLabel("0")
        self.badge.setStyleSheet("background: transparent; color: #71717a; font-size: 11px; font-weight: 400; border: none;")
        layout.addWidget(self.badge)

        self._apply_style(False)

    def _load_icon(self, icon_path: str):
        self.icon_path = icon_path
        if icon_path and Path(icon_path).exists():
            pix = QIcon(str(icon_path)).pixmap(13, 13)
            self.icon_label.setPixmap(pix)
        else:
            self.icon_label.clear()

    def set_title(self, title: str):
        self.raw_title = title
        self.lbl_title.setText(title)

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
    """商业级分类集导航列表 (整行通栏纯中性黑灰排布，对齐三态质检模型)"""
    filter_changed = Signal(int)  # 0: 全部, 1: 精选, 2: 淘汰/排除, 3: 待复核

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(140)
        self._counts = (0, 0, 0, 0)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(3)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        # 换用统一规范的矢量 SVG 图标
        grid_icon = str(_ICONS_DIR / "grid.svg")
        star_icon = str(_ICONS_DIR / "star.svg")
        alert_icon = str(_ICONS_DIR / "alert.svg")

        self.card_all = ScenarioCollectionItem(grid_icon, t("sidebar.all_photos"), self)
        self.card_selected = ScenarioCollectionItem(star_icon, t("sidebar.ai_picks"), self, prefix_symbol="★")
        self.card_review = ScenarioCollectionItem(alert_icon, t("sidebar.needs_review"), self, prefix_symbol="?")
        self.card_vetoed = ScenarioCollectionItem(alert_icon, t("sidebar.rejects"), self, prefix_symbol="!")

        self.btn_group.addButton(self.card_all, 0)
        self.btn_group.addButton(self.card_selected, 1)
        self.btn_group.addButton(self.card_vetoed, 2)
        self.btn_group.addButton(self.card_review, 3)

        self.btn_group.idClicked.connect(self._on_button_clicked)

        main_layout.addWidget(self.card_all)
        main_layout.addWidget(self.card_selected)
        main_layout.addWidget(self.card_review)
        main_layout.addWidget(self.card_vetoed)

        self.card_all.setChecked(True)

    def retranslate_ui(self):
        """刷新侧边栏分类集语言"""
        self.card_all.set_title(t("sidebar.all_photos"))
        self.card_selected.set_title(t("sidebar.ai_picks"))
        self.card_review.set_title(t("sidebar.needs_review"))
        self.card_vetoed.set_title(t("sidebar.rejects"))
        self.update_counts(*self._counts)

    def _on_button_clicked(self, btn_id: int):
        self.card_all._apply_style(btn_id == 0)
        self.card_selected._apply_style(btn_id == 1)
        self.card_vetoed._apply_style(btn_id == 2)
        self.card_review._apply_style(btn_id == 3)
        self.filter_changed.emit(btn_id)

    def clear_selection(self):
        """清除所有宏观分类集的选中状态 (用于与下方连拍组列表互斥)"""
        self.btn_group.setExclusive(False)
        for btn in (self.card_all, self.card_selected, self.card_review, self.card_vetoed):
            btn.setChecked(False)
            btn._apply_style(False)
        self.btn_group.setExclusive(True)

    def current_row(self) -> int:
        """获取当前激活的宏观筛选行索引 (若未选中返回 -1)"""
        for r, btn in ((0, self.card_all), (1, self.card_selected), (2, self.card_vetoed), (3, self.card_review)):
            if btn.isChecked():
                return r
        return -1

    def set_current_row(self, row: int, emit_signal: bool = True):
        self.btn_group.setExclusive(False)
        for r, btn in ((0, self.card_all), (1, self.card_selected), (2, self.card_vetoed), (3, self.card_review)):
            is_active = (r == row)
            btn.setChecked(is_active)
            btn._apply_style(is_active)
        self.btn_group.setExclusive(True)
        if emit_signal:
            self.filter_changed.emit(row)

    def update_counts(self, groups_count: int, selected_count: int, vetoed_count: int, review_count: int = 0):
        self._counts = (groups_count, selected_count, vetoed_count, review_count)
        self.card_all.set_badge_text(t("sidebar.badge_groups", count=groups_count))
        self.card_selected.set_badge_text(t("sidebar.badge_photos", count=selected_count))
        self.card_review.set_badge_text(t("sidebar.badge_photos", count=review_count))
        self.card_vetoed.set_badge_text(t("sidebar.badge_photos", count=vetoed_count))
