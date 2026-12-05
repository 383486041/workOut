# -*- coding: utf-8 -*-
"""配置中心。

设计目标：
* **无 Qt 依赖** —— 纯 Python，可在任意线程/测试环境使用；
* **嵌套结构 + 点号路径** —— ``cfg.get("link.edge.side")``；
* **自动迁移** —— 旧版（v1 扁平结构）配置自动升级为 v2 嵌套结构；
* **原子写入** —— 先写临时文件再 ``os.replace``，断电也不会写坏配置；
* **变更订阅** —— UI / 业务模块通过 ``subscribe`` 响应配置变化。
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import threading
import uuid
from typing import Any, Callable, Dict, Iterable, List, Optional

SCHEMA_VERSION = 2
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]?\d)$")

# --------------------------------------------------------------------------- #
# 默认配置
# --------------------------------------------------------------------------- #
DEFAULTS: Dict[str, Any] = {
    "version": SCHEMA_VERSION,
    "reminder": {
        "times": ["18:00"],            # 提醒时间点（HH:MM），支持多个
        "workdays": [0, 1, 2, 3, 4],   # 0=周一 … 6=周日
        "work_start": "09:00",         # 用于计算今日工时进度
        "snooze_minutes": 5,
        "sound": True,
        "auto_close_seconds": 0,       # 0 = 不自动关闭
        "title": "今日下班时间到啦！",
        "subtitle": "辛苦了一整天，记得保存工作、打卡下班，把时间还给自己。",
        "show_clock": True,
        "paused": False,
    },
    "appearance": {
        "skin": "glass",               # 见 app/ui/skins.py SKINS（glass / comic / manga / pop）
        "theme": "aurora",             # 见 app/ui/theme.py POPUP_THEMES
        "animation": "aurora",         # aurora | particles | minimal
        "confetti": True,
        "font_family": "Microsoft YaHei UI",
        "title_size": 44,
        "subtitle_size": 18,
        "title_color": "#FFFFFF",
        "subtitle_color": "#CBD5E1",
        "accent_color": "#38BDF8",
        "background_type": "theme",    # theme | color | image
        "background_color": "#0F172A",
        "background_image": "",
        "overlay": 0.55,               # 壁纸/纯色模式下的暗色遮罩浓度
    },
    "widget": {
        "enabled": True,
        "x": -1,
        "y": -1,
        "opacity": 0.96,
        "scale": 1.0,
        "locked": False,
        "always_on_top": True,
        "theme": "auto",               # auto | morning | noon | afternoon | evening | night | rain | cold | hot
        "show_weather": True,
        "compact": False,
        "weather_city": "南京浦口",      # 天气城市（wttr.in 可用任意城市名）
        "weather_code": "101190107",   # 中国天气网城市编码（可选，留空则只用 wttr.in）
    },
    "link": {
        "enabled": False,
        "role": "host",                # host（主控）| client（从机）
        "device_name": "",
        "device_id": "",
        "port": 24800,
        "discovery_port": 24801,
        "require_pin": False,
        "pin": "",
        "host_ip": "",                 # client 模式手动指定主机
        "host_port": 24800,
        "share_mouse": True,
        "share_keyboard": True,
        "share_clipboard": True,
        "share_files": True,
        "side": "right",               # 对方设备位于本机的哪一侧：left | right | up | down
        "dwell_ms": 110,               # 顶到边缘多久后切换（防误触）
        "edge_px": 2,                  # 判定“贴边”的像素阈值
        "receive_dir": "",             # 接收文件保存目录（空 = 系统的 Downloads/WorkOut）
        "trusted_devices": [],         # [{"id":..., "name":...}]
    },
    "system": {
        "autostart": False,
        "language": "zh_CN",           # zh_CN | en_US
        "start_minimized": True,
        "check_updates": True,
    },
    "health": {
        "enabled": True,
        # 久坐
        "sit_reminder": True,
        "sit_interval_min": 45,        # 连续久坐多少分钟提醒
        "sit_snooze_min": 10,
        "auto_away_reset": True,       # 长时间无键鼠输入自动视为已起身
        # 喝水
        "water_reminder": True,
        "water_interval_min": 60,
        "water_snooze_min": 15,
        # 身体档案（用于水分评估）
        "weight_kg": 62.0,
        "sex": "female",               # female | male | other
        "activity": "light",           # sedentary | light | moderate | active
    },
}


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """用 override 覆盖 base（递归），返回新字典。"""
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _split_key(dotted: str) -> List[str]:
    return [p for p in str(dotted).split(".") if p]


def normalize_times(values: Iterable[Any]) -> List[str]:
    """清洗提醒时间列表：去重、排序、丢弃非法值。"""
    out = set()
    for item in values or []:
        text = str(item).strip()
        m = TIME_RE.match(text)
        if m:
            out.add(f"{int(m.group(1)):02d}:{int(m.group(2)):02d}")
    return sorted(out)


def normalize_workdays(values: Iterable[Any]) -> List[int]:
    out = set()
    for item in values or []:
        try:
            day = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= day <= 6:
            out.add(day)
    return sorted(out)


def default_config_path() -> str:
    """默认配置文件路径（打包后与 exe 同目录，开发时在项目根目录）。"""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "config.json")


# --------------------------------------------------------------------------- #
# v1 → v2 迁移
# --------------------------------------------------------------------------- #
def migrate_v1(old: Dict[str, Any]) -> Dict[str, Any]:
    """把 v1 的扁平配置迁移到 v2 嵌套结构（尽力而为，缺失项用默认值）。"""
    new: Dict[str, Any] = copy.deepcopy(DEFAULTS)

    def take(key: str, default: Any = None) -> Any:
        return old.get(key, default)

    reminder = new["reminder"]
    reminder["times"] = normalize_times(take("reminder_times", reminder["times"])) or reminder["times"]
    reminder["workdays"] = normalize_workdays(take("workdays", reminder["workdays"]))
    reminder["snooze_minutes"] = int(take("snooze_minutes", reminder["snooze_minutes"]) or 5)
    reminder["sound"] = bool(take("enable_sound", True))
    reminder["auto_close_seconds"] = int(take("auto_close_seconds", 0) or 0)
    reminder["title"] = take("title_text", reminder["title"])
    reminder["subtitle"] = take("subtitle_text", reminder["subtitle"])
    reminder["show_clock"] = bool(take("show_clock", True))

    app = new["appearance"]
    app["font_family"] = take("font_family", app["font_family"])
    app["title_size"] = int(take("title_font_size", app["title_size"]) or app["title_size"])
    app["subtitle_size"] = int(take("subtitle_font_size", app["subtitle_size"]) or app["subtitle_size"])
    app["title_color"] = take("title_color", app["title_color"])
    app["subtitle_color"] = take("subtitle_color", app["subtitle_color"])
    app["accent_color"] = take("clock_color", app["accent_color"])
    app["overlay"] = float(take("overlay_opacity", app["overlay"]) or app["overlay"])
    bg_type = take("background_type", "preset_dark")
    if bg_type == "preset_dark":
        app["background_type"] = "theme"
        app["theme"] = "midnight"
    elif bg_type in ("gradient", "color", "image"):
        app["background_type"] = bg_type
        if bg_type == "gradient":
            app["theme"] = take("gradient_preset", "sunset")
        if bg_type == "image":
            app["background_image"] = take("custom_image_path", "")
        app["background_color"] = take("background_color", app["background_color"])

    wid = new["widget"]
    wid["enabled"] = bool(take("show_pet", True))
    wid["x"] = int(take("pet_pos_x", -1) or -1)
    wid["y"] = int(take("pet_pos_y", -1) or -1)
    wid["opacity"] = float(take("pet_opacity", wid["opacity"]) or wid["opacity"])
    wid["locked"] = bool(take("pet_locked", False))
    wid["theme"] = take("pet_override_theme", "auto") or "auto"

    new["system"]["autostart"] = bool(take("autostart", False))
    return new


# --------------------------------------------------------------------------- #
# ConfigStore
# --------------------------------------------------------------------------- #
class ConfigStore:
    """线程安全的配置存储。"""

    def __init__(self, path: Optional[str] = None, *, autosave: bool = True) -> None:
        self.path = path or default_config_path()
        self.autosave = autosave
        self._lock = threading.RLock()
        self._subscribers: List[Callable[[str, Any], None]] = []
        self._data: Dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    # ---- 读写 ------------------------------------------------------------ #
    def load(self) -> Dict[str, Any]:
        """从磁盘加载配置；文件不存在/损坏时回退默认值（并保留备份）。"""
        with self._lock:
            raw: Dict[str, Any] = {}
            if os.path.exists(self.path):
                try:
                    with open(self.path, encoding="utf-8") as fh:
                        loaded = json.load(fh)
                    if isinstance(loaded, dict):
                        raw = loaded
                    else:
                        raise ValueError("配置文件根节点不是对象")
                except Exception as exc:  # noqa: BLE001 - 任何异常都回退默认值
                    print(f"[config] 读取配置失败，已回退默认值: {exc}")
                    self._backup_broken_file()
                    raw = {}

            version = raw.get("version", 1)
            if version < SCHEMA_VERSION:
                data = migrate_v1(raw) if raw else copy.deepcopy(DEFAULTS)
                data["version"] = SCHEMA_VERSION
            else:
                data = _deep_merge(DEFAULTS, raw)

            self._data = self._sanitize(data)
            if not os.path.exists(self.path):
                self.save()
            return self._data

    def save(self) -> bool:
        """原子写入磁盘。"""
        with self._lock:
            try:
                directory = os.path.dirname(self.path) or "."
                os.makedirs(directory, exist_ok=True)
                tmp = f"{self.path}.tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(self._data, fh, ensure_ascii=False, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self.path)
                return True
            except Exception as exc:  # noqa: BLE001
                print(f"[config] 写入配置失败: {exc}")
                return False

    def _backup_broken_file(self) -> None:
        try:
            if os.path.exists(self.path):
                os.replace(self.path, self.path + ".bak")
        except OSError:
            pass

    # ---- 访问 ------------------------------------------------------------ #
    def get(self, dotted: str, default: Any = None) -> Any:
        with self._lock:
            node: Any = self._data
            for part in _split_key(dotted):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return copy.deepcopy(node) if isinstance(node, (dict, list)) else node

    def set(self, dotted: str, value: Any, *, save: Optional[bool] = None, notify: bool = True) -> None:
        with self._lock:
            parts = _split_key(dotted)
            if not parts:
                return
            node = self._data
            for part in parts[:-1]:
                nxt = node.get(part)
                if not isinstance(nxt, dict):
                    nxt = {}
                    node[part] = nxt
                node = nxt
            old = node.get(parts[-1])
            node[parts[-1]] = value
            changed = old != value
            should_save = self.autosave if save is None else save
            if should_save and changed:
                self.save()
        if notify and changed:
            self._notify(dotted, value)

    def update(self, values: Dict[str, Any], *, save: Optional[bool] = None, notify: bool = True) -> None:
        """批量更新（浅层合并到根）。"""
        with self._lock:
            self._data = self._sanitize(_deep_merge(self._data, values))
            should_save = self.autosave if save is None else save
            if should_save:
                self.save()
        if notify:
            self._notify("*", None)

    def reset(self, section: Optional[str] = None, *, save: bool = True) -> None:
        """恢复默认（可只恢复某个分区）。"""
        with self._lock:
            if section:
                parts = _split_key(section)
                node = self._data
                for part in parts[:-1]:
                    node = node.setdefault(part, {})
                node[parts[-1]] = copy.deepcopy(DEFAULTS[parts[-1]])
            else:
                self._data = copy.deepcopy(DEFAULTS)
            self._data = self._sanitize(self._data)
            if save:
                self.save()
        self._notify(section or "*", None)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def export_json(self) -> str:
        return json.dumps(self.snapshot(), ensure_ascii=False, indent=2)

    def import_json(self, text: str) -> bool:
        try:
            data = json.loads(text)
        except Exception:  # noqa: BLE001
            return False
        if not isinstance(data, dict):
            return False
        with self._lock:
            self._data = self._sanitize(_deep_merge(DEFAULTS, data))
            self.save()
        self._notify("*", None)
        return True

    # ---- 订阅 ------------------------------------------------------------ #
    def subscribe(self, callback: Callable[[str, Any], None]) -> Callable[[], None]:
        with self._lock:
            self._subscribers.append(callback)

        def _unsubscribe() -> None:
            with self._lock:
                if callback in self._subscribers:
                    self._subscribers.remove(callback)

        return _unsubscribe

    def _notify(self, key: str, value: Any) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for cb in subs:
            try:
                cb(key, value)
            except Exception as exc:  # noqa: BLE001 - 订阅者异常不影响主流程
                print(f"[config] 订阅者异常: {exc}")

    # ---- 校验 ------------------------------------------------------------ #
    def _sanitize(self, data: Dict[str, Any]) -> Dict[str, Any]:
        data.setdefault("version", SCHEMA_VERSION)
        data["version"] = SCHEMA_VERSION

        rem = data.setdefault("reminder", {})
        rem["times"] = normalize_times(rem.get("times", [])) or list(DEFAULTS["reminder"]["times"])
        rem["workdays"] = normalize_workdays(rem.get("workdays", []))
        rem["snooze_minutes"] = max(1, min(120, int(rem.get("snooze_minutes", 5) or 5)))
        rem["auto_close_seconds"] = max(0, min(3600, int(rem.get("auto_close_seconds", 0) or 0)))
        if not TIME_RE.match(str(rem.get("work_start", "09:00"))):
            rem["work_start"] = "09:00"
        for key in ("sound", "show_clock", "paused"):
            rem[key] = bool(rem.get(key, DEFAULTS["reminder"][key]))

        app = data.setdefault("appearance", {})
        app["title_size"] = max(20, min(96, int(app.get("title_size", 44) or 44)))
        app["subtitle_size"] = max(12, min(40, int(app.get("subtitle_size", 18) or 18)))
        app["overlay"] = max(0.0, min(1.0, float(app.get("overlay", 0.55) or 0.0)))
        if app.get("background_type") not in ("theme", "color", "image"):
            app["background_type"] = "theme"

        wid = data.setdefault("widget", {})
        wid["opacity"] = max(0.3, min(1.0, float(wid.get("opacity", 0.96) or 0.96)))
        wid["scale"] = max(0.7, min(1.6, float(wid.get("scale", 1.0) or 1.0)))
        for key in ("enabled", "locked", "always_on_top", "show_weather", "compact"):
            wid[key] = bool(wid.get(key, DEFAULTS["widget"][key]))

        link = data.setdefault("link", {})
        if link.get("role") not in ("host", "client"):
            link["role"] = "host"
        if link.get("side") not in ("left", "right", "up", "down"):
            link["side"] = "right"
        link["port"] = max(1024, min(65535, int(link.get("port", 24800) or 24800)))
        link["host_port"] = max(1024, min(65535, int(link.get("host_port", 24800) or 24800)))
        link["discovery_port"] = max(1024, min(65535, int(link.get("discovery_port", 24801) or 24801)))
        link["dwell_ms"] = max(0, min(2000, int(link.get("dwell_ms", 110) or 0)))
        link["edge_px"] = max(1, min(24, int(link.get("edge_px", 2) or 2)))
        for key in ("enabled", "require_pin", "share_mouse", "share_keyboard", "share_clipboard", "share_files"):
            link[key] = bool(link.get(key, DEFAULTS["link"][key]))
        link["pin"] = re.sub(r"\D", "", str(link.get("pin", "")))[:8]
        if not link.get("device_id"):
            link["device_id"] = uuid.uuid4().hex
        if not link.get("device_name"):
            link["device_name"] = _default_device_name()
        if not isinstance(link.get("trusted_devices"), list):
            link["trusted_devices"] = []

        sysc = data.setdefault("system", {})
        if sysc.get("language") not in ("zh_CN", "en_US"):
            sysc["language"] = "zh_CN"
        for key in ("autostart", "start_minimized", "check_updates"):
            sysc[key] = bool(sysc.get(key, DEFAULTS["system"][key]))

        health = data.setdefault("health", {})
        for key in ("enabled", "sit_reminder", "water_reminder", "auto_away_reset"):
            health[key] = bool(health.get(key, DEFAULTS["health"][key]))
        for key, low, high in (
            ("sit_interval_min", 5, 240),
            ("sit_snooze_min", 1, 120),
            ("water_interval_min", 10, 360),
            ("water_snooze_min", 1, 180),
        ):
            try:
                health[key] = max(low, min(high, int(health.get(key, DEFAULTS["health"][key]) or low)))
            except (TypeError, ValueError):
                health[key] = DEFAULTS["health"][key]
        try:
            health["weight_kg"] = max(25.0, min(250.0, float(health.get("weight_kg", 62.0) or 62.0)))
        except (TypeError, ValueError):
            health["weight_kg"] = 62.0
        if health.get("sex") not in ("female", "male", "other"):
            health["sex"] = "female"
        if health.get("activity") not in ("sedentary", "light", "moderate", "active"):
            health["activity"] = "light"
        return data


def _default_device_name() -> str:
    try:
        import socket

        name = socket.gethostname()
    except Exception:  # noqa: BLE001
        name = "PC"
    return name or "PC"


# 兼容旧代码的别名
ConfigManager = ConfigStore
