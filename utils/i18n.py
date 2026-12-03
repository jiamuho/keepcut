"""
国际化多语言引擎与持久化配置中心 (I18n Engine & Preferences Store)
支持中英文双语即时切换，严守商业级摄影工作流规范 (Narrative Select / Lightroom / Capture One)。
"""

import json
from pathlib import Path
from typing import Dict, Any, Callable, List
from PySide6.QtCore import QObject, Signal, QLocale
from utils.app_paths import APP_VERSION, data_dir


def detect_system_language() -> str:
    """自动检测操作系统当前语言环境，返回 'zh' 或 'en'"""
    try:
        sys_name = QLocale.system().name().lower()
        if sys_name.startswith("zh"):
            return "zh"
    except Exception:
        pass
    return "en"


TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "history.photo": {"zh": "照片", "en": "Photo"},
    "history.judgment": {"zh": "历史判断", "en": "Historical judgment"},
    "history.source": {"zh": "来源", "en": "Source"},
    "history.imported": {"zh": "此前导入", "en": "Imported"},
    "history.overridden": {"zh": "已被新操作覆盖", "en": "Overridden by a later action"},
    "history.preferred": {"zh": "相对更喜欢", "en": "Relative preference"},
    "history.accepted": {"zh": "单张可接受", "en": "Accepted individually"},
    "history.review": {"zh": "历史复核提示", "en": "Prior review note"},
    "history.related": {"zh": "相对比较关联", "en": "Referenced in a comparison"},
    "history.explanation": {"zh": "历史排除不计入“已排除”；已被新操作覆盖的记录会注明。", "en": "Prior exclusions are separate from your exclusions. Later overrides are identified."},
    "history.close": {"zh": "关闭", "en": "Close"},

    "card.loading": {"zh": "正在载入…", "en": "Loading…"},
    "card.no_face": {"zh": "未检出主体正脸", "en": "No subject face"},
    "card.load_failed": {"zh": "图片无法载入", "en": "Image unavailable"},
    "card.exclude": {"zh": "排除", "en": "Exclude"},
    "card.undo_exclude": {"zh": "撤销排除", "en": "Undo exclusion"},
    "card.exclude_hint": {"zh": "记录本相册的人工排除，可随时撤销", "en": "Mark as excluded; you can undo this"},
    "card.selected_badge": {"zh": "★ 精选", "en": "★ Pick"},
    "card.source_manual": {"zh": "来源：人工选定", "en": "Source: your selection"},
    "card.source_auto": {"zh": "来源：自动推荐", "en": "Source: automatic recommendation"},
    "card.source_history": {"zh": "来源：此前导入的历史评价", "en": "Source: imported historical feedback"},
    "card.excluded": {"zh": "已排除", "en": "Excluded"},
    "card.history_excluded": {"zh": "历史排除", "en": "Prior exclusion"},
    "card.review": {"zh": "待复核", "en": "Review"},
    "card.defect": {"zh": "技术问题", "en": "Technical issue"},
    "card.ref_prefix": {"zh": "参考", "en": "Ref"},
    "card.no_matching_photos": {"zh": "当前筛选条件下无照片", "en": "No photos match current filter"},
    "recent.browse_other": {"zh": "选择其他文件夹... (Ctrl+O)", "en": "Browse Other Folder... (Ctrl+O)"},
    "recent.empty": {"zh": "(暂无最近打开历史)", "en": "(No Recent Folders)"},
    "recent.header": {"zh": "最近打开的相册:", "en": "Recent Folders:"},
    "recent.clear": {"zh": "清除历史记录", "en": "Clear History"},
    "status.shortcuts_ab": {"zh": "←→ 切换候选  •  空格 设为标杆  •  Esc 退出对比  •  ↑↓ 切换连拍组", "en": "←→: Challenger  •  Space: Make Hero  •  Esc: Exit A/B  •  ↑↓: Switch Burst"},
    "status.analysis_ready": {"zh": "已就绪 · {groups} 组 · 精选 {picks} 张 · 待复核 {review} 张 · 确认缺陷 {vetoed} 张", "en": "Ready · {groups} bursts · {picks} picks · {review} review · {vetoed} issues"},
    "status.excluded": {"zh": "已排除: {stem}", "en": "Excluded: {stem}"},
    "status.unexcluded": {"zh": "已撤销排除: {stem}", "en": "Undo exclude: {stem}"},
    "setup.quick_resume": {"zh": "秒开上次分析结果 →", "en": "Instant Resume Last Session →"},
    "pref.export_diag": {"zh": "导出诊断日志", "en": "Export Diagnostics"},
    "pref.diag_saved": {"zh": "脱敏诊断日志已导出（不含任何照片或个人隐私）：\n{path}", "en": "Sanitized diagnostics saved (no photos or private data included):\n{path}"},
    "beta.expired_title": {"zh": "KeepCut 内测版已到期", "en": "KeepCut Beta Expired"},
    "beta.expired_msg": {
        "zh": "当前内测版本有效期已于 {date} 结束。\n\n"
              "感谢参与实测！请联系作者获取最新版本：\n"
              "邮箱：jiamu01@qq.com\n"
              "微信：HOYJ0905",
        "en": "This KeepCut beta build expired on {date}.\n\n"
              "Thank you for testing! Please contact the author for the latest build:\n"
              "Email: jiamu01@qq.com\n"
              "WeChat: HOYJ0905"
    },
    "beta.clock_msg": {
        "zh": "检测到系统时钟异常回拨，当前内测版已暂停运行。\n请校准系统时间后重试，或联系作者获取新版（jiamu01@qq.com）。",
        "en": "System clock rollback detected; this beta build cannot continue.\nPlease restore your system clock or contact jiamu01@qq.com for the latest build."
    },
    "beta.expiring_soon": {"zh": "内测版将于 {days} 天后到期 ({date})，欢迎反馈并获取新版", "en": "Beta expires in {days} day(s) ({date}). Feedback welcome!"},
    "beta.valid_until": {"zh": "内测有效期至", "en": "Beta valid until"},
    "setup.selection_rule": {"zh": "AI 每组最多推荐 1 张，审核时支持人工同组多选或整组不选", "en": "AI recommends at most 1 per group; you can manually pick multiple or leave empty"},
    "filter.history": {"zh": "历史评价 · {count}", "en": "History · {count}"},
    "filter.history_title": {"zh": "历史评价记录", "en": "Imported feedback"},
    "filter.history_hint": {"zh": "此前导入的评价，不计作本次软件内的人工操作", "en": "Imported judgments, separate from actions in this review"},

    # App
    "app.title": {
        "zh": "KeepCut (定格) - 专业人像连拍智能选片系统",
        "en": "KeepCut - Professional AI Photo Culling Studio"
    },
    # Top bar
    "topbar.open_album": {"zh": "打开相册", "en": "Open Folder"},
    "topbar.change_album": {"zh": "更换相册", "en": "Change Folder"},
    "topbar.open_album_tooltip": {"zh": "打开相册文件夹 (Ctrl+O)", "en": "Open Photo Folder (Ctrl+O)"},
    "topbar.all": {"zh": "全部", "en": "All"},
    "topbar.picks": {"zh": "精选", "en": "Picks"},
    "topbar.review": {"zh": "待复核", "en": "Review"},
    "topbar.rejects": {"zh": "淘汰", "en": "Rejects"},
    "topbar.export_picks": {"zh": "导出精选", "en": "Export Picks"},
    "topbar.undo_export": {"zh": "撤销导出", "en": "Undo Export"},
    "topbar.preferences_tooltip": {"zh": "偏好与系统设置", "en": "Preferences & Settings"},
    "topbar.no_album": {"zh": "尚未导入相册", "en": "No Folder Selected"},

    # Setup / Dashboard
    "setup.drop_title": {"zh": "拖拽照片文件夹至此", "en": "Drag & Drop Photo Folder Here"},
    "setup.drop_subtitle": {"zh": "支持 RAW 与 JPG 照片", "en": "Supports RAW + JPEG Files"},
    "setup.select_other": {"zh": "选择其他相册", "en": "Browse Folder..."},
    "setup.back_to_picks": {"zh": "返回选片结果 →", "en": "Back to Picks →"},
    "setup.photos_count": {"zh": "待选照片: {count} 张", "en": "Photos: {count}"},
    "setup.matched_raws": {"zh": "配对 RAW: {count} 份", "en": "Matched RAWs: {count}"},
    "setup.policy_header": {"zh": "保留策略:", "en": "Picks per Group:"},
    "setup.policy_single_title": {"zh": "单张精选", "en": "Single Pick"},
    "setup.policy_single_sub": {"zh": "每组最多 1 张，无合适照片可不选", "en": "At most 1 per group; no pick when uncertain"},
    "setup.policy_single_tag": {"zh": "最多 1 张", "en": "Up to 1"},
    "setup.policy_top2_title": {"zh": "优选双张", "en": "Top 2 Picks"},
    "setup.policy_top2_sub": {"zh": "每组保留前 2 张备选", "en": "Keep top 2 for safety & alternates"},
    "setup.policy_top2_tag": {"zh": "保留 2 张", "en": "2 per group"},
    "setup.policy_dynamic_title": {"zh": "择优双选", "en": "Smart Dual"},
    "setup.policy_dynamic_sub": {"zh": "若前两张同样出色，自动同时保留", "en": "Keep both if closely matched in score"},
    "setup.policy_dynamic_tag": {"zh": "保留 1~2 张", "en": "1-2 per group"},
    "setup.cluster_header": {"zh": "相似照片去重:", "en": "Burst Sensitivity:"},
    "setup.include_subfolders": {"zh": "包含子文件夹", "en": "Include Subfolders"},
    "setup.cluster_mild": {"zh": "轻度去重", "en": "Mild"},
    "setup.cluster_mild_tip": {"zh": "轻度去重：连拍分得更细，稍有微动即建新组，多留表情变化，防止漏片", "en": "Mild: Splits into finer groups to preserve subtle facial and pose variations"},
    "setup.cluster_std": {"zh": "标准", "en": "Standard"},
    "setup.cluster_std_tip": {"zh": "标准去重 (推荐)：兼顾动作与表情，人像客片日常平衡推荐", "en": "Standard: Balanced grouping for typical portrait sessions"},
    "setup.cluster_heavy": {"zh": "强力去重", "en": "Heavy"},
    "setup.cluster_heavy_tip": {"zh": "强力去重：同机位动作深度合并，快速去重，只挑顶尖大片", "en": "Heavy: Deeply collapses similar angles for rapid hero shot selection"},
    "setup.ready_title": {"zh": "准备选片", "en": "Ready to Cull"},
    "setup.default_album_name": {"zh": "照片相册", "en": "Photo Folder"},
    "setup.start_cull_simple": {"zh": "开始智能选片", "en": "Start AI Culling"},
    "setup.start_cull": {"zh": "开始智能选片 ({count} 张)", "en": "Start AI Culling ({count} Photos)"},
    "setup.culling_running": {"zh": "正在执行智能选片...", "en": "Culling in Progress..."},
    "setup.btn_cancel": {"zh": "取消分析", "en": "Cancel"},
    "setup.btn_cancelling": {"zh": "正在中止...", "en": "Cancelling..."},
    "setup.progress_analyzing": {"zh": "正在分析 {curr}/{total} · 预计剩余 {eta}", "en": "Analyzing {curr}/{total} · ETA {eta}"},
    "setup.progress_analyzing_calc": {"zh": "正在分析 {curr}/{total} · 计算剩余时间...", "en": "Analyzing {curr}/{total} · Estimating..."},
    "setup.progress_clustering": {"zh": "正在执行连拍聚类与评分...", "en": "Clustering bursts & ranking..."},
    "setup.cancelled_status": {"zh": "已中止分析，可重新开始或更换相册。", "en": "Analysis cancelled. You can restart or choose another folder."},
    "setup.progress_calc": {"zh": "预计时间 计算中...", "en": "ETA Calculating..."},
    "setup.progress_eta": {"zh": "预计时间 {time}", "en": "ETA {time}"},
    "setup.progress_done": {"zh": "分析完成", "en": "Completed"},

    # Filter & Sort Bar
    "filter.status": {"zh": "状态", "en": "Status"},
    "filter.all": {"zh": "全部状态", "en": "All Photos"},
    "filter.picks_only": {"zh": "仅看精选 ★", "en": "Picks Only ★"},
    "filter.rejects_only": {"zh": "仅看淘汰 !", "en": "Rejects Only !"},
    "filter.human_rejected": {"zh": "已排除", "en": "Excluded"},
    "filter.review_only": {"zh": "待复核", "en": "Needs review"},
    "filter.unpicked_only": {"zh": "仅看待决 ?", "en": "Unrated Only ?"},
    "filter.sort": {"zh": "排序", "en": "Sort By"},
    "filter.sort_score": {"zh": "参考分排序", "en": "Reference score"},
    "filter.sort_time": {"zh": "拍摄时间排序", "en": "Capture Time"},
    "filter.sort_status": {"zh": "精选淘汰优先", "en": "Status Priority"},
    "filter.desc": {"zh": "↓ 降序", "en": "↓ Desc"},
    "filter.asc": {"zh": "↑ 升序", "en": "↑ Asc"},
    "filter.fixed": {"zh": "— 固定", "en": "— Fixed"},
    "filter.view": {"zh": "视图", "en": "View"},
    "filter.view_grid": {"zh": "平铺并排", "en": "Side-by-Side"},
    "filter.view_ab": {"zh": "A/B 裁决", "en": "A/B Compare"},
    "filter.view_loupe": {"zh": "全屏审片 (F)", "en": "Full Screen (F)"},

    # Loupe / Full-Screen Viewer
    "loupe.title": {"zh": "KeepCut - 全屏审片与 100% 验焦", "en": "KeepCut - Full-Screen Review & 100% Loupe"},
    "loupe.auto_advance": {"zh": "标记后自动下一张", "en": "Auto-Advance"},
    "loupe.zoom_100": {"zh": "100% 验焦 (Z)", "en": "100% Zoom (Z)"},
    "loupe.btn_pick": {"zh": "设为精选 (P)", "en": "Pick (P)"},
    "loupe.btn_exclude": {"zh": "排除 (X)", "en": "Exclude (X)"},
    "loupe.state_pass": {"zh": "技术通过", "en": "Passed"},

    # Sidebar
    "sidebar.catalog": {"zh": "相册目录", "en": "Catalog"},
    "sidebar.change": {"zh": "更换", "en": "Change"},
    "sidebar.curr_album": {"zh": "当前相册", "en": "Current Folder"},
    "sidebar.views": {"zh": "照片视图", "en": "Views"},
    "sidebar.all_photos": {"zh": "全部照片", "en": "All Photos"},
    "sidebar.ai_picks": {"zh": "智能精选", "en": "AI Picks"},
    "sidebar.needs_review": {"zh": "待复核", "en": "Needs Review"},
    "sidebar.candidates": {"zh": "待决备选", "en": "Candidates"},
    "sidebar.rejects": {"zh": "淘汰废片", "en": "Rejects"},
    "sidebar.burst_groups": {"zh": "连拍分组", "en": "Burst Groups"},
    "sidebar.cluster_tolerance": {"zh": "连拍聚合", "en": "Burst Sensitivity"},
    "sidebar.burst_group_prefix": {"zh": "连拍组", "en": "Burst"},
    "sidebar.badge_groups": {"zh": "{count} 组", "en": "{count} bursts"},
    "sidebar.badge_photos": {"zh": "{count} 张", "en": "{count} photos"},

    # Cards & Evaluation HUD
    "card.sharp": {"zh": "对焦清晰", "en": "Sharp Focus"},
    "card.soft": {"zh": "清晰欠佳", "en": "Soft Focus"},
    "card.catchlight": {"zh": "眼神有光", "en": "Catchlight"},
    "card.expressive_eye": {"zh": "灵动眼神", "en": "Expressive Eyes"},
    "card.natural_eye": {"zh": "自然眼神", "en": "Natural Eyes"},
    "card.narrow_eye": {"zh": "眼神微眯", "en": "Narrow Eyes"},
    "card.frontal": {"zh": "端正视角", "en": "Frontal View"},
    "card.hero_angle": {"zh": "角度参考", "en": "Angle reference"},
    "card.side_profile": {"zh": "侧颜视角", "en": "Side Profile"},
    "card.steep_profile": {"zh": "大侧视角", "en": "Steep Profile"},
    "card.vivid_smile": {"zh": "神态生动", "en": "Vivid Expression"},
    "card.relaxed_smile": {"zh": "神态舒展", "en": "Relaxed Pose"},
    "card.calm_smile": {"zh": "神态沉静", "en": "Serene"},
    "card.back_view": {"zh": "氛围背影", "en": "Back View"},
    "card.hair_sharpness": {"zh": "发丝锐度 {val}", "en": "Hair Sharpness {val}"},
    "card.rejected_score": {"zh": "淘汰 0.0 分", "en": "Rejected 0.0"},
    "card.pts_suffix": {"zh": "分", "en": "pts"},
    "card.ai_best_pick": {"zh": "★ 智能精选", "en": "★ AI Pick"},
    "card.candidate_tag": {"zh": "挑战者 B (候选)", "en": "Challenger B (Candidate)"},
    "card.benchmark_tag": {"zh": "标杆 A (当前冠军)", "en": "Benchmark A (Hero)"},
    "card.btn_pick": {"zh": "设为精选", "en": "Pick"},
    "card.btn_unpick": {"zh": "取消精选", "en": "Unpick"},
    "card.btn_keep": {"zh": "改选保留", "en": "Keep Anyway"},
    "card.pending": {"zh": "待定", "en": "Pending"},
    "card.ab_benchmark": {"zh": "★ A 标杆", "en": "★ Hero A"},
    "card.ab_challenger": {"zh": "⇄ B 候选 ({pos})", "en": "⇄ Challenger B ({pos})"},
    "card.ab_single_photo": {"zh": "A/B 裁决  •  本组仅 1 张照片", "en": "A/B Compare • Single photo in burst"},
    "card.ab_challenger_info": {"zh": "A/B 裁决  •  挑战者 {curr}/{total}", "en": "A/B Compare • Challenger {curr}/{total}"},
    "card.burst_info": {"zh": "本组 {total} 张  •  {picks}", "en": "{total} Photos in Burst • {picks}"},
    "card.picks_count": {"zh": "已精选 {count} 张", "en": "{count} Picked"},
    "card.picks_zero": {"zh": "未精选", "en": "0 Picked"},
    "card.btn_promote": {"zh": "⇄ 设为新标杆 (空格)", "en": "⇄ Make Hero (Space)"},
    "card.btn_prev_cand": {"zh": "◀ 上一候选", "en": "◀ Previous"},
    "card.btn_next_cand": {"zh": "下一候选 ▶", "en": "Next ▶"},
    "card.btn_prev_photo": {"zh": "◀ 上一张", "en": "◀ Previous"},
    "card.btn_next_photo": {"zh": "下一张 ▶", "en": "Next ▶"},
    "card.btn_prev_page": {"zh": "◀ 上一页", "en": "◀ Prev Page"},
    "card.btn_next_page": {"zh": "下一页 ▶", "en": "Next Page ▶"},

    # Veto reasons
    "veto.defocus": {"zh": "焦点脱焦", "en": "Defocus"},
    "veto.blink": {"zh": "闭眼", "en": "Blink"},
    "veto.hair_defocus": {"zh": "发丝脱焦", "en": "Soft Hair"},
    "veto.blur": {"zh": "画面模糊", "en": "Motion Blur"},
    "veto.corrupt": {"zh": "坏损文件", "en": "Corrupt File"},

    # Shortcuts / Status
    "status.shortcuts_hint": {"zh": "1~9 精选/取消  •  0 清空本组  •  ←→ 移动焦点  •  ↑↓ 切换连拍组", "en": "1-9: Pick/Unpick  •  0: Clear Group  •  ←→: Navigate  •  ↑↓: Switch Burst"},
    "status.ready": {"zh": "就绪", "en": "Ready"},
    "status.viewport_ready": {"zh": "视口就绪", "en": "Viewport Ready"},
    "status.group_none": {"zh": "无", "en": "None"},
    "status.marked_pick": {"zh": "已精选: {stem}", "en": "Marked Pick: {stem}"},
    "status.unmarked_pick": {"zh": "已取消精选: {stem}", "en": "Unmarked Pick: {stem}"},
    "status.promoted_benchmark": {"zh": "标杆晋级: {stem}", "en": "Promoted to Benchmark: {stem}"},
    "status.recluster": {"zh": "已按【{mode}】模式重组为 {count} 组连拍 (精选 {picks} 张)", "en": "Regrouped under [{mode}]: {count} bursts ({picks} picks)"},
    "hint.space_pick": {"zh": "空格 设为标杆 / 精选", "en": "Space: Pick / Benchmark"},
    "hint.tab_next": {"zh": "Tab 切换对比挑战者", "en": "Tab: Next Challenger"},
    "hint.zoom": {"zh": "双击 100% 细节对焦", "en": "Double-click: 100% Zoom"},

    # Preferences Dialog
    "pref.title": {"zh": "偏好与系统设置", "en": "Preferences & Settings"},
    "pref.tab_export": {"zh": "导出设置", "en": "Export Settings"},
    "pref.tab_lang": {"zh": "界面语言", "en": "Language"},
    "pref.tab_criteria": {"zh": "选片准则说明", "en": "Culling Criteria"},
    "pref.export_group_title": {"zh": "导出格式", "en": "Export Formats"},
    "pref.export_desc": {"zh": "选择执行「导出精选」时包含的文件格式：", "en": "Select file formats to include when exporting picks:"},
    "pref.export_jpg": {"zh": "JPG 格式照片", "en": "JPEG Photos (.jpg)"},
    "pref.export_raw": {"zh": "RAW 底片文件", "en": "RAW Original Files"},
    "pref.export_tip": {"zh": "仅复制勾选的格式，原片保留在原目录。", "en": "Only checked formats are copied. Originals stay in their folder."},
    "pref.lang_group_title": {"zh": "界面语言", "en": "Interface Language"},
    "pref.lang_zh": {"zh": "中文 (简体)", "en": "中文 (简体)"},
    "pref.lang_en": {"zh": "English (US)", "en": "English (US)"},
    "pref.lang_tip": {"zh": "语言即时生效并自动记忆保存。", "en": "Changes apply immediately and persist automatically."},
    "pref.about_group_title": {"zh": "关于软件", "en": "About KeepCut"},
    "pref.app_info": {"zh": f"KeepCut (定格) {APP_VERSION}", "en": f"KeepCut {APP_VERSION}"},
    "pref.licenses": {"zh": "第三方组件与许可", "en": "Third-party licenses"},
    "pref.author_label": {"zh": "作者", "en": "Author"},
    "pref.author_val": {"zh": "jiamu", "en": "jiamu"},
    "pref.email_label": {"zh": "邮箱", "en": "Email"},
    "pref.email_val": {"zh": "jiamu01@qq.com", "en": "jiamu01@qq.com"},
    "pref.wechat_label": {"zh": "交流微信", "en": "WeChat"},
    "pref.wechat_val": {"zh": "HOYJ0905", "en": "HOYJ0905"},
    "pref.copy": {"zh": "复制", "en": "Copy"},
    "pref.copied": {"zh": "已复制!", "en": "Copied!"},
    "pref.btn_save": {"zh": "确定并保存", "en": "Apply & Save"},
    "pref.btn_cancel": {"zh": "取消", "en": "Cancel"},
    "pref.err_no_format": {"zh": "请至少勾选一种导出格式 (JPG 或 RAW)！", "en": "Please select at least one format to export (JPG or RAW)!"},

    # Criteria content
    "criteria.title": {"zh": "技术检查与选片说明", "en": "Quality Checks and Selection"},
    "criteria.content": {
        "zh": "照片仅在本机分析，新用户不附带任何人工评价或个人偏好。\n\n"
              "• 检查主体面部、可见眼部与局部清晰度；不确定时标为待复核。\n"
              "• 闭眼可能是拍摄意图，待复核不等于废片。\n"
              "• 参考分用于同组比较，不能完整判断表情、身体姿态或构图美感。\n"
              "• 每组最多推荐一张，用户可以改选、排除或整组不选。",
        "en": "Photos are analyzed locally. New users start without personal judgments or preferences.\n\n"
              "• Subject, visible-eye and detail checks mark uncertain results for review.\n"
              "• Closed eyes may be intentional; review does not mean reject.\n"
              "• Reference scores cannot fully judge expression, body pose or composition.\n"
              "• At most one recommendation per group; you can change it or leave a group empty."
    },

    # Dispatch Dialogs
    "dispatch.confirm_title": {"zh": "确认导出", "en": "Confirm Export"},
    "dispatch.exporting": {"zh": "正在导出 ({curr}/{total}): {stem}", "en": "Exporting ({curr}/{total}): {stem}"},
    "dispatch.btn_exporting": {"zh": "导出中...", "en": "Exporting..."},
    "dispatch.btn_default_dir": {"zh": "导出到 _精选", "en": "Export to _精选"},
    "dispatch.btn_choose_dir": {"zh": "选择其他目录...", "en": "Choose Folder..."},
    "dispatch.btn_xmp_only": {"zh": "仅导出 XMP 标记 (LR/C1)", "en": "Export XMP Sidecars (LR/C1)"},
    "dispatch.xmp_success_msg": {
        "zh": "已完成无损 XMP 标记写入（零文件复制，原片未动）：\n\n"
              "精选标记 (5★ 绿标): {picks} 份\n"
              "排除/缺陷标记 (1★ 红标): {rejects} 份\n\n"
              "在 Lightroom Classic 中右键文件夹选择「从文件读取元数据」即可自动同步。",
        "en": "Non-destructive XMP sidecars written (no files copied, originals untouched):\n\n"
              "Picks (5★ Green): {picks}\n"
              "Rejects (1★ Red): {rejects}\n\n"
              "In Lightroom Classic, choose 'Read Metadata from File' to sync."
    },
    "status.selection_undone": {"zh": "已撤销上一步选片操作", "en": "Undid last culling action"},
    "dispatch.choose_dir_title": {"zh": "选择导出目标文件夹", "en": "Choose Export Destination Folder"},
    "dispatch.btn_open_folder": {"zh": "打开导出文件夹", "en": "Open Export Folder"},
    "dispatch.btn_close": {"zh": "关闭", "en": "Close"},
    "dispatch.confirm_msg": {
        "zh": "即将把当前相册已选定的 {count} 张精选照片及其文件\n"
              "复制到当前目录下的 【_精选】 文件夹中。\n\n"
              "原片保留原位。撤销导出只移除未修改的导出副本。是否继续？",
        "en": "Ready to copy {count} picked photos\n"
              "into the '_精选' folder in the project directory.\n\n"
              "Originals stay in place. Undo removes only unchanged exported copies. Proceed?"
    },
    "dispatch.success_title": {"zh": "归档成功", "en": "Export Completed"},
    "dispatch.success_msg": {
        "zh": "已成功归档至：\n{dir}\n\n"
              "共归档精选 JPG: {jpg_cnt} 张\n"
              "联动归档同名 RAW: {raw_cnt} 份\n\n"
              "原片保留原位。Ctrl+Z 可撤销本次复制导出。",
        "en": "Successfully exported to:\n{dir}\n\n"
        "Exported JPGs: {jpg_cnt}\n"
        "Exported RAWs: {raw_cnt}\n\n"
        "Originals stay in place. Ctrl+Z undoes this copy export."
    },
    "dispatch.fail_title": {"zh": "归档失败", "en": "Export Failed"},
    "dispatch.fail_msg": {"zh": "执行分流出现异常: {err}", "en": "Export encountered an error: {err}"},
    "dispatch.undo_title": {"zh": "撤回成功", "en": "Undo Successful"},
    "dispatch.undo_msg": {"zh": "已撤销 {jpg_cnt} 张 JPG 与 {raw_cnt} 份 RAW 的导出，原片保持原位。", "en": "Undid export of {jpg_cnt} JPEGs and {raw_cnt} RAWs. Originals remain in place."}
}


