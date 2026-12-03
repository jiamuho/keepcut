"""
顶部筛选与排序控制栏 (Filter & Sort Header Bar) - Obsidian Neutral Studio 专业版
承载范围筛选、状态过滤、三大排序策略 (时间/评分/精选淘汰优先) 以及三大并排对比视图模式。
"""

from pathlib import Path
from typing import Dict, Any
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QWidget, QPushButton, QComboBox, QButtonGroup
)
from utils.i18n import t

_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "icons"
_CHEVRON_SVG = str(_ICONS_DIR / "chevron_down.svg").replace("\\", "/")
_CHEVRON_HOVER_SVG = str(_ICONS_DIR / "chevron_down_hover.svg").replace("\\", "/")


class FilterSortHeaderBar(QFrame):
    """主核审区顶部筛选与排序控制栏 (36px 黄金工具栏规格)"""
    criteria_changed = Signal(dict)
    filter_changed = Signal(dict)
    sort_changed = Signal(str, bool)
    view_mode_changed = Signal(str)
    history_requested = Signal()
    loupe_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setObjectName("filter_sort_bar")
        self.setStyleSheet("""
            QFrame#filter_sort_bar {
                background-color: #141417;
                border: none;
                border-bottom: 1px solid #1e1e22;
            }
            QLabel {
                color: #71717a;
                font-size: 11px;
                font-weight: 500;
            }
            QComboBox {
                background-color: #1a1a1f;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 2px 20px 2px 8px;
                color: #d4d4d8;
                font-size: 11px;
                font-weight: 400;
                min-width: 76px;
            }
            QComboBox:hover {
                background-color: #222228;
                border-color: #3f3f46;
                color: #ffffff;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: center right;
                width: 16px;
                border: none;
                margin-right: 4px;
            }
            QComboBox::down-arrow {
                image: url("__CHEVRON_SVG__");
                width: 9px;
                height: 9px;
            }
            QComboBox::down-arrow:hover {
                image: url("__CHEVRON_HOVER_SVG__");
            }
            QComboBox QAbstractItemView {
                background-color: #18181c;
                border: 1px solid #28282e;
                border-radius: 3px;
                color: #e4e4e7;
                selection-background-color: #27272a;
                selection-color: #ffffff;
                outline: none;
            }
            QPushButton#btn_direction {
                background-color: #1a1a1f;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 2px 8px;
                color: #cbd5e1;
                font-size: 11px;
                font-weight: 500;
                min-width: 52px;
            }
            QPushButton#btn_direction:hover {
                background-color: #24242c;
                border-color: #3f3f46;
                color: #ffffff;
            }
            QPushButton#btn_direction:disabled {
                background-color: #121215;
                border-color: #1a1a1e;
                color: #52525b;
            }
            QPushButton#btn_view_adaptive, QPushButton#btn_view_ab {
                background-color: #1a1a1f;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 2px 10px;
                color: #a1a1aa;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton#btn_view_adaptive:hover, QPushButton#btn_view_ab:hover {
                background-color: #24242c;
                color: #ffffff;
            }
            QPushButton#btn_view_adaptive:checked, QPushButton#btn_view_ab:checked {
                background-color: #27272a;
                color: #ffffff;
                border-color: #52525b;
                font-weight: 600;
            }
        """.replace("__CHEVRON_SVG__", _CHEVRON_SVG).replace("__CHEVRON_HOVER_SVG__", _CHEVRON_HOVER_SVG))
        self._sort_ascending = False  # 默认降序 (高分在前 / 最新在前)
        self._excluded_count = 0
        self._history_count = 0
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(10)

        # -------------------------------------------------------------
        # 1. 状态过滤 (Status)
        # -------------------------------------------------------------
        self.lbl_status = QLabel(t("filter.status"))
        layout.addWidget(self.lbl_status)
        self.cmb_status = QComboBox()
        self.cmb_status.setFocusPolicy(Qt.NoFocus)
        self.cmb_status.addItem(t("filter.all"), "all")
        self.cmb_status.addItem(t("filter.picks_only"), "selected")
        self.cmb_status.addItem(t("filter.rejects_only"), "vetoed")
        self.cmb_status.addItem(t("filter.unpicked_only"), "unpicked")
        self.cmb_status.addItem(t("filter.review_only"), "review")
        self.cmb_status.currentIndexChanged.connect(self._on_criteria_updated)
        layout.addWidget(self.cmb_status)

        # 分割线
        sep1 = QFrame()
        sep1.setFrameShape(QFrame.VLine)
        sep1.setStyleSheet("background-color: #242429; max-width: 1px; border: none; margin: 8px 4px;")
        layout.addWidget(sep1)

        # -------------------------------------------------------------
        # 2. 三大排序方案 (时间 / 评分 / 精选淘汰优先)
        # -------------------------------------------------------------
        self.lbl_sort = QLabel(t("filter.sort"))
        layout.addWidget(self.lbl_sort)
        self.cmb_sort = QComboBox()
        self.cmb_sort.setFocusPolicy(Qt.NoFocus)
        self.cmb_sort.addItem(t("filter.sort_score"), "score")
        self.cmb_sort.addItem(t("filter.sort_time"), "time")
        self.cmb_sort.addItem(t("filter.sort_status"), "status")
        self.cmb_sort.currentIndexChanged.connect(self._on_sort_mode_changed)
        layout.addWidget(self.cmb_sort)

        # 升降序切换按钮 (精选淘汰优先模式下自动禁用并提示固定)
        self.btn_direction = QPushButton(t("filter.desc"))
        self.btn_direction.setObjectName("btn_direction")
        self.btn_direction.setFocusPolicy(Qt.NoFocus)
        self.btn_direction.setCursor(Qt.PointingHandCursor)
        self.btn_direction.clicked.connect(self._on_toggle_direction)
        layout.addWidget(self.btn_direction)

        self.btn_history = QPushButton()
        self.btn_history.setFocusPolicy(Qt.NoFocus)
        self.btn_history.setStyleSheet('color: #8e9baa; background: transparent; border: none; font-size: 11px; padding: 2px 6px;')
        self.btn_history.hide()
        self.btn_history.clicked.connect(self.history_requested.emit)
        layout.addWidget(self.btn_history)

        layout.addStretch()

        # 分割线
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.VLine)
        sep2.setStyleSheet("background-color: #242429; max-width: 1px; border: none; margin: 8px 4px;")
        layout.addWidget(sep2)

        # -------------------------------------------------------------
        # 3. 视图模式切换 (平铺并排 vs A/B 裁决) - 专业分段按钮组
        # -------------------------------------------------------------
        self.lbl_view = QLabel(t("filter.view"))
        layout.addWidget(self.lbl_view)
        self.view_btn_group = QButtonGroup(self)
        self.view_btn_group.setExclusive(True)

        self.btn_view_adaptive = QPushButton("⊞ " + t("filter.view_grid"))
        self.btn_view_adaptive.setObjectName("btn_view_adaptive")
        self.btn_view_adaptive.setFocusPolicy(Qt.NoFocus)
        self.btn_view_adaptive.setCheckable(True)
        self.btn_view_adaptive.setChecked(True)
        self.btn_view_adaptive.setCursor(Qt.PointingHandCursor)
        self.view_btn_group.addButton(self.btn_view_adaptive, 0)
        layout.addWidget(self.btn_view_adaptive)

        self.btn_view_ab = QPushButton("⇄ " + t("filter.view_ab"))
        self.btn_view_ab.setObjectName("btn_view_ab")
        self.btn_view_ab.setFocusPolicy(Qt.NoFocus)
        self.btn_view_ab.setCheckable(True)
        self.btn_view_ab.setCursor(Qt.PointingHandCursor)
        self.view_btn_group.addButton(self.btn_view_ab, 1)
        layout.addWidget(self.btn_view_ab)

        self.btn_view_loupe = QPushButton("⛶ " + t("filter.view_loupe"))
        self.btn_view_loupe.setObjectName("btn_view_loupe")
        self.btn_view_loupe.setFocusPolicy(Qt.NoFocus)
        self.btn_view_loupe.setCursor(Qt.PointingHandCursor)
        self.btn_view_loupe.setStyleSheet("""
            QPushButton {
                background-color: #1a1a1f;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 2px 10px;
                color: #a1a1aa;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #24242c;
                border-color: #3f3f46;
                color: #ffffff;
            }
        """)
        self.btn_view_loupe.clicked.connect(self.loupe_requested.emit)
        layout.addWidget(self.btn_view_loupe)

        self.view_btn_group.idClicked.connect(lambda _: self._on_criteria_updated())

    def retranslate_ui(self):
        """即时刷新语言文案"""
        self.lbl_status.setText(t("filter.status"))
        current_status = self.cmb_status.currentData()
        self.cmb_status.blockSignals(True)
        self.cmb_status.clear()
        self.cmb_status.addItem(t("filter.all"), "all")
        self.cmb_status.addItem(t("filter.picks_only"), "selected")
        self.cmb_status.addItem(t("filter.rejects_only"), "vetoed")
        self.cmb_status.addItem(t("filter.unpicked_only"), "unpicked")
        self.cmb_status.addItem(t("filter.review_only"), "review")
        if self._excluded_count:
            self.cmb_status.addItem(t("filter.human_rejected")+f' ({self._excluded_count})', "rejected")
        idx = self.cmb_status.findData(current_status)
        if idx >= 0:
            self.cmb_status.setCurrentIndex(idx)
        self.cmb_status.blockSignals(False)

        self.lbl_sort.setText(t("filter.sort"))
        current_sort = self.cmb_sort.currentData()
        self.cmb_sort.blockSignals(True)
        self.cmb_sort.clear()
        self.cmb_sort.addItem(t("filter.sort_score"), "score")
        self.cmb_sort.addItem(t("filter.sort_time"), "time")
        self.cmb_sort.addItem(t("filter.sort_status"), "status")
        idx = self.cmb_sort.findData(current_sort)
        if idx >= 0:
            self.cmb_sort.setCurrentIndex(idx)
        self.cmb_sort.blockSignals(False)

        if current_sort == "status":
            self.btn_direction.setText(t("filter.fixed"))
        else:
            self.btn_direction.setText(t("filter.asc") if self._sort_ascending else t("filter.desc"))

        self.lbl_view.setText(t("filter.view"))
        self.btn_view_adaptive.setText("⊞ " + t("filter.view_grid"))
        self.btn_view_ab.setText("⇄ " + t("filter.view_ab"))
        if hasattr(self, "btn_view_loupe"):
            self.btn_view_loupe.setText("⛶ " + t("filter.view_loupe"))
        self.btn_history.setText(t('filter.history', count=self._history_count))
        self.btn_history.setToolTip(t('filter.history_hint'))

    def set_feedback_counts(self, excluded, history):
        self._excluded_count, self._history_count = excluded, history
        current = self.cmb_status.currentData()
        self.cmb_status.blockSignals(True)
        index = self.cmb_status.findData('rejected')
        if index >= 0:
            self.cmb_status.removeItem(index)
        if excluded:
            self.cmb_status.addItem(t('filter.human_rejected')+f' ({excluded})', 'rejected')
        self.cmb_status.setCurrentIndex(max(0, self.cmb_status.findData(current)))
        self.cmb_status.blockSignals(False)
        self.btn_history.setText(t('filter.history', count=history))
        self.btn_history.setToolTip(t('filter.history_hint'))
        self.btn_history.setVisible(history > 0)
        if current == 'rejected' and not excluded:
            self._on_criteria_updated()

    def _on_sort_mode_changed(self):
        """当排序模式改变时，动态控制升降序按钮启用状态"""
        mode = self.cmb_sort.currentData()
        if mode == "status":
            # 精选淘汰优先无需升序或降序，自动禁用并展示固定指示
            self.btn_direction.setEnabled(False)
            self.btn_direction.setText(t("filter.fixed"))
        else:
            self.btn_direction.setEnabled(True)
            self.btn_direction.setText(t("filter.asc") if self._sort_ascending else t("filter.desc"))

        self._on_criteria_updated()

    def _on_toggle_direction(self):
        """切换升降序"""
        self._sort_ascending = not self._sort_ascending
        self.btn_direction.setText(t("filter.asc") if self._sort_ascending else t("filter.desc"))
        self._on_criteria_updated()

    def _on_criteria_updated(self):
        """汇总所有筛选与排序条件并对外广播"""
        criteria = self.get_criteria()
        self.criteria_changed.emit(criteria)
        self.filter_changed.emit({
            "scope": criteria["scope"],
            "status": criteria["status"]
        })
        self.sort_changed.emit(criteria["sort_mode"], criteria["ascending"])
        self.view_mode_changed.emit(criteria["view_mode"])

    def get_criteria(self) -> Dict[str, Any]:
        """获取当前生效的筛选与排序标准字典"""
        view_mode = "ab_compare" if self.btn_view_ab.isChecked() else "adaptive"
        return {
            "scope": "group",
            "status": self.cmb_status.currentData(),
            "sort_mode": self.cmb_sort.currentData(),
            "ascending": self._sort_ascending if self.cmb_sort.currentData() != "status" else False,
            "view_mode": view_mode
        }

    def set_view_mode(self, mode: str):
        """程序化切换视图模式"""
        if mode == "ab_compare":
            self.btn_view_ab.setChecked(True)
        else:
            self.btn_view_adaptive.setChecked(True)
        self._on_criteria_updated()

    def set_counts(self, group_count: int, total_count: int):
        """保持接口兼容，由状态栏统一呈现"""
        pass

