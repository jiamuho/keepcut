"""
偏好与系统设置面板 (Preferences & System Settings Dialog)
单页极简现代化设计：导出格式控制 (JPG / RAW)、界面语言分段切换以及软件开发与版本信息。
"""

from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QRadioButton, QButtonGroup, QWidget, QFrame
)

from utils.i18n import i18n, t
from learner.preference_learner import PreferenceLearner


class PreferencesDialog(QDialog):
    """「眸选」 偏好与系统设置对话框 (单页紧凑架构，极简无冗余)"""

    def __init__(self, learner: Optional[PreferenceLearner] = None, parent=None):
        super().__init__(parent)
        self.learner = learner
        self.setFixedSize(400, 390)
        self.setStyleSheet("background-color: #141418;")
        self._init_ui()

    def _init_ui(self):
        self.setWindowTitle(t("pref.title"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # 1. 导出格式配置区块
        sec_export = QVBoxLayout()
        sec_export.setSpacing(8)

        lbl_exp_header = QLabel(t("pref.export_group_title"))
        lbl_exp_header.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 700; letter-spacing: 0.5px;")
        sec_export.addWidget(lbl_exp_header)

        chk_row = QHBoxLayout()
        chk_row.setSpacing(16)

        chk_qss = """
            QCheckBox {
                color: #e4e4e7;
                font-size: 12px;
                font-weight: 500;
                spacing: 7px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border: 1.5px solid #3f3f46;
                border-radius: 3px;
                background-color: #18181b;
            }
            QCheckBox::indicator:hover {
                border-color: #3b82f6;
            }
            QCheckBox::indicator:checked {
                background-color: #2563eb;
                border: 1.5px solid #3b82f6;
                image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='3.5' stroke-linecap='round' stroke-linejoin='round'><polyline points='20 6 9 17 4 12'></polyline></svg>");
            }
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

        # 2. 界面语言分段选择区块
        sec_lang = QVBoxLayout()
        sec_lang.setSpacing(8)

        lbl_lang_header = QLabel(t("pref.lang_group_title"))
        lbl_lang_header.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 700; letter-spacing: 0.5px;")
        sec_lang.addWidget(lbl_lang_header)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(8)

        lang_qss = """
            QRadioButton {
                background-color: #18181b;
                color: #a1a1aa;
                border: 1px solid #28282e;
                border-radius: 4px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 500;
            }
            QRadioButton:hover {
                background-color: #202026;
                color: #ffffff;
                border-color: #3f3f46;
            }
            QRadioButton:checked {
                background-color: #1e293b;
                color: #ffffff;
                border: 1px solid #38bdf8;
                font-weight: 600;
            }
            QRadioButton::indicator {
                width: 0px;
                height: 0px;
            }
        """

        self.lang_group = QButtonGroup(self)
        self.rb_zh = QRadioButton(t("pref.lang_zh"))
        self.rb_en = QRadioButton(t("pref.lang_en"))
        self.rb_zh.setCursor(Qt.PointingHandCursor)
        self.rb_en.setCursor(Qt.PointingHandCursor)
        self.rb_zh.setStyleSheet(lang_qss)
        self.rb_en.setStyleSheet(lang_qss)

        self.lang_group.addButton(self.rb_zh, 0)
        self.lang_group.addButton(self.rb_en, 1)

        if i18n.language == "en":
            self.rb_en.setChecked(True)
        else:
            self.rb_zh.setChecked(True)

        lang_row.addWidget(self.rb_zh)
        lang_row.addWidget(self.rb_en)
        lang_row.addStretch()
        sec_lang.addLayout(lang_row)

        layout.addLayout(sec_lang)

        # 分割微线
        line2 = QFrame()
        line2.setFrameShape(QFrame.HLine)
        line2.setStyleSheet("border: none; background-color: #202026; max-height: 1px;")
        layout.addWidget(line2)

        # 3. 关于软件与作者信息区块
        sec_about = QVBoxLayout()
        sec_about.setSpacing(6)

        about_card = QFrame()
        about_card.setStyleSheet("""
            QFrame {
                background-color: #17171c;
                border: 1px solid #25252d;
                border-radius: 4px;
                padding: 4px;
            }
        """)
        about_layout = QVBoxLayout(about_card)
        about_layout.setContentsMargins(12, 10, 12, 10)
        about_layout.setSpacing(6)

        lbl_app_name = QLabel(t("pref.app_info"))
        lbl_app_name.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 700; border: none; background: transparent;")
        about_layout.addWidget(lbl_app_name)

        meta_row1 = QHBoxLayout()
        meta_row1.setContentsMargins(0, 0, 0, 0)
        lbl_author = QLabel(f"{t('pref.author_label')}: <span style='color: #e4e4e7;'>{t('pref.author_val')}</span>")
        lbl_author.setTextFormat(Qt.RichText)
        lbl_author.setStyleSheet("color: #71717a; font-size: 11px; border: none; background: transparent;")
        meta_row1.addWidget(lbl_author)

        lbl_email = QLabel(f"{t('pref.email_label')}: <span style='color: #38bdf8;'>{t('pref.email_val')}</span>")
        lbl_email.setTextFormat(Qt.RichText)
        lbl_email.setStyleSheet("color: #71717a; font-size: 11px; border: none; background: transparent;")
        meta_row1.addWidget(lbl_email)
        meta_row1.addStretch()
        about_layout.addLayout(meta_row1)

        meta_row2 = QHBoxLayout()
        meta_row2.setContentsMargins(0, 0, 0, 0)
        lbl_wechat = QLabel(f"{t('pref.wechat_label')}: <span style='color: #e4e4e7;'>{t('pref.wechat_val')}</span>")
        lbl_wechat.setTextFormat(Qt.RichText)
        lbl_wechat.setStyleSheet("color: #71717a; font-size: 11px; border: none; background: transparent;")
        meta_row2.addWidget(lbl_wechat)
        meta_row2.addStretch()
        about_layout.addLayout(meta_row2)

        sec_about.addWidget(about_card)
        layout.addLayout(sec_about)

        # 4. 内联非阻塞防呆警告标签
        self.lbl_warning = QLabel("")
        self.lbl_warning.setStyleSheet("color: #f87171; font-size: 11px; font-weight: 500;")
        layout.addWidget(self.lbl_warning)

        # 5. 底部取消与保存操作按钮
        btn_box = QHBoxLayout()
        btn_box.setContentsMargins(0, 4, 0, 0)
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
        self.btn_save.setFixedSize(88, 30)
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
        target_lang = "en" if self.rb_en.isChecked() else "zh"
        i18n.language = target_lang

        self.accept()


# 保留别名兼容
PreferenceDialog = PreferencesDialog
