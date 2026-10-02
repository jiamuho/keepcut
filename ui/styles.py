"""
Obsidian Neutral Studio 专业摄影工坊设计系统样式表 (V2 纯中性黑灰版)
严守 Lightroom Classic / Capture One Pro 顶级商业选片工具设计规范：
1. 95% 纯中性黑灰色阶，彻底消除高饱和彩虹发光外框与彩色进度条，画布神圣，界面隐形；
2. 3px ~ 4px 工业微圆角，告别移动端气泡玩具感；
3. 平整深灰选区色块 (#242428) 与 2px 极细微光指示线，彻底消灭孤立浮空绿色线框盒；
4. 4px 极简悬浮圆角暗色微型滚动条，与深色工作台浑然一体。
"""
from pathlib import Path

_ICONS_DIR = Path(__file__).resolve().parent.parent / "assets" / "icons"
_CHEVRON_SVG = str(_ICONS_DIR / "chevron_down.svg").replace("\\", "/")
_CHEVRON_HOVER_SVG = str(_ICONS_DIR / "chevron_down_hover.svg").replace("\\", "/")

DARK_THEME_QSS = """
/* 全局基础设置 */
QMainWindow, QDialog {
    background-color: #0e0e11;
    color: #e4e4e7;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif;
}

QWidget {
    background-color: transparent;
    color: #a1a1aa;
    font-size: 12px;
    selection-background-color: #27272a;
    selection-color: #ffffff;
}

/* 顶部专业控制栏 (40px 极简通透) */
QToolBar {
    background-color: #141417;
    border-bottom: 1px solid #1e1e22;
    padding: 6px 14px;
    spacing: 10px;
}

QToolBar::separator {
    background-color: #242429;
    width: 1px;
    margin: 4px 6px;
}

/* 按钮通用工业微质感 (3px 微圆角) */
QPushButton {
    background-color: #1c1c20;
    border: 1px solid #28282e;
    border-radius: 3px;
    padding: 4px 12px;
    color: #d4d4d8;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #26262c;
    border-color: #383842;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #16161a;
    border-color: #202026;
}

QPushButton:disabled {
    background-color: #121215;
    border-color: #1a1a1e;
    color: #52525b;
}

/* 核心分流导出按钮 (沉稳工业深色，杜绝高饱和纯绿) */
QPushButton#action_btn {
    background-color: #24272f;
    border: 1px solid #3b82f6;
    color: #ffffff;
    font-weight: 600;
    padding: 5px 16px;
    border-radius: 3px;
}

QPushButton#action_btn:hover {
    background-color: #2d323c;
    border-color: #60a5fa;
}

QPushButton#action_btn:pressed {
    background-color: #1d2026;
}

QPushButton#action_btn:disabled {
    background-color: #16181e;
    border-color: #232730;
    color: #52525b;
}

/* 下拉框与微调框 */
QComboBox, QSpinBox {
    background-color: #18181c;
    border: 1px solid #28282e;
    border-radius: 3px;
    padding: 4px 22px 4px 8px;
    color: #e4e4e7;
}

QComboBox:hover, QSpinBox:hover {
    border-color: #3f3f46;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 16px;
    border: none;
    margin-right: 4px;
}

QComboBox::down-arrow {
    image: url("__CHEVRON_SVG__");
    width: 9px;
    height: 9px;
}

QComboBox::down-arrow:hover {
    image: url("__CHEVRON_HOVER_SVG__");
}

QComboBox QAbstractItemView {
    background-color: #18181c;
    border: 1px solid #28282e;
    border-radius: 3px;
    color: #e4e4e7;
    selection-background-color: #27272a;
    selection-color: #ffffff;
}

/* 连拍组专业目录列表 (彻底消灭浮空绿色线框盒，改为平整深灰选区 + 左侧指示线) */
QListWidget {
    background-color: #141417;
    border: 1px solid #1e1e22;
    border-radius: 4px;
    outline: none;
    padding: 2px;
}

QListWidget::item {
    padding: 6px 10px;
    border-radius: 3px;
    margin: 1px 2px;
    color: #a1a1aa;
    font-size: 12px;
    border: none;
    border-left: 2px solid transparent;
}

QListWidget::item:hover {
    background-color: #1c1c21;
    color: #e4e4e7;
}

QListWidget::item:selected {
    background-color: #242428;
    color: #ffffff;
    font-weight: 600;
    border-left: 2px solid #e4e4e7;
}

/* 进度条 (细微中性) */
QProgressBar {
    background-color: #18181c;
    border: 1px solid #242429;
    border-radius: 2px;
    text-align: center;
    color: #71717a;
    font-size: 10px;
}

QProgressBar::chunk {
    background-color: #3f3f46;
    border-radius: 2px;
}

/* 底部状态栏 */
QStatusBar {
    background-color: #0e0e11;
    border-top: 1px solid #1a1a1e;
    color: #71717a;
    padding: 2px 10px;
    font-size: 11px;
}

QStatusBar::item {
    border: none;
    padding: 0 4px;
}


/* 4px 极简悬浮圆角暗色微型滚动条 (完全融入中性灰背景) */
QScrollBar:vertical {
    border: none;
    background: transparent;
    width: 4px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #2a2a30;
    min-height: 20px;
    border-radius: 2px;
}

QScrollBar::handle:vertical:hover {
    background: #3f3f48;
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
    height: 4px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #2a2a30;
    min-width: 20px;
    border-radius: 2px;
}

QScrollBar::handle:horizontal:hover {
    background: #3f3f48;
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
    background-color: #1a1a1e;
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}

/* 提示悬浮 Tooltip */
QToolTip {
    background-color: #1c1c20;
    color: #e4e4e7;
    border: 1px solid #2e2e36;
    border-radius: 3px;
    padding: 4px 8px;
    font-size: 11px;
}
"""
DARK_THEME_QSS = DARK_THEME_QSS.replace("__CHEVRON_SVG__", _CHEVRON_SVG).replace("__CHEVRON_HOVER_SVG__", _CHEVRON_HOVER_SVG)
