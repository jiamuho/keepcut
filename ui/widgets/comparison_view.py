"""
当前连拍组核审视图 (Burst Culling Survey View) - Obsidian Studio Pro 重构版
对标 Aftershoot / Narrative Select 商业级摄影工作台核心标准：
1. 宽度扩充至 380px，横排优化为 3~4 张对比，主图与人脸特写面积提升 2.2 倍，细节毕现；
2. 中段集成【商业级多维美学评分仪表盘】，五维进度条与语义状态彻底填充死寂黑色虚空；
3. 持久化固定高度底部核审底栏 (Zero-CLS)，彻底杜绝不同组切换时的视口跳跃；
4. 全面适配 Obsidian Studio Pro 低饱和暗调，护眼、内敛、沉稳。
"""

from pathlib import Path
from typing import Optional, List
import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame,
    QScrollArea, QProgressBar, QGridLayout
)

from core.data_models import ImageItem, BurstGroup
from core.ranker import PhotoRanker
from utils.image_io import ImageIO


class MetricMicroBar(QWidget):
    """多维评分微型指示条 (标签 + 细条进度 + 数值/状态)"""
    def __init__(self, icon_label: str, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.lbl_title = QLabel(icon_label)
        self.lbl_title.setFixedWidth(52)
        self.lbl_title.setStyleSheet("color: #8492a6; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.lbl_title)

        self.pbar = QProgressBar()
        self.pbar.setFixedHeight(5)
        self.pbar.setTextVisible(False)
        self.pbar.setRange(0, 100)
        self.pbar.setStyleSheet("""
            QProgressBar {
                background-color: #1e232d;
                border: none;
                border-radius: 2px;
            }
            QProgressBar::chunk {
                background-color: #059669;
                border-radius: 2px;
            }
        """)
        layout.addWidget(self.pbar, 1)

        self.lbl_val = QLabel("0")
        self.lbl_val.setFixedWidth(78)
        self.lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_val.setStyleSheet("color: #cbd5e1; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.lbl_val)

    def set_data(self, value: float, text: str, color_chunk: str = "#059669"):
        self.pbar.setValue(int(max(0, min(100, value))))
        self.pbar.setStyleSheet(f"""
            QProgressBar {{
                background-color: #1e232d;
                border: none;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background-color: {color_chunk};
                border-radius: 2px;
            }}
        """)
        self.lbl_val.setText(text)


class StudioScoreWidget(QFrame):
    """商业级多维美学评分仪表盘 (内嵌卡片中段，终结黑色虚空)"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(114)
        self.setStyleSheet("""
            QFrame {
                background-color: #11141a;
                border: 1px solid #1c202a;
                border-radius: 6px;
            }
        """)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)

        self.bar_eye = MetricMicroBar("👁️ 眼神")
        self.bar_sharp = MetricMicroBar("🎯 锐度")
        self.bar_smile = MetricMicroBar("✨ 神态")
        self.bar_pose = MetricMicroBar("📐 姿态")

        layout.addWidget(self.bar_eye)
        layout.addWidget(self.bar_sharp)
        layout.addWidget(self.bar_smile)
        layout.addWidget(self.bar_pose)


class PhotoCardWidget(QFrame):
    """单张照片商业级核审卡片 (380px 宽幅，上下垂直对齐 + 中段美学评分仪表盘)"""
    toggled = Signal(str)  # 传递 stem

    def __init__(self, item: ImageItem, index: int, parent=None):
        super().__init__(parent)
        self.item = item
        self.index = index
        self._raw_full_pixmap: Optional[QPixmap] = None
        self.setFixedWidth(380)
        self.setCursor(Qt.PointingHandCursor)
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("photo_card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # 1. 顶部操作栏: 固定高度 28px
        top_bar_widget = QWidget()
        top_bar_widget.setFixedHeight(28)
        top_bar = QHBoxLayout(top_bar_widget)
        top_bar.setContentsMargins(2, 0, 2, 0)
        top_bar.setSpacing(6)

        key_label = QLabel(f"<font color='#38bdf8'><b>[{self.index}]</b></font>")
        key_label.setStyleSheet("font-size: 13px; font-weight: bold;")
        top_bar.addWidget(key_label)

        score_col = "#34d399" if self.item.final_score >= 60 else "#f87171"
        self.lbl_score_pill = QLabel(f"综合分 <font color='{score_col}'><b>{self.item.final_score:.1f}</b></font>")
        self.lbl_score_pill.setStyleSheet("""
            background-color: #14171e;
            border: 1px solid #232834;
            border-radius: 4px;
            padding: 2px 6px;
            font-size: 11px;
            color: #94a3b8;
        """)
        top_bar.addWidget(self.lbl_score_pill)

        top_bar.addStretch()

        self.badge_label = QLabel()
        self.badge_label.setStyleSheet("font-size: 11px;")
        top_bar.addWidget(self.badge_label)
        layout.addWidget(top_bar_widget)

        # 2. 核心 200% 人脸/眼神特写区 (Loupe Zoom，固定高度 180px)
        face_box = QFrame()
        face_box.setFixedHeight(180)
        face_box.setStyleSheet("background-color: #0d0f13; border-radius: 6px; border: 1px solid #1c202a;")
        face_layout = QVBoxLayout(face_box)
        face_layout.setContentsMargins(4, 4, 4, 4)
        face_layout.setSpacing(2)

        self.face_img_label = QLabel()
        self.face_img_label.setAlignment(Qt.AlignCenter)
        self.face_img_label.setStyleSheet("background: transparent; color: #64748b; font-size: 11px;")
        face_layout.addWidget(self.face_img_label, 1)

        # 隐藏但保留 face_metric_label 用于兼容原有测试与文本读取
        self.face_metric_label = QLabel()
        self.face_metric_label.setVisible(False)
        face_layout.addWidget(self.face_metric_label)

        layout.addWidget(face_box)

        # 3. 商业级多维美学评分仪表盘 (填充中段死寂空间)
        self.score_hud = StudioScoreWidget(self)
        layout.addWidget(self.score_hud)

        # 4. 核心全景大图显示区：弹性填满剩余高度 (stretch=1)
        self.img_label = QLabel()
        self.img_label.setAlignment(Qt.AlignCenter)
        self.img_label.setMinimumHeight(280)
        self.img_label.setStyleSheet("background-color: #0d0f13; border-radius: 6px; border: 1px solid #1c202a;")
        layout.addWidget(self.img_label, 1)

        # 5. 底部信息与切换按钮: 固定高度 30px
        bottom_bar_widget = QWidget()
        bottom_bar_widget.setFixedHeight(30)
        bottom_bar = QHBoxLayout(bottom_bar_widget)
        bottom_bar.setContentsMargins(2, 0, 2, 0)
        bottom_bar.setSpacing(6)

        raw_tag = f" <font color='#a78bfa'>({self.item.raw_path.suffix.upper()[1:]})</font>" if self.item.raw_path else ""
        self.name_label = QLabel(f"<b>{self.item.stem}</b>{raw_tag}")
        self.name_label.setStyleSheet("font-size: 11px; color: #cbd5e1;")
        bottom_bar.addWidget(self.name_label)

        bottom_bar.addStretch()

        self.toggle_btn = QPushButton("设为精选")
        self.toggle_btn.setFixedHeight(24)
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._on_toggle)
        bottom_bar.addWidget(self.toggle_btn)
        layout.addWidget(bottom_bar_widget)

        # 加载图像与评分数据
        self._load_face_crop()
        self._load_full_image()
        self.update_state_view()

    def _update_metrics_view(self):
        """解析并装载多维美学评分微型仪表盘与兼容标签"""
        face = self.item.primary_face or (self.item.faces[0] if self.item.faces else None)
        if not face:
            g_sh = getattr(self.item, "global_sharpness", 75.0)
            score_col = "#34d399" if self.item.final_score >= 60 else "#f87171"
            self.face_metric_label.setText(
                f"全图锐度 {g_sh:.0f} · 美学 {self.item.aesthetic_score:.1f} · 总分 {self.item.final_score:.1f}"
            )
            # 填补 HUD 数据
            self.score_hud.bar_eye.set_data(0, "无正脸数据", "#475569")
            self.score_hud.bar_sharp.set_data(g_sh, f"{g_sh:.0f}", "#059669" if g_sh >= 50 else "#d97706")
            self.score_hud.bar_smile.set_data(self.item.aesthetic_score, f"{self.item.aesthetic_score:.1f}", "#0284c7")
            self.score_hud.bar_pose.set_data(70, "环境构图", "#64748b")
            return

        is_back = getattr(face, "is_back_view", False) or getattr(self.item, "is_back_view", False)
        if is_back:
            light_val = getattr(face, "lighting_score", 75.0)
            aes_val = self.item.aesthetic_score if self.item.aesthetic_score > 0 else 75.0
            # 兼容性文本注入
            self.face_metric_label.setText(
                f"氛围背影 · 发丝锐度 {face.sharpness:.0f} · 光影 {light_val:.0f} · 美感 {aes_val:.1f} · 总分 {self.item.final_score:.1f}"
            )
            # HUD 矩阵装载
            self.score_hud.bar_eye.set_data(100, "氛围构图", "#0284c7")
            self.score_hud.bar_sharp.lbl_title.setText("🎯 发丝")
            self.score_hud.bar_sharp.set_data(
                face.sharpness * 1.2, f"{face.sharpness:.0f}",
                "#059669" if face.sharpness >= 20 else "#9f1239"
            )
            self.score_hud.bar_smile.lbl_title.setText("💡 光影")
            self.score_hud.bar_smile.set_data(light_val, f"{light_val:.0f}", "#0284c7")
            self.score_hud.bar_pose.lbl_title.setText("🎨 意境")
            self.score_hud.bar_pose.set_data(aes_val, f"{aes_val:.1f}", "#d97706")
        else:
            pose_score = PhotoRanker.compute_portrait_pose_score(face.yaw, face.pitch, face.roll)
            light_val = getattr(face, "lighting_score", 75.0)

            # 兼容性文本注入
            eye_desc = "笑眼" if face.is_smiling_eye else ("睁眼" if face.eye_openness >= 0.35 else "闭眼")
            self.face_metric_label.setText(
                f"锐度 {face.sharpness:.0f} · {eye_desc} {face.eye_openness * 100:.0f}% · 表情 {face.smile_score * 100:.0f}% · "
                f"姿态 {pose_score:.0f}({face.yaw:+.0f}°) · 光影 {light_val:.0f} · 总分 {self.item.final_score:.1f}"
            )

            # HUD 矩阵装载
            # 1. 眼神
            if face.is_smiling_eye:
                self.score_hud.bar_eye.set_data(95, "自然笑眼", "#059669")
            elif face.eye_openness >= 0.35:
                pct = face.eye_openness * 100
                self.score_hud.bar_eye.set_data(pct, f"睁眼 {pct:.0f}%", "#0284c7" if pct >= 60 else "#38bdf8")
            else:
                pct = face.eye_openness * 100
                self.score_hud.bar_eye.set_data(pct, f"闭眼 {pct:.0f}%", "#9f1239")

            # 2. 锐度
            sh_pct = min(100.0, face.sharpness * 1.5)
            self.score_hud.bar_sharp.set_data(
                sh_pct, f"{face.sharpness:.0f}",
                "#059669" if face.sharpness >= 25 else "#9f1239"
            )

            # 3. 表情
            sm_pct = face.smile_score * 100
            self.score_hud.bar_smile.set_data(
                sm_pct, f"{sm_pct:.0f}%",
                "#059669" if sm_pct >= 25 else "#8492a6"
            )

            # 4. 姿态
            yaw_str = f"{face.yaw:+.0f}°"
            self.score_hud.bar_pose.set_data(
                pose_score, f"{yaw_str} ({pose_score:.0f})",
                "#0284c7" if pose_score >= 80 else "#8492a6"
            )

    def _load_face_crop(self):
        """裁切 200% 眼神特写或氛围背影焦点"""
        self._update_metrics_view()

        face = self.item.primary_face
        if not face:
            self.face_img_label.setText("未检出主体正脸" if not self.item.is_back_view else "👤 氛围背影")
            return

        cached_face = ImageIO.get_face_pixmap(self.item.stem)
        if cached_face:
            self.face_img_label.setPixmap(cached_face)
            return

        img = ImageIO.read_cv2(self.item.jpg_path)
        if img is None:
            self.face_img_label.setText("无法载入")
            return

        # 同步应用四向人脸自适应直立旋转
        if self.item.rotation_angle == 90:
            img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        elif self.item.rotation_angle == 270:
            img = cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
        elif self.item.rotation_angle == 180:
            img = cv2.rotate(img, cv2.ROTATE_180)

        h, w = img.shape[:2]
        is_back = getattr(face, "is_back_view", False) or getattr(self.item, "is_back_view", False)

        if is_back and face.bbox and len(face.bbox) == 4:
            x1, y1, x2, y2 = face.bbox
            bw, bh = x2 - x1, y2 - y1
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            side = int(max(bw, bh) * 1.3)
            crop_x1 = max(0, cx - side // 2)
            crop_y1 = max(0, cy - side // 2)
            crop_x2 = min(w, cx + side // 2)
            crop_y2 = min(h, cy + side // 2)
            crop = img[crop_y1:crop_y2, crop_x1:crop_x2]
        elif hasattr(face, "landmarks") and len(face.landmarks) >= 5 and not is_back:
            lm = np.array(face.landmarks)
            r_eye, l_eye = lm[0], lm[1]
            interocular = float(np.linalg.norm(l_eye - r_eye))

            x1, y1, x2, y2 = face.bbox if (face.bbox and len(face.bbox) == 4) else (0, 0, 0, 0)
            bw, bh = x2 - x1, y2 - y1
            is_profile = bw > 0 and (interocular < bw * 0.28 or abs(getattr(face, "yaw", 0.0)) > 35.0)

            if is_profile and bw > 0:
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                side = int(max(bw, bh) * 1.25)
            else:
                cx = int((r_eye[0] + l_eye[0]) * 0.5)
                cy = int((r_eye[1] + l_eye[1]) * 0.5 + interocular * 0.25)
                side = int(max(interocular * 2.8, 80))

            crop_x1 = max(0, cx - side // 2)
            crop_y1 = max(0, cy - side // 2)
            crop_x2 = min(w, cx + side // 2)
            crop_y2 = min(h, cy + side // 2)
            crop = img[crop_y1:crop_y2, crop_x1:crop_x2]
        elif face.bbox and len(face.bbox) == 4:
            x1, y1, x2, y2 = face.bbox
            bw, bh = x2 - x1, y2 - y1
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            side = int(max(bw, bh) * 1.1)
            crop_x1 = max(0, cx - side // 2)
            crop_y1 = max(0, cy - side // 2)
            crop_x2 = min(w, cx + side // 2)
            crop_y2 = min(h, cy + side // 2)
            crop = img[crop_y1:crop_y2, crop_x1:crop_x2]
        else:
            crop = None

        if crop is not None and crop.size > 0:
            crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            ch, cw = crop_rgb.shape[:2]
            qimg = QImage(crop_rgb.data, cw, ch, 3 * cw, QImage.Format_RGB888)
            pix = QPixmap.fromImage(qimg)
            # 升级特写分辨率尺寸至 360 x 170
            scaled = pix.scaled(360, 170, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            ImageIO.set_face_pixmap(self.item.stem, scaled)
            self.face_img_label.setPixmap(scaled)
        else:
            self.face_img_label.setText("未检出主体正脸" if not is_back else "氛围背影")

    def _load_full_image(self):
        cached_full = ImageIO.get_full_pixmap(self.item.stem)
        if cached_full:
            self._raw_full_pixmap = cached_full
            self._refresh_scaled_full_image()
            return

        pix = ImageIO.read_qpixmap(
            self.item.jpg_path,
            rotation_angle=self.item.rotation_angle,
            max_size=(900, 1200)
        )
        if not pix.isNull():
            ImageIO.set_full_pixmap(self.item.stem, pix)
            self._raw_full_pixmap = pix
            self._refresh_scaled_full_image()
        else:
            self.img_label.setText("载入失败")

    def _refresh_scaled_full_image(self):
        """根据当前 img_label 的实际视口宽高动态平滑缩放原图"""
        if self._raw_full_pixmap and not self._raw_full_pixmap.isNull():
            target_w = max(180, self.img_label.width() - 8)
            target_h = max(240, self.img_label.height() - 8)
            scaled = self._raw_full_pixmap.scaled(
                target_w, target_h,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            self.img_label.setPixmap(scaled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_scaled_full_image()

    def update_state_view(self):
        """刷新精选边框与按钮文本 (低饱和暗色调微质感)"""
        if self.item.is_selected:
            self.badge_label.setText("<font color='#34d399'><b>★ 已精选</b></font>")
            self.toggle_btn.setText("取消精选")
            self.toggle_btn.setStyleSheet("""
                QPushButton {
                    background-color: #123023;
                    color: #6ee7b7;
                    border: 1px solid #059669;
                    border-radius: 4px;
                    padding: 2px 10px;
                    font-size: 11px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #163d2c;
                    border-color: #10b981;
                }
            """)
            self.setStyleSheet("""
                #photo_card {
                    background-color: #0e1e18;
                    border: 1.5px solid #059669;
                    border-radius: 10px;
                }
            """)
        elif self.item.is_vetoed:
            self.badge_label.setText(f"<font color='#fda4af'><b>❌ {self.item.veto_reason}</b></font>")
            self.toggle_btn.setText("改选保留")
            self.toggle_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2b161a;
                    color: #fca5a5;
                    border: 1px solid #9f1239;
                    border-radius: 4px;
                    padding: 2px 10px;
                    font-size: 11px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #381c22;
                    border-color: #e11d48;
                }
            """)
            self.setStyleSheet("""
                #photo_card {
                    background-color: #1c1215;
                    border: 1.5px solid #9f1239;
                    border-radius: 10px;
                }
            """)
        else:
            self.badge_label.setText("<font color='#64748b'>备选待定</font>")
            self.toggle_btn.setText("设为精选")
            self.toggle_btn.setStyleSheet("""
                QPushButton {
                    background-color: #1e222a;
                    color: #cbd5e1;
                    border: 1px solid #2d3340;
                    border-radius: 4px;
                    padding: 2px 10px;
                    font-size: 11px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #282e3b;
                    color: #ffffff;
                    border-color: #059669;
                }
            """)
            self.setStyleSheet("""
                #photo_card {
                    background-color: #14171d;
                    border: 1px solid #1f242e;
                    border-radius: 10px;
                }
            """)

    def _on_toggle(self):
        self.toggled.emit(self.item.stem)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggled.emit(self.item.stem)


class GroupComparisonWidget(QWidget):
    """当前组全景平铺对比区域 (支持连拍组直接平铺与固定底栏流式分页，零布局位移)"""
    item_selection_toggled = Signal(str)
    PAGE_SIZE: int = 10  # 单页最多渲染 10 张大图，保证 60fps 丝滑流畅

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_group: Optional[BurstGroup] = None
        self.cards: List[PhotoCardWidget] = []
        self._page_index: int = 0
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. 横向滚动视口 (占据主空间，顶部始终贴合顶部边框，绝对零跳跃)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.container = QWidget()
        self.h_layout = QHBoxLayout(self.container)
        self.h_layout.setContentsMargins(16, 16, 16, 16)
        self.h_layout.setSpacing(16)
        self.h_layout.setAlignment(Qt.AlignLeft)

        self.scroll.setWidget(self.container)
        main_layout.addWidget(self.scroll, 1)

        # 2. 底部持久化核审导航栏 (Survey Dock, 高度恒定 34px，永不隐藏，彻底终结 CLS 抖动)
        self.survey_dock = QWidget()
        self.survey_dock.setFixedHeight(34)
        self.survey_dock.setStyleSheet("""
            QWidget {
                background-color: #101217;
                border-top: 1px solid #1c202a;
            }
            QPushButton {
                background-color: #1a1e27;
                border: 1px solid #282f3d;
                border-radius: 4px;
                color: #cbd5e1;
                padding: 2px 14px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #242b38;
                color: #ffffff;
                border-color: #059669;
            }
            QPushButton:disabled {
                background-color: #12141a;
                color: #3b4354;
                border-color: #181c24;
            }
        """)
        dock_layout = QHBoxLayout(self.survey_dock)
        dock_layout.setContentsMargins(16, 0, 16, 0)
        dock_layout.setSpacing(12)

        self.btn_prev_page = QPushButton("◀ 上一页")
        self.btn_prev_page.setFixedHeight(24)
        self.btn_prev_page.clicked.connect(self._on_prev_page)

        self.lbl_page_info = QLabel("共 0 张照片")
        self.lbl_page_info.setStyleSheet("color: #8492a6; font-size: 11px; font-weight: 500;")

        self.btn_next_page = QPushButton("下一页 ▶")
        self.btn_next_page.setFixedHeight(24)
        self.btn_next_page.clicked.connect(self._on_next_page)

        dock_layout.addWidget(self.btn_prev_page)
        dock_layout.addStretch()
        dock_layout.addWidget(self.lbl_page_info)
        dock_layout.addStretch()
        dock_layout.addWidget(self.btn_next_page)

        # 建立属性兼容别名，满足现有测试代码
        self.pagination_bar = self.survey_dock

        main_layout.addWidget(self.survey_dock)

    def load_group(self, group: Optional[BurstGroup]):
        self.current_group = group
        self._page_index = 0
        self._render_current_page()

    def _render_current_page(self):
        """渲染当前分页卡片，底部栏固定高度维持零跳跃"""
        self.cards.clear()

        # 清空现有子控件
        while self.h_layout.count():
            item = self.h_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if not self.current_group or not self.current_group.items:
            self.lbl_page_info.setText("当前无照片")
            self.btn_prev_page.setEnabled(False)
            self.btn_next_page.setEnabled(False)
            self.btn_prev_page.hide()
            self.btn_next_page.hide()
            return

        total_items = len(self.current_group.items)
        if total_items <= self.PAGE_SIZE:
            # 照片数量较少时，隐藏翻页按钮，仅展示说明，底栏高度依旧固定维持 34px
            self.btn_prev_page.hide()
            self.btn_next_page.hide()
            self.lbl_page_info.setText(f"当前组共 {total_items} 张照片 · 全部就绪 · 快捷键 [1~{min(9, total_items)}] 快速精选")
            items_to_render = self.current_group.items
        else:
            self.btn_prev_page.show()
            self.btn_next_page.show()
            total_pages = (total_items + self.PAGE_SIZE - 1) // self.PAGE_SIZE
            self._page_index = max(0, min(self._page_index, total_pages - 1))
            start_idx = self._page_index * self.PAGE_SIZE
            end_idx = min(total_items, start_idx + self.PAGE_SIZE)
            items_to_render = self.current_group.items[start_idx:end_idx]

            self.lbl_page_info.setText(
                f"第 {self._page_index + 1} / {total_pages} 页 · 显示第 {start_idx + 1}~{end_idx} 张 (共 {total_items} 张)"
            )
            self.btn_prev_page.setEnabled(self._page_index > 0)
            self.btn_next_page.setEnabled(self._page_index < total_pages - 1)

        for offset, it in enumerate(items_to_render):
            shortcut_num = (offset + 1) if offset < 9 else offset + 1
            card = PhotoCardWidget(it, index=shortcut_num)
            card.toggled.connect(self._on_item_toggled)
            self.h_layout.addWidget(card)
            self.cards.append(card)

        # 滚回视口最左侧
        self.scroll.horizontalScrollBar().setValue(0)

    def _on_prev_page(self):
        if self._page_index > 0:
            self._page_index -= 1
            self._render_current_page()

    def _on_next_page(self):
        if self.current_group:
            total_pages = (len(self.current_group.items) + self.PAGE_SIZE - 1) // self.PAGE_SIZE
            if self._page_index < total_pages - 1:
                self._page_index += 1
                self._render_current_page()

    def update_card_state(self, stem: str):
        """原地刷新单张卡片精选/淘汰状态，零耗时零闪烁"""
        for card in self.cards:
            if card.item.stem == stem:
                card.update_state_view()
                break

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
