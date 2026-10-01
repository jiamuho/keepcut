"""
「眸选」 (Glint) 主窗口框架 - 商业级工作台重构版 (Commercial-Grade Architecture)
对标 Aftershoot / Narrative Select 摄影工作流规范：
1. 彻底解决局域网 SMB 网络假死：异步后台目录扫描与智能本地 1080p 高速缓存；
2. 彻底消除控件冗余重复：全局唯一下拉框与按钮，收口在底部专业控制台；
3. 专业三区布局：左侧快速过滤器与连拍组导航，右上 200% 眼睛微表情特写，右下全景大图。
"""

import os
import shutil
import tempfile
from pathlib import Path
from typing import List, Optional, Dict
from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QPushButton, QLabel, QComboBox,
    QProgressBar, QFileDialog, QMessageBox, QStatusBar, QToolBar,
    QDialog, QSlider, QFormLayout, QStackedWidget, QFrame
)

from core.data_models import ImageItem, BurstGroup
from core.file_scanner import FileScanner
from core.exif_parser import ExifParser
from core.burst_cluster import BurstCluster
from core.face_analyzer import FaceAnalyzer
from core.ranker import PhotoRanker
from core.dispatcher import PhotoDispatcher, DispatchMode
from learner.preference_learner import PreferenceLearner
from ui.widgets.face_strip import FaceStripWidget
from ui.widgets.comparison_view import GroupComparisonWidget
from ui.widgets.dashboard import EmptyStateView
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
    """后台平滑异步选片分析线程 (带本地高速缓存，杜绝重复网络读取)"""
    progress = Signal(int, int, str)  # 当前进度(0~100), 总量, 状态描述
    finished_analysis = Signal(list, list)  # items, groups
    error = Signal(str)

    def __init__(self, items: List[ImageItem], keep_mode: int, dynamic_keep: bool, weights=None):
        super().__init__()
        self.items = items
        self.keep_mode = keep_mode
        self.dynamic_keep = dynamic_keep
        self.weights = weights

    def run(self):
        try:
            total = len(self.items)
            if total == 0:
                self.error.emit("待分析照片列表为空！")
                return

            # 阶段 1: 解析拍摄时间戳 (10% ~ 25%)
            self.progress.emit(10, total, f"正在索引拍摄时间戳与元数据 ({total} 张)...")
            for idx, it in enumerate(self.items, start=1):
                it.exif = ExifParser.parse(it.jpg_path)
                if idx % 15 == 0 or idx == total:
                    pct = 10 + int((idx / total) * 15)
                    self.progress.emit(pct, total, f"正在解析时间戳 ({idx}/{total}): {it.stem}")

            # 阶段 2: 连拍与相似度聚类 (25% ~ 30%)
            self.progress.emit(25, total, "正在按时间窗口与感知哈希进行连拍分组...")
            cluster = BurstCluster()
            groups = cluster.cluster(self.items)
            self.progress.emit(30, total, f"已切分为 {len(groups)} 组连拍，准备开始 AI 人脸质检...")

            # 阶段 3: AI 深度人脸质检与四向自适应直立化 (30% ~ 90%)
            import time
            analyzer = FaceAnalyzer()
            t_start = time.perf_counter()
            for idx, it in enumerate(self.items, start=1):
                analyzer.analyze_image(it)
                pct = 30 + int((idx / total) * 60)
                elapsed = time.perf_counter() - t_start
                avg_time = elapsed / idx
                rem_sec = int((total - idx) * avg_time)
                time_str = f"剩余约 {rem_sec} 秒" if rem_sec < 60 else f"剩余约 {rem_sec // 60} 分 {rem_sec % 60} 秒"
                self.progress.emit(pct, total, f"AI 人脸质检中 [{it.stem}] ({idx}/{total}) · {time_str}")

            # 阶段 4: 双层漏斗排序决策 (90% ~ 100%)
            self.progress.emit(92, total, "正在执行双层漏斗打分与选优决策...")
            ranker = PhotoRanker(
                weights=self.weights,
                default_keep_count=self.keep_mode,
                dynamic_margin_ratio=0.03
            )
            for g in groups:
                ranker.rank_group(g, keep_count=self.keep_mode, dynamic_keep=self.dynamic_keep)

            self.progress.emit(100, total, f"分析完成！共识别 {len(groups)} 组连拍")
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
    """「眸选」 (Glint) 商业级主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("眸选 (Glint) - 专业人像连拍智能选片系统 V1.0")
        self.resize(1440, 920)
        self.setAcceptDrops(True)  # 开启窗口目录拖拽支持

        # 核心数据与业务模块
        self.current_folder: Optional[Path] = None
        self.items: List[ImageItem] = []
        self.groups: List[BurstGroup] = []
        self.active_group: Optional[BurstGroup] = None
        self.learner = PreferenceLearner()
        self.last_dispatched_dir: Optional[Path] = None
        self.current_filter_mode: str = "all"  # "all", "selected", "vetoed"

        self._init_ui()
        self.setStyleSheet(DARK_THEME_QSS)

    def _init_ui(self):
        # 1. 顶部简洁导航栏 (极简无冗余)
        self.toolbar = QToolBar("主导航栏")
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)

        self.btn_open = QPushButton("📁 打开相册目录")
        self.btn_open.clicked.connect(self._on_browse_folder)
        self.toolbar.addWidget(self.btn_open)

        self.lbl_path = QLabel("尚未导入任何相册")
        self.lbl_path.setStyleSheet("color: #94a3b8; padding-left: 10px; font-size: 13px;")
        self.toolbar.addWidget(self.lbl_path)

        self.toolbar.addSeparator()

        self.btn_pref = QPushButton("⚙ 审美偏好设置")
        self.btn_pref.clicked.connect(self._on_open_preferences)
        self.toolbar.addWidget(self.btn_pref)

        # 2. 中间多状态堆叠区域 (QStackedWidget)
        self.stack = QStackedWidget()

        # 状态 0: 初始空状态引导页
        self.empty_view = EmptyStateView()
        self.empty_view.browse_clicked.connect(self._on_browse_folder)
        self.stack.addWidget(self.empty_view)

        # 状态 1: 商业化三区工作台 (Splitter)
        self.workstation = QSplitter(Qt.Horizontal)

        # 2.1 左侧侧边栏 (280px)
        sidebar = QWidget()
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(8, 8, 8, 8)
        sidebar_layout.setSpacing(8)

        # 快速过滤器面板
        filter_header = QLabel("<b>场景过滤</b>")
        filter_header.setStyleSheet("color: #94a3b8; font-size: 11px;")
        sidebar_layout.addWidget(filter_header)

        self.filter_list = QListWidget()
        self.filter_list.setFixedHeight(110)
        self.item_all = QListWidgetItem("🖼️ 全部照片 (0)")
        self.item_selected = QListWidgetItem("★ 推荐精选 (0)")
        self.item_vetoed = QListWidgetItem("❌ 废片淘汰 (0)")
        self.filter_list.addItem(self.item_all)
        self.filter_list.addItem(self.item_selected)
        self.filter_list.addItem(self.item_vetoed)
        self.filter_list.setCurrentRow(0)
        self.filter_list.currentRowChanged.connect(self._on_filter_changed)
        sidebar_layout.addWidget(self.filter_list)

        # 连拍分组列表
        group_header = QLabel("<b>连拍动作组 (Bursts)</b>")
        group_header.setStyleSheet("color: #94a3b8; font-size: 11px;")
        sidebar_layout.addWidget(group_header)

        self.group_list = QListWidget()
        self.group_list.currentRowChanged.connect(self._on_group_selected)
        sidebar_layout.addWidget(self.group_list, 1)

        self.workstation.addWidget(sidebar)

        # 2.2 右侧核心主画布 (垂直两区: 上特写 + 下全景)
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(10)

        # 上方: 200% 人脸/眼神微表情特写横向滑条
        self.face_strip = FaceStripWidget()
        self.face_strip.selection_changed.connect(self._on_item_toggle_requested)
        right_layout.addWidget(self.face_strip)

        # 下方: 全景并排对比视图 (Loupe Grid)
        self.comp_view = GroupComparisonWidget()
        self.comp_view.item_selection_toggled.connect(self._on_item_toggle_requested)
        right_layout.addWidget(self.comp_view, 1)

        self.workstation.addWidget(right_panel)
        self.workstation.setSizes([280, 1160])
        self.stack.addWidget(self.workstation)

        # 默认展示空状态
        self.stack.setCurrentIndex(0)
        self.setCentralWidget(self.stack)

        # 3. 底部专业控制台 (唯一下拉框与全局动作收口于此)
        self._init_bottom_console()

    def _init_bottom_console(self):
        """底部一体化操作与状态控制台 (杜绝任何重复)"""
        console = QFrame()
        console.setStyleSheet("""
            QFrame {
                background-color: #1a1c21;
                border-top: 1px solid #2d3039;
                padding: 6px 14px;
            }
        """)
        layout = QHBoxLayout(console)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(14)

        # 键盘快捷键提示
        self.lbl_shortcuts = QLabel("⌨ 快捷键: [1~9] 切换精选  |  [←/→] 切换组")
        self.lbl_shortcuts.setStyleSheet("color: #64748b; font-size: 11px;")
        layout.addWidget(self.lbl_shortcuts)

        # 中间实时状态与进度提示
        self.lbl_status = QLabel("请导入包含相机照片的文件夹")
        self.lbl_status.setStyleSheet("color: #cbd5e1; font-weight: 500; font-size: 12px;")
        layout.addWidget(self.lbl_status, 1)

        # 平滑进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(200)
        self.progress_bar.setFixedHeight(18)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # 唯一的保留策略下拉框
        layout.addWidget(QLabel("每组保留:"))
        self.cb_keep = QComboBox()
        self.cb_keep.addItems(["1 张 (最佳Top 1)", "2 张 (优选Top 2)", "动态分差 (分差<3%同时保留)"])
        self.cb_keep.setFixedWidth(200)
        self.cb_keep.currentIndexChanged.connect(self._on_keep_policy_changed)
        layout.addWidget(self.cb_keep)

        # 核心启动分析大按钮
        self.btn_analyze = QPushButton("⚡ 开始智能选片")
        self.btn_analyze.setEnabled(False)
        self.btn_analyze.clicked.connect(self._on_start_analysis)
        layout.addWidget(self.btn_analyze)

        # 核心一键分流大按钮
        self.btn_dispatch = QPushButton("🚀 一键分流到 _精选")
        self.btn_dispatch.setObjectName("action_btn")
        self.btn_dispatch.setEnabled(False)
        self.btn_dispatch.clicked.connect(self._on_dispatch)
        layout.addWidget(self.btn_dispatch)

        # 撤回分流按钮
        self.btn_undo = QPushButton("↩ 撤回")
        self.btn_undo.setEnabled(False)
        self.btn_undo.clicked.connect(self._on_undo)
        layout.addWidget(self.btn_undo)

        # 设置底部状态栏承载
        status_bar = QStatusBar()
        status_bar.setSizeGripEnabled(False)
        status_bar.addWidget(console, 1)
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

    def _load_folder(self, folder: Path):
        """采用异步线程极速扫描网络/本地相册目录"""
        self.current_folder = folder
        self.lbl_path.setText(f"📁 {self.current_folder.resolve()}")
        self.lbl_status.setText("正在极速索引相册目录...")
        self.btn_analyze.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)

        self.scan_worker = FolderScanWorker(folder)
        self.scan_worker.finished_scan.connect(self._on_scan_finished)
        self.scan_worker.error.connect(self._on_scan_error)
        self.scan_worker.start()

    @Slot(list, str)
    def _on_scan_finished(self, items: List[ImageItem], raw_exts_str: str):
        self.progress_bar.setVisible(False)
        if not items:
            QMessageBox.warning(self, "提示", f"在目录中未发现任何 JPG/JPEG 照片：\n{self.current_folder}")
            self.lbl_status.setText("相册中未发现 JPG 照片，请重新选择。")
            return

        self.items = items
        self.btn_analyze.setEnabled(True)
        raw_count = sum(1 for it in items if it.raw_path is not None)

        # 直接切换进入三区工作台
        self.stack.setCurrentIndex(1)

        # 初始化过滤器标签
        self.item_all.setText(f"🖼️ 全部照片 ({len(items)})")
        self.item_selected.setText(f"★ 推荐精选 (0)")
        self.item_vetoed.setText(f"❌ 废片淘汰 (0)")

        # 临时将整套照片放入一个伪初始组展示
        init_group = BurstGroup(group_id="ALL", items=items[:20])
        self.groups = [init_group]
        self._refresh_group_list()
        self.group_list.setCurrentRow(0)

        ext_info = f" | 配对 RAW: {raw_count} 份 ({raw_exts_str})" if raw_count else ""
        self.lbl_status.setText(
            f"已就绪：发现 {len(items)} 张照片{ext_info}。点击右下方【⚡ 开始智能选片】执行人脸质检。"
        )

    @Slot(str)
    def _on_scan_error(self, err_msg: str):
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "读取失败", f"扫描照片目录失败: {err_msg}")
        self.lbl_status.setText("扫描失败，请重试。")

    def _on_start_analysis(self):
        if not self.items:
            return

        idx = self.cb_keep.currentIndex()
        keep_mode = 1 if idx == 0 else (2 if idx == 1 else 1)
        dynamic_keep = (idx == 2)

        self.btn_analyze.setEnabled(False)
        self.btn_dispatch.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        # 启动后台平滑分析线程
        self.worker = AnalysisWorker(
            items=self.items,
            keep_mode=keep_mode,
            dynamic_keep=dynamic_keep,
            weights=self.learner.preference.weights
        )
        self.worker.progress.connect(self._on_analysis_progress)
        self.worker.finished_analysis.connect(self._on_analysis_finished)
        self.worker.error.connect(self._on_analysis_error)
        self.worker.start()

    @Slot(int, int, str)
    def _on_analysis_progress(self, current: int, total: int, desc: str):
        self.progress_bar.setValue(current)
        self.lbl_status.setText(desc)

    @Slot(list, list)
    def _on_analysis_finished(self, items: List[ImageItem], groups: List[BurstGroup]):
        self.items = items
        self.groups = groups
        self.btn_analyze.setEnabled(True)
        self.btn_dispatch.setEnabled(True)
        self.progress_bar.setVisible(False)

        # 更新快速过滤器统计
        total_selected = sum(1 for it in items if it.is_selected)
        total_vetoed = sum(1 for it in items if it.is_vetoed)
        self.item_all.setText(f"🖼️ 全部照片 ({len(items)})")
        self.item_selected.setText(f"★ 推荐精选 ({total_selected})")
        self.item_vetoed.setText(f"❌ 废片淘汰 ({total_vetoed})")

        # 刷新侧边栏组列表
        self._refresh_group_list()
        if groups:
            self.group_list.setCurrentRow(0)

        total_raw = sum(1 for it in items if it.is_selected and it.raw_path)
        self.lbl_status.setText(
            f"✅ 选片完毕！共 {len(items)} 张 | 识别出 {len(groups)} 组连拍 | 推荐精选 {total_selected} 张 (含 {total_raw} 组配对RAW)"
        )

    @Slot(str)
    def _on_analysis_error(self, err_msg: str):
        self.btn_analyze.setEnabled(True)
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "错误", err_msg)
        self.lbl_status.setText(f"处理失败: {err_msg}")

    def _refresh_group_list(self):
        """刷新侧边栏连拍组列表项"""
        self.group_list.clear()
        for idx, g in enumerate(self.groups, start=1):
            sel_cnt = len(g.selected_items)
            item_text = f"组 {idx:02d} ({g.count}张)  ★ 已选 {sel_cnt}"
            lw_item = QListWidgetItem(item_text)
            self.group_list.addItem(lw_item)

    def _on_filter_changed(self, row: int):
        """快速分类筛选切换"""
        if row == 0:  # 全部
            self.current_filter_mode = "all"
            self._refresh_group_list()
            if self.groups:
                self.group_list.setCurrentRow(0)
        elif row == 1:  # 仅看精选
            self.current_filter_mode = "selected"
            selected_items = [it for it in self.items if it.is_selected]
            self.active_group = BurstGroup(group_id="SELECTED", items=selected_items)
            self.face_strip.load_group(self.active_group)
            self.comp_view.load_group(self.active_group)
        elif row == 2:  # 仅看淘汰废片
            self.current_filter_mode = "vetoed"
            vetoed_items = [it for it in self.items if it.is_vetoed]
            self.active_group = BurstGroup(group_id="VETOED", items=vetoed_items)
            self.face_strip.load_group(self.active_group)
            self.comp_view.load_group(self.active_group)

    def _on_group_selected(self, row: int):
        if 0 <= row < len(self.groups):
            self.active_group = self.groups[row]
            self.face_strip.load_group(self.active_group)
            self.comp_view.load_group(self.active_group)

    def _on_keep_policy_changed(self, idx: int):
        """底部下拉框动态切换保留数量"""
        if not self.groups or len(self.groups) <= 1:
            return

        keep_mode = 1 if idx == 0 else (2 if idx == 1 else 1)
        dynamic_keep = (idx == 2)

        ranker = PhotoRanker(
            weights=self.learner.preference.weights,
            default_keep_count=keep_mode,
            dynamic_margin_ratio=0.03
        )
        for g in self.groups:
            ranker.rank_group(g, keep_count=keep_mode, dynamic_keep=dynamic_keep)

        # 刷新视图
        if self.active_group:
            self.face_strip.load_group(self.active_group)
            self.comp_view.load_group(self.active_group)
        self._refresh_group_list()

        # 刷新分类计数
        total_selected = sum(1 for it in self.items if it.is_selected)
        self.item_selected.setText(f"★ 推荐精选 ({total_selected})")

    def _on_item_toggle_requested(self, stem: str):
        """用户点击或快捷键切换了某张照片的选择状态"""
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

        if target_item.is_selected and original_ai_pick and (target_item.stem != original_ai_pick.stem):
            ok, explanation = self.learner.learn_from_correction(original_ai_pick, target_item)
            self.lbl_status.setText(f"💡 {explanation}")

        self.face_strip.load_group(self.active_group)
        self.comp_view.load_group(self.active_group)

        curr_row = self.group_list.currentRow()
        if 0 <= curr_row < self.group_list.count():
            sel_cnt = len(self.active_group.selected_items)
            self.group_list.item(curr_row).setText(
                f"组 {curr_row + 1:02d} ({self.active_group.count}张)  ★ 已选 {sel_cnt}"
            )

        total_selected = sum(1 for it in self.items if it.is_selected)
        self.item_selected.setText(f"★ 推荐精选 ({total_selected})")

    def _on_dispatch(self):
        """执行一键安全分流"""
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
                    f"如需还原，可直接点击底部的【撤回】按钮。"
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

    def keyPressEvent(self, event):
        """键盘快捷键支持"""
        if Qt.Key_1 <= event.key() <= Qt.Key_9:
            num = event.key() - Qt.Key_0
            self.comp_view.trigger_shortcut(num)
        elif event.key() == Qt.Key_Left:
            curr = self.group_list.currentRow()
            if curr > 0:
                self.group_list.setCurrentRow(curr - 1)
        elif event.key() == Qt.Key_Right:
            curr = self.group_list.currentRow()
            if curr < self.group_list.count() - 1:
                self.group_list.setCurrentRow(curr + 1)
        else:
            super().keyPressEvent(event)
