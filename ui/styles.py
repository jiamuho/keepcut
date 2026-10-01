"""
摄影专业深色质感皮肤样式表 (Glint Dark Pro QSS)
以深石墨灰、暗夜黑与翡翠绿为主色调，保护摄影师长期选片用眼
"""

DARK_THEME_QSS = """
QMainWindow, QDialog {
    background-color: #18191c;
    color: #e2e4e9;
    font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
}

QWidget {
    background-color: #18191c;
    color: #e2e4e9;
    font-size: 13px;
}

/* 顶部控制栏 */
QToolBar {
    background-color: #202227;
    border-bottom: 1px solid #2d3039;
    padding: 8px 12px;
    spacing: 12px;
}

/* 按钮通用风格 */
QPushButton {
    background-color: #2b2e37;
    border: 1px solid #3c404d;
    border-radius: 6px;
    padding: 6px 14px;
    color: #f0f2f5;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #383c48;
    border-color: #525768;
}

QPushButton:pressed {
    background-color: #22242b;
}

/* 核心行动高亮大按钮 (一键分流) */
QPushButton#action_btn {
    background-color: #10b981;
    border: 1px solid #059669;
    color: #ffffff;
    font-weight: 600;
    padding: 7px 18px;
}

QPushButton#action_btn:hover {
    background-color: #059669;
}

QPushButton#action_btn:disabled {
    background-color: #27473b;
    border-color: #1d332a;
    color: #64748b;
}

/* 下拉框与微调框 */
QComboBox, QSpinBox {
    background-color: #262830;
    border: 1px solid #3c404d;
    border-radius: 5px;
    padding: 5px 10px;
    color: #f0f2f5;
}

QComboBox:hover, QSpinBox:hover {
    border-color: #10b981;
}

/* 连拍组高密度专业数据列表 (行高压缩至 28px，大幅提升单屏信息密度) */
QListWidget {
    background-color: #14161b;
    border: 1px solid #20242e;
    border-radius: 6px;
    outline: none;
}

QListWidget::item {
    padding: 5px 10px;
    border-bottom: none;
    border-radius: 4px;
    margin: 1px 3px;
    color: #94a3b8;
    font-size: 12px;
}

QListWidget::item:hover {
    background-color: #1f232b;
    color: #e2e8f0;
}

QListWidget::item:selected {
    background-color: #162a22;
    border: 1px solid #10b981;
    color: #ffffff;
    font-weight: bold;
}

/* 进度条 */
QProgressBar {
    background-color: #262830;
    border: 1px solid #3c404d;
    border-radius: 4px;
    text-align: center;
    color: #e2e4e9;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #10b981;
    border-radius: 3px;
}

/* 底部状态栏 */
QStatusBar {
    background-color: #131417;
    border-top: 1px solid #262830;
    color: #94a3b8;
    padding: 4px 10px;
    font-size: 12px;
}
"""
