"""
「KeepCut (定格)」 主窗口框架 - 商业级工作台重构版 (Commercial-Grade Architecture)
对标 Aftershoot / Narrative Select 摄影工作流规范：
1. 彻底解决生命周期混乱：未分析前只停留在极简配置页，绝不提前生成伪组或展示 0 分卡片；
2. 彻底对齐人脸特写与全景大图：单列卡片内纵向 1:1 耦合，视线绝不跳跃；
3. 极简操作收口：导入页单一大启动按钮，审核页单一大分流按钮，零学习成本。
"""

import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Dict
from PySide6.QtCore import Qt, QThread, Signal, Slot, QSize, QSettings, QEvent
from PySide6.QtGui import QKeySequence, QShortcut, QIcon
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QPushButton, QLabel, QComboBox,
    QProgressBar, QFileDialog, QMessageBox, QStatusBar, QToolBar,
    QDialog, QStackedWidget, QFrame, QFormLayout, QSizePolicy,
    QToolButton, QMenu, QApplication
)

from core.data_models import ImageItem, BurstGroup
from core.file_scanner import FileScanner
from core.exif_parser import ExifParser
from core.burst_cluster import BurstCluster, CLUSTER_PRESETS
from core.face_analyzer import FaceAnalyzer
from core.ranker import PhotoRanker
from core.dispatcher import PhotoDispatcher, DispatchMode
from learner.preference_learner import PreferenceLearner
from ui.widgets.dashboard import ProjectSetupWidget
from ui.widgets.comparison_view import GroupComparisonWidget
from ui.widgets.scenario_filter import ScenarioFilterWidget
from ui.widgets.filter_sort_bar import FilterSortHeaderBar
from ui.widgets.face_strip import FaceStripWidget
from ui.widgets.cluster_switcher import ClusterToleranceWidget
from ui.dialogs.preferences_dialog import PreferencesDialog, PreferenceDialog
from ui.styles import DARK_THEME_QSS
from utils.image_io import ImageIO
from utils.i18n import i18n, t

_ICONS_DIR = Path(__file__).resolve().parent.parent / "assets" / "icons"


class FolderScanWorker(QThread):
    """后台异步目录扫描线程 (防止局域网 SMB 阻塞主界面)"""
    finished_scan = Signal(list, str)  # items, raw_exts_str
    error = Signal(str)

    def __init__(self, folder: Path):
        super().__init__()
        self.folder = folder

    def run(self):
        try:
            items = FileScanner.scan_directory(self.folder)
            raw_exts = set(it.raw_path.suffix.upper() for it in items if it.raw_path)
            raw_exts_str = ", ".join(sorted(raw_exts))
            self.finished_scan.emit(items, raw_exts_str)
        except Exception as e:
            self.error.emit(str(e))


class AnalysisWorker(QThread):
    """后台平滑异步选片分析线程 (带本地高速缓存与真实动态测速)"""
    progress = Signal(int, int, str)  # 当前进度(0~100), 总量, 状态描述
    finished_analysis = Signal(list, list)  # items, groups
    error = Signal(str)

    def __init__(self, items: List[ImageItem], keep_mode: int, dynamic_keep: bool, weights=None, cluster_mode: str = "standard"):
        super().__init__()
        self.items = items
        self.keep_mode = keep_mode
        self.dynamic_keep = dynamic_keep
        self.weights = weights
        self.cluster_mode = cluster_mode

    def run(self):
        try:
            total = len(self.items)
            if total == 0:
                self.error.emit("待分析照片列表为空！")
                return

            # 阶段 1: 解析拍摄时间戳 (10% ~ 20%)
            self.progress.emit(10, total, "")
            for idx, it in enumerate(self.items, start=1):
                it.exif = ExifParser.parse(it.jpg_path)
                if idx % 20 == 0 or idx == total:
                    pct = 10 + int((idx / total) * 10)
                    self.progress.emit(pct, total, "")

            # 阶段 2: AI 深度人脸质检与四向自适应直立化 (20% ~ 75%)
            analyzer = FaceAnalyzer()
            for idx, it in enumerate(self.items, start=1):
                analyzer.analyze_image(it)
                pct = 20 + int((idx / total) * 55)
                self.progress.emit(pct, total, "")

            # 阶段 3: 多维语义连拍聚类 (结合三层审美硬门禁与容差档位) (75% ~ 85%)
            self.progress.emit(75, total, "")
            cluster = BurstCluster(mode=self.cluster_mode)
            groups = cluster.cluster(self.items)
            self.progress.emit(85, total, "")

            # 阶段 4: 双层漏斗排序决策 (85% ~ 100%)
            self.progress.emit(88, total, "")
            ranker = PhotoRanker(
                weights=self.weights,
                default_keep_count=self.keep_mode,
                dynamic_margin_ratio=0.03
            )
            for g in groups:
                ranker.rank_group(g, keep_count=self.keep_mode, dynamic_keep=self.dynamic_keep)

            self.progress.emit(100, total, "")
            self.finished_analysis.emit(self.items, groups)

        except Exception as e:
            self.error.emit(f"分析流水线异常: {str(e)}")


