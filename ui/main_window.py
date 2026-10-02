"""
「眸选」 (Glint) 主窗口框架 - 商业级工作台重构版 (Commercial-Grade Architecture)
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
from PySide6.QtCore import Qt, QThread, Signal, Slot, QSize
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QPushButton, QLabel, QComboBox,
    QProgressBar, QFileDialog, QMessageBox, QStatusBar, QToolBar,
    QDialog, QStackedWidget, QFrame, QFormLayout, QSizePolicy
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
from ui.styles import DARK_THEME_QSS
from utils.image_io import ImageIO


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
            self.progress.emit(10, total, f"正在索引拍摄时间戳与元数据 ({total} 张)...")
            for idx, it in enumerate(self.items, start=1):
                it.exif = ExifParser.parse(it.jpg_path)
                if idx % 20 == 0 or idx == total:
                    pct = 10 + int((idx / total) * 10)
                    self.progress.emit(pct, total, f"解析元数据 ({idx}/{total}): {it.stem}")

            # 阶段 2: AI 深度人脸质检与四向自适应直立化 (20% ~ 75%)
            analyzer = FaceAnalyzer()
            t_start = time.perf_counter()
            for idx, it in enumerate(self.items, start=1):
                analyzer.analyze_image(it)
                pct = 20 + int((idx / total) * 55)
                elapsed = time.perf_counter() - t_start
                avg_time = elapsed / idx
                rem_sec = int((total - idx) * avg_time)
                time_str = f"剩余约 {rem_sec} 秒" if rem_sec < 60 else f"剩余约 {rem_sec // 60} 分 {rem_sec % 60} 秒"
                self.progress.emit(pct, total, f"AI 人脸质检中 [{it.stem}] ({idx}/{total}) · {time_str}")

            # 阶段 3: 多维语义连拍聚类 (结合三层审美硬门禁与容差档位) (75% ~ 85%)
            preset_name = CLUSTER_PRESETS.get(self.cluster_mode, {}).get("name", self.cluster_mode)
            self.progress.emit(75, total, f"正在按【{preset_name}】模式与审美硬门禁进行多维连拍聚类...")
            cluster = BurstCluster(mode=self.cluster_mode)
            groups = cluster.cluster(self.items)
            self.progress.emit(85, total, f"已智能收敛为 {len(groups)} 组连拍，准备双层漏斗选优...")

            # 阶段 4: 双层漏斗排序决策 (85% ~ 100%)
            self.progress.emit(88, total, "正在执行双层漏斗打分与选优决策...")
            ranker = PhotoRanker(
                weights=self.weights,
                default_keep_count=self.keep_mode,
                dynamic_margin_ratio=0.03
            )
            for g in groups:
                ranker.rank_group(g, keep_count=self.keep_mode, dynamic_keep=self.dynamic_keep)

            self.progress.emit(100, total, f"分析完成！共精炼为 {len(groups)} 组连拍")
            self.finished_analysis.emit(self.items, groups)

        except Exception as e:
            self.error.emit(f"分析流水线异常: {str(e)}")


class PreferenceDialog(QDialog):
    """用户偏好设置面板"""
    def __init__(self, learner: PreferenceLearner, parent=None):
        super().__init__(parent)
        self.learner = learner
        self.setWindowTitle("「眸选」 审美偏好设置")
        self.setFixedSize(380, 260)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        desc = QLabel("系统会根据您的纠偏操作自动微调以下权重，您也可以在此手动重置：")
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(desc)

        form = QFormLayout()
        w = self.learner.preference.weights
        self.lbl_sharp = QLabel(f"{w.get('sharpness', 0.35) * 100:.1f}%")
        self.lbl_eye = QLabel(f"{w.get('eye_openness', 0.25) * 100:.1f}%")
        self.lbl_smile = QLabel(f"{w.get('smile', 0.20) * 100:.1f}%")
        self.lbl_pose = QLabel(f"{w.get('pose', 0.10) * 100:.1f}%")

        form.addRow("眼部焦点清晰度权重:", self.lbl_sharp)
        form.addRow("眼神开合饱满度权重:", self.lbl_eye)
        form.addRow("笑容与微表情权重:", self.lbl_smile)
        form.addRow("立体姿态角度权重:", self.lbl_pose)
        layout.addLayout(form)

        info = QLabel(f"累计纠偏学习样本: {self.learner.preference.total_corrections} 次")
        info.setStyleSheet("color: #34d399; font-weight: bold;")
        layout.addWidget(info)

        btn_box = QHBoxLayout()
        reset_btn = QPushButton("恢复出厂默认偏好")
        reset_btn.clicked.connect(self._on_reset)
        btn_box.addWidget(reset_btn)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_box.addWidget(close_btn)

        layout.addLayout(btn_box)

    def _on_reset(self):
        self.learner.reset_to_defaults()
        QMessageBox.information(self, "提示", "已重置为系统出厂默认审美权重！")
        self.accept()


class MainWindow(QMainWindow):
    """「眸选」 (Glint) 商业级极简主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("眸选 (Glint) - 专业人像连拍智能选片系统")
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
        self.toolbar = QToolBar("全局操作栏")
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)

        # 选择新文件夹 (启动时未载入相册前默认隐藏，载入及分析完成后常驻可见)
        self.btn_back_setup = QPushButton("选择新文件夹")
        self.btn_open_album = self.btn_back_setup
        self.btn_back_setup.setVisible(False)
        self.btn_back_setup.setStyleSheet("""
            QPushButton {
                background-color: #1a1a1f;
                color: #d4d4d8;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #24242c;
                border-color: #3f3f46;
                color: #ffffff;
            }
        """)
        self.btn_back_setup.clicked.connect(self._on_back_to_setup)
        self.toolbar.addWidget(self.btn_back_setup)

        self.toolbar.addSeparator()

        # 相册名称 (沉稳主标题)
        self.lbl_album_title = QLabel("尚未导入相册")
        self.lbl_album_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #f4f4f5; padding-left: 4px;")
        self.toolbar.addWidget(self.lbl_album_title)

        # 单行浅灰元数据面包屑 (彻底废除红绿方块，画布神圣，界面隐形)
        sep_lbl = QLabel("•")
        sep_lbl.setStyleSheet("color: #52525b; font-size: 10px; padding: 0 4px;")
        self.toolbar.addWidget(sep_lbl)

        self.badge_all = QLabel("全部 0 张")
        self.badge_all.setStyleSheet("color: #71717a; font-size: 11px; background: transparent; border: none; padding: 0 2px;")
        self.toolbar.addWidget(self.badge_all)

        sep_lbl2 = QLabel("•")
        sep_lbl2.setStyleSheet("color: #3f3f46; font-size: 10px; padding: 0 4px;")
        self.toolbar.addWidget(sep_lbl2)

        self.badge_selected = QLabel("精选 0 张")
        self.badge_selected.setStyleSheet("color: #a1a1aa; font-size: 11px; font-weight: 500; background: transparent; border: none; padding: 0 2px;")
        self.toolbar.addWidget(self.badge_selected)

        sep_lbl3 = QLabel("•")
        sep_lbl3.setStyleSheet("color: #3f3f46; font-size: 10px; padding: 0 4px;")
        self.toolbar.addWidget(sep_lbl3)

        self.badge_vetoed = QLabel("淘汰 0 张")
        self.badge_vetoed.setStyleSheet("color: #71717a; font-size: 11px; background: transparent; border: none; padding: 0 2px;")
        self.toolbar.addWidget(self.badge_vetoed)

        # 右侧操作区
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.toolbar.addWidget(spacer)

        self.btn_undo = QPushButton("↩ 撤回")
        self.btn_undo.setEnabled(False)
        self.btn_undo.setStyleSheet("""
            QPushButton {
                background-color: #1a1a1f;
                color: #a1a1aa;
                border: 1px solid #28282e;
                border-radius: 3px;
                padding: 4px 10px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #24242c;
                color: #ffffff;
            }
        """)
        self.btn_undo.clicked.connect(self._on_undo)
        self.toolbar.addWidget(self.btn_undo)

        self.btn_dispatch = QPushButton("导出精选")
        self.btn_dispatch.setEnabled(False)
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

        # 审美偏好静默小图标 (26x26px 置于顶栏最右侧边缘，不抢视线)
        self.btn_pref = QPushButton("⚙")
        self.btn_pref.setFixedSize(26, 26)
        self.btn_pref.setToolTip("审美偏好权重设置")
        self.btn_pref.setStyleSheet("""
            QPushButton {
                background-color: #1a1a1f;
                color: #71717a;
                border: 1px solid #28282e;
                border-radius: 3px;
                font-size: 13px;
                padding: 0px;
                margin-left: 6px;
            }
            QPushButton:hover {
                background-color: #24242c;
                color: #e4e4e7;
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

        # 1. 视图范围 (全部 / 精选 / 淘汰)
        filter_header = QLabel("视图  VIEWS")
        filter_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(filter_header)

        self.scenario_filter = ScenarioFilterWidget()
        self.scenario_filter.filter_changed.connect(self._on_filter_changed)
        sidebar_layout.addWidget(self.scenario_filter)

        # 细微分割线
        sep1 = QFrame()
        sep1.setFrameShape(QFrame.HLine)
        sep1.setStyleSheet("background-color: #1e1e22; max-height: 1px; border: none; margin: 4px 0;")
        sidebar_layout.addWidget(sep1)

        # 2. 连拍动作聚合度策略 (单色极简分段控制器)
        cluster_header = QLabel("聚合策略  GROUPING")
        cluster_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(cluster_header)

        self.cluster_switcher = ClusterToleranceWidget(default_mode="standard", parent=self)
        self.cluster_switcher.tolerance_changed.connect(self._on_cluster_mode_changed)
        sidebar_layout.addWidget(self.cluster_switcher)

        # 细微分割线
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.HLine)
        sep2.setStyleSheet("background-color: #1e1e22; max-height: 1px; border: none; margin: 4px 0;")
        sidebar_layout.addWidget(sep2)

        # 3. 连拍动作组列表 (目录树结构化排版)
        group_header = QLabel("连拍分组  BURSTS")
        group_header.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 2px;")
        sidebar_layout.addWidget(group_header)

        self.group_list = QListWidget()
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

        # 1. 左侧动态动作指南 (移除了重复冗余的 1~9，支持多模式动态切换)
        self.lbl_shortcuts = QLabel("↑↓ 换组  •  ←→ 游标  •  [空格] 精选  •  [0] 清空精选  •  Ctrl+Z 撤回")
        self.lbl_shortcuts.setStyleSheet("color: #71717a; font-size: 10px; padding-left: 8px; border: none; background: transparent;")
        status_bar.addWidget(self.lbl_shortcuts)

        # 2. 中间弹性视口状态 (纯净资产与对决状态，无冗余废话)
        spacer1 = QWidget()
        spacer1.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        status_bar.addWidget(spacer1, 1)

        self.lbl_viewport_info = QLabel("视口就绪")
        self.lbl_viewport_info.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 400; border: none; background: transparent;")
        self.comp_view.viewport_info_changed.connect(self.lbl_viewport_info.setText)
        status_bar.addWidget(self.lbl_viewport_info)

        spacer2 = QWidget()
        spacer2.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        status_bar.addWidget(spacer2, 1)

        # 3. 右侧当前组指示器
        self.lbl_status = QLabel("就绪")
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

    def _on_browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择相机照片文件夹")
        if folder:
            self._load_folder(Path(folder))

    def _on_return_to_workstation(self):
        """从配置页安全返回选片工作台 (0 数据丢失)"""
        self.stack.setCurrentIndex(1)

    def _on_back_to_setup(self):
        """打开新相册 (直接弹出目录选择，若用户取消则原地留在工作台，杜绝卡死)"""
        self._on_browse_folder()

    def _load_folder(self, folder: Path):
        """极速扫描目录，完成后展示就绪配置卡片"""
        ImageIO.clear_cache()
        self.current_folder = folder
        self.btn_back_setup.setVisible(True)
        self.lbl_album_title.setText(f"{self.current_folder.name}")
        self.lbl_status.setText("正在极速索引相册目录...")
        self.setup_view.set_analyzing(True, "正在扫描照片与配对 RAW 原片...", 10)
        self.stack.setCurrentIndex(0)

        self.scan_worker = FolderScanWorker(folder)
        self.scan_worker.finished_scan.connect(self._on_scan_finished)
        self.scan_worker.error.connect(self._on_scan_error)
        self.scan_worker.start()

    @Slot(list, str)
    def _on_scan_finished(self, items: List[ImageItem], raw_exts_str: str):
        if not items:
            QMessageBox.warning(self, "提示", f"在目录中未发现任何 JPG/JPEG 照片：\n{self.current_folder}")
            self.setup_view.show_empty()
            self.lbl_status.setText("未发现照片，请重新选择。")
            return

        self.items = items
        self.groups = []  # 严禁在未分析前捏造任何伪连拍组
        raw_count = sum(1 for it in items if it.raw_path is not None)

        # 获取相册封面缩略图 (使用最新/首张照片作为多文件层叠封面)
        cover_path = items[0].jpg_path if items else None

        # 停留在配置页，展示真实相册多文件层叠卡片与高对比度保留策略
        self.setup_view.show_ready(self.current_folder, len(items), raw_count, raw_exts_str, cover_path=cover_path)
        self.lbl_status.setText(f"已发现 {len(items)} 张照片。请选择保留策略并点击【开始智能选片】。")

    @Slot(str)
    def _on_scan_error(self, err_msg: str):
        self.setup_view.show_empty()
        QMessageBox.critical(self, "读取失败", f"扫描照片目录失败: {err_msg}")
        self.lbl_status.setText("扫描失败，请重试。")

    def _on_start_analysis(self, keep_mode: int, dynamic_keep: bool, cluster_mode: str = "standard"):
        """启动后台智能选片流水线"""
        if not self.items:
            return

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
        self.badge_all.setText(f"全部: {len(self.items)}")
        self.badge_selected.setText(f"精选: {total_selected}")
        self.badge_vetoed.setText(f"淘汰: {total_vetoed}")
        self.scenario_filter.update_counts(len(self.groups), total_selected, total_vetoed)

        if self.groups:
            self.group_list.setCurrentRow(0)

        preset_name = CLUSTER_PRESETS.get(mode, {}).get("name", mode)
        self.lbl_status.setText(f"⚡ 已即时按【{preset_name}】重组为 {len(self.groups)} 组连拍 (精选 {total_selected} 张，零等待)")

    @Slot(int, int, str)
    def _on_analysis_progress(self, current: int, total: int, desc: str):
        self.setup_view.set_analyzing(True, desc, current)
        self.lbl_status.setText(desc)

    @Slot(list, list)
    def _on_analysis_finished(self, items: List[ImageItem], groups: List[BurstGroup]):
        self.items = items
        self.groups = groups
        self.setup_view.set_analyzing(False)

        # 切换进入专业审核工作台
        self.stack.setCurrentIndex(1)
        self.btn_dispatch.setEnabled(True)
        self.btn_back_setup.setVisible(True)
        self.btn_back_setup.setText("选择新文件夹")

        # 刷新统计标签
        total_selected = sum(1 for it in items if it.is_selected)
        total_vetoed = sum(1 for it in items if it.is_vetoed)
        self.badge_all.setText(f"全部: {len(items)}")
        self.badge_selected.setText(f"精选: {total_selected}")
        self.badge_vetoed.setText(f"淘汰: {total_vetoed}")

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

        lbl_name = QLabel(f"连拍组 {group_idx:02d}")
        lbl_name.setFixedWidth(74)
        lbl_name.setStyleSheet("color: #e4e4e7; font-size: 11px; font-weight: 500; background: transparent;")
        layout.addWidget(lbl_name)

        layout.addStretch()

        lbl_cnt = QLabel(f"{count} 张")
        lbl_cnt.setFixedWidth(42)
        lbl_cnt.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl_cnt.setStyleSheet("color: #71717a; font-size: 11px; background: transparent;")
        layout.addWidget(lbl_cnt)

        lbl_dot = QLabel("•")
        lbl_dot.setFixedWidth(14)
        lbl_dot.setAlignment(Qt.AlignCenter)
        lbl_dot.setStyleSheet("color: #3f3f46; font-size: 9px; background: transparent;")
        layout.addWidget(lbl_dot)

        pick_str = f"★ {sel_cnt}" if sel_cnt > 0 else "无"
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
            pick_str = f"★ {sel_cnt}" if sel_cnt > 0 else "无"
            item_text = f"连拍组 {idx:02d}    {g.count} 张    •    {pick_str}"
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
                self.lbl_shortcuts.setText("←→ 换候选  •  空格 设为标杆  •  Esc 退出  •  ↑↓ 换组")
            else:
                self.lbl_shortcuts.setText("↑↓ 换组  •  ←→ 游标  •  [空格] 精选  •  [0] 清空精选  •  Ctrl+Z 撤回")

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

        if target_item.is_selected and original_ai_pick and (target_item.stem != original_ai_pick.stem):
            ok, explanation = self.learner.learn_from_correction(original_ai_pick, target_item)
            self.lbl_status.setText(f"💡 {explanation}")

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
        self.badge_selected.setText(f"精选: {total_selected}")
        self.badge_vetoed.setText(f"淘汰: {total_vetoed}")
        self.scenario_filter.update_counts(len(self.groups), total_selected, total_vetoed)

    def _on_dispatch(self):
        """一键安全分流"""
        if not self.items:
            return

        selected_count = sum(1 for it in self.items if it.is_selected)
        if selected_count == 0:
            QMessageBox.information(self, "提示", "当前没有勾选任何精选照片！")
            return

        reply = QMessageBox.question(
            self,
            "确认归档分流",
            f"即将把选中的 {selected_count} 张照片（以及所有配对成功的同名 RAW 原片）\n"
            f"安全移动到当前目录下的 【_精选】 文件夹中。\n\n"
            f"原文件绝不删除，随时支持【一键撤回】。是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )

        if reply == QMessageBox.Yes:
            try:
                jpg_cnt, raw_cnt, dest_dir = PhotoDispatcher.dispatch(
                    items=self.items,
                    mode=DispatchMode.MOVE
                )
                self.last_dispatched_dir = dest_dir
                self.btn_undo.setEnabled(True)
                QMessageBox.information(
                    self,
                    "归档成功",
                    f"已成功归档至：\n{dest_dir}\n\n"
                    f"共归档精选 JPG: {jpg_cnt} 张\n"
                    f"联动归档同名 RAW: {raw_cnt} 份\n\n"
                    f"如需还原，可直接点击顶部的【撤回】按钮。"
                )
                self.lbl_status.setText(f"归档成功！{jpg_cnt} 张 JPG 与 {raw_cnt} 份 RAW 已移入 _精选。")
            except Exception as e:
                QMessageBox.critical(self, "归档失败", f"执行分流出现异常: {e}")

    def _on_undo(self):
        """一键撤回分流"""
        if not self.last_dispatched_dir or not self.last_dispatched_dir.exists():
            QMessageBox.warning(self, "提示", "未找到可撤销的归档记录！")
            return

        try:
            r_jpg, r_raw = PhotoDispatcher.undo(self.last_dispatched_dir)
            self.btn_undo.setEnabled(False)
            QMessageBox.information(
                self,
                "撤回成功",
                f"已将 {r_jpg} 张 JPG 与 {r_raw} 份 RAW 完整还原至原始目录！"
            )
            self.lbl_status.setText("已撤销上一次分流，所有原片已原路还原。")
        except Exception as e:
            QMessageBox.critical(self, "撤回失败", f"还原出现异常: {e}")

    def _on_open_preferences(self):
        dialog = PreferenceDialog(self.learner, self)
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
        self.badge_selected.setText(f"精选: {total_selected}")
        self.badge_vetoed.setText(f"淘汰: {total_vetoed}")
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
        elif event.key() == Qt.Key_Left:
            # 左箭头：焦点游标左移
            self.comp_view.focus_prev()
            return
        elif event.key() == Qt.Key_Right:
            # 右箭头：焦点游标右移
            self.comp_view.focus_next()
            return
        elif event.key() in (Qt.Key_Space, Qt.Key_Return):
            # 空格/回车：切换当前焦点照片的精选状态
            self.comp_view.toggle_focused_item()
            return
        elif event.key() in (Qt.Key_Up, Qt.Key_PageUp):
            # 垂直上下箭头：切换连拍组
            curr = self.group_list.currentRow()
            if curr > 0:
                self.group_list.setCurrentRow(curr - 1)
            return
        elif event.key() in (Qt.Key_Down, Qt.Key_PageDown):
            curr = self.group_list.currentRow()
            if curr < self.group_list.count() - 1:
                self.group_list.setCurrentRow(curr + 1)
            return
        elif event.key() == Qt.Key_Z and (event.modifiers() & Qt.ControlModifier):
            if self.btn_undo.isEnabled():
                self._on_undo()
            return
        else:
            super().keyPressEvent(event)

