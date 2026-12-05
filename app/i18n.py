# -*- coding: utf-8 -*-
"""极简国际化：``tr("key")``，默认中文，可切换英文。

不引入第三方依赖；缺失的键会回退到中文，再回退到键本身，
因此新增文案时不必同步维护所有语言。
"""
from __future__ import annotations

import threading
from typing import Dict

_LOCK = threading.RLock()
_CURRENT = "zh_CN"

ZH: Dict[str, str] = {}
EN: Dict[str, str] = {}


def _add(mapping: Dict[str, str], **kwargs: str) -> None:
    mapping.update(kwargs)


# --------------------------------------------------------------------------- #
# 通用
# --------------------------------------------------------------------------- #
_add(ZH, app_name="WorkOut", app_tagline="准时下班 · 跨屏协作", ok="确定", cancel="取消",
     save="保存", apply="应用", close="关闭", test="测试", reset="重置", default="默认",
     enabled="已启用", disabled="已禁用", on="开", off="关", yes="是", no="否",
     browse="浏览", clear="清除", copy="复制", copied="已复制", open="打开", delete="删除",
     add="添加", remove="移除", rename="重命名", search="搜索", loading="加载中…",
     none="无", unknown="未知", today="今天", tomorrow="明天", yesterday="昨天",
     weekday_names="周一,周二,周三,周四,周五,周六,周日")
_add(EN, app_name="WorkOut", app_tagline="Leave on time · Cross-screen", ok="OK", cancel="Cancel",
     save="Save", apply="Apply", close="Close", test="Test", reset="Reset", default="Default",
     enabled="Enabled", disabled="Disabled", on="On", off="Off", yes="Yes", no="No",
     browse="Browse", clear="Clear", copy="Copy", copied="Copied", open="Open", delete="Delete",
     add="Add", remove="Remove", rename="Rename", search="Search", loading="Loading…",
     none="None", unknown="Unknown", today="Today", tomorrow="Tomorrow", yesterday="Yesterday",
     weekday_names="Mon,Tue,Wed,Thu,Fri,Sat,Sun")

# --------------------------------------------------------------------------- #
# 托盘 / 菜单
# --------------------------------------------------------------------------- #
_add(ZH, tray_open="打开设置中心", tray_preview="预览全屏提醒", tray_widget="显示桌面挂件",
     tray_pause="暂停今日提醒", tray_resume="恢复定时提醒", tray_autostart="开机自动启动",
     tray_link="跨屏协作", tray_about="关于 WorkOut", tray_exit="退出",
     tray_tooltip="WorkOut · {next}")
_add(EN, tray_open="Open settings", tray_preview="Preview full-screen reminder", tray_widget="Show desktop widget",
     tray_pause="Pause today's reminders", tray_resume="Resume reminders", tray_autostart="Start with Windows",
     tray_link="Cross-screen link", tray_about="About WorkOut", tray_exit="Exit",
     tray_tooltip="WorkOut · {next}")

# --------------------------------------------------------------------------- #
# 提醒
# --------------------------------------------------------------------------- #
_add(ZH, reminder_next="下次提醒", reminder_none="未设置提醒时间", reminder_paused="提醒已暂停",
     reminder_holiday="今日休息", reminder_off_work="已下班", reminder_working="工作中",
     reminder_holiday_sub="非工作日，好好享受假期", reminder_off_work_sub="今天辛苦了，早点回家",
     reminder_snooze="稍后提醒", reminder_snoozed="已设置 {minutes} 分钟后再次提醒",
     reminder_fired="下班时间到", reminder_confirm="收到，下班！", reminder_later="再忙 {minutes} 分钟",
     reminder_hint="Esc 关闭 · Enter 确认 · S 稍后提醒", reminder_progress="今日工时进度",
     reminder_remaining="距离下班", reminder_overtime="已超时 {minutes} 分钟",
     reminder_start_title="下班提醒助手已启动", reminder_start_body="正在后台守护你的下班时间")
_add(EN, reminder_next="Next reminder", reminder_none="No reminder time set", reminder_paused="Reminders paused",
     reminder_holiday="Day off", reminder_off_work="Off work", reminder_working="Working",
     reminder_holiday_sub="Not a workday — enjoy your time", reminder_off_work_sub="Great job today, head home",
     reminder_snooze="Snooze", reminder_snoozed="Will remind again in {minutes} min",
     reminder_fired="Time to leave", reminder_confirm="Got it, off work!", reminder_later="Busy for {minutes} more min",
     reminder_hint="Esc close · Enter confirm · S snooze", reminder_progress="Today's progress",
     reminder_remaining="Time left", reminder_overtime="{minutes} min overtime",
     reminder_start_title="WorkOut is running", reminder_start_body="Guarding your off-work time in the background")

