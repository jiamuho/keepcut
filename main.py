"""
「KeepCut (定格)」 - 专业人像连拍智能选片系统
应用程序启动入口
"""

import sys
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from utils.app_paths import APP_VERSION


def _init_windows_runtime():
    """Windows 运行环境适配：无控制台输出保护与独立控制台自动隐匿"""
    # 1. 确保在无控制台模式 (pythonw.exe) 下运行时，stdout/stderr 安全不抛异常
    if sys.stdout is None:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    if sys.stderr is None:
        try:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass

    # 2. Windows 平台黑框隐匿：若用户通过 python.exe 直接双击或脚本拉起并产生独立控制台黑框，自动将其隐匿
    if sys.platform == "win32" and "--debug" not in sys.argv:
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                # 获取该控制台关联的进程数
                # 若只有 1 或 2 个进程 (双击或独立脚本拉起的控制台)，自动将其隐藏
                process_list = (ctypes.c_uint * 4)()
                count = ctypes.windll.kernel32.GetConsoleProcessList(process_list, 4)
                if count <= 2:
                    ctypes.windll.user32.ShowWindow(hwnd, 0)  # 0 = SW_HIDE
        except Exception:
            pass


def main():
    _init_windows_runtime()
    if '--self-test' in sys.argv:
        from core.diagnostics import run
        index = sys.argv.index('--self-test')
        if index + 1 >= len(sys.argv):
            raise SystemExit('--self-test requires an output JSON path')
        raise SystemExit(run(sys.argv[index + 1]))
    from ui.main_window import MainWindow

    # 针对 Windows 高分屏 (High DPI) 进行自适应缩放优化
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("KeepCut")
    app.setApplicationDisplayName("KeepCut (定格)")
    app.setOrganizationName("KeepCutStudio")
    app.setApplicationVersion(APP_VERSION)

    from utils.beta_guard import check_beta_status
    beta = check_beta_status()
    if beta.expired:
        from PySide6.QtWidgets import QMessageBox
        from utils.i18n import t
        msg = t("beta.clock_msg") if beta.clock_tampered else t("beta.expired_msg", date=beta.expiry_date.isoformat())
        QMessageBox.information(None, t("beta.expired_title"), msg)
        sys.exit(0)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
