"""
全屏单图审片与 100% 像素级验焦放大镜 (Full-Screen Loupe Review & 1:1 Focus Inspector)
对标 Lightroom Classic / Capture One / Narrative Select 商业级审片体验：
1. 支持单图沉浸式全屏审片 (F 键)，搭配 P(精选)/X(排除)/→(跳过) 与自动推进心流模式；
2. 支持 100% / 200% 原图无损像素验焦放大 (Z 键或双击)，自动居中定位至主体眼部坐标；
3. 支持鼠标左键拖拽平移、滚轮缩放、底部 EXIF 参数与 AI 三态质检摘要实时展示。
"""

from typing import List, Optional, Tuple
from PySide6.QtCore import Qt, Signal, QPointF, QRectF
from PySide6.QtGui import QPainter, QPixmap, QColor, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QPushButton, QCheckBox, QFrame
)

from core.data_models import ImageItem
from utils.image_io import ImageIO
from utils.i18n import t, translate_quality_reason


def format_exif_summary(item: ImageItem) -> str:
    """将照片 EXIF 格式化为简洁专业参数串 (如 85mm · f/1.4 · 1/500s · ISO 200)"""
    exif = getattr(item, "exif", None)
    if exif is None:
        return ""
    parts: List[str] = []
    if exif.focal_length:
        fl = int(round(exif.focal_length)) if abs(exif.focal_length - round(exif.focal_length)) < 0.05 else round(exif.focal_length, 1)
        parts.append(f"{fl}mm")
    if exif.f_number:
        parts.append(f"f/{exif.f_number:.1f}")
    if exif.exposure_time:
        exp = str(exif.exposure_time).strip()
        parts.append(exp if exp.endswith("s") else f"{exp}s")
    if exif.iso:
        parts.append(f"ISO {exif.iso}")
    return " · ".join(parts)