# --------------------------------------------------------------------------- #
# 设置页
# --------------------------------------------------------------------------- #
_add(ZH, nav_dashboard="概览", nav_schedule="提醒", nav_appearance="外观", nav_widget="挂件",
     nav_link="跨屏协作", nav_health="健康", nav_system="系统", nav_about="关于",
     dash_hero_title="距离下班", dash_schedule="今日提醒安排", dash_quick="快捷开关",
     dash_link_card="跨屏协作", dash_widget_card="桌面挂件", dash_weather="实时天气",
     sched_times="提醒时间点", sched_times_sub="支持多个时间点，例如 17:55 收拾工位、18:00 准时打卡",
     sched_days="工作日", sched_days_sub="选择需要提醒的星期", sched_content="提醒文案",
     sched_behavior="提醒行为", sched_snooze="稍后提醒时长（分钟）", sched_sound="播放提示音",
     sched_auto_close="自动关闭（秒，0 = 不自动）", sched_title="主标题", sched_subtitle="副标题",
     sched_show_clock="显示实时时钟", sched_work_start="上班时间（用于进度计算）",
     preset_workdays="工作日", preset_all="每天", preset_weekend="周末",
     appear_theme="主题风格", appear_theme_sub="全屏提醒的整体视觉基调",
     appear_animation="背景动效", appear_font="字体与字号", appear_colors="颜色",
     appear_background="背景来源", appear_preview="实时预览", appear_confetti="下班彩带特效",
     anim_aurora="极光流体", anim_particles="星尘粒子", anim_minimal="静谧极简",
     anim_stars="星河流动", anim_ink="水墨晕染",
     bg_theme="跟随主题", bg_color="纯色", bg_image="自定义壁纸",
     widget_enable="启用桌面挂件", widget_theme="挂件装扮", widget_theme_auto="自动感知环境（推荐）",
     widget_opacity="不透明度", widget_scale="缩放", widget_lock="锁定位置（禁止拖动）",
     widget_top="始终置顶", widget_reset_pos="重置位置", widget_weather="显示天气",
     widget_compact="紧凑模式", widget_preview="挂件预览")
_add(EN, nav_dashboard="Overview", nav_schedule="Reminder", nav_appearance="Appearance", nav_widget="Widget",
     nav_link="Cross-screen", nav_health="Health", nav_system="System", nav_about="About",
     dash_hero_title="Time to off work", dash_schedule="Today's schedule", dash_quick="Quick toggles",
     dash_link_card="Cross-screen link", dash_widget_card="Desktop widget", dash_weather="Weather",
     sched_times="Reminder times", sched_times_sub="Multiple times supported, e.g. 17:55 tidy up, 18:00 clock out",
     sched_days="Workdays", sched_days_sub="Pick the days to remind", sched_content="Message",
     sched_behavior="Behavior", sched_snooze="Snooze (minutes)", sched_sound="Play a sound",
     sched_auto_close="Auto close (seconds, 0 = never)", sched_title="Title", sched_subtitle="Subtitle",
     sched_show_clock="Show live clock", sched_work_start="Work start (for progress)",
     preset_workdays="Workdays", preset_all="Every day", preset_weekend="Weekend",
     appear_theme="Theme", appear_theme_sub="Overall look of the full-screen reminder",
     appear_animation="Background motion", appear_font="Font & size", appear_colors="Colors",
     appear_background="Background source", appear_preview="Live preview", appear_confetti="Confetti on off-work",
     anim_aurora="Aurora flow", anim_particles="Stardust", anim_minimal="Minimal",
     anim_stars="Galaxy", anim_ink="Ink wash",
     bg_theme="Follow theme", bg_color="Solid color", bg_image="Custom wallpaper",
     widget_enable="Enable desktop widget", widget_theme="Widget outfit", widget_theme_auto="Auto (recommended)",
     widget_opacity="Opacity", widget_scale="Scale", widget_lock="Lock position",
     widget_top="Always on top", widget_reset_pos="Reset position", widget_weather="Show weather",
     widget_compact="Compact mode", widget_preview="Widget preview")

# --------------------------------------------------------------------------- #
# 跨屏协作
# --------------------------------------------------------------------------- #
_add(ZH, link_title="跨屏协作", link_sub="一套鼠标键盘，跨越两台电脑；文件拖到屏幕边缘即可跨设备传输",
     link_role="本机角色", link_role_host="主控（被控端接入）", link_role_client="从机（接入主控）",
     link_enable="启用跨屏协作", link_device_name="设备名称", link_port="监听端口",
     link_pin="配对码", link_pin_hint="留空表示无需配对码", link_require_pin="要求配对码",
     link_host_ip="主控地址", link_connect="连接", link_disconnect="断开", link_discover="扫描局域网设备",
     link_status_idle="未启动", link_status_waiting="等待设备接入…", link_status_connecting="正在连接…",
     link_status="连接状态",
     link_status_connected="已连接", link_status_error="连接失败", link_layout="屏幕布局",
     link_layout_sub="对方设备位于本机的哪一侧", link_side_left="左侧", link_side_right="右侧",
     link_side_up="上方", link_side_down="下方", link_share_mouse="共享鼠标", link_share_keyboard="共享键盘",
     link_share_clipboard="同步剪贴板", link_share_files="跨设备拖拽文件",
     link_dwell="边缘触发延时（毫秒）", link_receive_dir="接收目录", link_transfers="传输列表",
     link_no_transfers="暂无传输任务", link_drag_tip="把文件拖到屏幕边缘，松手即可发送到另一台电脑",
     link_switched="已切换到 {device}", link_return_hint="移回边缘即可返回", link_latency="延迟 {ms} ms",
     link_trusted="已信任设备", link_manual="手动输入地址", link_discovered="局域网设备",
     link_peer_offline="对端已离线", link_file_received="收到文件 {name}", link_file_sent="已发送 {name}",
     link_open_folder="打开文件夹", link_copy_files_tip="也可以直接复制文件（Ctrl+C），另一台电脑粘贴即可")
