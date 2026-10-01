"""
「眸选」 (Glint) 主窗口框架 (Main Window)
集成工具栏、连拍组侧边导航、人脸特写带、并排全景视图与后台异步流水线
"""

from pathlib import Path
from typing import List, Optional
from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QPushButton, QLabel, QComboBox,
    QProgressBar, QFileDialog, QMessageBox, QStatusBar, QToolBar,
    QDialog, QSlider, QFormLayout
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
from ui.styles import DARK_THEME_QSS


class AnalysisWorker(QThread):
    """后台异步选片分析线程"""
    progress = Signal(int, int, str)  # 当前进度, 总量, 状态描述
    finished_analysis = Signal(list, list)  # items, groups
    error = Signal(str)

    def __init__(self, folder: str, keep_mode: int, dynamic_keep: bool, weights=None):
        super().__init__()
        self.folder = folder
        self.keep_mode = keep_mode
        self.dynamic_keep = dynamic_keep
        self.weights = weights

    def run(self):
        try:
            self.progress.emit(0, 100, "正在扫描照片及匹配同名 RAW 文件...")
            items = FileScanner.scan_directory(self.folder)
            if not items:
                self.error.emit("所选目录未找到任何 JPG 图片！")
                return

            total = len(items)
            self.progress.emit(10, total, f"找到 {total} 张照片，正在解析拍摄时间与连拍分组...")

            # 1. 解析 EXIF
            for it in items:
                it.exif = ExifParser.parse(it.jpg_path)

            # 2. 连拍聚类
            cluster = BurstCluster()
            groups = cluster.cluster(items)

            # 3. 人脸与画质分析
            self.progress.emit(25, total, "正在进行 AI 人脸检测、闭眼与焦点质检...")
            analyzer = FaceAnalyzer()
            for idx, it in enumerate(items, start=1):
                analyzer.analyze_image(it)
                pct = int(25 + (idx / total) * 60)
                self.progress.emit(pct, total, f"AI 质检中 ({idx}/{total}): {it.stem}")

            # 4. 选优排序
            self.progress.emit(90, total, "正在进行双层漏斗打分与选优决策...")
            ranker = PhotoRanker(
                weights=self.weights,
                default_keep_count=self.keep_mode,
                dynamic_margin_ratio=0.03
            )
            for g in groups:
                ranker.rank_group(g, keep_count=self.keep_mode, dynamic_keep=self.dynamic_keep)

            self.progress.emit(100, total, "分析完成！")
            self.finished_analysis.emit(items, groups)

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

        # 核心数据与业务模块
        self.current_folder: Optional[Path] = None
        self.items: List[ImageItem] = []
        self.groups: List[BurstGroup] = []
        self.active_group: Optional[BurstGroup] = None
        self.learner = PreferenceLearner()
        self.last_dispatched_dir: Optional[Path] = None

        self._init_ui()
        self.setStyleSheet(DARK_THEME_QSS)

    def _init_ui(self):
        # 1. 顶部工具栏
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

        self.toolbar.addSeparator()

        # 保留策略
        self.toolbar.addWidget(QLabel("每组保留:"))
        self.cb_keep = QComboBox()
        self.cb_keep.addItems(["1 张 (最佳Top 1)", "2 张 (优选Top 2)", "动态分差 (分差<3%同时保留)"])
        self.toolbar.addWidget(self.cb_keep)

        # 开始分析按钮
        self.btn_analyze = QPushButton("⚡ 开始智能分析")
        self.btn_analyze.clicked.connect(self._on_start_analysis)
        self.toolbar.addWidget(self.btn_analyze)

        self.toolbar.addSeparator()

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

        # 2. 中间主体 (Splitter: 左侧连拍组列表，右侧方案B对比面板)
        splitter = QSplitter(Qt.Horizontal)

        # 左侧列表
        self.group_list = QListWidget()
        self.group_list.setFixedWidth(260)
        self.group_list.currentRowChanged.connect(self._on_group_selected)
        splitter.addWidget(self.group_list)

        # 右侧核心区域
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

        splitter.addWidget(right_panel)
        self.setCentralWidget(splitter)

        # 3. 底部状态栏
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(200)
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

        self.status_bar.showMessage("就绪。请选择待筛选的相机照片文件夹。")

    def _on_browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择相机照片文件夹")
        if folder:
            self.current_folder = Path(folder)
            self.lbl_path.setText(str(self.current_folder))
            self.status_bar.showMessage(f"已载入目录: {self.current_folder}。点击【开始智能分析】进行初筛。")

    def _on_start_analysis(self):
        if not self.current_folder or not self.current_folder.exists():
            QMessageBox.warning(self, "警告", "请先选择有效的照片文件夹！")
            return

        idx = self.cb_keep.currentIndex()
        keep_mode = 1 if idx == 0 else (2 if idx == 1 else 1)
        dynamic_keep = (idx == 2)

        self.btn_analyze.setEnabled(False)
        self.btn_dispatch.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        # 启动后台工作线程
        self.worker = AnalysisWorker(
            folder=str(self.current_folder),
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
        self.btn_analyze.setEnabled(True)
        self.btn_dispatch.setEnabled(True)
        self.progress_bar.setVisible(False)

        # 刷新侧边组列表
        self.group_list.clear()
        total_selected = sum(1 for it in items if it.is_selected)
        total_raw = sum(1 for it in items if it.is_selected and it.raw_path)

        for idx, g in enumerate(groups, start=1):
            sel_cnt = len(g.selected_items)
            item_text = f"组 {idx:02d} ({g.count}张)  ★ 已选 {sel_cnt}"
            lw_item = QListWidgetItem(item_text)
            self.group_list.addItem(lw_item)

        if groups:
            self.group_list.setCurrentRow(0)

        self.status_bar.showMessage(
            f"✅ 分析完毕！共 {len(items)} 张 | 识别出 {len(groups)} 组连拍 | 推荐精选 {total_selected} 张 (含 {total_raw} 组配对RAW)"
        )

    @Slot(str)
    def _on_analysis_error(self, err_msg: str):
        self.btn_analyze.setEnabled(True)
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