class _I18nHub(QObject):
    """全局国际化通信与偏好持久化中枢"""
    language_changed = Signal(str)
    settings_changed = Signal(dict)

    def __init__(self):
        super().__init__()
        self._config_file = data_dir() / "app_settings.json"
        self._language: str = detect_system_language()
        self._export_jpg: bool = True
        self._export_raw: bool = True
        self._load_config()

    def _load_config(self):
        if self._config_file.exists():
            try:
                with open(self._config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._language = data.get("language", detect_system_language())
                    self._export_jpg = data.get("export_jpg", True)
                    self._export_raw = data.get("export_raw", True)
            except Exception:
                pass

    def _save_config(self):
        try:
            self._config_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self._config_file, "w", encoding="utf-8") as f:
                json.dump({
                    "language": self._language,
                    "export_jpg": self._export_jpg,
                    "export_raw": self._export_raw
                }, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    @property
    def language(self) -> str:
        return self._language

    @language.setter
    def language(self, lang: str):
        if lang not in ("zh", "en"):
            lang = "zh"
        if self._language != lang:
            self._language = lang
            self._save_config()
            self.language_changed.emit(lang)

    @property
    def export_jpg(self) -> bool:
        return self._export_jpg

    @property
    def export_raw(self) -> bool:
        return self._export_raw

    def update_export_settings(self, export_jpg: bool, export_raw: bool):
        self._export_jpg = export_jpg
        self._export_raw = export_raw
        self._save_config()
        self.settings_changed.emit({
            "export_jpg": export_jpg,
            "export_raw": export_raw
        })

    def t(self, key: str, **kwargs) -> str:
        """获取本地化文案，支持变量插值"""
        entry = TRANSLATIONS.get(key)
        if not entry:
            return key
        text = entry.get(self._language) or entry.get("zh") or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text


# 全局单例
i18n = _I18nHub()
t = i18n.t


def translate_veto_reason(reason: str) -> str:
    """翻译淘汰原因"""
    if not reason:
        return ""
    r = reason.lower()
    if "脱焦" in r or "defocus" in r:
        return t("veto.defocus")
    if "闭眼" in r or "blink" in r:
        return t("veto.blink")
    if "发丝" in r or "hair" in r:
        return t("veto.hair_defocus")
    if "模糊" in r or "blur" in r:
        return t("veto.blur")
    if "损坏" in r or "坏损" in r or "corrupt" in r:
        return t("veto.corrupt")
    return reason


_QUALITY_REASON_EN_MAP = {
    "主体可见眼与局部细节通过检查": "Visible eye and local detail passed",
    "未获得可靠主体正脸；背影、遮挡或漏检需人工区分": "No reliable frontal face; verify back view or occlusion",
    "人脸检测模型未就绪": "Face detector unavailable",
    "未验证到同一主体的面部结构；可能是遮挡、背影或误检": "Subject face structure unverified; check occlusion or back view",
    "主体定位或眼部像素不足": "Insufficient subject or eye pixels",
    "眼部细节明显偏软，待原图确认焦点": "Soft eye detail; verify focus at 100%",
    "眼部细节处于边界，建议比较同组原图": "Borderline eye sharpness; compare with burst",
    "眼睑闭合或向下看，需确认拍摄意图": "Eyelids closed or looking down; verify intent",
    "特殊角度下眼睑结构不可靠": "Eyelid geometry unreliable at this angle",
    "头发覆盖可见眼部，眼睛状态待复核": "Hair occluding eye; needs review",
    "眼部遮挡或配饰影响眼睛判断": "Occlusion or accessory over eye",
    "可见眼部区域的主体像素不足": "Insufficient subject pixels in eye region",
    "眼部像素与眼睑结构提示闭合，需区分眨眼与有意闭眼": "Eyes appear closed; verify blink vs. intentional",
    "眼部像素与眼睑结构结论冲突": "Conflicting eye openness signals",
    "眼睛判断对裁切变化敏感": "Eye check sensitive to crop shift",
    "疑似衣物纹理误检为人脸": "Possible clothing false detection",
    "独立裁切定位不稳定，多尺度检查未能共同确认": "Unstable multi-scale eye localization",
    "同一主体在独立裁切中未稳定检出": "Subject not consistently detected on re-crop",
    "缺少可见眼部像素证据": "Missing visible eye evidence",
    "文件无法解码": "Unreadable image file",
}


def translate_quality_reason(reason: str) -> str:
    """在英文模式下将底层质检原因映射为专业英文表述，中文模式原样返回"""
    if not reason or i18n.language != "en":
        return reason
    if reason.startswith("合影成员："):
        inner = reason[len("合影成员："):]
        return "Group member: " + _QUALITY_REASON_EN_MAP.get(inner, inner)
    return _QUALITY_REASON_EN_MAP.get(reason, reason)