class PreferenceDialog(QDialog):
    """「KeepCut (定格)」智能选片准则与质检说明 (透明、可预测、无黑盒)"""
    def __init__(self, learner: Optional[PreferenceLearner] = None, parent=None):
        super().__init__(parent)
        self.learner = learner
        self.setWindowTitle("「KeepCut」 智能选片准则说明")
        self.setFixedSize(380, 260)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        title = QLabel("行业级人像黄金初选准则")
        title.setStyleSheet("color: #f8fafc; font-size: 13px; font-weight: 700;")
        layout.addWidget(title)

        desc = QLabel(
            "「KeepCut」采用出厂固化的专业人像摄影评估模型，严苛保障底线品质，零黑盒漂移：\n\n"
            "• 严苛硬指标淘汰：优先自动剔除闭眼、半闭眼以及焦点脱焦模糊废片；\n"
            "• 眼神光与微表情：优先精选杜氏笑眼、眼神光充足且神态舒展生动的瞬间；\n"
            "• 黄金立体视角：优先推荐 10°~30° 秀出下颌轮廓与侧光质感的微侧人像；\n"
            "• 稳定与确定性：标准出厂固化，绝不在后台暗中篡改规则，保障选片结果可预测。"
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #94a3b8; font-size: 11px; line-height: 1.6;")
        layout.addWidget(desc)

        layout.addStretch()

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        close_btn = QPushButton("我知道了")
        close_btn.setFixedSize(80, 26)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #24272f;
                color: #e4e4e7;
                border: 1px solid #3b82f6;
                border-radius: 3px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #2d323c;
            }
        """)
        close_btn.clicked.connect(self.accept)
        btn_box.addWidget(close_btn)
        layout.addLayout(btn_box)


class MainWindow(QMainWindow):
    """「KeepCut (定格)」 商业级极简主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("KeepCut (定格) - 专业人像连拍智能选片系统")
        self.resize(1440, 920)
        self.setAcceptDrops(True)

        # 核心数据与业务模块
        self.current_folder: Optional[Path] = None
        self.items: List[ImageItem] = []
        self.groups: List[BurstGroup] = []
        self.active_group: Optional[BurstGroup] = None
        self.learner = PreferenceLearner()
        self.last_dispatched_dir: Optional[Path] = None
        self.current_filter_mode: str = "all"  # "all", "selected", "vetoed"
        self.cluster_mode: str = "standard"  # 连拍聚合度: "conservative", "standard", "aggressive"
        self.keep_mode: int = 1
        self.dynamic_keep: bool = False

        # 保持兼容测试
        self.face_strip = FaceStripWidget()

        self._init_ui()
        self.setStyleSheet(DARK_THEME_QSS)

        # 注册全局事件过滤器：彻底解决子控件 (QListWidget, QPushButton 等) 焦点拦截吞噬空格与方向键的问题
        app = QApplication.instance()
        if app:
            app.installEventFilter(self)

        # 连接全局多语言动态响应并执行初次本地化
        i18n.language_changed.connect(self._apply_language)
        self._apply_language()

    def _init_ui(self):
        # 1. 顶部专业全局操作栏
        self._init_toolbar()

        # 2. 核心堆叠视图 (Stack)
        self.stack = QStackedWidget()

        # 状态 0: 商业级相册导入与启动配置卡片页
        self.setup_view = ProjectSetupWidget()
        self.setup_view.browse_clicked.connect(self._on_browse_folder)
        self.setup_view.change_folder_clicked.connect(self._on_browse_folder)
        self.setup_view.start_analysis_clicked.connect(self._on_start_analysis)
        self.setup_view.return_workstation_clicked.connect(self._on_return_to_workstation)
        self.stack.addWidget(self.setup_view)

        # 状态 1: 专业核审工作台
        self._init_workstation()
        self.stack.addWidget(self.workstation)

        # 默认停留在导入配置页
        self.stack.setCurrentIndex(0)
        self.setCentralWidget(self.stack)

        # 3. 底部状态与快捷键提示栏
        self._init_statusbar()

    def _init_toolbar(self):
        """顶部全局导航与操作栏 (Obsidian Neutral Studio 纯中性黑灰通透排布)"""
        self.toolbar = QToolBar()
        self.toolbar.setMovable(False)
        self.toolbar.setIconSize(QSize(11, 11))
        self.addToolBar(self.toolbar)

        # 打开相册 / 更换文件夹 (商业级设计：全局常驻可见，支持 Ctrl+O 与最近历史下拉菜单)
        self.btn_open_folder = QToolButton()
        self.btn_open_folder.setIcon(QIcon(str(_ICONS_DIR / "folder.svg")))
        self.btn_open_folder.setIconSize(QSize(11, 11))
        self.btn_open_folder.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_open_folder.setText(t("topbar.open_album"))
        self.btn_open_folder.setToolTip(t("topbar.open_album_tooltip"))
        self.btn_open_folder.setPopupMode(QToolButton.MenuButtonPopup)
        self.btn_open_folder.setFocusPolicy(Qt.NoFocus)
        self.btn_open_folder.setStyleSheet("""
            QToolButton {
                background-color: #1a1a1f;
                color: #d4d4d8;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 500;
            }
            QToolButton:hover {
                background-color: #24242c;
                border-color: #3f3f46;
                color: #ffffff;
            }
            QToolButton::menu-button {
                border-left: 1px solid #28282e;
                width: 14px;
            }
        """)
        self.recent_menu = QMenu(self)
        self.recent_menu.setStyleSheet("""
            QMenu {
                background-color: #161619;
                color: #e4e4e7;
                border: 1px solid #28282e;
                padding: 4px;
                font-size: 11px;
            }
            QMenu::item {
                padding: 5px 16px 5px 12px;
                border-radius: 2px;
            }
            QMenu::item:selected {
                background-color: #222228;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background-color: #242429;
                margin: 4px 2px;
            }
        """)
        self.btn_open_folder.setMenu(self.recent_menu)
        self.btn_open_folder.clicked.connect(self._on_browse_folder)
        self.toolbar.addWidget(self.btn_open_folder)
        self.btn_open_folder.show()

        # 兼容现有属性引用
        self.btn_back_setup = self.btn_open_folder
        self.btn_open_album = self.btn_open_folder

        # 全局 Ctrl+O 快捷键
        self.shortcut_open = QShortcut(QKeySequence("Ctrl+O"), self)
        self.shortcut_open.activated.connect(self._on_browse_folder)

        self._update_recent_menu()

        self.toolbar.addSeparator()

        # 相册名称 (沉稳主标题)
        self.lbl_album_title = QLabel(t("topbar.no_album"))
        self.lbl_album_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f4f4f5; padding-left: 4px;")
        self.toolbar.addWidget(self.lbl_album_title)

        # 单行浅灰元数据面包屑 (彻底废除红绿方块，画布神圣，界面隐形)
        sep_lbl = QLabel("•")
        sep_lbl.setStyleSheet("color: #52525b; font-size: 10px; padding: 0 4px;")
        self.toolbar.addWidget(sep_lbl)

        self.badge_all = QLabel(f"{t('topbar.all')}: 0")
        self.badge_all.setStyleSheet("color: #71717a; font-size: 11px; background: transparent; border: none; padding: 0 2px;")
        self.toolbar.addWidget(self.badge_all)

        sep_lbl2 = QLabel("•")
        sep_lbl2.setStyleSheet("color: #3f3f46; font-size: 10px; padding: 0 4px;")
        self.toolbar.addWidget(sep_lbl2)

        self.badge_selected = QLabel(f"{t('topbar.picks')}: 0")
        self.badge_selected.setStyleSheet("color: #a1a1aa; font-size: 11px; font-weight: 500; background: transparent; border: none; padding: 0 2px;")
        self.toolbar.addWidget(self.badge_selected)

        sep_lbl3 = QLabel("•")
        sep_lbl3.setStyleSheet("color: #3f3f46; font-size: 10px; padding: 0 4px;")
        self.toolbar.addWidget(sep_lbl3)

        self.badge_vetoed = QLabel(f"{t('topbar.rejects')}: 0")
        self.badge_vetoed.setStyleSheet("color: #71717a; font-size: 11px; background: transparent; border: none; padding: 0 2px;")
        self.toolbar.addWidget(self.badge_vetoed)

        # 右侧操作区
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.toolbar.addWidget(spacer)

        self.btn_dispatch = QPushButton(t("topbar.export_picks"))
        self.btn_dispatch.setEnabled(False)
        self.btn_dispatch.setFocusPolicy(Qt.NoFocus)
        self.btn_dispatch.setStyleSheet("""
            QPushButton {
                background-color: #24272f;
                border: 1px solid #3b82f6;
                border-radius: 3px;
                color: #ffffff;
                font-weight: 600;
                padding: 5px 16px;
                font-size: 12px;
                margin-left: 6px;
            }
            QPushButton:hover {
                background-color: #2d323c;
                border-color: #60a5fa;
            }
            QPushButton:disabled {
                background-color: #16181e;
                border-color: #232730;
                color: #52525b;
            }
        """)
        self.btn_dispatch.clicked.connect(self._on_dispatch)
        self.toolbar.addWidget(self.btn_dispatch)

        # 智能选片准则说明小图标 (26x26px 置于顶栏最右侧边缘，不抢视线)
        self.btn_pref = QPushButton()
        self.btn_pref.setIcon(QIcon(str(_ICONS_DIR / "settings.svg")))
        self.btn_pref.setIconSize(QSize(14, 14))
        self.btn_pref.setFixedSize(26, 26)
        self.btn_pref.setFocusPolicy(Qt.NoFocus)
        self.btn_pref.setToolTip(t("topbar.preferences_tooltip"))
        self.btn_pref.setStyleSheet("""
            QPushButton {
                background-color: #1a1a1f;
                color: #71717a;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 0px;
                margin-left: 6px;
            }
            QPushButton:hover {
                background-color: #24242c;
                border-color: #3f3f46;
            }
        """)
        self.btn_pref.clicked.connect(self._on_open_preferences)
        self.toolbar.addWidget(self.btn_pref)

    def _init_workstation(self):
        """专业核审三区工作台"""
        self.workstation = QSplitter(Qt.Horizontal)

        # 左侧导航栏 (250px 纯中性黑灰目录树)
        sidebar = QWidget()
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(8, 8, 8, 8)
        sidebar_layout.setSpacing(6)

        # 0. 相册目录 (商业级设计：常驻指示当前所在目录并提供一键更换)
        self.lbl_catalog_header = QLabel(t("sidebar.catalog"))
        self.lbl_catalog_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(self.lbl_catalog_header)

        self.catalog_card = QFrame()
        self.catalog_card.setStyleSheet("""
            QFrame {
                background-color: #141418;
                border: 1px solid #202026;
                border-radius: 4px;
            }
        """)
        catalog_layout = QHBoxLayout(self.catalog_card)
        catalog_layout.setContentsMargins(8, 5, 8, 5)
        catalog_layout.setSpacing(6)

        self.lbl_sidebar_folder_name = QLabel(t("sidebar.curr_album"))
        self.lbl_sidebar_folder_name.setStyleSheet("color: #e4e4e7; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        self.lbl_sidebar_folder_name.setToolTip("当前照片所在目录")
        catalog_layout.addWidget(self.lbl_sidebar_folder_name, 1)

        self.btn_sidebar_change = QPushButton(t("sidebar.change"))
        self.btn_sidebar_change.setFocusPolicy(Qt.NoFocus)
        self.btn_sidebar_change.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_change.setStyleSheet("""
            QPushButton {
                background-color: #1c1c22;
                color: #a1a1aa;
                border: 1px solid #2a2a32;
                border-radius: 3px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #272730;
                color: #ffffff;
                border-color: #3f3f46;
            }
        """)
        self.btn_sidebar_change.clicked.connect(self._on_browse_folder)
        catalog_layout.addWidget(self.btn_sidebar_change)

        sidebar_layout.addWidget(self.catalog_card)

        # 细微分割线
        sep0 = QFrame()
        sep0.setFrameShape(QFrame.HLine)
        sep0.setStyleSheet("background-color: #1e1e22; max-height: 1px; border: none; margin: 4px 0;")
        sidebar_layout.addWidget(sep0)

        # 1. 视图范围 (全部 / 精选 / 淘汰)
        self.lbl_views_header = QLabel(t("sidebar.views"))
        self.lbl_views_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(self.lbl_views_header)

        self.scenario_filter = ScenarioFilterWidget()
        self.scenario_filter.filter_changed.connect(self._on_filter_changed)
        sidebar_layout.addWidget(self.scenario_filter)

        # 细微分割线
        sep1 = QFrame()
        sep1.setFrameShape(QFrame.HLine)
        sep1.setStyleSheet("background-color: #1e1e22; max-height: 1px; border: none; margin: 4px 0;")
        sidebar_layout.addWidget(sep1)

        # 2. 连拍动作聚合度策略 (单色极简分段控制器)
        self.lbl_cluster_header = QLabel(t("sidebar.cluster_tolerance"))
        self.lbl_cluster_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(self.lbl_cluster_header)

        self.cluster_switcher = ClusterToleranceWidget(default_mode="standard", parent=self)
        self.cluster_switcher.tolerance_changed.connect(self._on_cluster_mode_changed)
        sidebar_layout.addWidget(self.cluster_switcher)

        # 细微分割线
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.HLine)
        sep2.setStyleSheet("background-color: #1e1e22; max-height: 1px; border: none; margin: 4px 0;")
        sidebar_layout.addWidget(sep2)

        # 3. 连拍动作组列表 (目录树结构化排版)
        self.lbl_bursts_header = QLabel(t("sidebar.burst_groups"))
        self.lbl_bursts_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(self.lbl_bursts_header)

        self.group_list = QListWidget()
        self.group_list.setFocusPolicy(Qt.NoFocus)
        self.group_list.currentRowChanged.connect(self._on_group_selected)
        sidebar_layout.addWidget(self.group_list, 1)

        self.workstation.addWidget(sidebar)

        # 右侧主审核工作区 (顶部预留筛选排序栏 + 下方照片对比画布)
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # 1. 顶部筛选与排序控制栏 (36px 黄金工具栏规格，静候下一步具体功能设计)
        self.filter_sort_bar = FilterSortHeaderBar(parent=right_panel)
        self.filter_sort_bar.criteria_changed.connect(self._on_criteria_changed)
        right_layout.addWidget(self.filter_sort_bar)

        # 2. 照片对比画布 (整体平移下移，占满剩余垂直空间)
        self.comp_view = GroupComparisonWidget()
        self.comp_view.item_selection_toggled.connect(self._on_item_toggle_requested)
        self.comp_view.candidate_promoted.connect(self._on_candidate_promoted)
        # 隐藏浮空双底栏，将视口与分页能力全面交由窗口统合单层底栏接管
        self.comp_view.survey_dock.hide()
        right_layout.addWidget(self.comp_view, 1)

        self.workstation.addWidget(right_panel)

        self.workstation.setSizes([250, 1190])

    def _init_statusbar(self):
        """极简统合单层底部栏 (高度24px，10px中性灰，集中展现快捷键、视口状态与组别)"""
        status_bar = QStatusBar()
        status_bar.setSizeGripEnabled(False)
        status_bar.setFixedHeight(24)
        status_bar.setStyleSheet("QStatusBar::item { border: none; padding: 0 4px; }")

        # 1. 左侧动态动作指南 (真实诚实无虚标，支持平铺与 A/B 对比模式动态切换)
        self.lbl_shortcuts = QLabel(t("status.shortcuts_hint"))
        self.lbl_shortcuts.setStyleSheet("color: #71717a; font-size: 10px; padding-left: 8px; border: none; background: transparent;")
        status_bar.addWidget(self.lbl_shortcuts)

        # 2. 中间弹性视口状态 (纯净资产与对决状态，无冗余废话)
        spacer1 = QWidget()
        spacer1.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        status_bar.addWidget(spacer1, 1)

        self.lbl_viewport_info = QLabel(t("status.viewport_ready"))
        self.lbl_viewport_info.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 400; border: none; background: transparent;")
        self.comp_view.viewport_info_changed.connect(self.lbl_viewport_info.setText)
        status_bar.addWidget(self.lbl_viewport_info)

        spacer2 = QWidget()
        spacer2.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        status_bar.addWidget(spacer2, 1)

        # 3. 右侧当前组指示器
        self.lbl_status = QLabel(t("status.ready"))
        self.lbl_status.setStyleSheet("color: #71717a; font-size: 10px; padding-right: 12px; border: none; background: transparent;")
        status_bar.addPermanentWidget(self.lbl_status)

        self.setStatusBar(status_bar)

    # 拖拽目录支持
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            folder = Path(url.toLocalFile())
            if folder.is_dir():
                self._load_folder(folder)
                break

    def _get_recent_folders(self) -> List[str]:
        settings = QSettings("PhotoSelector", "PhotoSelector")
        recent = settings.value("recent_folders", [])
        if isinstance(recent, str):
            recent = [recent] if recent else []
        elif not isinstance(recent, list):
            recent = list(recent) if recent else []
        valid = []
        for p in recent:
            if isinstance(p, str) and Path(p).is_dir() and p not in valid:
                valid.append(p)
        return valid

    def _add_recent_folder(self, folder: Path):
        recent = self._get_recent_folders()
        folder_str = str(folder.resolve())
        if folder_str in recent:
            recent.remove(folder_str)
        recent.insert(0, folder_str)
        recent = recent[:8]
        settings = QSettings("PhotoSelector", "PhotoSelector")
        settings.setValue("recent_folders", recent)
        self._update_recent_menu()

    def _update_recent_menu(self):
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        act_browse = self.recent_menu.addAction(QIcon(str(_ICONS_DIR / "folder.svg")), "选择其他文件夹... (Ctrl+O)")
        act_browse.triggered.connect(self._on_browse_folder)
        self.recent_menu.addSeparator()

        recent = self._get_recent_folders()
        if not recent:
            act_empty = self.recent_menu.addAction("(暂无最近打开历史)")
            act_empty.setEnabled(False)
        else:
            recent_header = self.recent_menu.addAction("最近打开的相册:")
            recent_header.setEnabled(False)
            for path_str in recent:
                p = Path(path_str)
                name = p.name or path_str
                action = self.recent_menu.addAction(f"  {name}  ({path_str})")
                action.setToolTip(path_str)
                def make_open_handler(target_path):
                    return lambda: self._load_folder(target_path)
                action.triggered.connect(make_open_handler(p))

            self.recent_menu.addSeparator()
            act_clear = self.recent_menu.addAction("清除历史记录")
            act_clear.triggered.connect(self._on_clear_recent_history)

    def _on_clear_recent_history(self):
        settings = QSettings("PhotoSelector", "PhotoSelector")
        settings.remove("recent_folders")
        self._update_recent_menu()

    def _on_browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择相机照片文件夹")
        if folder:
            self._load_folder(Path(folder))

    def _on_return_to_workstation(self):
        """从配置页安全返回选片工作台 (0 数据丢失)"""
        if self.current_folder:
            self.lbl_album_title.setText(self.current_folder.name)
            if hasattr(self, 'lbl_sidebar_folder_name'):
                self.lbl_sidebar_folder_name.setText(self.current_folder.name)
                self.lbl_sidebar_folder_name.setToolTip(str(self.current_folder.resolve()))
        self.stack.setCurrentIndex(1)

    def _on_back_to_setup(self):
        """打开新相册 (直接弹出目录选择，若用户取消则原地留在工作台，杜绝卡死)"""
        self._on_browse_folder()

    def _load_folder(self, folder: Path):
        """极速扫描目录，完成后展示就绪配置卡片"""
        ImageIO.clear_cache()
        self.pending_folder = folder
        self._add_recent_folder(folder)
        self.lbl_album_title.setText(f"{folder.name}")
        if hasattr(self, 'lbl_sidebar_folder_name'):
            self.lbl_sidebar_folder_name.setText(folder.name)
            self.lbl_sidebar_folder_name.setToolTip(str(folder.resolve()))
        self.lbl_status.setText("正在极速索引相册目录...")
        self.setup_view.set_analyzing(True, "正在扫描照片与配对 RAW 原片...", 10)
        self.stack.setCurrentIndex(0)

        self.scan_worker = FolderScanWorker(folder)
        self.scan_worker.finished_scan.connect(self._on_scan_finished)
        self.scan_worker.error.connect(self._on_scan_error)
        self.scan_worker.start()

    @Slot(list, str)
    def _on_scan_finished(self, items: List[ImageItem], raw_exts_str: str):
        target_folder = getattr(self, "pending_folder", self.current_folder)
        if not items:
            QMessageBox.warning(self, "提示", f"在目录中未发现任何 JPG/JPEG 照片：\n{target_folder}")
            self.setup_view.show_empty()
            self.lbl_status.setText("未发现照片，请重新选择。")
            return

        self.pending_items = items
        if not self.groups:
            self.items = items
            self.current_folder = target_folder

        raw_count = sum(1 for it in items if it.raw_path is not None)

        # 获取相册封面缩略图 (使用最新/首张照片作为多文件层叠封面)
        cover_path = items[0].jpg_path if items else None

        # 停留在配置页，展示真实相册多文件层叠卡片与高对比度保留策略
        self.stack.setCurrentIndex(0)
        self.setup_view.show_ready(target_folder, len(items), raw_count, raw_exts_str, cover_path=cover_path)
        # 如果已经存在上一批次核审结果，启用【返回原选片结果】通道
        self.setup_view.set_has_analyzed_results(bool(self.groups))
        self.lbl_status.setText(f"已发现 {len(items)} 张照片。请选择保留策略并点击【开始智能选片】。")

    @Slot(str)
    def _on_scan_error(self, err_msg: str):
        self.setup_view.show_empty()
        QMessageBox.critical(self, "读取失败", f"扫描照片目录失败: {err_msg}")
        self.lbl_status.setText("扫描失败，请重试。")

    def _on_start_analysis(self, keep_mode: int, dynamic_keep: bool, cluster_mode: str = "standard"):
        """启动后台智能选片流水线"""
        target_items = getattr(self, "pending_items", None) or self.items
        if not target_items:
            return

        if hasattr(self, "pending_folder") and self.pending_folder:
            self.current_folder = self.pending_folder
            self.lbl_album_title.setText(self.current_folder.name)
            if hasattr(self, 'lbl_sidebar_folder_name'):
                self.lbl_sidebar_folder_name.setText(self.current_folder.name)
                self.lbl_sidebar_folder_name.setToolTip(str(self.current_folder.resolve()))

        self.items = target_items
        self.pending_items = None

        self.keep_mode = keep_mode
        self.dynamic_keep = dynamic_keep
        self.cluster_mode = cluster_mode
        if hasattr(self, "cluster_switcher"):
            self.cluster_switcher.set_mode(cluster_mode)

        self.setup_view.set_analyzing(True, "正在准备分析流水线...", 5)
        self.btn_dispatch.setEnabled(False)

        self.worker = AnalysisWorker(
            items=self.items,
            keep_mode=keep_mode,
            dynamic_keep=dynamic_keep,
            weights=self.learner.preference.weights,
            cluster_mode=cluster_mode
        )
        self.worker.progress.connect(self._on_analysis_progress)
        self.worker.finished_analysis.connect(self._on_analysis_finished)
        self.worker.error.connect(self._on_analysis_error)
        self.worker.start()

    def _on_cluster_mode_changed(self, mode: str):
        """用户在审查界面实时切换连拍聚合度 (零延迟即时重聚类，无需重扫人脸)"""
        if not self.items:
            self.cluster_mode = mode
            return

        self.cluster_mode = mode
        cluster = BurstCluster(mode=mode)
        new_groups = cluster.cluster(self.items)

        ranker = PhotoRanker(
            weights=self.learner.preference.weights,
            default_keep_count=self.keep_mode,
            dynamic_margin_ratio=0.03
        )
        for g in new_groups:
            ranker.rank_group(g, keep_count=self.keep_mode, dynamic_keep=self.dynamic_keep)

        self.groups = new_groups
        self._refresh_group_list()

        # 刷新顶部徽标与胶囊统计
        total_selected = sum(1 for it in self.items if it.is_selected)
        total_vetoed = sum(1 for it in self.items if it.is_vetoed)
        self._update_badges()
        self.scenario_filter.update_counts(len(self.groups), total_selected, total_vetoed)

        if self.groups:
            self.group_list.setCurrentRow(0)

        preset_name = CLUSTER_PRESETS.get(mode, {}).get("name", mode)
        self.lbl_status.setText(f"已按【{preset_name}】模式重组为 {len(self.groups)} 组连拍 (精选 {total_selected} 张)")

    @Slot(int, int, str)
    def _on_analysis_progress(self, current: int, total: int, desc: str):
        self.setup_view.set_analyzing(True, desc, current)
        self.lbl_status.setText(f"{desc} ({current}%)")

    @Slot(list, list)
    def _on_analysis_finished(self, items: List[ImageItem], groups: List[BurstGroup]):
        self.items = items
        self.groups = groups
        self.setup_view.set_analyzing(False)

        # 切换进入专业审核工作台
        self.stack.setCurrentIndex(1)
        self.btn_dispatch.setEnabled(True)
        if hasattr(self, 'btn_open_folder'):
            self.btn_open_folder.setText("更换相册")
        if self.current_folder:
            self.lbl_album_title.setText(f"{self.current_folder.name}")
            if hasattr(self, 'lbl_sidebar_folder_name'):
                self.lbl_sidebar_folder_name.setText(self.current_folder.name)
                self.lbl_sidebar_folder_name.setToolTip(str(self.current_folder.resolve()))

        # 刷新统计标签
        total_selected = sum(1 for it in items if it.is_selected)
        total_vetoed = sum(1 for it in items if it.is_vetoed)
        self._update_badges()

        # 刷新侧边栏场景过滤与连拍组
        self.scenario_filter.update_counts(len(groups), total_selected, total_vetoed)
        self._refresh_group_list()
        if groups:
            self.group_list.setCurrentRow(0)

        total_raw = sum(1 for it in items if it.is_selected and it.raw_path)
        self.lbl_status.setText(f"已就绪 · 共 {len(groups)} 组")
        self.setup_view.set_has_analyzed_results(True)
        self.comp_view.set_all_items(items)
        if groups:
            self.filter_sort_bar.set_counts(groups[0].count, len(items))

    @Slot(str)
    def _on_analysis_error(self, err_msg: str):
        self.setup_view.set_analyzing(False)
        QMessageBox.critical(self, "错误", err_msg)
        self.lbl_status.setText(f"处理失败: {err_msg}")

    def _create_group_item_widget(self, group_idx: int, count: int, sel_cnt: int) -> QWidget:
        """创建定宽四列像素级垂直对齐的连拍组行组件"""
        widget = QWidget()
        widget.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        widget.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(6, 0, 8, 0)
        layout.setSpacing(0)

        lbl_name = QLabel(f"{t('sidebar.burst_group_prefix')} {group_idx:02d}")
        lbl_name.setFixedWidth(78)
        lbl_name.setStyleSheet("color: #e4e4e7; font-size: 11px; font-weight: 500; background: transparent;")
        layout.addWidget(lbl_name)

        layout.addStretch()

        lbl_cnt = QLabel(t("sidebar.badge_photos", count=count))
        lbl_cnt.setFixedWidth(52)
        lbl_cnt.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl_cnt.setStyleSheet("color: #71717a; font-size: 11px; background: transparent;")
        layout.addWidget(lbl_cnt)

        lbl_dot = QLabel("•")
        lbl_dot.setFixedWidth(14)
        lbl_dot.setAlignment(Qt.AlignCenter)
        lbl_dot.setStyleSheet("color: #3f3f46; font-size: 9px; background: transparent;")
        layout.addWidget(lbl_dot)

        pick_str = f"★ {sel_cnt}" if sel_cnt > 0 else t("status.group_none")
        pick_color = "#cbd5e1" if sel_cnt > 0 else "#52525b"
        lbl_pick = QLabel(pick_str)
        lbl_pick.setFixedWidth(36)
        lbl_pick.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl_pick.setStyleSheet(f"color: {pick_color}; font-size: 11px; font-weight: {'500' if sel_cnt > 0 else '400'}; background: transparent;")
        layout.addWidget(lbl_pick)

        return widget

    def _refresh_group_list(self):
        """刷新侧边栏连拍组列表项 (定宽四列对齐，置空原生文本消除重叠重影，未精选暗灰显示无)"""
        self.group_list.clear()
        for idx, g in enumerate(self.groups, start=1):
            sel_cnt = len(g.selected_items)
            pick_str = f"★ {sel_cnt}" if sel_cnt > 0 else t("status.group_none")
            item_text = f"{t('sidebar.burst_group_prefix')} {idx:02d}    {t('sidebar.badge_photos', count=g.count)}    •    {pick_str}"
            lw_item = QListWidgetItem("")
            lw_item.setData(Qt.UserRole, item_text)
            lw_item.setSizeHint(QSize(220, 28))
            self.group_list.addItem(lw_item)
            row_widget = self._create_group_item_widget(idx, g.count, sel_cnt)
            self.group_list.setItemWidget(lw_item, row_widget)

    def _on_filter_changed(self, row: int):
        """快速分类筛选 (与下方连拍组单选完全互斥)"""
        # 清除下方连拍组的高亮选中状态
        self.group_list.blockSignals(True)
        self.group_list.clearSelection()
        self.group_list.setCurrentRow(-1)
        self.group_list.blockSignals(False)

        if row == 0:  # 全部连拍组 / 全局相册总览
            self.current_filter_mode = "all"
            self.active_group = BurstGroup(group_id="ALL", items=self.items)
            self.comp_view.load_group(self.active_group)
            self.lbl_viewport_info.setText(f"全部相册共 {len(self.items)} 张照片  •  全部已载入视口")
            self.lbl_status.setText(f"全局相册 ({len(self.items)} 张)")
            self.filter_sort_bar.set_counts(len(self.items), len(self.items))
        elif row == 1:  # 仅看精选
            self.current_filter_mode = "selected"
            selected_items = [it for it in self.items if it.is_selected]
            self.active_group = BurstGroup(group_id="SELECTED", items=selected_items)
            self.comp_view.load_group(self.active_group)
            self.lbl_viewport_info.setText(f"精选共 {len(selected_items)} 张照片  •  全部已载入视口")
            self.lbl_status.setText(f"全局精选 ({len(selected_items)} 张)")
            self.filter_sort_bar.set_counts(len(selected_items), len(self.items))
        elif row == 2:  # 仅看淘汰废片
            self.current_filter_mode = "vetoed"
            vetoed_items = [it for it in self.items if it.is_vetoed]
            self.active_group = BurstGroup(group_id="VETOED", items=vetoed_items)
            self.comp_view.load_group(self.active_group)
            self.lbl_viewport_info.setText(f"淘汰共 {len(vetoed_items)} 张照片  •  全部已载入视口")
            self.lbl_status.setText(f"全局淘汰 ({len(vetoed_items)} 张)")
            self.filter_sort_bar.set_counts(len(vetoed_items), len(self.items))

    def _on_criteria_changed(self, criteria: dict):
        """响应顶部筛选排序控制栏的变动 (状态、三大排序、视图模式)"""
        self.comp_view.apply_criteria(criteria)
        if hasattr(self, 'lbl_shortcuts'):
            if criteria.get("view_mode") == "ab_compare":
                self.lbl_shortcuts.setText("←→ 切换候选  •  空格 设为标杆  •  Esc 退出对比  •  ↑↓ 切换连拍组")
            else:
                self.lbl_shortcuts.setText("1~9 精选/取消  •  0 清空本组  •  ←→ 移动焦点  •  ↑↓ 切换连拍组")

        if criteria.get("scope") == "all":
            self.lbl_status.setText(f"全局相册 ({len(self.items)} 张)")
        else:
            if self.active_group and self.groups:
                try:
                    curr_idx = self.groups.index(self.active_group) + 1
                    self.lbl_status.setText(f"组 {curr_idx:02d} / {len(self.groups):02d}")
                except ValueError:
                    self.lbl_status.setText(f"组 01 / {len(self.groups):02d}")

    def _on_group_selected(self, row: int):
        if 0 <= row < len(self.groups):
            # 选中具体连拍组，与上方宏观集合互斥：清除宏观集合的所有高亮选中状态
            self.scenario_filter.clear_selection()
            self.active_group = self.groups[row]
            self.comp_view.load_group(self.active_group)
            self.lbl_status.setText(f"组 {row + 1:02d} / {len(self.groups):02d}")
            self.filter_sort_bar.set_counts(self.active_group.count, len(self.items))

    def _on_item_toggle_requested(self, stem: str):
        """用户点击或按快捷键切换精选状态 (原地极速响应，0ms 卡顿)"""
        if not self.active_group:
            return

        target_item: Optional[ImageItem] = None
        for it in self.active_group.items:
            if it.stem == stem:
                target_item = it
                break

        if not target_item:
            return

        original_ai_pick = self.active_group.best_item

        target_item.is_selected = not target_item.is_selected
        target_item.is_manually_modified = True
        if target_item.is_selected:
            # 人工选定精选时解除淘汰标记
            target_item.is_vetoed = False

        if target_item.is_selected:
            self.lbl_status.setText(f"★ 已精选: {target_item.stem}")
        else:
            self.lbl_status.setText(f"已取消精选: {target_item.stem}")

        # 原地刷新当前卡片，绝不全量重建 load_group，实现 0ms 极速响应！
        self.comp_view.update_card_state(stem)

        curr_row = self.group_list.currentRow()
        if 0 <= curr_row < self.group_list.count():
            sel_cnt = len(self.active_group.selected_items)
            pick_str = f"★ {sel_cnt}" if sel_cnt > 0 else "无"
            item = self.group_list.item(curr_row)
            item.setText("")
            item.setData(Qt.UserRole, f"连拍组 {curr_row + 1:02d}    {self.active_group.count} 张    •    {pick_str}")
            row_widget = self._create_group_item_widget(curr_row + 1, self.active_group.count, sel_cnt)
            self.group_list.setItemWidget(item, row_widget)

        total_selected = sum(1 for it in self.items if it.is_selected)
        total_vetoed = sum(1 for it in self.items if it.is_vetoed)
        self._update_badges()
        self.scenario_filter.update_counts(len(self.groups), total_selected, total_vetoed)

    def _on_candidate_promoted(self, demoted_ref_stem: str, promoted_cand_stem: str):
        """处理 A/B 裁决模式下挑战者 B 晋级为标杆 A (直接生效，杜绝二次取反翻转 Bug)"""
        if not self.active_group:
            return

        demoted_item = None
        promoted_item = None
        for it in self.active_group.items:
            if it.stem == demoted_ref_stem:
                demoted_item = it
            elif it.stem == promoted_cand_stem:
                promoted_item = it

        if promoted_item:
            promoted_item.is_selected = True
            promoted_item.is_vetoed = False
            promoted_item.is_manually_modified = True
        if demoted_item and demoted_item.stem != promoted_cand_stem:
            demoted_item.is_selected = False
            demoted_item.is_manually_modified = True

        self.lbl_status.setText(f"★ 标杆晋级: {promoted_cand_stem}")

        # 刷新侧边栏组状态
        curr_row = self.group_list.currentRow()
        if 0 <= curr_row < self.group_list.count():
            sel_cnt = len(self.active_group.selected_items)
            pick_str = f"★ {sel_cnt}" if sel_cnt > 0 else "无"
            item = self.group_list.item(curr_row)
            item.setText("")
            item.setData(Qt.UserRole, f"连拍组 {curr_row + 1:02d}    {self.active_group.count} 张    •    {pick_str}")
            row_widget = self._create_group_item_widget(curr_row + 1, self.active_group.count, sel_cnt)
            self.group_list.setItemWidget(item, row_widget)

        total_selected = sum(1 for it in self.items if it.is_selected)
        total_vetoed = sum(1 for it in self.items if it.is_vetoed)
        self._update_badges()
        self.scenario_filter.update_counts(len(self.groups), total_selected, total_vetoed)

    def _update_badges(self):
        """统一刷新顶栏三色宏观元数据胶囊"""
        total_items = len(self.items) if self.items else 0
        total_selected = sum(1 for it in self.items if it.is_selected) if self.items else 0
        total_vetoed = sum(1 for it in self.items if it.is_vetoed) if self.items else 0
        if hasattr(self, 'badge_all'):
            self.badge_all.setText(f"{t('topbar.all')}: {total_items}")
        if hasattr(self, 'badge_selected'):
            self.badge_selected.setText(f"{t('topbar.picks')}: {total_selected}")
        if hasattr(self, 'badge_vetoed'):
            self.badge_vetoed.setText(f"{t('topbar.rejects')}: {total_vetoed}")

    def _apply_language(self, lang: Optional[str] = None):
        """即时响应系统语言切换，多级级联重绘所有组件"""
        self.setWindowTitle(t("app.title"))

        # 顶栏
        if hasattr(self, "btn_open_folder"):
            self.btn_open_folder.setText(t("topbar.open_album"))
            self.btn_open_folder.setToolTip(t("topbar.open_album_tooltip"))
        if hasattr(self, "btn_dispatch"):
            self.btn_dispatch.setText(t("topbar.export_picks"))
        if hasattr(self, "btn_pref"):
            self.btn_pref.setToolTip(t("topbar.preferences_tooltip"))

        if hasattr(self, "lbl_album_title"):
            if not self.current_folder:
                self.lbl_album_title.setText(t("topbar.no_album"))
            else:
                self.lbl_album_title.setText(self.current_folder.name)

        self._update_badges()

        # 侧边栏
        if hasattr(self, "lbl_catalog_header"):
            self.lbl_catalog_header.setText(t("sidebar.catalog"))
        if hasattr(self, "btn_sidebar_change"):
            self.btn_sidebar_change.setText(t("sidebar.change"))
        if hasattr(self, "lbl_sidebar_folder_name"):
            if not self.current_folder:
                self.lbl_sidebar_folder_name.setText(t("sidebar.curr_album"))
            else:
                self.lbl_sidebar_folder_name.setText(self.current_folder.name)
        if hasattr(self, "lbl_views_header"):
            self.lbl_views_header.setText(t("sidebar.views"))
        if hasattr(self, "lbl_cluster_header"):
            self.lbl_cluster_header.setText(t("sidebar.cluster_tolerance"))
        if hasattr(self, "lbl_bursts_header"):
            self.lbl_bursts_header.setText(t("sidebar.burst_groups"))

        if hasattr(self, "lbl_shortcuts"):
            self.lbl_shortcuts.setText(t("status.shortcuts_hint"))

        if hasattr(self, "scenario_filter"):
            self.scenario_filter.retranslate_ui()

        if hasattr(self, "cluster_switcher"):
            self.cluster_switcher.retranslate_ui()

        if hasattr(self, "group_list") and self.groups:
            self._refresh_group_list()

        # 子视图
        if hasattr(self, "setup_view"):
            self.setup_view.retranslate_ui()

        if hasattr(self, "filter_sort_bar"):
            self.filter_sort_bar.retranslate_ui()

        if hasattr(self, "comp_view"):
            self.comp_view.retranslate_ui()

    def _on_dispatch(self):
        """一键安全分流 (尊重 JPG / RAW 导出偏好)"""
        if not self.items:
            return

        selected_count = sum(1 for it in self.items if it.is_selected)
        if selected_count == 0:
            msg = "当前没有勾选任何精选照片！" if i18n.language == "zh" else "No picked photos to export!"
            QMessageBox.information(self, t("pref.title"), msg)
            return

        reply = QMessageBox.question(
            self,
            t("dispatch.confirm_title"),
            t("dispatch.confirm_msg", count=selected_count),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )

        if reply == QMessageBox.Yes:
            try:
                jpg_cnt, raw_cnt, dest_dir = PhotoDispatcher.dispatch(
                    items=self.items,
                    mode=DispatchMode.MOVE,
                    export_jpg=i18n.export_jpg,
                    export_raw=i18n.export_raw
                )
                self.last_dispatched_dir = dest_dir
                self._can_undo = True
                QMessageBox.information(
                    self,
                    t("dispatch.success_title"),
                    t("dispatch.success_msg", dir=dest_dir, jpg_cnt=jpg_cnt, raw_cnt=raw_cnt)
                )
                status_msg = f"已成功归档至 {dest_dir.name}：{jpg_cnt} JPG, {raw_cnt} RAW" if i18n.language == "zh" else f"Exported to {dest_dir.name}: {jpg_cnt} JPG, {raw_cnt} RAW"
                self.lbl_status.setText(status_msg)
            except Exception as e:
                QMessageBox.critical(self, t("dispatch.fail_title"), t("dispatch.fail_msg", err=e))

    def _on_undo(self):
        """一键撤回分流"""
        if not self.last_dispatched_dir or not self.last_dispatched_dir.exists():
            msg = "未找到可撤销的归档记录！" if i18n.language == "zh" else "No export history to undo!"
            QMessageBox.warning(self, t("pref.title"), msg)
            return

        try:
            r_jpg, r_raw = PhotoDispatcher.undo(self.last_dispatched_dir)
            self._can_undo = False
            QMessageBox.information(
                self,
                t("dispatch.undo_title"),
                t("dispatch.undo_msg", jpg_cnt=r_jpg, raw_cnt=r_raw)
            )
            undo_status = "已撤销上一次分流，所有原片已原路还原。" if i18n.language == "zh" else "Export undone. Files restored to original location."
            self.lbl_status.setText(undo_status)
        except Exception as e:
            QMessageBox.critical(self, t("dispatch.fail_title"), f"Undo failed: {e}")

    def _on_open_preferences(self):
        dialog = PreferencesDialog(self.learner, self)
        dialog.exec()

    def _on_clear_current_group_selections(self):
        """快捷键 0 一键取消当前活动组所有照片的精选状态"""
        if not self.active_group:
            return
        has_selected = any(it.is_selected for it in self.active_group.items)
        if not has_selected:
            return

        for it in self.active_group.items:
            if it.is_selected:
                it.is_selected = False
                it.is_manually_modified = True

        self.comp_view.refresh_views()
        self.comp_view._render_current_page()

        curr_row = self.group_list.currentRow()
        if 0 <= curr_row < self.group_list.count():
            item = self.group_list.item(curr_row)
            item.setText("")
            item.setData(Qt.UserRole, f"组 {curr_row + 1:02d}    {self.active_group.count} 张    !    未精选")
            row_widget = self._create_group_item_widget(curr_row + 1, self.active_group.count, 0)
            self.group_list.setItemWidget(item, row_widget)

        total_selected = sum(1 for it in self.items if it.is_selected)
        total_vetoed = sum(1 for it in self.items if it.is_vetoed)
        self._update_badges()
        self.scenario_filter.update_counts(len(self.groups), total_selected, total_vetoed)

    def keyPressEvent(self, event):
        """键盘快捷键支持 (全景流式平铺模式与 A/B 裁决模式无缝分流)"""
        # 1. A/B 裁决模式专属快捷键
        if hasattr(self, 'comp_view') and self.comp_view.is_ab_mode:
            if event.key() == Qt.Key_Left:
                self.comp_view.prev_candidate()
                return
            elif event.key() == Qt.Key_Right:
                self.comp_view.next_candidate()
                return
            elif event.key() in (Qt.Key_Space, Qt.Key_Return):
                self.comp_view.promote_candidate()
                return
            elif event.key() == Qt.Key_Escape:
                if hasattr(self, 'filter_sort_bar'):
                    self.filter_sort_bar.set_view_mode("adaptive")
                return
            elif event.key() in (Qt.Key_Up, Qt.Key_PageUp):
                curr = self.group_list.currentRow()
                if curr > 0:
                    self.group_list.setCurrentRow(curr - 1)
                return
            elif event.key() in (Qt.Key_Down, Qt.Key_PageDown):
                curr = self.group_list.currentRow()
                if curr < self.group_list.count() - 1:
                    self.group_list.setCurrentRow(curr + 1)
                return

        # 2. 全景平铺模式快捷键
        if event.key() == Qt.Key_0:
            # 快捷键 0：清空当前组全部精选
            self._on_clear_current_group_selections()
            return
        elif Qt.Key_1 <= event.key() <= Qt.Key_9:
            # 快捷键 1~9：单键直达切换卡片
            num = event.key() - Qt.Key_0
            self.comp_view.trigger_shortcut(num)
            return
        elif event.key() in (Qt.Key_Up, Qt.Key_PageUp):
            # 严格切换上一组连拍 (垂直列表)
            curr = self.group_list.currentRow()
            if curr > 0:
                self.group_list.setCurrentRow(curr - 1)
            return
        elif event.key() in (Qt.Key_Down, Qt.Key_PageDown):
            # 严格切换下一组连拍 (垂直列表)
            curr = self.group_list.currentRow()
            if curr < self.group_list.count() - 1:
                self.group_list.setCurrentRow(curr + 1)
            return
        elif event.key() == Qt.Key_Left:
            # 严格水平移动视口卡片焦点，绝不切换连拍组！
            self.comp_view.focus_prev()
            return
        elif event.key() == Qt.Key_Right:
            # 严格水平移动视口卡片焦点，绝不切换连拍组！
            self.comp_view.focus_next()
            return
        elif event.key() in (Qt.Key_Space, Qt.Key_Return):
            # 空格/回车：切换当前焦点照片的精选状态
            self.comp_view.toggle_focused_item()
            return
        elif event.key() == Qt.Key_Z and (event.modifiers() & Qt.ControlModifier):
            if getattr(self, '_can_undo', False):
                self._on_undo()
            return
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        app = QApplication.instance()
        if app:
            app.removeEventFilter(self)
        super().closeEvent(event)

    def eventFilter(self, watched, event):
        """全局快捷键事件过滤器：彻底解决子控件 (QListWidget, QPushButton, QComboBox 等) 焦点拦截吞噬空格与方向键的问题"""
        if event.type() in (QEvent.KeyPress, QEvent.KeyRelease):
            # 1. 若当前存在活跃的独立模态弹窗 (如文件选择、偏好设置、提示框)，放行原生事件
            if QApplication.activeModalWidget() is not None:
                return super().eventFilter(watched, event)

            # 2. 若当前位于相册导入启动配置页 (stack index != 1)，放行原生控件事件
            if hasattr(self, 'stack') and self.stack.currentIndex() != 1:
                return super().eventFilter(watched, event)

            # 3. 若用户正在文本编辑框内打字输入，放行
            from PySide6.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit
            if isinstance(watched, (QLineEdit, QTextEdit, QPlainTextEdit)):
                return super().eventFilter(watched, event)

            key = event.key()
            is_shortcut_key = key in (
                Qt.Key_Space, Qt.Key_Return,
                Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right,
                Qt.Key_PageUp, Qt.Key_PageDown,
                Qt.Key_Escape,
                Qt.Key_0, Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4,
                Qt.Key_5, Qt.Key_6, Qt.Key_7, Qt.Key_8, Qt.Key_9
            ) or (key == Qt.Key_Z and (event.modifiers() & Qt.ControlModifier))

            if is_shortcut_key:
                if event.type() == QEvent.KeyPress:
                    self.keyPressEvent(event)
                return True

        return super().eventFilter(watched, event)