_add(EN, link_title="Cross-screen link", link_sub="One mouse & keyboard across two PCs; drag files to the screen edge to transfer",
     link_role="Role", link_role_host="Host (others connect in)", link_role_client="Client (connect to host)",
     link_enable="Enable cross-screen link", link_device_name="Device name", link_port="Listen port",
     link_pin="Pairing code", link_pin_hint="Leave empty to disable", link_require_pin="Require pairing code",
     link_host_ip="Host address", link_connect="Connect", link_disconnect="Disconnect", link_discover="Scan LAN",
     link_status_idle="Stopped", link_status_waiting="Waiting for a device…", link_status_connecting="Connecting…",
     link_status="Connection",
     link_status_connected="Connected", link_status_error="Connection failed", link_layout="Screen layout",
     link_layout_sub="Which side the other device sits on", link_side_left="Left", link_side_right="Right",
     link_side_up="Above", link_side_down="Below", link_share_mouse="Share mouse", link_share_keyboard="Share keyboard",
     link_share_clipboard="Sync clipboard", link_share_files="Cross-device file drag",
     link_dwell="Edge dwell (ms)", link_receive_dir="Receive folder", link_transfers="Transfers",
     link_no_transfers="No transfers yet", link_drag_tip="Drag a file to the screen edge and release to send it",
     link_switched="Switched to {device}", link_return_hint="Move back to the edge to return", link_latency="{ms} ms",
     link_trusted="Trusted devices", link_manual="Enter address", link_discovered="LAN devices",
     link_peer_offline="Peer went offline", link_file_received="Received {name}", link_file_sent="Sent {name}",
     link_open_folder="Open folder", link_copy_files_tip="You can also copy files (Ctrl+C) and paste on the other PC")

# --------------------------------------------------------------------------- #
# 健康
# --------------------------------------------------------------------------- #
_add(ZH, health_sub="久坐提醒、喝水提醒与身体水分状态评估",
     health_sit="久坐提醒", health_water="喝水提醒", health_drink="喝一杯 (+250 ml)",
     health_stand="已起身", health_status="身体状态")
_add(EN, health_sub="Sedentary & hydration reminders with a body water estimate",
     health_sit="Sedentary reminder", health_water="Hydration reminder", health_drink="Drink (+250 ml)",
     health_stand="I stood up", health_status="Body status")

# --------------------------------------------------------------------------- #
# 系统 / 关于
# --------------------------------------------------------------------------- #
_add(ZH, sys_autostart="开机自动启动", sys_language="界面语言", sys_minimized="启动时不显示设置窗口",
     sys_updates="检查更新", sys_export="导出配置", sys_import="导入配置", sys_reset="恢复默认设置",
     sys_reset_confirm="确定要恢复默认设置吗？当前配置会被覆盖。", sys_saved="设置已保存",
     sys_saved_body="配置已即时生效", about_version="版本", about_desc="一款把「准时下班」和「跨屏协作」"
     "结合在一起的 Windows 桌面工具。", about_star="给个 Star", about_docs="文档", about_repo="仓库",
     about_issue="反馈问题", about_license="开源协议", about_tech="技术栈")
_add(EN, sys_autostart="Start with Windows", sys_language="Language", sys_minimized="Don't show settings on start",
     sys_updates="Check for updates", sys_export="Export config", sys_import="Import config", sys_reset="Restore defaults",
     sys_reset_confirm="Restore default settings? Current config will be overwritten.", sys_saved="Settings saved",
     sys_saved_body="Changes took effect immediately", about_version="Version", about_desc="A Windows desktop tool that "
     "combines leaving work on time with cross-screen collaboration.", about_star="Give a Star", about_docs="Docs",
     about_repo="Repository", about_issue="Report an issue", about_license="License", about_tech="Tech stack")

_LANGS = {"zh_CN": ZH, "en_US": EN}


def set_language(lang: str) -> None:
    global _CURRENT
    with _LOCK:
        _CURRENT = lang if lang in _LANGS else "zh_CN"


def current_language() -> str:
    with _LOCK:
        return _CURRENT


def available_languages() -> Dict[str, str]:
    return {"zh_CN": "简体中文", "en_US": "English"}


def tr(key: str, **kwargs: object) -> str:
    """翻译；缺失时依次回退：当前语言 → 中文 → 键名。"""
    with _LOCK:
        lang = _CURRENT
    text = _LANGS.get(lang, ZH).get(key)
    if text is None:
        text = ZH.get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text


def weekday_name(index: int) -> str:
    names = tr("weekday_names").split(",")
    try:
        return names[int(index) % 7]
    except (ValueError, IndexError):
        return str(index)
