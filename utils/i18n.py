"""
国际化多语言引擎与持久化配置中心 (I18n Engine & Preferences Store)
支持中英文双语即时切换，严守商业级摄影工作流规范 (Narrative Select / Lightroom / Capture One)。
"""

import json
from pathlib import Path
from typing import Dict, Any, Callable, List
from PySide6.QtCore import QObject, Signal, QLocale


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
    "topbar.rejects": {"zh": "淘汰", "en": "Rejects"},
    "topbar.export_picks": {"zh": "导出精选", "en": "Export Picks"},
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
    "setup.policy_single_sub": {"zh": "每组仅保留最优 1 张", "en": "Keep top 1 hero shot per burst"},
    "setup.policy_single_tag": {"zh": "保留 1 张", "en": "1 per group"},
    "setup.policy_top2_title": {"zh": "优选双张", "en": "Top 2 Picks"},
    "setup.policy_top2_sub": {"zh": "每组保留前 2 张备选", "en": "Keep top 2 for safety & alternates"},
    "setup.policy_top2_tag": {"zh": "保留 2 张", "en": "2 per group"},
    "setup.policy_dynamic_title": {"zh": "择优双选", "en": "Smart Dual"},
    "setup.policy_dynamic_sub": {"zh": "若前两张同样出色，自动同时保留", "en": "Keep both if closely matched in score"},
    "setup.policy_dynamic_tag": {"zh": "保留 1~2 张", "en": "1-2 per group"},
    "setup.cluster_header": {"zh": "相似照片去重:", "en": "Burst Sensitivity:"},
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
    "setup.progress_calc": {"zh": "预计时间 计算中...", "en": "ETA Calculating..."},
    "setup.progress_eta": {"zh": "预计时间 {time}", "en": "ETA {time}"},
    "setup.progress_done": {"zh": "分析完成", "en": "Completed"},

    # Filter & Sort Bar
    "filter.status": {"zh": "状态", "en": "Status"},
    "filter.all": {"zh": "全部状态", "en": "All Photos"},
    "filter.picks_only": {"zh": "仅看精选 ★", "en": "Picks Only ★"},
    "filter.rejects_only": {"zh": "仅看淘汰 !", "en": "Rejects Only !"},
    "filter.unpicked_only": {"zh": "仅看待决 ?", "en": "Unrated Only ?"},
    "filter.sort": {"zh": "排序", "en": "Sort By"},
    "filter.sort_score": {"zh": "AI 评分排序", "en": "AI Score"},
    "filter.sort_time": {"zh": "拍摄时间排序", "en": "Capture Time"},
    "filter.sort_status": {"zh": "精选淘汰优先", "en": "Status Priority"},
    "filter.desc": {"zh": "↓ 降序", "en": "↓ Desc"},
    "filter.asc": {"zh": "↑ 升序", "en": "↑ Asc"},
    "filter.fixed": {"zh": "— 固定", "en": "— Fixed"},
    "filter.view": {"zh": "视图", "en": "View"},
    "filter.view_grid": {"zh": "平铺并排", "en": "Side-by-Side"},
    "filter.view_ab": {"zh": "A/B 裁决", "en": "A/B Compare"},

    # Sidebar
    "sidebar.catalog": {"zh": "相册目录", "en": "Catalog"},
    "sidebar.change": {"zh": "更换", "en": "Change"},
    "sidebar.curr_album": {"zh": "当前相册", "en": "Current Folder"},
    "sidebar.views": {"zh": "照片视图", "en": "Views"},
    "sidebar.all_photos": {"zh": "全部照片", "en": "All Photos"},
    "sidebar.ai_picks": {"zh": "智能精选", "en": "AI Picks"},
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
    "card.hero_angle": {"zh": "黄金视角", "en": "Hero Angle"},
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
    "pref.export_tip": {"zh": "仅移动勾选的格式，未勾选的文件保留在原目录。", "en": "Only checked formats are moved; unchecked files stay in original folder."},
    "pref.lang_group_title": {"zh": "界面语言", "en": "Interface Language"},
    "pref.lang_zh": {"zh": "中文 (简体)", "en": "中文 (简体)"},
    "pref.lang_en": {"zh": "English (US)", "en": "English (US)"},
    "pref.lang_tip": {"zh": "语言即时生效并自动记忆保存。", "en": "Changes apply immediately and persist automatically."},
    "pref.about_group_title": {"zh": "关于软件", "en": "About KeepCut"},
    "pref.app_info": {"zh": "KeepCut (定格) v1.0.0", "en": "KeepCut v1.0.0"},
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
    "criteria.title": {"zh": "行业级人像黄金初选准则", "en": "Studio Portrait AI Culling Standards"},
    "criteria.content": {
        "zh": "「KeepCut」采用出厂固化的专业人像摄影评估模型，严苛保障底线品质，零黑盒漂移：\n\n"
              "• 严苛硬指标淘汰：优先自动剔除闭眼、半闭眼以及焦点脱焦模糊废片；\n"
              "• 眼神光与微表情：优先精选杜氏笑眼、眼神光充足且神态舒展生动的瞬间；\n"
              "• 黄金立体视角：优先推荐 10°~30° 秀出下颌轮廓与侧光质感的微侧人像；\n"
              "• 稳定与确定性：标准出厂固化，绝不在后台暗中篡改规则，保障选片结果可预测。",
        "en": "KeepCut runs on deterministic studio portrait evaluation standards with zero black-box drift:\n\n"
              "• Strict Veto Gate: Automatically rejects blinks, half-blinks, and soft defocus blur;\n"
              "• Catchlight & Smile: Prioritizes Duchenne smiling eyes, vibrant catchlight, and expressive moods;\n"
              "• Hero Angle: Recommends 10°~30° 3/4 profiles showcasing jawline definition and Rembrandt side-lighting;\n"
              "• Predictable & Stable: Rules are frozen to guarantee predictable, zero-drift culling results."
    },

    # Dispatch Dialogs
    "dispatch.confirm_title": {"zh": "确认导出", "en": "Confirm Export"},
    "dispatch.confirm_msg": {
        "zh": "即将把当前相册已选定的 {count} 张精选照片及其文件\n"
              "安全移动到当前目录下的 【_精选】 文件夹中。\n\n"
              "原文件绝不删除，随时支持快捷键 Ctrl+Z 撤回。是否继续？",
        "en": "Ready to export {count} picked photos\n"
              "into the '_精选' folder in the project directory.\n\n"
              "Original files remain safe, and you can undo anytime with Ctrl+Z. Proceed?"
    },
    "dispatch.success_title": {"zh": "归档成功", "en": "Export Completed"},
    "dispatch.success_msg": {
        "zh": "已成功归档至：\n{dir}\n\n"
              "共归档精选 JPG: {jpg_cnt} 张\n"
              "联动归档同名 RAW: {raw_cnt} 份\n\n"
              "如需还原，可随时按快捷键 Ctrl+Z。",
        "en": "Successfully exported to:\n{dir}\n\n"
        "Exported JPGs: {jpg_cnt}\n"
        "Exported RAWs: {raw_cnt}\n\n"
        "To undo, press Ctrl+Z anytime."
    },
    "dispatch.fail_title": {"zh": "归档失败", "en": "Export Failed"},
    "dispatch.fail_msg": {"zh": "执行分流出现异常: {err}", "en": "Export encountered an error: {err}"},
    "dispatch.undo_title": {"zh": "撤回成功", "en": "Undo Successful"},
    "dispatch.undo_msg": {"zh": "已将 {jpg_cnt} 张 JPG 与 {raw_cnt} 份 RAW 完整还原至原始目录！", "en": "Restored {jpg_cnt} JPGs and {raw_cnt} RAWs to original directory!"}
}


class _I18nHub(QObject):
    """全局国际化通信与偏好持久化中枢"""
    language_changed = Signal(str)
    settings_changed = Signal(dict)

    def __init__(self):
        super().__init__()
        new_cfg = Path.home() / ".keepcut" / "app_settings.json"
        old_cfg = Path.home() / ".glint" / "app_settings.json"
        if not new_cfg.exists() and old_cfg.exists():
            self._config_file = old_cfg
        else:
            self._config_file = new_cfg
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
