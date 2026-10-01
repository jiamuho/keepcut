"""
当前连拍组核审视图 (Burst Culling Survey View)
对标 Aftershoot / Narrative Select 摄影工作台核心设计：
将每张照片的【200% 人脸/眼神特写】与【全景大图】在单列卡片中上下垂直对齐，
彻底根治视线跳跃与横向滚动不同步问题，支持键盘 [1~9] 秒级切换精选。
"""

from pathlib import Path
from typing import Optional, List
import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame, QScrollArea
)

from core.data_models import ImageItem, BurstGroup
from utils.image_io import ImageIO


class PhotoCardWidget(QFrame):
    """单张照片核审卡片 (上下垂直对齐: 顶部人脸特写 + 底部全景大图)"""
    toggled = Signal(str)  # 传递 stem

    def __init__(self, item: ImageItem, index: int, parent=None):
        super().__init__(parent)
        self.item = item
        self.index = index
        self._raw_full_pixmap: Optional[QPixmap] = None
        self.setFixedWidth(270)
        self.setCursor(Qt.PointingHandCursor)
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("photo_card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # 1. 顶部操作栏: 固定高度 26px，彻底根除顶部巨大虚空
        top_bar_widget = QWidget()
        top_bar_widget.setFixedHeight(26)
        top_bar = QHBoxLayout(top_bar_widget)
        top_bar.setContentsMargins(2, 0, 2, 0)
        top_bar.setSpacing(4)

        key_label = QLabel(f"<font color='#38bdf8'><b>[{self.index}]</b></font>")
        key_label.setStyleSheet("font-size: 13px; font-weight: bold;")
        top_bar.addWidget(key_label)

        top_bar.addStretch()

        self.badge_label = QLabel()
        self.badge_label.setStyleSheet("font-size: 11px;")
        top_bar.addWidget(self.badge_label)
        layout.addWidget(top_bar_widget)

        # 2. 核心 200% 人脸/眼神/背影焦点对齐区 (Loupe Zoom)
        face_box = QFrame()
        face_box.setFixedHeight(165)
        face_box.setStyleSheet("background-color: #121418; border-radius: 6px; border: 1px solid #232730;")
        face_layout = QVBoxLayout(face_box)
        face_layout.setContentsMargins(4, 4, 4, 4)
        face_layout.setSpacing(3)

        self.face_img_label = QLabel()
        self.face_img_label.setAlignment(Qt.AlignCenter)
        self.face_img_label.setStyleSheet("background: transparent; color: #64748b; font-size: 11px;")
        face_layout.addWidget(self.face_img_label, 1)

        self.face_metric_label = QLabel()
        self.face_metric_label.setAlignment(Qt.AlignCenter)
        self.face_metric_label.setStyleSheet("font-size: 11px; background: transparent;")
        face_layout.addWidget(self.face_metric_label)

        self._load_face_crop()
        layout.addWidget(face_box)

        # 3. 核心全景大图显示区：弹性填满剩余高度 (stretch=1)
        self.img_label = QLabel()
        self.img_label.setAlignment(Qt.AlignCenter)
        self.img_label.setMinimumHeight(240)
        self.img_label.setStyleSheet("background-color: #121418; border-radius: 6px; border: 1px solid #232730;")
        self._load_full_image()
        layout.addWidget(self.img_label, 1)

        # 4. 底部信息与切换按钮: 固定高度贴底
        bottom_bar_widget = QWidget()
        bottom_bar_widget.setFixedHeight(30)
        bottom_bar = QHBoxLayout(bottom_bar_widget)
        bottom_bar.setContentsMargins(2, 0, 2, 0)
        bottom_bar.setSpacing(4)

        raw_tag = f" <font color='#a78bfa'>(+{self.item.raw_path.suffix.upper()[1:]})</font>" if self.item.raw_path else ""
        self.name_label = QLabel(f"<b>{self.item.stem}</b>{raw_tag}")
        self.name_label.setStyleSheet("font-size: 11px; color: #cbd5e1;")
        bottom_bar.addWidget(self.name_label)

        bottom_bar.addStretch()

        self.toggle_btn = QPushButton("设为精选")
        self.toggle_btn.setFixedHeight(24)
        self.toggle_btn.clicked.connect(self._on_toggle)
        bottom_bar.addWidget(self.toggle_btn)
        layout.addWidget(bottom_bar_widget)

        self.update_state_view()

    def _load_face_crop(self):
        """裁切 200% 眼神特写或氛围背影焦点"""
        face = self.item.primary_face
        if not face:
            self.face_img_label.setText("未检出主体正脸")
            self.face_metric_label.setText(f"<font color='#64748b'>总分 {self.item.final_score:.1f}</font>")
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
            # 氛围背影：以主体发丝/头部轮廓为中心自适应扩展裁切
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
            scaled = pix.scaled(250, 135, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.face_img_label.setPixmap(scaled)
        else:
            self.face_img_label.setText("未检出主体正脸" if not is_back else "氛围背影")

        if is_back:
            sharp_col = "#34d399" if face.sharpness >= 20 else "#f87171"
            self.face_metric_label.setText(
                f"<font color='#38bdf8'>👤 氛围背影</font> · "
                f"<font color='{sharp_col}'>发丝锐度 {face.sharpness:.0f}</font> · "
                f"<font color='#f1f5f9'><b>总分 {self.item.final_score:.1f}</b></font>"
            )
        else:
            sharp_col = "#34d399" if face.sharpness >= 25 else "#f87171"
            if face.is_smiling_eye:
                eye_str = "<font color='#34d399'>😊 灵动笑眼</font>"
            elif face.eye_openness >= 0.35:
                eye_str = f"<font color='#38bdf8'>睁眼 {face.eye_openness * 100:.0f}%</font>"
            else:
                eye_str = f"<font color='#f87171'>闭眼 {face.eye_openness * 100:.0f}%</font>"

            self.face_metric_label.setText(
                f"<font color='{sharp_col}'>锐度 {face.sharpness:.0f}</font> · "
                f"{eye_str} · "
                f"<font color='#f1f5f9'><b>总分 {self.item.final_score:.1f}</b></font>"
            )

    def _load_full_image(self):
        pix = ImageIO.read_qpixmap(
            self.item.jpg_path,
            rotation_angle=self.item.rotation_angle,
            max_size=(600, 900)
        )
        if not pix.isNull():
            self._raw_full_pixmap = pix
            self._refresh_scaled_full_image()
        else:
            self.img_label.setText("载入失败")

    def _refresh_scaled_full_image(self):
        """根据当前 img_label 的实际视口宽高动态平滑缩放原图"""
        if self._raw_full_pixmap and not self._raw_full_pixmap.isNull():
            target_w = max(120, self.img_label.width() - 8)
            target_h = max(200, self.img_label.height() - 8)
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
        """刷新精选边框与按钮文本"""
        if self.item.is_selected:
            self.badge_label.setText("<font color='#34d399'><b>★ 已精选</b></font>")
            self.toggle_btn.setText("取消精选")
            self.toggle_btn.setStyleSheet("""
                QPushButton {
                    background-color: #1e3a2f;
                    color: #34d399;
                    border: 1px solid #10b981;
                    border-radius: 4px;
                    padding: 2px 8px;
                    font-size: 11px;
                }
            """)
            self.setStyleSheet("""
                #photo_card {
                    background-color: #16241f;
                    border: 2px solid #10b981;
                    border-radius: 10px;
                }
            """)
        elif self.item.is_vetoed:
            self.badge_label.setText(f"<font color='#f87171'><b>❌ {self.item.veto_reason}</b></font>")
            self.toggle_btn.setText("改选保留")
            self.toggle_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2d1e20;
                    color: #fca5a5;
                    border: 1px solid #ef4444;
                    border-radius: 4px;
                    padding: 2px 8px;
                    font-size: 11px;
                }
            """)
            self.setStyleSheet("""
                #photo_card {
                    background-color: #221c1e;
                    border: 1px solid #7f1d1d;
                    border-radius: 10px;
                }
            """)
        else:
            self.badge_label.setText("<font color='#64748b'>备选未选中</font>")
            self.toggle_btn.setText("设为精选")
            self.toggle_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2b303c;
                    color: #cbd5e1;
                    border: 1px solid #475569;
                    border-radius: 4px;
                    padding: 2px 8px;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #374151;
                    color: #ffffff;
                    border-color: #10b981;
                }
            """)
            self.setStyleSheet("""
                #photo_card {
                    background-color: #1e2128;
                    border: 1px solid #2e3340;
                    border-radius: 10px;
                }
            """)

    def _on_toggle(self):
        self.toggled.emit(self.item.stem)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggled.emit(self.item.stem)


class GroupComparisonWidget(QWidget):
    """当前组全景平铺对比区域 (单次横向滚动，全列上下对齐)"""
    item_selection_toggled = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_group: Optional[BurstGroup] = None
        self.cards: List[PhotoCardWidget] = []
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.container = QWidget()
        self.h_layout = QHBoxLayout(self.container)
        self.h_layout.setContentsMargins(12, 12, 12, 12)
        self.h_layout.setSpacing(14)
        self.h_layout.setAlignment(Qt.AlignLeft)

        self.scroll.setWidget(self.container)
        main_layout.addWidget(self.scroll)

    def load_group(self, group: Optional[BurstGroup]):
        self.current_group = group
        self.cards.clear()

        # 清空现有子控件
        while self.h_layout.count():
            item = self.h_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if not group or not group.items:
            return

        for idx, it in enumerate(group.items, start=1):
            card = PhotoCardWidget(it, index=idx)
            card.toggled.connect(self._on_item_toggled)
            self.h_layout.addWidget(card)
            self.cards.append(card)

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
