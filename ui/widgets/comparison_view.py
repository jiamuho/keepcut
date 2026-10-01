"""
当前连拍组全景并排对比视图 (Group Side-by-Side Comparison Widget)
支持大图平铺对比、快捷键 1~9 选择切换、高亮精选边框及配对 RAW 标记
"""

from pathlib import Path
from typing import Optional, List
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame, QScrollArea
)

from core.data_models import ImageItem, BurstGroup
from utils.image_io import ImageIO


class PhotoCardWidget(QFrame):
    """单张全景对比卡片"""
    toggled = Signal(str)  # 传递 stem

    def __init__(self, item: ImageItem, index: int, parent=None):
        super().__init__(parent)
        self.item = item
        self.index = index
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("photo_card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # 顶部标签栏: 快捷键序号 + 状态徽章
        top_bar = QHBoxLayout()
        key_label = QLabel(f"<font color='#38bdf8'><b>[{self.index}]</b></font>")
        top_bar.addWidget(key_label)

        top_bar.addStretch()

        self.badge_label = QLabel()
        top_bar.addWidget(self.badge_label)
        layout.addLayout(top_bar)

        # 核心全景图片显示区
        self.img_label = QLabel()
        self.img_label.setAlignment(Qt.AlignCenter)
        self.img_label.setMinimumSize(220, 280)
        self.img_label.setStyleSheet("background-color: #121316; border-radius: 6px;")
        self._load_image()
        layout.addWidget(self.img_label, 1)

        # 底部信息与切换按钮
        bottom_bar = QHBoxLayout()
        raw_tag = f" <font color='#a78bfa'>(+{self.item.raw_path.suffix.upper()[1:]})</font>" if self.item.raw_path else ""
        self.name_label = QLabel(f"<b>{self.item.stem}</b>{raw_tag}")
        self.name_label.setStyleSheet("font-size: 11px;")
        bottom_bar.addWidget(self.name_label)

        bottom_bar.addStretch()

        self.toggle_btn = QPushButton("设为精选")
        self.toggle_btn.clicked.connect(self._on_toggle)
        bottom_bar.addWidget(self.toggle_btn)
        layout.addLayout(bottom_bar)

        self.update_state_view()

    def _load_image(self):
        pix = ImageIO.read_qpixmap(
            self.item.jpg_path,
            rotation_angle=self.item.rotation_angle,
            max_size=(640, 840)
        )
        if not pix.isNull():
            scaled = pix.scaled(320, 420, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.img_label.setPixmap(scaled)
        else:
            self.img_label.setText("载入失败")

    def update_state_view(self):
        """刷新精选边框与按钮文本"""
        if self.item.is_selected:
            self.badge_label.setText("<font color='#34d399'><b>★ 已精选</b></font>")
            self.toggle_btn.setText("取消精选")
            self.toggle_btn.setStyleSheet("background-color: #1e3a2f; color: #34d399; border-color: #10b981;")
            self.setStyleSheet(
                "#photo_card { background-color: #192621; border: 2px solid #10b981; border-radius: 8px; }"
            )
        elif self.item.is_vetoed:
            self.badge_label.setText(f"<font color='#f87171'><b>❌ {self.item.veto_reason}</b></font>")
            self.toggle_btn.setText("改选保留")
            self.toggle_btn.setStyleSheet("")
            self.setStyleSheet(
                "#photo_card { background-color: #221c1d; border: 1px solid #7f1d1d; border-radius: 8px; }"
            )
        else:
            self.badge_label.setText("<font color='#64748b'>备选未选中</font>")
            self.toggle_btn.setText("设为精选")
            self.toggle_btn.setStyleSheet("")
            self.setStyleSheet(
                "#photo_card { background-color: #202227; border: 1px solid #333640; border-radius: 8px; }"
            )

    def _on_toggle(self):
        self.toggled.emit(self.item.stem)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggled.emit(self.item.stem)


class GroupComparisonWidget(QWidget):
    """当前组全景平铺对比区域"""
    item_selection_toggled = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_group: Optional[BurstGroup] = None
        self.cards: List[PhotoCardWidget] = []
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.container = QWidget()
        self.h_layout = QHBoxLayout(self.container)
        self.h_layout.setContentsMargins(10, 10, 10, 10)
        self.h_layout.setSpacing(14)
        self.h_layout.setAlignment(Qt.AlignLeft)

        self.scroll.setWidget(self.container)
        main_layout.addWidget(self.scroll)

    def load_group(self, group: Optional[BurstGroup]):
        self.current_group = group
        self.cards.clear()

        # 清空现有子控件
        while self.h_layout.count():
            item = self.h_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if not group or not group.items:
            return

        for idx, it in enumerate(group.items, start=1):
            card = PhotoCardWidget(it, index=idx)
            card.toggled.connect(self._on_item_toggled)
            self.h_layout.addWidget(card)
            self.cards.append(card)

    def _on_item_toggled(self, stem: str):
        self.item_selection_toggled.emit(stem)

    def trigger_shortcut(self, index: int):
        """数字键 1~9 快捷触发选择"""
        if 1 <= index <= len(self.cards):
            card = self.cards[index - 1]
            card._on_toggle()

    def refresh_views(self):
        """刷新所有卡片样式"""
        for c in self.cards:
            c.update_state_view()
