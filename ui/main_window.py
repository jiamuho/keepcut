"""
「眸选」 (Glint) 主窗口框架 (Main Window)
集成状态驱动面板（空状态、即时统计看板、连拍工作台）、人脸特写带、并排全景视图与平滑异步流水线
"""

from pathlib import Path
from typing import List, Optional
from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QPushButton, QLabel, QComboBox,
    QProgressBar, QFileDialog, QMessageBox, QStatusBar, QToolBar,
    QDialog, QSlider, QFormLayout, QStackedWidget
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
from ui.widgets.dashboard import EmptyStateView, FolderReadyView
from ui.styles import DARK_THEME_QSS


class AnalysisWorker(QThread):
    """后台平滑异步选片分析线程"""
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
            self.progress.emit(10, total, f"正在解析 {total} 张照片拍摄时间戳...")
            for idx, it in enumerate(self.items, start=1):
                it.exif = ExifParser.parse(it.jpg_path)
                if idx % 10 == 0 or idx == total:
                    pct = 10 + int((idx / total) * 15)
                    self.progress.emit(pct, total, f"正在解析时间戳 ({idx}/{total}): {it.stem}")

            # 阶段 2: 连拍与相似度聚类 (25% ~ 30%)
            self.progress.emit(25, total, "正在按时间窗口与感知哈希进行连拍分组...")
            cluster = BurstCluster()
            groups = cluster.cluster(self.items)
            self.progress.emit(30, total, f"已切分为 {len(groups)} 组连拍，准备开始 AI 人脸质检...")

            # 阶段 3: AI 深度人脸质检与画质评估 (30% ~ 90%)
            analyzer = FaceAnalyzer()
            for idx, it in enumerate(self.items, start=1):
                analyzer.analyze_image(it)
                pct = 30 + int((idx / total) * 60)
                self.progress.emit(pct, total, f"AI 质检中 [{it.stem}] ({idx}/{total})")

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
    """「眸选」 (Glint) 主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("眸选 (Glint) - 专业人像连拍智能选片系统 V1.0")
        self.resize(1380, 880)
        self.setAcceptDrops(True)  # 开启窗口目录拖拽支持

        # 核心数据与业务模块
        self.current_folder: Optional[Path] = None
        self.items: List[ImageItem] = []
        self.groups: List[BurstGroup] = []
        self.active_group: Optional[BurstGroup] = None
        self.learner = PreferenceLearner()
        self.last_dispatched_dir: Optional[Path] = None
        self.last_keep_mode: int = 1
        self.last_dynamic_keep: bool = False

        self._init_ui()
        self.setStyleSheet(DARK_THEME_QSS)

    def _init_ui(self):
        # 1. 顶部工具栏 (按状态区分，未分析前绝不展示重复控件)
        self.toolbar = QToolBar("主控制栏")
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)

        # 文件夹选择
        self.btn_open = QPushButton("📁 选择照片目录")
        self.btn_open.clicked.connect(self._on_browse_folder)
        self.toolbar.addWidget(self.btn_open)

        self.lbl_path = QLabel("尚未选择相册目录")
        self.lbl_path.setStyleSheet("color: #94a3b8; padding-right: 12px;")
        self.toolbar.addWidget(self.lbl_path)

        self.sep_workstation = self.toolbar.addSeparator()

        # 工作台专属控件 (分析完成后才显现，彻底杜绝与中间看板重复)
        self.lbl_keep_toolbar = QLabel("每组保留:")
        self.toolbar.addWidget(self.lbl_keep_toolbar)

        self.cb_keep_toolbar = QComboBox()
        self.cb_keep_toolbar.addItems(["1 张 (最佳Top 1)", "2 张 (优选Top 2)", "动态分差 (分差<3%同时保留)"])
        self.cb_keep_toolbar.currentIndexChanged.connect(self._on_keep_count_changed_in_workstation)
        self.toolbar.addWidget(self.cb_keep_toolbar)

        # 一键确认分流大按钮
        self.btn_dispatch = QPushButton("🚀 一键分流到 _精选 文件夹")
        self.btn_dispatch.setObjectName("action_btn")
        self.btn_dispatch.setEnabled(False)
        self.btn_dispatch.clicked.connect(self._on_dispatch)
        self.toolbar.addWidget(self.btn_dispatch)

        # 一键撤回
        self.btn_undo = QPushButton("↩ 撤回分流")
        self.btn_undo.setEnabled(False)
        self.btn_undo.clicked.connect(self._on_undo)
        self.toolbar.addWidget(self.btn_undo)

        self.toolbar.addSeparator()

        # 偏好设置
        self.btn_pref = QPushButton("⚙ 审美偏好")
        self.btn_pref.clicked.connect(self._on_open_preferences)
        self.toolbar.addWidget(self.btn_pref)

        # 初始状态下：隐藏工作台专属按钮 (避免与中间看板产生重复)
        self._set_workstation_toolbar_visible(False)

        # 2. 中间多状态堆叠区域 (QStackedWidget)
        self.stack = QStackedWidget()

        # 状态 0: 初始空状态引导页
        self.empty_view = EmptyStateView()
        self.empty_view.browse_clicked.connect(self._on_browse_folder)
        self.stack.addWidget(self.empty_view)

        # 状态 1: 文件夹选定后的数据反馈看板
        self.ready_view = FolderReadyView()
        self.ready_view.start_analysis_clicked.connect(self._start_analysis_with_options)
        self.ready_view.change_folder_clicked.connect(self._on_browse_folder)
        self.stack.addWidget(self.ready_view)

        # 状态 2: 分析完成后的方案 B 连拍对比工作台
        self.workstation = QSplitter(Qt.Horizontal)

        # 工作台左侧: 连拍组列表
        self.group_list = QListWidget()
        self.group_list.setFixedWidth(260)
        self.group_list.currentRowChanged.connect(self._on_group_selected)
        self.workstation.addWidget(self.group_list)

        # 工作台右侧: 上特写 + 下全景
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(8)

        # 上方: 100% 人脸/眼神特写横向滑条
        self.face_strip = FaceStripWidget()
        self.face_strip.selection_changed.connect(self._on_item_toggle_requested)
        right_layout.addWidget(self.face_strip)

        # 下方: 全景并排对比视图
        self.comp_view = GroupComparisonWidget()
        self.comp_view.item_selection_toggled.connect(self._on_item_toggle_requested)
        right_layout.addWidget(self.comp_view, 1)

        self.workstation.addWidget(right_panel)
        self.stack.addWidget(self.workstation)

        # 默认展现空状态页
        self.stack.setCurrentIndex(0)
        self.setCentralWidget(self.stack)

        # 3. 底部状态栏
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

        self.status_bar.showMessage("就绪。请选择或拖入包含相机照片的文件夹。")

    def _set_workstation_toolbar_visible(self, visible: bool):
        """控制工具栏中工作台专属控件的显隐"""
        self.sep_workstation.setVisible(visible)
        self.lbl_keep_toolbar.setVisible(visible)
        self.cb_keep_toolbar.setVisible(visible)
        self.btn_dispatch.setVisible(visible)
        self.btn_undo.setVisible(visible and (self.last_dispatched_dir is not None))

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
        """载入目录并立刻给出统计反馈"""
        try:
            items = FileScanner.scan_directory(folder)
            if not items:
                QMessageBox.warning(self, "提示", f"在目录中未发现任何 JPG/JPEG 照片：\n{folder}")
                return

            self.current_folder = folder
            self.items = items
            self.lbl_path.setText(str(self.current_folder))

            # 统计配对 RAW 数量
            raw_count = sum(1 for it in items if it.raw_path is not None)
            raw_exts = set(it.raw_path.suffix.upper() for it in items if it.raw_path)
            raw_exts_str = ", ".join(sorted(raw_exts))

            # 重置为就绪状态，确保隐藏工具栏工作台按钮
            self._set_workstation_toolbar_visible(False)

            # 刷新看板数据并切到状态 1 (反馈看板)
            self.ready_view.update_summary(
                folder=self.current_folder,
                total_jpg=len(items),
                total_raw=raw_count,
                raw_exts=raw_exts_str
            )
            self.stack.setCurrentIndex(1)
            self.status_bar.showMessage(
                f"已就绪：发现 {len(items)} 张 JPG，成功配对 {raw_count} 份 RAW ({raw_exts_str})。点击【开始智能选片】执行分析。"
            )

        except Exception as e:
            QMessageBox.critical(self, "读取失败", f"扫描照片目录失败: {e}")

    def _start_analysis_with_options(self, keep_mode: int, dynamic_keep: bool):
        if not self.items:
            QMessageBox.warning(self, "警告", "请先选择有效的照片文件夹！")
            return

        self.last_keep_mode = keep_mode
        self.last_dynamic_keep = dynamic_keep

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
        self.status_bar.showMessage(desc)

    @Slot(list, list)
    def _on_analysis_finished(self, items: List[ImageItem], groups: List[BurstGroup]):
        self.items = items
        self.groups = groups
        self.progress_bar.setVisible(False)

        # 切换到状态 2: 连拍工作台
        self.stack.setCurrentIndex(2)

        # 此时才激活并展现工具栏专属动作 (单向真理来源)
        self._set_workstation_toolbar_visible(True)

        # 同步保留策略下拉框选项
        keep_idx = 0 if self.last_keep_mode == 1 and not self.last_dynamic_keep else (1 if self.last_keep_mode == 2 else 2)
        self.cb_keep_toolbar.blockSignals(True)
        self.cb_keep_toolbar.setCurrentIndex(keep_idx)
        self.cb_keep_toolbar.blockSignals(False)

        # 刷新侧边组列表
        self._refresh_group_list()

        if groups:
            self.group_list.setCurrentRow(0)

        total_selected = sum(1 for it in items if it.is_selected)
        total_raw = sum(1 for it in items if it.is_selected and it.raw_path)
        self.status_bar.showMessage(
            f"✅ 分析完毕！共 {len(items)} 张 | 识别出 {len(groups)} 组连拍 | 推荐精选 {total_selected} 张 (含 {total_raw} 组配对RAW)"
        )

    def _refresh_group_list(self):
        """刷新侧边栏连拍组列表项"""
        self.group_list.clear()
        for idx, g in enumerate(self.groups, start=1):
            sel_cnt = len(g.selected_items)
            item_text = f"组 {idx:02d} ({g.count}张)  ★ 已选 {sel_cnt}"
            lw_item = QListWidgetItem(item_text)
            self.group_list.addItem(lw_item)

    def _on_keep_count_changed_in_workstation(self, idx: int):
        """用户在工作台阶段动态修改每组保留策略"""
        if not self.groups:
            return

        keep_mode = 1 if idx == 0 else (2 if idx == 1 else 1)
        dynamic_keep = (idx == 2)
        self.last_keep_mode = keep_mode
        self.last_dynamic_keep = dynamic_keep

        ranker = PhotoRanker(
            weights=self.learner.preference.weights,
            default_keep_count=keep_mode,
            dynamic_margin_ratio=0.03
        )
        for g in self.groups:
            ranker.rank_group(g, keep_count=keep_mode, dynamic_keep=dynamic_keep)

        # 刷新视图与左侧列表
        if self.active_group:
            self.face_strip.load_group(self.active_group)
            self.comp_view.load_group(self.active_group)
        self._refresh_group_list()

    @Slot(str)
    def _on_analysis_error(self, err_msg: str):
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "错误", err_msg)
        self.status_bar.showMessage(f"处理失败: {err_msg}")

    def _on_group_selected(self, row: int):
        if 0 <= row < len(self.groups):
            self.active_group = self.groups[row]
            self.face_strip.load_group(self.active_group)
            self.comp_view.load_group(self.active_group)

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

        # 记录 AI 原先推荐的第一名
        original_ai_pick = self.active_group.best_item

        # 状态翻转
        target_item.is_selected = not target_item.is_selected
        target_item.is_manually_modified = True

        # 如果用户把某张原本未选中的手动勾选为精选，触发自适应偏好学习
        if target_item.is_selected and original_ai_pick and (target_item.stem != original_ai_pick.stem):
            ok, explanation = self.learner.learn_from_correction(original_ai_pick, target_item)
            self.status_bar.showMessage(f"💡 {explanation}")

        # 刷新视图
        self.face_strip.load_group(self.active_group)
        self.comp_view.load_group(self.active_group)

        # 刷新左侧列表标签
        curr_row = self.group_list.currentRow()
        if 0 <= curr_row < self.group_list.count():
            sel_cnt = len(self.active_group.selected_items)
            self.group_list.item(curr_row).setText(
                f"组 {curr_row + 1:02d} ({self.active_group.count}张)  ★ 已选 {sel_cnt}"
            )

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
                    f"如需还原，可直接点击工具栏上的【撤回分流】按钮。"
                )
                self.status_bar.showMessage(f"归档成功！{jpg_cnt} 张 JPG 与 {raw_cnt} 份 RAW 已移入 _精选。")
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
            self.status_bar.showMessage("已撤销上一次分流，所有原片已原路还原。")
        except Exception as e:
            QMessageBox.critical(self, "撤回失败", f"还原出现异常: {e}")

    def _on_open_preferences(self):
        dialog = PreferenceDialog(self.learner, self)
        dialog.exec()

    def keyPressEvent(self, event):
        """键盘快捷键支持"""
        # 数字键 1 ~ 9
        if Qt.Key_1 <= event.key() <= Qt.Key_9:
            num = event.key() - Qt.Key_0
            self.comp_view.trigger_shortcut(num)
        # 方向键左/右切换连拍组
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