class ZoomableImageCanvas(QWidget):
    """支持适应视口、100%/200% 像素级放大、自动聚焦眼部坐标与拖拽平移的暗房画布"""
    zoom_changed = Signal(float, bool)  # (scale_factor, is_fit_mode)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap: Optional[QPixmap] = None
        self._is_fit: bool = True
        self._zoom: float = 1.0
        self._center: QPointF = QPointF(0.5, 0.5)  # 归一化图像焦点坐标 [0..1, 0..1]
        self._dragging: bool = False
        self._last_pos: QPointF = QPointF()
        self._focus_anchor: Tuple[float, float] = (0.5, 0.5)
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)

    @property
    def is_fit_mode(self) -> bool:
        return self._is_fit

    @property
    def zoom_factor(self) -> float:
        return self._zoom

    def set_image(self, pixmap: QPixmap, focus_anchor: Tuple[float, float] = (0.5, 0.5), start_zoom_100: bool = False):
        self._pixmap = pixmap
        self._focus_anchor = (
            max(0.0, min(1.0, float(focus_anchor[0]))),
            max(0.0, min(1.0, float(focus_anchor[1]))),
        )
        if start_zoom_100:
            self._is_fit = False
            self._zoom = 1.0
            self._center = QPointF(*self._focus_anchor)
        else:
            self._is_fit = True
            self._zoom = 1.0
            self._center = QPointF(0.5, 0.5)
        self._update_cursor()
        self.zoom_changed.emit(self._zoom, self._is_fit)
        self.update()

    def toggle_100_zoom(self):
        if self._pixmap is None or self._pixmap.isNull():
            return
        if self._is_fit:
            self._is_fit = False
            self._zoom = 1.0
            self._center = QPointF(*self._focus_anchor)
        else:
            self._is_fit = True
            self._zoom = 1.0
            self._center = QPointF(0.5, 0.5)
        self._update_cursor()
        self.zoom_changed.emit(self._zoom, self._is_fit)
        self.update()

    def set_zoom(self, zoom: float, fit: bool = False):
        self._is_fit = fit
        self._zoom = max(0.25, min(4.0, float(zoom)))
        if fit:
            self._center = QPointF(0.5, 0.5)
        self._update_cursor()
        self.zoom_changed.emit(self._zoom, self._is_fit)
        self.update()

    def _update_cursor(self):
        if self._is_fit:
            self.setCursor(Qt.ArrowCursor)
        else:
            self.setCursor(Qt.ClosedHandCursor if self._dragging else Qt.OpenHandCursor)

    def _clamp_center(self):
        self._center = QPointF(
            max(0.0, min(1.0, self._center.x())),
            max(0.0, min(1.0, self._center.y())),
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0b0b0e"))
        if self._pixmap is None or self._pixmap.isNull():
            painter.setPen(QColor("#71717a"))
            painter.drawText(self.rect(), Qt.AlignCenter, t("card.load_failed"))
            return

        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        vw, vh = self.width(), self.height()
        pw, ph = self._pixmap.width(), self._pixmap.height()
        if pw <= 0 or ph <= 0 or vw <= 0 or vh <= 0:
            return

        if self._is_fit:
            scale = min(vw / pw, vh / ph)
            dw, dh = pw * scale, ph * scale
            dx = (vw - dw) * 0.5
            dy = (vh - dh) * 0.5
            painter.drawPixmap(QRectF(dx, dy, dw, dh), self._pixmap, QRectF(0, 0, pw, ph))
        else:
            dw, dh = pw * self._zoom, ph * self._zoom
            cx_px = self._center.x() * dw
            cy_px = self._center.y() * dh
            dx = vw * 0.5 - cx_px
            dy = vh * 0.5 - cy_px
            painter.drawPixmap(QRectF(dx, dy, dw, dh), self._pixmap, QRectF(0, 0, pw, ph))

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self.toggle_100_zoom()
            event.accept()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton and not self._is_fit:
            self._dragging = True
            self._last_pos = event.position()
            self._update_cursor()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._dragging and self._pixmap and not self._pixmap.isNull():
            delta = event.position() - self._last_pos
            self._last_pos = event.position()
            dw = max(1.0, self._pixmap.width() * self._zoom)
            dh = max(1.0, self._pixmap.height() * self._zoom)
            self._center = QPointF(
                self._center.x() - delta.x() / dw,
                self._center.y() - delta.y() / dh,
            )
            self._clamp_center()
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            self._update_cursor()
            event.accept()

    def wheelEvent(self, event: QWheelEvent):
        if self._pixmap is None or self._pixmap.isNull():
            return
        dy = event.angleDelta().y()
        if dy > 0:
            if self._is_fit:
                self._is_fit = False
                self._zoom = 1.0
                self._center = QPointF(*self._focus_anchor)
            else:
                self._zoom = min(4.0, self._zoom * 1.25)
        elif dy < 0:
            if not self._is_fit:
                next_z = self._zoom / 1.25
                if next_z <= 0.65:
                    self._is_fit = True
                    self._zoom = 1.0
                    self._center = QPointF(0.5, 0.5)
                else:
                    self._zoom = next_z
        self._update_cursor()
        self.zoom_changed.emit(self._zoom, self._is_fit)
        self.update()
        event.accept()


class LoupeViewerDialog(QDialog):
    """全屏单图审片与 100% 对焦检查器对话框"""
    pick_toggled = Signal(str)
    exclude_toggled = Signal(str)

    def __init__(
        self,
        items: List[ImageItem],
        start_index: int = 0,
        start_zoom_100: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.items = list(items)
        self.current_index = max(0, min(start_index, len(self.items) - 1)) if self.items else 0
        self._start_zoom_100 = start_zoom_100
        self.setWindowTitle(t("loupe.title"))
        self.resize(1320, 880)
        self.setStyleSheet("background-color: #0b0b0e; color: #e4e4e7;")
        self._init_ui()
        if self.items:
            self._load_current(start_zoom_100=start_zoom_100)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.canvas = ZoomableImageCanvas(self)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        layout.addWidget(self.canvas, 1)

        # 底部沉浸式操作与诊断栏
        dock = QFrame()
        dock.setFixedHeight(52)
        dock.setStyleSheet("""
            QFrame {
                background-color: #121216;
                border-top: 1px solid #22222a;
            }
            QPushButton {
                background-color: #1c1c23;
                border: 1px solid #2e2e38;
                border-radius: 3px;
                color: #d4d4d8;
                padding: 4px 12px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #272732;
                border-color: #52525b;
                color: #ffffff;
            }
        """)
        dock_layout = QHBoxLayout(dock)
        dock_layout.setContentsMargins(16, 0, 16, 0)
        dock_layout.setSpacing(10)

        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 600; border: none; background: transparent;")
        dock_layout.addWidget(self.lbl_info)

        self.lbl_exif = QLabel("")
        self.lbl_exif.setStyleSheet("color: #71717a; font-size: 11px; border: none; background: transparent;")
        dock_layout.addWidget(self.lbl_exif)

        self.lbl_quality = QLabel("")
        self.lbl_quality.setStyleSheet("color: #a1a1aa; font-size: 11px; border: none; background: transparent;")
        dock_layout.addWidget(self.lbl_quality)

        dock_layout.addStretch()

        self.chk_auto_advance = QCheckBox(t("loupe.auto_advance"))
        self.chk_auto_advance.setChecked(True)
        self.chk_auto_advance.setFocusPolicy(Qt.NoFocus)
        self.chk_auto_advance.setStyleSheet("color: #a1a1aa; font-size: 11px; background: transparent; border: none;")
        dock_layout.addWidget(self.chk_auto_advance)

        self.btn_zoom = QPushButton(t("loupe.zoom_100"))
        self.btn_zoom.setFocusPolicy(Qt.NoFocus)
        self.btn_zoom.clicked.connect(self.canvas.toggle_100_zoom)
        dock_layout.addWidget(self.btn_zoom)

        self.btn_exclude = QPushButton(t("loupe.btn_exclude"))
        self.btn_exclude.setFocusPolicy(Qt.NoFocus)
        self.btn_exclude.clicked.connect(self._on_exclude_clicked)
        dock_layout.addWidget(self.btn_exclude)

        self.btn_pick = QPushButton(t("loupe.btn_pick"))
        self.btn_pick.setFocusPolicy(Qt.NoFocus)
        self.btn_pick.clicked.connect(self._on_pick_clicked)
        dock_layout.addWidget(self.btn_pick)

        self.btn_close = QPushButton(t("history.close"))
        self.btn_close.setFocusPolicy(Qt.NoFocus)
        self.btn_close.clicked.connect(self.accept)
        dock_layout.addWidget(self.btn_close)

        layout.addWidget(dock)

    @property
    def current_item(self) -> Optional[ImageItem]:
        if 0 <= self.current_index < len(self.items):
            return self.items[self.current_index]
        return None

    @staticmethod
    def _compute_eye_anchor(item: ImageItem, pix_w: int, pix_h: int) -> Tuple[float, float]:
        """自动计算主体眼部归一化焦点坐标，100% 放大时直达眼睛"""
        face = item.primary_face or (item.faces[0] if item.faces else None)
        if not face or pix_w <= 0 or pix_h <= 0:
            return (0.5, 0.5)
        if face.landmarks and len(face.landmarks) >= 2:
            rx, ry = face.landmarks[0]
            lx, ly = face.landmarks[1]
            cx = (rx + lx) * 0.5 / pix_w
            cy = (ry + ly) * 0.5 / pix_h
            return (max(0.0, min(1.0, cx)), max(0.0, min(1.0, cy)))
        if face.bbox and len(face.bbox) == 4:
            x1, y1, x2, y2 = face.bbox
            cx = (x1 + x2) * 0.5 / pix_w
            cy = (y1 + (y2 - y1) * 0.38) / pix_h
            return (max(0.0, min(1.0, cx)), max(0.0, min(1.0, cy)))
        return (0.5, 0.5)

    def _load_current(self, start_zoom_100: bool = False):
        item = self.current_item
        if item is None:
            return
        pix = ImageIO.read_qpixmap(item.jpg_path, rotation_angle=item.rotation_angle, max_size=None)
        anchor = self._compute_eye_anchor(item, pix.width(), pix.height()) if not pix.isNull() else (0.5, 0.5)
        self.canvas.set_image(pix, focus_anchor=anchor, start_zoom_100=start_zoom_100)
        self.refresh_hud()

    def refresh_hud(self):
        item = self.current_item
        if item is None:
            return
        self.lbl_info.setText(f"{self.current_index + 1} / {len(self.items)}  •  {item.stem}")
        exif_str = format_exif_summary(item)
        self.lbl_exif.setText(exif_str)

        state_label = {
            "pass": t("loupe.state_pass"),
            "review": t("card.review"),
            "failed": t("card.defect"),
        }.get(item.quality_state, "")
        reasons_t = [translate_quality_reason(r) for r in item.quality_reasons[:2]] if item.quality_reasons else []
        sep = "；" if t("card.ref_prefix") == "参考" else "; "
        reasons = sep.join(reasons_t)
        self.lbl_quality.setText(f"{state_label}  {reasons}".strip())

        if item.is_selected:
            self.btn_pick.setText(f"★ {t('card.btn_unpick')} (P)")
            self.btn_pick.setStyleSheet(
                "QPushButton { background-color: #26384a; border: 1px solid #5c7896; color: #d7e6f5; font-weight: 600; padding: 4px 12px; border-radius: 3px; font-size: 11px; }"
            )
        else:
            self.btn_pick.setText(f"{t('card.btn_pick')} (P)")
            self.btn_pick.setStyleSheet("")

        if getattr(item, "user_excluded", False):
            self.btn_exclude.setText(f"{t('card.undo_exclude')} (X)")
        else:
            self.btn_exclude.setText(f"{t('card.exclude')} (X)")

    def _on_zoom_changed(self, zoom: float, is_fit: bool):
        if is_fit:
            self.btn_zoom.setText(t("loupe.zoom_100"))
        else:
            self.btn_zoom.setText(f"{int(round(zoom * 100))}% (Z)")

    def next_photo(self) -> bool:
        if self.current_index < len(self.items) - 1:
            self.current_index += 1
            self._load_current(start_zoom_100=False)
            return True
        return False

    def prev_photo(self) -> bool:
        if self.current_index > 0:
            self.current_index -= 1
            self._load_current(start_zoom_100=False)
            return True
        return False

    def _on_pick_clicked(self):
        item = self.current_item
        if item is None:
            return
        self.pick_toggled.emit(item.stem)
        self.refresh_hud()
        if self.chk_auto_advance.isChecked():
            self.next_photo()

    def _on_exclude_clicked(self):
        item = self.current_item
        if item is None:
            return
        self.exclude_toggled.emit(item.stem)
        self.refresh_hud()
        if self.chk_auto_advance.isChecked():
            self.next_photo()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key_Escape:
            if not self.canvas.is_fit_mode:
                self.canvas.set_zoom(1.0, fit=True)
            else:
                self.accept()
            return
        elif key == Qt.Key_Right:
            self.next_photo()
            return
        elif key == Qt.Key_Left:
            self.prev_photo()
            return
        elif key == Qt.Key_Z:
            self.canvas.toggle_100_zoom()
            return
        elif key in (Qt.Key_P, Qt.Key_Space):
            self._on_pick_clicked()
            return
        elif key == Qt.Key_X:
            self._on_exclude_clicked()
            return
        elif key == Qt.Key_F:
            self.accept()
            return
        super().keyPressEvent(event)
