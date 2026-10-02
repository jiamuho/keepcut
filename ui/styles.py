"""
Obsidian Studio Pro 黑曜石专业摄影工坊设计系统样式表
对标 Aftershoot / Narrative Select / Lightroom Pro 顶级商业选片软件
采用低饱和深石墨灰、暗夜曜石黑与低明度翡翠绿，极具呼吸感与专业护眼质感
"""

DARK_THEME_QSS = """
/* 全局基础设置 */
QMainWindow, QDialog {
    background-color: #0c0d10;
    color: #e2e8f0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif;
}

QWidget {
    background-color: transparent;
    color: #cbd5e1;
    font-size: 13px;
    selection-background-color: #047857;
    selection-color: #ffffff;
}

/* 顶部专业控制栏 */
QToolBar {
    background-color: #121419;
    border-bottom: 1px solid #1e222b;
    padding: 8px 16px;
    spacing: 12px;
}

QToolBar::separator {
    background-color: #242936;
    width: 1px;
    margin: 4px 8px;
}

/* 按钮通用高级微质感 */
QPushButton {
    background-color: #1e222a;
    border: 1px solid #2d3340;
    border-radius: 6px;
    padding: 5px 14px;
    color: #e2e8f0;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #282e3b;
    border-color: #3f4759;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #171a20;
    border-color: #242936;
}

QPushButton:disabled {
    background-color: #14161c;
    border-color: #1f232d;
    color: #4b5563;
}

/* 核心行动高亮大按钮 (一键分流) */
QPushButton#action_btn {
    background-color: #059669;
    border: 1px solid #10b981;
    color: #ffffff;
    font-weight: 600;
    padding: 7px 18px;
    border-radius: 6px;
}

QPushButton#action_btn:hover {
    background-color: #10b981;
    border-color: #34d399;
}

QPushButton#action_btn:pressed {
    background-color: #047857;
}

QPushButton#action_btn:disabled {
    background-color: #1a2722;
    border-color: #17382c;
    color: #4d7a68;
}

/* 下拉框与微调框 */
QComboBox, QSpinBox {
    background-color: #181b22;
    border: 1px solid #2d3340;
    border-radius: 6px;
    padding: 5px 10px;
    color: #e2e8f0;
}

QComboBox:hover, QSpinBox:hover {
    border-color: #059669;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
}

QComboBox QAbstractItemView {
    background-color: #181b22;
    border: 1px solid #2d3340;
    border-radius: 6px;
    color: #e2e8f0;
    selection-background-color: #11261f;
    selection-color: #34d399;
}

/* 连拍组高密度专业数据列表 */
QListWidget {
    background-color: #121419;
    border: 1px solid #1e222b;
    border-radius: 8px;
    outline: none;
    padding: 4px;
}

QListWidget::item {
    padding: 7px 12px;
    border-radius: 6px;
    margin: 2px 2px;
    color: #94a3b8;
    font-size: 12px;
    border: 1px solid transparent;
}

QListWidget::item:hover {
    background-color: #1a1e27;
    color: #e2e8f0;
}

QListWidget::item:selected {
    background-color: #10241b;
    border: 1px solid #059669;
    color: #ffffff;
    font-weight: 600;
}

/* 进度条 */
QProgressBar {
    background-color: #181b22;
    border: 1px solid #282d38;
    border-radius: 4px;
    text-align: center;
    color: #94a3b8;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #059669;
    border-radius: 3px;
}

/* 底部状态栏 */
QStatusBar {
    background-color: #0c0d10;
    border-top: 1px solid #1c2029;
    color: #64748b;
    padding: 3px 12px;
    font-size: 12px;
}

/* 6px 极简悬浮圆角暗色滚动条 (对标顶级商业软件) */
QScrollBar:vertical {
    border: none;
    background: transparent;
    width: 6px;
    margin: 0px 0px 0px 0px;
}

QScrollBar::handle:vertical {
    background: #2b303d;
    min-height: 24px;
    border-radius: 3px;
}

QScrollBar::handle:vertical:hover {
    background: #42495b;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    border: none;
    background: none;
    height: 0px;
}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}

QScrollBar:horizontal {
    border: none;
    background: transparent;
    height: 6px;
    margin: 0px 0px 0px 0px;
}

QScrollBar::handle:horizontal {
    background: #2b303d;
    min-width: 24px;
    border-radius: 3px;
}

QScrollBar::handle:horizontal:hover {
    background: #42495b;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    border: none;
    background: none;
    width: 0px;
}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
}

/* 分割器手柄 */
QSplitter::handle {
    background-color: #1a1e27;
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}

/* 提示悬浮泡泡 Tooltip */
QToolTip {
    background-color: #1e222a;
    color: #f1f5f9;
    border: 1px solid #333a4a;
    border-radius: 5px;
    padding: 5px 9px;
    font-size: 11px;
}
"""
