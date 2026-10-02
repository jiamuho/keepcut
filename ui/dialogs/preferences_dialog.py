"""
偏好与系统设置面板 (Preferences & System Settings Dialog)
单页极简高对比度设计：
1. 导出格式高对比度实体勾选 (JPG / RAW)；
2. 界面语言专业分段按钮 (纯正蓝底高亮激活，告别易混淆原生圆圈)；
3. 开发团队与软件信息整齐分行排布 (关于卡片)。
"""

from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QWidget, QFrame
)

from utils.i18n import i18n, t
from learner.preference_learner import PreferenceLearner

_CHECK_ICON_PATH = (Path(__file__).resolve().parent.parent.parent / "assets" / "icons" / "check.svg").as_posix()


class _LangRadioProxy:
    """兼容老测试中对 dialog.rb_zh / rb_en 的调用属性"""
    def __init__(self, owner: "PreferencesDialog", lang_code: str):
        self._owner = owner
        self._lang_code = lang_code

    def isChecked(self) -> bool:
        return self._owner.selected_language == self._lang_code

    def setChecked(self, val: bool):
        if val:
            self._owner.set_language(self._lang_code)


class PreferencesDialog(QDialog):
    """「眸选」 偏好与系统设置对话框 (单页紧凑高对比度架构)"""

    def __init__(self, learner: Optional[PreferenceLearner] = None, parent=None):
        super().__init__(parent)
        self.learner = learner
        self.selected_language: str = i18n.language
        self.rb_zh = _LangRadioProxy(self, "zh")
        self.rb_en = _LangRadioProxy(self, "en")
        self.setFixedSize(400, 430)
        self.setStyleSheet("background-color: #141418;")
        self._init_ui()

    def _init_ui(self):
        self.setWindowTitle(t("pref.title"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        # 1. 导出格式配置区块
        sec_export = QVBoxLayout()
        sec_export.setSpacing(8)

        lbl_exp_header = QLabel(t("pref.export_group_title"))
        lbl_exp_header.setStyleSheet("color: #f4f4f5; font-size: 13px; font-weight: 700;")
        sec_export.addWidget(lbl_exp_header)

        chk_row = QHBoxLayout()
        chk_row.setSpacing(16)

        chk_qss = f"""
            QCheckBox {{
                color: #e4e4e7;
                font-size: 12px;
                font-weight: 500;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 17px;
                height: 17px;
                border: 1.5px solid #3f3f46;
                border-radius: 3px;
                background-color: #18181b;
            }}
            QCheckBox::indicator:hover {{
                border-color: #3b82f6;
            }}
            QCheckBox::indicator:checked {{
                background-color: #2563eb;
                border: 1.5px solid #3b82f6;
                image: url("{_CHECK_ICON_PATH}");
            }}
        """

        self.chk_jpg = QCheckBox(t("pref.export_jpg"))
        self.chk_jpg.setChecked(i18n.export_jpg)
        self.chk_jpg.setStyleSheet(chk_qss)
        self.chk_jpg.stateChanged.connect(self._clear_warning)
        chk_row.addWidget(self.chk_jpg)

        self.chk_raw = QCheckBox(t("pref.export_raw"))
        self.chk_raw.setChecked(i18n.export_raw)
        self.chk_raw.setStyleSheet(chk_qss)
        self.chk_raw.stateChanged.connect(self._clear_warning)
        chk_row.addWidget(self.chk_raw)

        chk_row.addStretch()
        sec_export.addLayout(chk_row)

        lbl_exp_tip = QLabel(t("pref.export_tip"))
        lbl_exp_tip.setWordWrap(True)
        lbl_exp_tip.setStyleSheet("color: #71717a; font-size: 11px;")
        sec_export.addWidget(lbl_exp_tip)

        layout.addLayout(sec_export)

        # 分割微线
        line1 = QFrame()
        line1.setFrameShape(QFrame.HLine)
        line1.setStyleSheet("border: none; background-color: #202026; max-height: 1px;")
        layout.addWidget(line1)

        # 2. 界面语言分段按钮区块 (高对比度纯色填充，告别原生黑圆圈)
        sec_lang = QVBoxLayout()
        sec_lang.setSpacing(8)

        lbl_lang_header = QLabel(t("pref.lang_group_title"))
        lbl_lang_header.setStyleSheet("color: #f4f4f5; font-size: 13px; font-weight: 700;")
        sec_lang.addWidget(lbl_lang_header)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)

        self.btn_lang_zh = QPushButton(t("pref.lang_zh"))
        self.btn_lang_en = QPushButton(t("pref.lang_en"))
        self.btn_lang_zh.setCursor(Qt.PointingHandCursor)
        self.btn_lang_en.setCursor(Qt.PointingHandCursor)
        self.btn_lang_zh.clicked.connect(lambda: self.set_language("zh"))
        self.btn_lang_en.clicked.connect(lambda: self.set_language("en"))

        lang_row.addWidget(self.btn_lang_zh)
        lang_row.addWidget(self.btn_lang_en)
        lang_row.addStretch()
        sec_lang.addLayout(lang_row)

        layout.addLayout(sec_lang)

        # 分割微线
        line2 = QFrame()
        line2.setFrameShape(QFrame.HLine)
        line2.setStyleSheet("border: none; background-color: #202026; max-height: 1px;")
        layout.addWidget(line2)

        # 3. 关于软件与作者信息区块 (整齐分行排布，杜绝两排挂单)
        sec_about = QVBoxLayout()
        sec_about.setSpacing(8)

        lbl_about_header = QLabel(t("pref.about_group_title"))
        lbl_about_header.setStyleSheet("color: #f4f4f5; font-size: 13px; font-weight: 700;")
        sec_about.addWidget(lbl_about_header)

        about_card = QFrame()
        about_card.setStyleSheet("""
            QFrame {
                background-color: #17171c;
                border: 1px solid #25252d;
                border-radius: 4px;
            }
        """)
        about_layout = QVBoxLayout(about_card)
        about_layout.setContentsMargins(14, 10, 14, 10)
        about_layout.setSpacing(5)

        lbl_app_name = QLabel(t("pref.app_info"))
        lbl_app_name.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 700; border: none; background: transparent;")
        about_layout.addWidget(lbl_app_name)

        # 分行呈现，每条信息独立一排，工整清晰
        lbl_author = QLabel(f"<span style='color: #71717a;'>{t('pref.author_label')}: </span><span style='color: #e4e4e7; font-weight: 500;'>{t('pref.author_val')}</span>")
        lbl_author.setTextFormat(Qt.RichText)
        lbl_author.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        about_layout.addWidget(lbl_author)

        lbl_email = QLabel(f"<span style='color: #71717a;'>{t('pref.email_label')}: </span><span style='color: #38bdf8; font-weight: 500;'>{t('pref.email_val')}</span>")
        lbl_email.setTextFormat(Qt.RichText)
        lbl_email.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        about_layout.addWidget(lbl_email)

        lbl_wechat = QLabel(f"<span style='color: #71717a;'>{t('pref.wechat_label')}: </span><span style='color: #e4e4e7; font-weight: 500;'>{t('pref.wechat_val')}</span>")
        lbl_wechat.setTextFormat(Qt.RichText)
        lbl_wechat.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        about_layout.addWidget(lbl_wechat)

        sec_about.addWidget(about_card)
        layout.addLayout(sec_about)

        # 4. 内联非阻塞防呆警告标签
        self.lbl_warning = QLabel("")
        self.lbl_warning.setStyleSheet("color: #f87171; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.lbl_warning)

        # 5. 底部取消与保存操作按钮
        btn_box = QHBoxLayout()
        btn_box.setContentsMargins(0, 2, 0, 0)
        btn_box.addStretch()

        self.btn_cancel = QPushButton(t("pref.btn_cancel"))
        self.btn_cancel.setFixedSize(76, 30)
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #1a1a1f;
                color: #a1a1aa;
                border: 1px solid #28282e;
                border-radius: 3px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #24242c;
                color: #ffffff;
            }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(self.btn_cancel)

        self.btn_save = QPushButton(t("pref.btn_save"))
        self.btn_save.setFixedSize(92, 30)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #24272f;
                color: #ffffff;
                border: 1px solid #3b82f6;
                border-radius: 3px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2d323c;
                border-color: #60a5fa;
            }
        """)
        self.btn_save.clicked.connect(self._on_save)
        btn_box.addWidget(self.btn_save)

        layout.addLayout(btn_box)

        # 应用当前语言按钮样式
        self._update_lang_button_styles()

    def set_language(self, lang: str):
        if lang in ("zh", "en"):
            self.selected_language = lang
            self._update_lang_button_styles()

    def _update_lang_button_styles(self):
        active_qss = """
            QPushButton {
                background-color: #2563eb;
                color: #ffffff;
                border: 1.5px solid #60a5fa;
                border-radius: 4px;
                font-size: 12px;
                font-weight: 700;
                padding: 6px 16px;
            }
        """
        inactive_qss = """
            QPushButton {
                background-color: #18181b;
                color: #71717a;
                border: 1px solid #28282e;
                border-radius: 4px;
                font-size: 12px;
                font-weight: 400;
                padding: 6px 16px;
            }
            QPushButton:hover {
                background-color: #222228;
                color: #d4d4d8;
                border-color: #3f3f46;
            }
        """
        if self.selected_language == "zh":
            self.btn_lang_zh.setStyleSheet(active_qss)
            self.btn_lang_en.setStyleSheet(inactive_qss)
        else:
            self.btn_lang_zh.setStyleSheet(inactive_qss)
            self.btn_lang_en.setStyleSheet(active_qss)

    def _clear_warning(self):
        if self.chk_jpg.isChecked() or self.chk_raw.isChecked():
            self.lbl_warning.setText("")

    def _on_save(self):
        export_jpg = self.chk_jpg.isChecked()
        export_raw = self.chk_raw.isChecked()
        if not export_jpg and not export_raw:
            self.lbl_warning.setText(t("pref.err_no_format"))
            return

        # 保存导出格式控制
        i18n.update_export_settings(export_jpg, export_raw)

        # 保存界面语言设置
        i18n.language = self.selected_language

        self.accept()


# 保留别名兼容
PreferenceDialog = PreferencesDialog
