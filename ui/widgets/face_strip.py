"""
100% 人脸/眼神对齐特写条控件 (Face Close-Up Strip Widget)
并排展示当前连拍组所有人脸核心裁切特写，展示锐度、睁眼与微表情标签
"""

from pathlib import Path
from typing import List, Optional
import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QVBoxLayout, QFrame, QScrollArea
)

from core.data_models import ImageItem, BurstGroup
from utils.image_io import ImageIO


class FaceCardWidget(QFrame):
    """单个面部特写卡片"""
    clicked = Signal(str)  # 发射 item stem

    def __init__(self, item: ImageItem, parent=None):
        super().__init__(parent)
        self.item = item
        self.setCursor(Qt.PointingHandCursor)
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("face_card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # 1. 人脸图像裁剪渲染
        self.img_label = QLabel()
        self.img_label.setFixedSize(140, 140)
        self.img_label.setAlignment(Qt.AlignCenter)
        self.img_label.setStyleSheet("background-color: #121316; border-radius: 4px;")
        self._load_face_crop()
        layout.addWidget(self.img_label)

        # 2. 状态与指标标签
        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignCenter)
        self._update_badges()
        layout.addWidget(self.status_label)

        self._update_border()

    def _load_face_crop(self):
        """裁剪人脸核心区并转换为 QPixmap，实现 200% 眼神与微表情高倍聚焦放大"""
        face = self.item.primary_face
        img = ImageIO.read_cv2(self.item.jpg_path)
        if img is None:
            self.img_label.setText("无法载入")
            return

        # 同步应用人脸自适应识别出的直立旋转角度
        if self.item.rotation_angle == 90:
            img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        elif self.item.rotation_angle == 270:
            img = cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
        elif self.item.rotation_angle == 180:
            img = cv2.rotate(img, cv2.ROTATE_180)

        h, w = img.shape[:2]

        # 优先使用瞳孔中点进行高精眼神特写裁切
        if face and hasattr(face, "landmarks") and len(face.landmarks) >= 5:
            lm = np.array(face.landmarks)
            r_eye, l_eye = lm[0], lm[1]
            interocular = float(np.linalg.norm(l_eye - r_eye))
            # 以两眼中心稍偏下（鼻子和嘴角方向）作为画中画锚点
            cx = int((r_eye[0] + l_eye[0]) * 0.5)
            cy = int((r_eye[1] + l_eye[1]) * 0.5 + interocular * 0.25)
            side = int(max(interocular * 2.8, 80))
            crop_x1 = max(0, cx - side // 2)
            crop_y1 = max(0, cy - side // 2)
            crop_x2 = min(w, cx + side // 2)
            crop_y2 = min(h, cy + side // 2)
            crop = img[crop_y1:crop_y2, crop_x1:crop_x2]
        elif face and face.bbox and len(face.bbox) == 4:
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
            # 无人脸时居中裁切
            side = min(h, w)
            crop = img[(h - side) // 2 : (h + side) // 2, (w - side) // 2 : (w + side) // 2]

        crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        ch, cw = crop_rgb.shape[:2]
        bytes_per_line = 3 * cw
        qimg = QImage(crop_rgb.data, cw, ch, bytes_per_line, QImage.Format_RGB888)
        pix = QPixmap.fromImage(qimg).scaled(
            160, 160, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
        )
        self.img_label.setFixedSize(160, 160)
        self.img_label.setPixmap(pix)

    def _update_badges(self):
        if self.item.is_vetoed:
            self.status_label.setText(f"<font color='#f87171'><b>❌ {self.item.veto_reason}</b></font>")
        else:
            face = self.item.primary_face
            sharp_val = int(face.sharpness) if face else 0
            open_pct = int(face.eye_openness * 100) if face else 0
            score = self.item.final_score
            self.status_label.setText(
                f"<font color='#94a3b8'>锐度 {sharp_val}</font> | "
                f"<font color='#60a5fa'>睁眼 {open_pct}%</font><br/>"
                f"<font color='#34d399'><b>总分 {score:.1f}</b></font>"
            )

    def _update_border(self):
        if self.item.is_selected:
            self.setStyleSheet(
                "#face_card { background-color: #1e3a2f; border: 2px solid #10b981; border-radius: 8px; }"
            )
        elif self.item.is_vetoed:
            self.setStyleSheet(
                "#face_card { background-color: #291e20; border: 1px solid #7f1d1d; border-radius: 8px; }"
            )
        else:
            self.setStyleSheet(
                "#face_card { background-color: #202227; border: 1px solid #333640; border-radius: 8px; }"
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.item.stem)


class FaceStripWidget(QWidget):
    """整组人脸对齐特写横向滑条"""
    selection_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 标题栏
        header = QLabel("<b>人脸核心 100% 焦点与神态对齐预览</b>")
        header.setStyleSheet("color: #94a3b8; padding: 4px 8px; font-size: 11px;")
        main_layout.addWidget(header)

        # 滚动区域
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(250)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.container = QWidget()
        self.h_layout = QHBoxLayout(self.container)
        self.h_layout.setContentsMargins(4, 4, 4, 4)
        self.h_layout.setSpacing(10)
        self.h_layout.setAlignment(Qt.AlignLeft)

        self.scroll.setWidget(self.container)
        main_layout.addWidget(self.scroll)

    def load_group(self, group: Optional[BurstGroup]):
        """加载连拍组中的所有人脸特写"""
        # 清空现有子控件
        while self.h_layout.count():
            item = self.h_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if not group or not group.items:
            return

        for it in group.items:
            card = FaceCardWidget(it)
            card.clicked.connect(self._on_card_clicked)
            self.h_layout.addWidget(card)

    def _on_card_clicked(self, stem: str):
        self.selection_changed.emit(stem)
