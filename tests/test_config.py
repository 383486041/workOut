# -*- coding: utf-8 -*-
"""配置中心测试（含 v1 → v2 迁移、原子写入、并发安全）。"""
from __future__ import annotations

import json
import os
import threading

from app.config import DEFAULTS, SCHEMA_VERSION, ConfigStore, migrate_v1, normalize_times, normalize_workdays


def test_defaults_structure():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    assert cfg.get("version") == SCHEMA_VERSION
    assert cfg.get("reminder.times") == ["18:00"]
    assert cfg.get("link.port") == 24800
    assert cfg.get("system.language") == "zh_CN"


def test_get_set_dotted():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    cfg.set("link.side", "left", notify=False)
    assert cfg.get("link.side") == "left"
    cfg.set("deep.nested.value", 42, notify=False)
    assert cfg.get("deep.nested.value") == 42
    assert cfg.get("missing.key", "fallback") == "fallback"


def test_get_returns_copy_for_containers():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    times = cfg.get("reminder.times")
    times.append("99:99")
    assert cfg.get("reminder.times") == ["18:00"]


def test_normalize_helpers():
    assert normalize_times(["18:00", "9:5", "25:00", "abc", "18:00"]) == ["09:05", "18:00"]
    assert normalize_times([]) == []
    assert normalize_workdays([0, 5, 9, -1, "2"]) == [0, 2, 5]


def test_sanitize_invalid_values():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    cfg.update({
        "reminder": {"times": ["bad", "18:30"], "workdays": [99], "snooze_minutes": 9999,
                     "auto_close_seconds": -5, "work_start": "nope"},
        "appearance": {"title_size": 9999, "overlay": 5.0, "background_type": "weird"},
        "widget": {"opacity": 9.9, "scale": 0.1},
        "link": {"role": "master", "side": "diagonal", "port": 1, "pin": "12ab34cd56", "dwell_ms": -3},
        "system": {"language": "fr_FR"},
    }, notify=False)
    assert cfg.get("reminder.times") == ["18:30"]
    assert cfg.get("reminder.workdays") == []
    assert cfg.get("reminder.snooze_minutes") == 120
    assert cfg.get("reminder.auto_close_seconds") == 0
    assert cfg.get("reminder.work_start") == "09:00"
    assert cfg.get("appearance.title_size") == 96
    assert cfg.get("appearance.overlay") == 1.0
    assert cfg.get("appearance.background_type") == "theme"
    assert cfg.get("widget.opacity") == 1.0
    assert cfg.get("widget.scale") == 0.7
    assert cfg.get("link.role") == "host"
    assert cfg.get("link.side") == "right"
    assert cfg.get("link.port") == 1024
    assert cfg.get("link.pin") == "123456"
    assert cfg.get("link.dwell_ms") == 0
    assert cfg.get("system.language") == "zh_CN"


def test_device_identity_generated():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    assert cfg.get("link.device_id")
    assert cfg.get("link.device_name")


def test_save_and_reload(tmp_path):
    path = str(tmp_path / "config.json")
    cfg = ConfigStore(path=path)
    cfg.set("reminder.title", "下班！")
    cfg.set("link.side", "left")
    again = ConfigStore(path=path)
    assert again.get("reminder.title") == "下班！"
    assert again.get("link.side") == "left"


def test_atomic_write_leaves_no_temp(tmp_path):
    path = str(tmp_path / "config.json")
    cfg = ConfigStore(path=path)
    cfg.set("reminder.title", "x")
    assert os.path.exists(path)
    assert not os.path.exists(path + ".tmp")


def test_broken_file_falls_back_and_backs_up(tmp_path):
    path = str(tmp_path / "config.json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("{not json")
    cfg = ConfigStore(path=path)
    assert cfg.get("reminder.times") == ["18:00"]
    assert os.path.exists(path + ".bak")


def test_migrate_v1():
    old = {
        "reminder_times": ["17:55", "18:00"],
        "workdays": [0, 1, 2, 3, 4],
        "snooze_minutes": 10,
        "enable_sound": False,
        "title_text": "旧标题",
        "subtitle_text": "旧副标题",
        "show_clock": False,
        "font_family": "Segoe UI",
        "title_font_size": 30,
        "background_type": "gradient",
        "gradient_preset": "aurora",
        "overlay_opacity": 0.4,
        "show_pet": False,
        "pet_pos_x": 100,
        "pet_pos_y": 200,
        "pet_opacity": 0.8,
        "pet_locked": True,
        "pet_override_theme": "night",
        "autostart": True,
    }
    new = migrate_v1(old)
    assert new["version"] == SCHEMA_VERSION
    assert new["reminder"]["times"] == ["17:55", "18:00"]
    assert new["reminder"]["sound"] is False
    assert new["reminder"]["title"] == "旧标题"
    assert new["reminder"]["show_clock"] is False
    assert new["appearance"]["font_family"] == "Segoe UI"
    assert new["appearance"]["title_size"] == 30
    assert new["appearance"]["background_type"] == "gradient"
    assert new["appearance"]["theme"] == "aurora"
    assert new["widget"]["enabled"] is False
    assert new["widget"]["x"] == 100
    assert new["widget"]["locked"] is True
    assert new["widget"]["theme"] == "night"
    assert new["system"]["autostart"] is True


def test_migrate_v1_file(tmp_path):
    path = str(tmp_path / "config.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"reminder_times": ["18:30"], "title_text": "v1"}, fh)
    cfg = ConfigStore(path=path)
    assert cfg.get("reminder.times") == ["18:30"]
    assert cfg.get("reminder.title") == "v1"
    assert cfg.get("version") == SCHEMA_VERSION


def test_subscribe_notifications():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    seen = []
    unsub = cfg.subscribe(lambda key, value: seen.append((key, value)))
    cfg.set("reminder.snooze_minutes", 15)
    cfg.set("reminder.snooze_minutes", 15)   # 未变化不通知
    assert seen == [("reminder.snooze_minutes", 15)]
    unsub()
    cfg.set("reminder.snooze_minutes", 20)
    assert len(seen) == 1


def test_reset_section_and_all():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    cfg.set("reminder.snooze_minutes", 42, notify=False)
    cfg.set("link.port", 30000, notify=False)
    cfg.reset("reminder", save=False)
    assert cfg.get("reminder.snooze_minutes") == DEFAULTS["reminder"]["snooze_minutes"]
    assert cfg.get("link.port") == 30000
    cfg.reset(save=False)
    assert cfg.get("link.port") == DEFAULTS["link"]["port"]


def test_export_import():
    cfg = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    cfg.set("reminder.title", "导出测试", notify=False)
    text = cfg.export_json()
    other = ConfigStore(path="__nonexistent__/config.json", autosave=False)
    assert other.import_json(text) is True
    assert other.get("reminder.title") == "导出测试"
    assert other.import_json("not json") is False
    assert other.import_json("[1,2,3]") is False


def test_concurrent_writes_keep_valid_json(tmp_path):
    path = str(tmp_path / "config.json")
    cfg = ConfigStore(path=path)

    def worker(index: int) -> None:
        for step in range(50):
            cfg.set("reminder.snooze_minutes", (index * step) % 60 + 1, notify=False)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["version"] == SCHEMA_VERSION
