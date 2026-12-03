"""
相册导入与选片配置面板 (Project Setup & Ingestion Dashboard)
对标 Aftershoot / Narrative Select 商业级设计规范：
1. 顶部相册多文件层叠封面卡片：以真实照片呈现多文件相册堆叠视觉质感；
2. 三档分组粒度与固定的一张选片规则；
3. 一体化进度条与操作流：零歧义、零冗余。
"""

from pathlib import Path
from typing import Optional, List
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath, QPixmap, QIcon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QProgressBar, QStackedWidget, QCheckBox
)

from utils.image_io import ImageIO
from ui.widgets.cluster_switcher import ClusterToleranceWidget
from utils.i18n import t

_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "icons"


class AlbumCoverStackWidget(QWidget):
    """现代暗房单画幅照片封面展台 (Modern Studio Frame - 3px微圆角与纯中性暗标)"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(260, 160)
        self.cover_pixmap: Optional[QPixmap] = None
        self.total_count: int = 0

    def set_cover(self, pixmap: Optional[QPixmap], count: int):
        self.cover_pixmap = pixmap
        self.total_count = count
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        frame_rect = QRectF(10, 10, 240, 140)
        path = QPainterPath()
        path.addRoundedRect(frame_rect, 3, 3)

        painter.save()
        painter.setClipPath(path)

        if self.cover_pixmap and not self.cover_pixmap.isNull():
            scaled = self.cover_pixmap.scaled(
                int(frame_rect.width()), int(frame_rect.height()),
                Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            sx = int(frame_rect.x() + (frame_rect.width() - scaled.width()) / 2)
            sy = int(frame_rect.y() + (frame_rect.height() - scaled.height()) / 2)
            painter.drawPixmap(sx, sy, scaled)
        else:
            painter.fillPath(path, QColor(18, 20, 24))
            painter.setPen(QColor(113, 113, 122))
            font = painter.font()
            font.setPointSize(10)
            painter.setFont(font)
            painter.drawText(frame_rect, Qt.AlignCenter, "相册缩略图")

        painter.restore()

        # 纯中性极细边框 (3px 微圆角)
        painter.setPen(QPen(QColor(36, 36, 41), 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(frame_rect, 3, 3)

        # 右下角暗房半透明微标牌 (0 绿边，0 Emoji)
        if self.total_count > 0:
            badge_text = f"{self.total_count} 张"
            badge_w = 58
            badge_h = 20
            badge_rect = QRectF(frame_rect.right() - badge_w - 6, frame_rect.bottom() - badge_h - 6, badge_w, badge_h)
            painter.setBrush(QColor(14, 14, 17, 215))
            painter.setPen(QPen(QColor(42, 42, 48), 1.0))
            painter.drawRoundedRect(badge_rect, 2, 2)

            font = painter.font()
            font.setPointSize(9)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor(161, 161, 170))
            painter.drawText(badge_rect, Qt.AlignCenter, badge_text)


class ProjectSetupWidget(QWidget):
    """商业级相册导入与启动配置统一工作面板"""
    browse_clicked = Signal()
    start_analysis_clicked = Signal(int, bool, str)  # keep_mode, dynamic_keep, cluster_mode
    cancel_analysis_clicked = Signal()
    change_folder_clicked = Signal()
    return_workstation_clicked = Signal()
    quick_resume_clicked = Signal()
    recursive_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_folder: Optional[Path] = None
        self.total_jpg = 0
        self.total_raw = 0
        self.raw_exts_str = ""
        self.selected_cluster_mode = "standard"  # 默认连拍聚合度: 标准平衡
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setAlignment(Qt.AlignCenter)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # 内部堆叠器：0=空状态引导，1=就绪配置卡片
        self.stack = QStackedWidget()

        # Page 0: 空状态引导页
        self.page_empty = self._create_empty_page()
        self.stack.addWidget(self.page_empty)

        # Page 1: 就绪配置与启动卡片
        self.page_ready = self._create_ready_page()
        self.stack.addWidget(self.page_ready)

        main_layout.addWidget(self.stack)

    def _create_empty_page(self) -> QWidget:
        """未导入相册时的旗舰级实线极简引导页 (零虚线，高级平整微质感)"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignCenter)
        layout.setContentsMargins(0, 0, 0, 0)

        # 核心主卡片容器 (纯净暗房实线、4px微圆角、中性深灰)
        card = QFrame()
        card.setObjectName("empty_state_card")
        card.setFixedSize(480, 240)
        card.setStyleSheet("""
            #empty_state_card {
                background-color: #151518;
                border: 1px solid #242429;
                border-radius: 4px;
            }
            #empty_state_card:hover {
                border-color: #3f3f46;
            }
            #empty_state_card QLabel {
                border: none;
                background: transparent;
            }
        """)

        card_layout = QVBoxLayout(card)
        card_layout.setAlignment(Qt.AlignCenter)
        card_layout.setContentsMargins(32, 24, 32, 24)
        card_layout.setSpacing(12)

        # 1. 顶部照片图标底座 (52x52 现代微圆角暗底，28px 矢量照片图标)
        icon_box = QFrame()
        icon_box.setFixedSize(52, 52)
        icon_box.setStyleSheet("""
            background-color: #1a1a20;
            border: 1px solid #282832;
            border-radius: 6px;
        """)
        ib_layout = QVBoxLayout(icon_box)
        ib_layout.setContentsMargins(0, 0, 0, 0)
        ib_layout.setAlignment(Qt.AlignCenter)

        icon_label = QLabel()
        pix = QIcon(str(_ICONS_DIR / "photo.svg")).pixmap(28, 28)
        icon_label.setPixmap(pix)
        icon_label.setStyleSheet("border: none; background: transparent;")
        icon_label.setAlignment(Qt.AlignCenter)
        ib_layout.addWidget(icon_label)
        card_layout.addWidget(icon_box, 0, Qt.AlignCenter)

        # 2. 标题与极简副标题 (去营销口号，聚焦纯粹功能)
        self.empty_title = QLabel(t("setup.drop_title"))
        self.empty_title.setStyleSheet("font-size: 15px; font-weight: 600; color: #f4f4f5;")
        self.empty_title.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(self.empty_title)

        self.empty_subtitle = QLabel(t("setup.drop_subtitle"))
        self.empty_subtitle.setStyleSheet("font-size: 11px; color: #71717a;")
        self.empty_subtitle.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(self.empty_subtitle)

        card_layout.addSpacing(4)

        # 3. 居中主行动按钮 (纯粹无 Emoji，规范文案：选择相册)
        self.btn_empty_browse = QPushButton(t("topbar.open_album"))
        self.btn_empty_browse.setFixedSize(140, 36)
        self.btn_empty_browse.setCursor(Qt.PointingHandCursor)
        self.btn_empty_browse.setStyleSheet("""
            QPushButton {
                background-color: #20242e;
                border: 1px solid #363e4f;
                border-radius: 3px;
                color: #f4f4f5;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #28303d;
                border-color: #475569;
                color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #171a22;
            }
        """)
        self.btn_empty_browse.clicked.connect(self.browse_clicked.emit)
        card_layout.addWidget(self.btn_empty_browse, 0, Qt.AlignCenter)

        layout.addWidget(card)
        return page

    def _create_ready_page(self) -> QWidget:
        """相册扫描就绪后的配置卡片"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignCenter)

        card = QFrame()
        card.setFixedWidth(580)
        card.setStyleSheet("""
            QFrame#ready_card {
                background-color: #16181d;
                border: 1px solid #242730;
                border-radius: 4px;
            }
        """)
        card.setObjectName("ready_card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 22, 28, 22)
        card_layout.setSpacing(14)

        # 1. 顶部相册单画幅封面展示区
        cover_center = QHBoxLayout()
        cover_center.setAlignment(Qt.AlignCenter)
        self.cover_stack = AlbumCoverStackWidget()
        cover_center.addWidget(self.cover_stack)
        card_layout.addLayout(cover_center)

        # 2. 目录标题与操作按钮
        info_bar = QHBoxLayout()
        self.lbl_folder_name = QLabel("准备选片")
        self.lbl_folder_name.setStyleSheet("font-size: 15px; font-weight: 600; color: #f8fafc; border: none; background: transparent;")
        info_bar.addWidget(self.lbl_folder_name)

        info_bar.addStretch()

        self.btn_return_workstation = QPushButton("返回选片结果 →")
        self.btn_return_workstation.setVisible(False)
        self.btn_return_workstation.setStyleSheet("""
            QPushButton {
                background-color: #202530;
                border: 1px solid #475569;
                border-radius: 3px;
                color: #cbd5e1;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2a3342;
                color: #ffffff;
            }
        """)
        self.btn_return_workstation.clicked.connect(self.return_workstation_clicked.emit)
        info_bar.addWidget(self.btn_return_workstation)

        self.btn_change = QPushButton(t("setup.select_other"))
        self.btn_change.setStyleSheet("""
            QPushButton {
                background: #1a1a1f;
                border: 1px solid #28282e;
                border-radius: 3px;
                color: #a1a1aa;
                padding: 4px 10px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #24242c;
                color: #f1f5f9;
                border-color: #3f3f46;
            }
        """)
        self.btn_change.clicked.connect(self.change_folder_clicked.emit)
        info_bar.addWidget(self.btn_change)
        card_layout.addLayout(info_bar)

        self.lbl_folder_path = QLabel("")
        self.lbl_folder_path.setStyleSheet("color: #71717a; font-size: 11px; border: none; background: transparent;")
        self.lbl_folder_path.setWordWrap(True)
        card_layout.addWidget(self.lbl_folder_path)

        # 3. 统计指标胶囊
        stats_box = QHBoxLayout()
        stats_box.setSpacing(10)

        self.pill_jpg = QLabel(t("setup.photos_count", count=0))
        self.pill_jpg.setStyleSheet("""
            background-color: #161619;
            color: #d4d4d8;
            border: 1px solid #242429;
            border-radius: 3px;
            padding: 5px 12px;
            font-size: 11px;
            font-weight: 500;
        """)
        stats_box.addWidget(self.pill_jpg)

        self.pill_raw = QLabel(t("setup.matched_raws", count=0))
        self.pill_raw.setStyleSheet("""
            background-color: #161619;
            color: #a1a1aa;
            border: 1px solid #242429;
            border-radius: 3px;
            padding: 5px 12px;
            font-size: 11px;
            font-weight: 500;
        """)
        stats_box.addWidget(self.pill_raw)
        stats_box.addStretch()

        self.chk_recursive = QCheckBox(t("setup.include_subfolders"))
        self.chk_recursive.setChecked(False)
        self.chk_recursive.setCursor(Qt.PointingHandCursor)
        self.chk_recursive.setStyleSheet("""
            QCheckBox {
                color: #a1a1aa;
                font-size: 11px;
                background: transparent;
                border: none;
                spacing: 6px;
            }
            QCheckBox:hover {
                color: #e4e4e7;
            }
        """)
        self.chk_recursive.toggled.connect(self.recursive_toggled.emit)
        stats_box.addWidget(self.chk_recursive)
        card_layout.addLayout(stats_box)

        # 4.2 连拍聚合去重程度
        cluster_row = QHBoxLayout()
        self.lbl_cluster_header = QLabel(t("setup.cluster_header"))
        self.lbl_cluster_header.setStyleSheet("color: #a1a1aa; font-weight: 600; font-size: 12px; border: none; background: transparent;")
        cluster_row.addWidget(self.lbl_cluster_header)
        cluster_row.addStretch()

        self.cluster_switcher = ClusterToleranceWidget(default_mode="standard", parent=self)
        self.cluster_switcher.tolerance_changed.connect(self._on_cluster_tolerance_changed)
        cluster_row.addWidget(self.cluster_switcher)
        card_layout.addLayout(cluster_row)

        # 5. 进度条 (默认隐藏)
        self.progress_container = QWidget()
        self.progress_container.setStyleSheet("border: none; background: transparent;")
        prog_layout = QVBoxLayout(self.progress_container)
        prog_layout.setContentsMargins(0, 0, 0, 0)
        prog_layout.setSpacing(4)

        prog_header_row = QHBoxLayout()
        prog_header_row.setContentsMargins(0, 0, 0, 0)

        self.lbl_progress_desc = QLabel("")
        self.lbl_progress_desc.setStyleSheet("color: #a1a1aa; font-size: 11px; font-weight: 400;")
        prog_header_row.addWidget(self.lbl_progress_desc)
        prog_header_row.addStretch()

        self.lbl_progress_pct = QLabel("0%")
        self.lbl_progress_pct.setStyleSheet("color: #e4e4e7; font-size: 11px; font-weight: 600;")
        prog_header_row.addWidget(self.lbl_progress_pct)
        prog_layout.addLayout(prog_header_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #141417;
                border: 1px solid #202026;
                border-radius: 2px;
            }
            QProgressBar::chunk {
                background-color: #3b82f6;
                border-radius: 1px;
            }
        """)
        prog_layout.addWidget(self.progress_bar)
        self.progress_container.setVisible(False)
        card_layout.addWidget(self.progress_container)

        # 6. 核心启动按钮与取消按钮行 (专业深色，杜绝高饱和纯绿)
        self.lbl_selection_rule = QLabel(t('setup.selection_rule'))
        self.lbl_selection_rule.setWordWrap(True)
        self.lbl_selection_rule.setStyleSheet('color: #8c929e; font-size: 11px; border: none; background: transparent;')
        card_layout.addWidget(self.lbl_selection_rule)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.btn_start = QPushButton(t("setup.start_cull_simple"))
        self.btn_start.setFixedHeight(38)
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #24272f;
                border: 1px solid #3b82f6;
                border-radius: 3px;
                color: #ffffff;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2d323c;
                border-color: #60a5fa;
            }
            QPushButton:pressed {
                background-color: #1d2026;
            }
            QPushButton:disabled {
                background-color: #16181e;
                border-color: #232730;
                color: #52525b;
            }
        """)
        self.btn_start.clicked.connect(self._on_start_clicked)
        action_row.addWidget(self.btn_start, 1)

        self.btn_cancel_analysis = QPushButton(t("setup.btn_cancel"))
        self.btn_cancel_analysis.setFixedHeight(38)
        self.btn_cancel_analysis.setFixedWidth(96)
        self.btn_cancel_analysis.setCursor(Qt.PointingHandCursor)
        self.btn_cancel_analysis.setVisible(False)
        self.btn_cancel_analysis.setStyleSheet("""
            QPushButton {
                background-color: #1c191b;
                border: 1px solid #4c262b;
                border-radius: 3px;
                color: #fca5a5;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2a1d20;
                border-color: #ef4444;
                color: #ffffff;
            }
            QPushButton:disabled {
                background-color: #16181e;
                border-color: #232730;
                color: #52525b;
            }
        """)
        self.btn_cancel_analysis.clicked.connect(self._on_cancel_clicked)
        action_row.addWidget(self.btn_cancel_analysis)
        self.btn_quick_resume = QPushButton(t("setup.quick_resume"))
        self.btn_quick_resume.setFixedHeight(34)
        self.btn_quick_resume.setCursor(Qt.PointingHandCursor)
        self.btn_quick_resume.setVisible(False)
        self.btn_quick_resume.setStyleSheet("""
            QPushButton {
                background-color: #182330;
                border: 1px solid #38bdf8;
                border-radius: 3px;
                color: #e0f2fe;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1f3145;
                color: #ffffff;
            }
        """)
        self.btn_quick_resume.clicked.connect(self.quick_resume_clicked.emit)
        card_layout.addWidget(self.btn_quick_resume)

        card_layout.addLayout(action_row)

        layout.addWidget(card)
        return page

    def show_empty(self):
        """显示初始空状态"""
        self.stack.setCurrentIndex(0)
        self.progress_container.setVisible(False)
        self.btn_start.setEnabled(True)

    def show_ready(
        self,
        folder: Optional[Path],
        total_jpg: int,
        total_raw: int,
        raw_exts: str,
        cover_path: Optional[Path] = None
    ):
        """显示导入完成就绪态"""
        self.current_folder = folder
        self.total_jpg = total_jpg
        self.total_raw = total_raw
        self.raw_exts_str = raw_exts

        name = folder.name if folder else t("setup.default_album_name")
        path_str = str(folder.resolve()) if folder else ""
        self.lbl_folder_name.setText(name)
        self.lbl_folder_path.setText(path_str)
        self.pill_jpg.setText(t("setup.photos_count", count=total_jpg))

        ext_suffix = f" ({raw_exts})" if raw_exts else ""
        self.pill_raw.setText(f"{t('setup.matched_raws', count=total_raw)}{ext_suffix}")

        # 载入相册封面堆叠缩略图
        cover_pixmap = None
        if cover_path and Path(cover_path).exists():
            cover_pixmap = ImageIO.read_qpixmap(cover_path, max_size=(360, 220))
        self.cover_stack.set_cover(cover_pixmap, total_jpg)

        self.progress_container.setVisible(False)
        self.btn_start.setEnabled(True)
        self.btn_start.setText(t("setup.start_cull", count=total_jpg))
        self.stack.setCurrentIndex(1)

    def set_has_cached_session(self, has_session: bool):
        """控制是否显示【秒开上次分析结果】快捷入口"""
        if hasattr(self, "btn_quick_resume"):
            self.btn_quick_resume.setVisible(has_session)

    def set_has_analyzed_results(self, has_results: bool):
        """控制是否显示【返回选片结果】入口 (确保用户绝不丢失已选片结果)"""
        self.btn_return_workstation.setVisible(has_results)

    def set_analyzing(self, is_running: bool, step_desc: str = "", progress_pct: int = 0, allow_cancel: bool = False):
        """更新分析进行中的状态、进度条与取消按钮"""
        self.progress_container.setVisible(is_running)
        self.btn_start.setEnabled(not is_running)
        if hasattr(self, "btn_cancel_analysis"):
            self.btn_cancel_analysis.setVisible(is_running and allow_cancel)
            if not is_running:
                self.btn_cancel_analysis.setEnabled(True)
                self.btn_cancel_analysis.setText(t("setup.btn_cancel"))
        if is_running:
            self.btn_start.setText(t("setup.culling_running"))
            if hasattr(self, "lbl_progress_desc"):
                self.lbl_progress_desc.setText(step_desc)
            self.lbl_progress_pct.setText(f"{progress_pct}%")
            self.progress_bar.setValue(progress_pct)
        else:
            if hasattr(self, "lbl_progress_desc"):
                self.lbl_progress_desc.setText("")
            if self.total_jpg > 0:
                self.btn_start.setText(t("setup.start_cull", count=self.total_jpg))
            else:
                self.btn_start.setText(t("setup.start_cull_simple"))

    def _on_cancel_clicked(self):
        self.btn_cancel_analysis.setEnabled(False)
        self.btn_cancel_analysis.setText(t("setup.btn_cancelling"))
        self.cancel_analysis_clicked.emit()

    def retranslate_ui(self):
        """响应多语言切换，即时刷新界面文案"""
        self.empty_title.setText(t("setup.drop_title"))
        self.empty_subtitle.setText(t("setup.drop_subtitle"))
        self.btn_empty_browse.setText(t("topbar.open_album"))

        if not self.current_folder:
            self.lbl_folder_name.setText(t("setup.ready_title"))
        self.btn_return_workstation.setText(t("setup.back_to_picks"))
        self.btn_change.setText(t("setup.select_other"))
        self.lbl_cluster_header.setText(t("setup.cluster_header"))
        self.lbl_selection_rule.setText(t("setup.selection_rule"))
        if hasattr(self, "chk_recursive"):
            self.chk_recursive.setText(t("setup.include_subfolders"))
        if hasattr(self, "btn_quick_resume"):
            self.btn_quick_resume.setText(t("setup.quick_resume"))
        if hasattr(self, "btn_cancel_analysis") and self.btn_cancel_analysis.isEnabled():
            self.btn_cancel_analysis.setText(t("setup.btn_cancel"))

        self.cluster_switcher.retranslate_ui()

        if self.total_jpg > 0 or self.total_raw > 0:
            self.pill_jpg.setText(t("setup.photos_count", count=self.total_jpg))
            ext_suffix = f" ({self.raw_exts_str})" if self.raw_exts_str else ""
            self.pill_raw.setText(f"{t('setup.matched_raws', count=self.total_raw)}{ext_suffix}")
            if self.btn_start.isEnabled():
                self.btn_start.setText(t("setup.start_cull", count=self.total_jpg))
        else:
            self.pill_jpg.setText(t("setup.photos_count", count=0))
            self.pill_raw.setText(t("setup.matched_raws", count=0))
            if self.btn_start.isEnabled():
                self.btn_start.setText(t("setup.start_cull_simple"))

    def _on_cluster_tolerance_changed(self, mode: str):
        """用户切换连拍聚合度"""
        self.selected_cluster_mode = mode

    def _on_start_clicked(self):
        self.start_analysis_clicked.emit(1, False, self.selected_cluster_mode)


# 保留别名兼容老代码
EmptyStateView = ProjectSetupWidget
