"""
偏好与系统设置面板 (Preferences & System Settings Dialog)
高级简约克制暗黑工坊风格设计：
1. 导出格式高对比度实体勾选 (JPG / RAW)，采用克制深海石板蓝底色与冰蓝细框；
2. 界面语言分段式胶囊控制器 (内嵌式暗色底轨 + 凸起炭黑微药丸，消除刺眼大色块)；
3. 开发团队与软件信息整齐分行排布，邮箱与微信号支持一键复制并提供动态反馈；
4. 纯正专业级暗色调配色，全面契合整体工作台风格。
"""

from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QWidget, QFrame, QTextBrowser, QFileDialog, QMessageBox
)

from utils.i18n import i18n, t
from learner.preference_learner import PreferenceLearner
from utils.app_paths import resource_path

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
    """「KeepCut (定格)」 偏好与系统设置对话框 (单页紧凑克制高级暗黑美学架构)"""

    def __init__(self, learner: Optional[PreferenceLearner] = None, parent=None):
        super().__init__(parent)
        self.learner = learner
        self.selected_language: str = i18n.language
        self.rb_zh = _LangRadioProxy(self, "zh")
        self.rb_en = _LangRadioProxy(self, "en")
        self.setFixedSize(400, 460)
        self.setStyleSheet("background-color: #121215; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', sans-serif;")
        
        self._btn_copy_qss = """
            QPushButton {
                background-color: #1c1c22;
                border: 1px solid #282832;
                border-radius: 3px;
                color: #94a3b8;
                font-size: 10px;
                font-weight: 500;
                padding: 1px 7px;
            }
            QPushButton:hover {
                background-color: #262630;
                color: #ffffff;
                border-color: #38bdf8;
            }
        """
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
        lbl_exp_header.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 600; letter-spacing: 0.3px;")
        sec_export.addWidget(lbl_exp_header)

        chk_row = QHBoxLayout()
        chk_row.setSpacing(16)

        chk_qss = f"""
            QCheckBox {{
                color: #d4d4d8;
                font-size: 12px;
                font-weight: 500;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
                border: 1px solid #2e2e38;
                border-radius: 3px;
                background-color: #16161a;
            }}
            QCheckBox::indicator:hover {{
                border-color: #454554;
                background-color: #1b1b22;
            }}
            QCheckBox::indicator:checked {{
                background-color: #1e293b;
                border: 1px solid #38bdf8;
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
        line1.setStyleSheet("border: none; background-color: #1e1e24; max-height: 1px;")
        layout.addWidget(line1)

        # 2. 界面语言分段胶囊区块 (内嵌式暗色底轨 + 炭黑微浮起药丸)
        sec_lang = QVBoxLayout()
        sec_lang.setSpacing(8)

        lbl_lang_header = QLabel(t("pref.lang_group_title"))
        lbl_lang_header.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 600; letter-spacing: 0.3px;")
        sec_lang.addWidget(lbl_lang_header)

        seg_frame = QFrame()
        seg_frame.setFixedHeight(34)
        seg_frame.setStyleSheet("""
            QFrame {
                background-color: #0d0d10;
                border: 1px solid #1e1e24;
                border-radius: 5px;
            }
        """)
        seg_layout = QHBoxLayout(seg_frame)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(3)

        self.btn_lang_zh = QPushButton(t("pref.lang_zh"))
        self.btn_lang_en = QPushButton(t("pref.lang_en"))
        self.btn_lang_zh.setCursor(Qt.PointingHandCursor)
        self.btn_lang_en.setCursor(Qt.PointingHandCursor)
        self.btn_lang_zh.clicked.connect(lambda: self.set_language("zh"))
        self.btn_lang_en.clicked.connect(lambda: self.set_language("en"))

        seg_layout.addWidget(self.btn_lang_zh)
        seg_layout.addWidget(self.btn_lang_en)
        seg_layout.addStretch()

        lang_row = QHBoxLayout()
        lang_row.addWidget(seg_frame)
        lang_row.addStretch()
        sec_lang.addLayout(lang_row)

        layout.addLayout(sec_lang)

        # 分割微线
        line2 = QFrame()
        line2.setFrameShape(QFrame.HLine)
        line2.setStyleSheet("border: none; background-color: #1e1e24; max-height: 1px;")
        layout.addWidget(line2)

        # 3. 关于软件与作者信息区块 (整齐分行排布，邮箱/微信支持快捷复制)
        sec_about = QVBoxLayout()
        sec_about.setSpacing(8)

        lbl_about_header = QLabel(t("pref.about_group_title"))
        lbl_about_header.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 600; letter-spacing: 0.3px;")
        sec_about.addWidget(lbl_about_header)

        about_card = QFrame()
        about_card.setStyleSheet("""
            QFrame {
                background-color: #16161b;
                border: 1px solid #202028;
                border-radius: 4px;
            }
        """)
        about_layout = QVBoxLayout(about_card)
        about_layout.setContentsMargins(14, 11, 14, 11)
        about_layout.setSpacing(6)

        lbl_app_name = QLabel(t("pref.app_info"))
        lbl_app_name.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 600; border: none; background: transparent;")
        about_layout.addWidget(lbl_app_name)

        from utils.beta_guard import check_beta_status
        beta_info = check_beta_status()
        lbl_beta_exp = QLabel(
            f"<span style='color: #71717a;'>{t('beta.valid_until')}: </span>"
            f"<span style='color: #a1a1aa; font-weight: 500;'>{beta_info.expiry_date.isoformat()}</span>"
        )
        lbl_beta_exp.setTextFormat(Qt.RichText)
        lbl_beta_exp.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        about_layout.addWidget(lbl_beta_exp)

        # 作者行
        row_author = QHBoxLayout()
        lbl_author = QLabel(f"<span style='color: #71717a;'>{t('pref.author_label')}: </span><span style='color: #d4d4d8; font-weight: 500;'>{t('pref.author_val')}</span>")
        lbl_author.setTextFormat(Qt.RichText)
        lbl_author.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        row_author.addWidget(lbl_author)
        row_author.addStretch()
        about_layout.addLayout(row_author)

        # 邮箱行 + 复制按钮
        row_email = QHBoxLayout()
        lbl_email = QLabel(f"<span style='color: #71717a;'>{t('pref.email_label')}: </span><span style='color: #38bdf8; font-weight: 500;'>{t('pref.email_val')}</span>")
        lbl_email.setTextFormat(Qt.RichText)
        lbl_email.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        row_email.addWidget(lbl_email)
        row_email.addSpacing(6)
        
        self.btn_copy_email = QPushButton(t("pref.copy"))
        self.btn_copy_email.setFixedHeight(19)
        self.btn_copy_email.setCursor(Qt.PointingHandCursor)
        self.btn_copy_email.setStyleSheet(self._btn_copy_qss)
        self.btn_copy_email.clicked.connect(lambda: self._copy_text(t("pref.email_val"), self.btn_copy_email))
        row_email.addWidget(self.btn_copy_email)
        row_email.addStretch()
        about_layout.addLayout(row_email)

        # 微信行 + 复制按钮
        row_wechat = QHBoxLayout()
        lbl_wechat = QLabel(f"<span style='color: #71717a;'>{t('pref.wechat_label')}: </span><span style='color: #d4d4d8; font-weight: 500;'>{t('pref.wechat_val')}</span>")
        lbl_wechat.setTextFormat(Qt.RichText)
        lbl_wechat.setStyleSheet("font-size: 11px; border: none; background: transparent;")
        row_wechat.addWidget(lbl_wechat)
        row_wechat.addSpacing(6)

        self.btn_copy_wechat = QPushButton(t("pref.copy"))
        self.btn_copy_wechat.setFixedHeight(19)
        self.btn_copy_wechat.setCursor(Qt.PointingHandCursor)
        self.btn_copy_wechat.setStyleSheet(self._btn_copy_qss)
        self.btn_copy_wechat.clicked.connect(lambda: self._copy_text(t("pref.wechat_val"), self.btn_copy_wechat))
        row_wechat.addWidget(self.btn_copy_wechat)
        row_wechat.addStretch()
        about_layout.addLayout(row_wechat)

        sec_about.addWidget(about_card)
        meta_btn_row = QHBoxLayout()
        meta_btn_row.setSpacing(8)
        license_button = QPushButton(t('pref.licenses'))
        license_button.setCursor(Qt.PointingHandCursor)
        license_button.setStyleSheet(self._btn_copy_qss)
        license_button.clicked.connect(self._show_licenses)
        meta_btn_row.addWidget(license_button, 1)

        self.btn_export_diag = QPushButton(t('pref.export_diag'))
        self.btn_export_diag.setCursor(Qt.PointingHandCursor)
        self.btn_export_diag.setStyleSheet(self._btn_copy_qss)
        self.btn_export_diag.clicked.connect(self._export_diagnostics)
        meta_btn_row.addWidget(self.btn_export_diag, 1)
        sec_about.addLayout(meta_btn_row)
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
        self.btn_cancel.setFixedSize(72, 28)
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #17171c;
                color: #8e8e98;
                border: 1px solid #24242e;
                border-radius: 3px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #202026;
                color: #ffffff;
            }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(self.btn_cancel)

        self.btn_save = QPushButton(t("pref.btn_save"))
        self.btn_save.setFixedSize(88, 28)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #1e293b;
                color: #e0f2fe;
                border: 1px solid #38bdf8;
                border-radius: 3px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #0284c7;
                color: #ffffff;
            }
        """)
        self.btn_save.clicked.connect(self._on_save)
        btn_box.addWidget(self.btn_save)

        layout.addLayout(btn_box)

        # 应用当前语言按钮样式
        self._update_lang_button_styles()

    def _show_licenses(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(t('pref.licenses'))
        dialog.resize(720, 530)
        layout = QVBoxLayout(dialog)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        notices = resource_path('assets/legal/THIRD_PARTY_NOTICES.html')
        if notices.exists():
            browser.setSource(QUrl.fromLocalFile(str(notices)))
        else:
            browser.setPlainText('Qt / PySide6: LGPL-3.0. Model and component licenses are included in release packages.')
        layout.addWidget(browser)
        dialog.exec()

    def _export_diagnostics(self):
        dest, _ = QFileDialog.getSaveFileName(
            self,
            t("pref.export_diag"),
            "keepcut-diagnostics.json",
            "JSON (*.json)"
        )
        if not dest:
            return
        try:
            from utils.diagnostics_export import export_sanitized_diagnostics
            out = export_sanitized_diagnostics(dest)
            QMessageBox.information(self, t("pref.export_diag"), t("pref.diag_saved", path=out))
        except Exception as exc:
            QMessageBox.critical(self, t("pref.export_diag"), str(exc))

    def _copy_text(self, text: str, btn: QPushButton):
        """一键复制并提供温和翡翠绿短暂反馈"""
        try:
            clipboard = QApplication.clipboard()
            if clipboard:
                clipboard.setText(text)
        except Exception:
            pass

        original_text = btn.text()
        btn.setText(t("pref.copied"))
        btn.setStyleSheet("""
            QPushButton {
                background-color: #064e3b;
                border: 1px solid #059669;
                border-radius: 3px;
                color: #34d399;
                font-size: 10px;
                font-weight: 600;
                padding: 1px 7px;
            }
        """)
        QTimer.singleShot(1500, lambda: self._reset_copy_btn(btn, original_text))

    def _reset_copy_btn(self, btn: QPushButton, original_text: str):
        """恢复复制按钮初始样式"""
        try:
            btn.setText(original_text)
            btn.setStyleSheet(self._btn_copy_qss)
        except Exception:
            pass

    def set_language(self, lang: str):
        if lang in ("zh", "en"):
            self.selected_language = lang
            self._update_lang_button_styles()

    def _update_lang_button_styles(self):
        active_qss = """
            QPushButton {
                background-color: #25252e;
                color: #ffffff;
                border: 1px solid #3b3b48;
                border-radius: 3px;
                font-size: 11px;
                font-weight: 600;
                padding: 4px 14px;
            }
        """
        inactive_qss = """
            QPushButton {
                background-color: transparent;
                color: #82828e;
                border: 1px solid transparent;
                border-radius: 3px;
                font-size: 11px;
                font-weight: 400;
                padding: 4px 14px;
            }
            QPushButton:hover {
                color: #d4d4d8;
                background-color: #17171d;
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
