"""
顶部筛选与排序控制栏 (Filter & Sort Header Bar) - Obsidian Neutral Studio 专业版
承载范围筛选、状态过滤、三大排序策略 (时间/评分/精选淘汰优先) 以及三大并排对比视图模式。
"""

from typing import Dict, Any
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QWidget, QPushButton, QComboBox
)


class FilterSortHeaderBar(QFrame):
    """主核审区顶部筛选与排序控制栏 (36px 黄金工具栏规格)"""
    criteria_changed = Signal(dict)
    filter_changed = Signal(dict)
    sort_changed = Signal(str, bool)
    view_mode_changed = Signal(str)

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
                padding: 2px 8px;
                color: #d4d4d8;
                font-size: 11px;
                font-weight: 400;
                min-width: 72px;
            }
            QComboBox:hover {
                background-color: #222228;
                border-color: #3f3f46;
                color: #ffffff;
            }
            QComboBox::drop-down {
                border: none;
                width: 14px;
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
        """)
        self._sort_ascending = False  # 默认降序 (高分在前 / 最新在前)
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(10)

        # -------------------------------------------------------------
        # 1. 范围筛选与状态过滤 (Scope & Status)
        # -------------------------------------------------------------
        layout.addWidget(QLabel("范围"))
        self.cmb_scope = QComboBox()
        self.cmb_scope.addItem("本组照片", "group")
        self.cmb_scope.addItem("全部照片", "all")
        self.cmb_scope.currentIndexChanged.connect(self._on_criteria_updated)
        layout.addWidget(self.cmb_scope)

        layout.addWidget(QLabel("状态"))
        self.cmb_status = QComboBox()
        self.cmb_status.addItem("全部状态", "all")
        self.cmb_status.addItem("仅看精选 ★", "selected")
        self.cmb_status.addItem("仅看淘汰 !", "vetoed")
        self.cmb_status.addItem("仅看待决 ?", "unpicked")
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
        layout.addWidget(QLabel("排序"))
        self.cmb_sort = QComboBox()
        self.cmb_sort.addItem("AI 评分排序", "score")
        self.cmb_sort.addItem("拍摄时间排序", "time")
        self.cmb_sort.addItem("精选淘汰优先", "status")
        self.cmb_sort.currentIndexChanged.connect(self._on_sort_mode_changed)
        layout.addWidget(self.cmb_sort)

        # 升降序切换按钮 (精选淘汰优先模式下自动禁用并提示固定)
        self.btn_direction = QPushButton("↓ 降序")
        self.btn_direction.setObjectName("btn_direction")
        self.btn_direction.setCursor(Qt.PointingHandCursor)
        self.btn_direction.clicked.connect(self._on_toggle_direction)
        layout.addWidget(self.btn_direction)

        layout.addStretch()

        # 分割线
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.VLine)
        sep2.setStyleSheet("background-color: #242429; max-width: 1px; border: none; margin: 8px 4px;")
        layout.addWidget(sep2)

        # -------------------------------------------------------------
        # 3. 三大并排对比视图模式 (自适应多图 / A/B二选一 / 人脸特写对齐)
        # -------------------------------------------------------------
        layout.addWidget(QLabel("视图"))
        self.cmb_view_mode = QComboBox()
        self.cmb_view_mode.addItem("⊞ 并排对比 (自适应)", "adaptive")
        self.cmb_view_mode.addItem("⇄ A/B 纠结对比", "ab_compare")
        self.cmb_view_mode.addItem("☺ 人脸眼部对齐", "face_loupe")
        self.cmb_view_mode.currentIndexChanged.connect(self._on_criteria_updated)
        layout.addWidget(self.cmb_view_mode)

    def _on_sort_mode_changed(self):
        """当排序模式改变时，动态控制升降序按钮启用状态"""
        mode = self.cmb_sort.currentData()
        if mode == "status":
            # 精选淘汰优先无需升序或降序，自动禁用并展示固定指示
            self.btn_direction.setEnabled(False)
            self.btn_direction.setText("— 固定")
        else:
            self.btn_direction.setEnabled(True)
            self.btn_direction.setText("↑ 升序" if self._sort_ascending else "↓ 降序")

        self._on_criteria_updated()

    def _on_toggle_direction(self):
        """切换升降序"""
        self._sort_ascending = not self._sort_ascending
        self.btn_direction.setText("↑ 升序" if self._sort_ascending else "↓ 降序")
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
        return {
            "scope": self.cmb_scope.currentData(),
            "status": self.cmb_status.currentData(),
            "sort_mode": self.cmb_sort.currentData(),
            "ascending": self._sort_ascending if self.cmb_sort.currentData() != "status" else False,
            "view_mode": self.cmb_view_mode.currentData()
        }

    def set_counts(self, group_count: int, total_count: int):
        """动态更新范围下拉框中的照片计数"""
        self.cmb_scope.setItemText(0, f"本组照片 ({group_count})")
        self.cmb_scope.setItemText(1, f"全部照片 ({total_count})")
