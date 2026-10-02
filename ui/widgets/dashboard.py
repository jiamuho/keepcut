"""
相册导入与选片配置面板 (Project Setup & Ingestion Dashboard)
对标 Aftershoot / Narrative Select 商业级设计规范：
1. 顶部相册多文件层叠封面卡片：以真实照片呈现多文件相册堆叠视觉质感；
2. 高对比度分段式策略卡片 (PolicyOptionCard)：彻底解决单选框不显眼、选中状态看不清的痛点；
3. 一体化进度条与操作流：零歧义、零冗余。
"""

from pathlib import Path
from typing import Optional, List
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QProgressBar, QStackedWidget
)

from utils.image_io import ImageIO
from ui.widgets.cluster_switcher import ClusterToleranceWidget


class AlbumCoverStackWidget(QWidget):
    """相册多文件层叠卡片视觉组件 (支持封面图与照片多层层叠阴影效果)"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(260, 150)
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

        # 1. 最底层层叠照片 (向右上偏移，构建相册照片堆叠立体感)
        painter.setBrush(QColor(30, 34, 43))
        painter.setPen(QPen(QColor(55, 65, 81), 1.5))
        painter.drawRoundedRect(QRectF(20, 4, 226, 134), 8, 8)

        # 2. 中间层层叠照片 (轻微偏移)
        painter.setBrush(QColor(38, 44, 56))
        painter.setPen(QPen(QColor(75, 85, 105), 1.5))
        painter.drawRoundedRect(QRectF(10, 8, 226, 134), 8, 8)

        # 3. 最顶层主照片 (显示最新照片缩略图)
        top_rect = QRectF(0, 12, 226, 134)
        path = QPainterPath()
        path.addRoundedRect(top_rect, 8, 8)
        painter.save()
        painter.setClipPath(path)

        if self.cover_pixmap and not self.cover_pixmap.isNull():
            scaled = self.cover_pixmap.scaled(
                int(top_rect.width()), int(top_rect.height()),
                Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            sx = int(top_rect.x() + (top_rect.width() - scaled.width()) / 2)
            sy = int(top_rect.y() + (top_rect.height() - scaled.height()) / 2)
            painter.drawPixmap(sx, sy, scaled)
        else:
            painter.fillPath(path, QColor(22, 26, 32))
            painter.setPen(QColor(148, 163, 184))
            font = painter.font()
            font.setPointSize(11)
            painter.setFont(font)
            painter.drawText(top_rect, Qt.AlignCenter, "📷 相册缩略图")

        painter.restore()

        # 顶层照片边框
        painter.setPen(QPen(QColor(100, 116, 139), 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(top_rect, 8, 8)

        # 4. 右下角多文件计数胶囊标签 (Pill Badge)
        if self.total_count > 0:
            badge_text = f"📚 {self.total_count} 张照片"
            badge_rect = QRectF(top_rect.right() - 106, top_rect.bottom() - 28, 98, 22)
            painter.setBrush(QColor(15, 23, 42, 225))
            painter.setPen(QPen(QColor(16, 185, 129), 1.2))
            painter.drawRoundedRect(badge_rect, 11, 11)

            font = painter.font()
            font.setPointSize(9)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor(241, 245, 249))
            painter.drawText(badge_rect, Qt.AlignCenter, badge_text)


class PolicyOptionCard(QFrame):
    """高辨识度保留策略选择卡片 (彻底解决原 RadioButton 看不清、选中不明显痛点)"""
    clicked = Signal(int)

    def __init__(self, index: int, title: str, subtitle: str, tag: str, parent=None):
        super().__init__(parent)
        self.index = index
        self.is_selected = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(54)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(12)

        # 单选状态圆圈图标 (● / ○)
        self.indicator_label = QLabel("○")
        self.indicator_label.setFixedWidth(22)
        self.indicator_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.indicator_label)

        # 标题与副标题垂直排布
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("font-size: 13px; background: transparent; border: none;")
        text_layout.addWidget(self.title_label)

        self.sub_label = QLabel(subtitle)
        self.sub_label.setStyleSheet("font-size: 11px; background: transparent; border: none;")
        text_layout.addWidget(self.sub_label)
        layout.addLayout(text_layout, 1)

        # 右侧标签胶囊
        self.tag_label = QLabel(tag)
        layout.addWidget(self.tag_label)

        self.update_style()

    def set_selected(self, selected: bool):
        self.is_selected = selected
        self.update_style()

    def update_style(self):
        if self.is_selected:
            # 选中状态：中性深灰底色 + 1px 白色细线高亮
            self.setStyleSheet("""
                QFrame {
                    background-color: #202026;
                    border: 1px solid #e4e4e7;
                    border-radius: 3px;
                }
            """)
            self.indicator_label.setText("●")
            self.indicator_label.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: bold; border: none; background: transparent;")
            self.title_label.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 600; border: none; background: transparent;")
            self.sub_label.setStyleSheet("color: #a1a1aa; font-size: 11px; border: none; background: transparent;")
            self.tag_label.setStyleSheet("""
                background-color: #27272a;
                color: #e4e4e7;
                font-size: 11px;
                font-weight: 500;
                border: 1px solid #3f3f46;
                border-radius: 2px;
                padding: 2px 6px;
            """)
        else:
            # 未选中状态：纯粹中性微暗底色
            self.setStyleSheet("""
                QFrame {
                    background-color: #141417;
                    border: 1px solid #202026;
                    border-radius: 3px;
                }
                QFrame:hover {
                    background-color: #1a1a1f;
                    border-color: #2e2e36;
                }
            """)
            self.indicator_label.setText("○")
            self.indicator_label.setStyleSheet("color: #52525b; font-size: 14px; border: none; background: transparent;")
            self.title_label.setStyleSheet("color: #a1a1aa; font-size: 12px; font-weight: 400; border: none; background: transparent;")
            self.sub_label.setStyleSheet("color: #52525b; font-size: 11px; border: none; background: transparent;")
            self.tag_label.setStyleSheet("""
                background-color: transparent;
                color: #52525b;
                font-size: 11px;
                border: 1px solid #202026;
                border-radius: 2px;
                padding: 2px 6px;
            """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.index)


class ProjectSetupWidget(QWidget):
    """商业级相册导入与启动配置统一工作面板"""
    browse_clicked = Signal()
    start_analysis_clicked = Signal(int, bool, str)  # keep_mode, dynamic_keep, cluster_mode
    change_folder_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_folder: Optional[Path] = None
        self.total_jpg = 0
        self.total_raw = 0
        self.raw_exts_str = ""
        self.selected_policy_index = 0  # 默认 0 = Top 1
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

        # 核心主卡片容器 (纯净实线、圆角16px、深色微渐变底色)
        card = QFrame()
        card.setObjectName("empty_state_card")
        card.setFixedSize(580, 330)
        card.setStyleSheet("""
            #empty_state_card {
                background-color: #1c1f26;
                border: 1px solid #2d3340;
                border-radius: 16px;
            }
            #empty_state_card:hover {
                border-color: #3b4252;
                background-color: #1e222b;
            }
            #empty_state_card QLabel {
                border: none;
                background: transparent;
            }
        """)

        card_layout = QVBoxLayout(card)
        card_layout.setAlignment(Qt.AlignCenter)
        card_layout.setContentsMargins(32, 26, 32, 26)
        card_layout.setSpacing(14)

        # 1. 顶部相机图标底座 (64x64 圆角深灰底座，内嵌晶莹相机)
        icon_box = QFrame()
        icon_box.setFixedSize(64, 64)
        icon_box.setStyleSheet("""
            background-color: #242934;
            border: 1px solid #353c4d;
            border-radius: 16px;
        """)
        ib_layout = QVBoxLayout(icon_box)
        ib_layout.setContentsMargins(0, 0, 0, 0)
        ib_layout.setAlignment(Qt.AlignCenter)

        icon_label = QLabel("📷")
        icon_label.setStyleSheet("font-size: 32px; border: none; background: transparent;")
        icon_label.setAlignment(Qt.AlignCenter)
        ib_layout.addWidget(icon_label)
        card_layout.addWidget(icon_box, 0, Qt.AlignCenter)

        # 2. 标题与副标题 (层级清晰，无任何边框杂乱)
        title = QLabel("将照片文件夹拖拽至此 开始选片")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #f8fafc;")
        title.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(title)

        subtitle = QLabel("支持自动配对相机 RAW 原片 · 毫秒级 AI 人脸质检与连拍选优")
        subtitle.setStyleSheet("font-size: 12px; color: #94a3b8;")
        subtitle.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(subtitle)

        # 3. 支持格式微胶囊标签栏 (精致轻量)
        format_box = QHBoxLayout()
        format_box.setSpacing(8)
        format_box.setAlignment(Qt.AlignCenter)

        for fmt_tag in ["RW2 松下", "NEF 尼康", "ARW 索尼", "CR3 佳能", "JPG / JPEG"]:
            pill = QLabel(fmt_tag)
            pill.setStyleSheet("""
                background-color: #232833;
                color: #94a3b8;
                border: 1px solid #333a4a;
                border-radius: 4px;
                padding: 3px 8px;
                font-size: 11px;
                font-weight: 500;
            """)
            format_box.addWidget(pill)
        card_layout.addLayout(format_box)

        card_layout.addSpacing(6)

        # 4. 居中主行动按钮
        btn_browse = QPushButton("📁 浏览打开相册")
        btn_browse.setFixedSize(160, 40)
        btn_browse.setCursor(Qt.PointingHandCursor)
        btn_browse.setStyleSheet("""
            QPushButton {
                background-color: #2b313d;
                border: 1px solid #434c5e;
                border-radius: 6px;
                color: #f1f5f9;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #363e4e;
                border-color: #10b981;
                color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #222731;
            }
        """)
        btn_browse.clicked.connect(self.browse_clicked.emit)
        card_layout.addWidget(btn_browse, 0, Qt.AlignCenter)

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
                background-color: #1e2128;
                border: 1px solid #2d333f;
                border-radius: 12px;
            }
        """)
        card.setObjectName("ready_card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 22, 28, 22)
        card_layout.setSpacing(14)

        # 1. 顶部相册多文件层叠封面展示区 (Stack Visual Effect)
        cover_center = QHBoxLayout()
        cover_center.setAlignment(Qt.AlignCenter)
        self.cover_stack = AlbumCoverStackWidget()
        cover_center.addWidget(self.cover_stack)
        card_layout.addLayout(cover_center)

        # 2. 目录标题与更换按钮
        info_bar = QHBoxLayout()
        self.lbl_folder_name = QLabel("📁 准备选片")
        self.lbl_folder_name.setStyleSheet("font-size: 15px; font-weight: bold; color: #f8fafc; border: none; background: transparent;")
        info_bar.addWidget(self.lbl_folder_name)

        info_bar.addStretch()

        btn_change = QPushButton("更换相册")
        btn_change.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: 1px solid #4b5563;
                border-radius: 4px;
                color: #94a3b8;
                padding: 4px 10px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #2d3748;
                color: #f1f5f9;
                border-color: #94a3b8;
            }
        """)
        btn_change.clicked.connect(self.change_folder_clicked.emit)
        info_bar.addWidget(btn_change)
        card_layout.addLayout(info_bar)

        self.lbl_folder_path = QLabel("")
        self.lbl_folder_path.setStyleSheet("color: #64748b; font-size: 11px; border: none; background: transparent;")
        self.lbl_folder_path.setWordWrap(True)
        card_layout.addWidget(self.lbl_folder_path)

        # 3. 统计指标胶囊
        stats_box = QHBoxLayout()
        stats_box.setSpacing(10)

        self.pill_jpg = QLabel("待选照片: 0 张")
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

        self.pill_raw = QLabel("配对 RAW: 0 份")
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
        card_layout.addLayout(stats_box)

        # 4. 高辨识度分段卡片式每组保留策略
        policy_header = QLabel("连拍每组保留策略:")
        policy_header.setStyleSheet("color: #a1a1aa; font-weight: 600; font-size: 12px; border: none; background: transparent;")
        card_layout.addWidget(policy_header)

        self.policy_cards: List[PolicyOptionCard] = []

        card_top1 = PolicyOptionCard(
            0,
            "极致精选 (推荐)",
            "每组仅保留 1 张焦点与神态最完美的照片",
            "每组 1 张"
        )
        card_top2 = PolicyOptionCard(
            1,
            "优选备用",
            "每组保留 Top 2，为挑片留出备选空间",
            "每组 2 张"
        )
        card_dynamic = PolicyOptionCard(
            2,
            "智能动态分差",
            "当第 2 名微表情极佳且分差 < 3% 时自动同时保留",
            "动态 1~2 张"
        )

        for c in [card_top1, card_top2, card_dynamic]:
            c.clicked.connect(self._on_policy_card_clicked)
            self.policy_cards.append(c)
            card_layout.addWidget(c)

        # 默认选中第 0 项
        self._on_policy_card_clicked(0)

        # 4.2 连拍聚合程度 (相似度容差调节)
        cluster_row = QHBoxLayout()
        cluster_header = QLabel("连拍聚合度 (容差):")
        cluster_header.setStyleSheet("color: #a1a1aa; font-weight: 600; font-size: 12px; border: none; background: transparent;")
        cluster_row.addWidget(cluster_header)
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
        self.lbl_progress_step = QLabel("准备开始分析...")
        self.lbl_progress_step.setStyleSheet("color: #a1a1aa; font-size: 11px; font-weight: 400;")
        prog_header_row.addWidget(self.lbl_progress_step)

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
                background-color: #475569;
                border-radius: 1px;
            }
        """)
        prog_layout.addWidget(self.progress_bar)
        self.progress_container.setVisible(False)
        card_layout.addWidget(self.progress_container)

        # 6. 核心启动按钮 (专业深色，杜绝高饱和纯绿)
        self.btn_start = QPushButton("开始智能选片")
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
        card_layout.addWidget(self.btn_start)

        layout.addWidget(card)
        return page

    def _on_policy_card_clicked(self, index: int):
        """切换保留策略卡片选中态"""
        self.selected_policy_index = index
        for c in self.policy_cards:
            c.set_selected(c.index == index)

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

        name = folder.name if folder else "照片相册"
        path_str = str(folder.resolve()) if folder else ""
        self.lbl_folder_name.setText(name)
        self.lbl_folder_path.setText(path_str)
        self.pill_jpg.setText(f"待选照片: {total_jpg} 张")

        ext_suffix = f" ({raw_exts})" if raw_exts else ""
        self.pill_raw.setText(f"配对 RAW: {total_raw} 份{ext_suffix}")

        # 载入相册封面堆叠缩略图
        cover_pixmap = None
        if cover_path and Path(cover_path).exists():
            cover_pixmap = ImageIO.read_qpixmap(cover_path, max_size=(360, 220))
        self.cover_stack.set_cover(cover_pixmap, total_jpg)

        self.progress_container.setVisible(False)
        self.btn_start.setEnabled(True)
        self.btn_start.setText(f"开始智能选片 ({total_jpg} 张)")
        self.stack.setCurrentIndex(1)

    def set_analyzing(self, is_running: bool, step_desc: str = "", progress_pct: int = 0):
        """更新分析进行中的状态与进度条"""
        self.progress_container.setVisible(is_running)
        self.btn_start.setEnabled(not is_running)
        if is_running:
            self.btn_start.setText("正在执行智能选片...")
            self.lbl_progress_step.setText(step_desc)
            self.lbl_progress_pct.setText(f"{progress_pct}%")
            self.progress_bar.setValue(progress_pct)
        else:
            self.btn_start.setText(f"开始智能选片 ({self.total_jpg} 张)")

    def _on_cluster_tolerance_changed(self, mode: str):
        """用户切换连拍聚合度"""
        self.selected_cluster_mode = mode

    def _on_start_clicked(self):
        if self.selected_policy_index == 0:
            keep_mode = 1
            dynamic_keep = False
        elif self.selected_policy_index == 1:
            keep_mode = 2
            dynamic_keep = False
        else:
            keep_mode = 1
            dynamic_keep = True

        self.start_analysis_clicked.emit(keep_mode, dynamic_keep, self.selected_cluster_mode)


# 保留别名兼容老代码
EmptyStateView = ProjectSetupWidget
