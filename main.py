"""
「眸选」 (Glint) - 专业人像连拍智能选片系统
应用程序启动入口
"""

import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow


def main():
    # 针对 Windows 高分屏 (High DPI) 进行自适应缩放优化
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Glint")
    app.setApplicationDisplayName("眸选 (Glint)")
    app.setOrganizationName("GlintStudio")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
