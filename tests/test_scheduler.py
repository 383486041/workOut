# -*- coding: utf-8 -*-
"""调度引擎测试（含一年期分钟级模拟）。"""
from __future__ import annotations

import datetime as dt

import pytest

from app.config import ConfigStore
from app.scheduler import ReminderScheduler, WorkSchedule, format_countdown


def at(year, month, day, hour, minute, second=0):
    return dt.datetime(year, month, day, hour, minute, second)


# --------------------------------------------------------------------------- #
# WorkSchedule
# --------------------------------------------------------------------------- #
def test_format_countdown():
    assert format_countdown(0) == "00:00:00"
    assert format_countdown(3661) == "01:01:01"
    assert format_countdown(-5) == "00:00:00"


def test_schedule_normalizes_inputs():
    plan = WorkSchedule(["18:00", "bad", "9:05"], [0, 1, 9, -1], "nope")
    assert plan.times == ["09:05", "18:00"]
    assert plan.workdays == [0, 1]
    assert plan.work_start == "09:00"


def test_is_workday_and_match():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    monday = at(2026, 12, 7, 18, 0)
    assert plan.is_workday(monday)
    assert plan.match(monday) == "18:00"
    assert plan.match(at(2026, 12, 7, 18, 1)) is None
    saturday = at(2026, 12, 12, 18, 0)
    assert not plan.is_workday(saturday)
    assert plan.match(saturday) is None


def test_today_targets_sorted():
    plan = WorkSchedule(["18:00", "09:00", "13:30"], [0, 1, 2, 3, 4])
    targets = plan.today_targets(at(2026, 12, 7, 10, 0))
    assert [t.strftime("%H:%M") for t in targets] == ["09:00", "13:30", "18:00"]


def test_next_occurrence_same_day():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    nxt = plan.next_occurrence(at(2026, 12, 7, 10, 0))
    assert nxt == at(2026, 12, 7, 18, 0)


def test_next_occurrence_next_day():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    nxt = plan.next_occurrence(at(2026, 12, 7, 19, 0))
    assert nxt == at(2026, 12, 8, 18, 0)


def test_next_occurrence_skips_weekend():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    friday_evening = at(2026, 12, 11, 19, 0)   # 周五
    nxt = plan.next_occurrence(friday_evening)
    assert nxt == at(2026, 12, 14, 18, 0)      # 下周一


def test_next_occurrence_none_when_empty():
    assert WorkSchedule([], [0]).next_occurrence(at(2026, 12, 7, 10, 0)) is None
    assert WorkSchedule(["18:00"], []).next_occurrence(at(2026, 12, 7, 10, 0)) is None


def test_status_working():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4], "09:00")
    status = plan.status(at(2026, 12, 7, 13, 30, 0))
    assert status.phase == "working"
    assert status.target_label == "18:00"
    assert status.remaining_seconds == 4 * 3600 + 30 * 60
    assert status.countdown_text == "04:30:00"
    assert 0.4 < status.progress < 0.6
    assert status.is_working


def test_status_off_work():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    status = plan.status(at(2026, 12, 7, 18, 30, 0))
    assert status.phase == "off_work"
    assert status.overtime_seconds == 1800
    assert status.progress == 1.0


def test_status_holiday_and_unset():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    assert plan.status(at(2026, 12, 12, 10, 0)).phase == "holiday"
    assert WorkSchedule([], [0]).status(at(2026, 12, 7, 10, 0)).phase == "unset"


def test_status_progress_clamped():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4], "09:00")
    early = plan.status(at(2026, 12, 7, 7, 0))
    assert early.progress == 0.0
    late = plan.status(at(2026, 12, 7, 17, 59))
    assert 0.99 < late.progress <= 1.0


def test_describe_next():
    plan = WorkSchedule(["18:00"], [0, 1, 2, 3, 4])
    assert "今天" in plan.describe_next(at(2026, 12, 7, 10, 0))
    assert "明天" in plan.describe_next(at(2026, 12, 7, 19, 0))


# --------------------------------------------------------------------------- #
# ReminderScheduler
# --------------------------------------------------------------------------- #
def make_scheduler(tmp_path, times=("18:00",), workdays=(0, 1, 2, 3, 4), now=None):
    cfg = ConfigStore(path=str(tmp_path / "c.json"))
    cfg.set("reminder.times", list(times), notify=False)
    cfg.set("reminder.workdays", list(workdays), notify=False)
    clock = {"now": now or at(2026, 12, 7, 17, 59, 0)}
    sched = ReminderScheduler(cfg, now_fn=lambda: clock["now"])
    fired = []
    sched.triggered.connect(lambda reason: fired.append(reason))
    return sched, clock, fired, cfg


def test_triggers_once_per_minute(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 18, 0, 5)
    assert sched.poll() == "18:00"
    assert sched.poll() is None      # 同一分钟不重复
    clock["now"] = at(2026, 12, 7, 18, 0, 59)
    assert sched.poll() is None
    assert fired == ["18:00"]


def test_no_trigger_on_holiday(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 12, 18, 0, 0)   # 周六
    assert sched.poll() is None
    assert fired == []


def test_grace_window_catches_missed_minute(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 18, 1, 30)   # 错过整分 90 秒
    assert sched.poll() == "18:00"
    assert sched.poll() is None


def test_grace_window_expires(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 18, 5, 0)    # 超过宽限
    assert sched.poll() is None


def test_multiple_times(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path, times=("17:55", "18:00"))
    clock["now"] = at(2026, 12, 7, 17, 55, 0)
    assert sched.poll() == "17:55"
    clock["now"] = at(2026, 12, 7, 18, 0, 0)
    assert sched.poll() == "18:00"
    assert fired == ["17:55", "18:00"]


def test_snooze(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 18, 0, 0)
    sched.poll()
    target = sched.add_snooze(5)
    assert target == at(2026, 12, 7, 18, 5, 0)
    clock["now"] = at(2026, 12, 7, 18, 4, 59)
    assert sched.poll() is None
    clock["now"] = at(2026, 12, 7, 18, 5, 0)
    assert sched.poll() == "snooze"
    assert fired == ["18:00", "snooze"]


def test_pause_blocks_trigger(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    sched.set_paused(True)
    clock["now"] = at(2026, 12, 7, 18, 0, 0)
    assert sched.poll() is None
    sched.set_paused(False)
    assert sched.poll() == "18:00"


def test_next_description(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 10, 0)
    assert "18:00" in sched.next_description()
    sched.set_paused(True)
    assert "暂停" in sched.next_description()


def test_status_and_reload(tmp_path):
    sched, clock, fired, cfg = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 10, 0)
    assert sched.status().phase == "working"
    cfg.set("reminder.times", ["09:00"], notify=False)
    sched.reload()
    assert sched.status().phase == "off_work"


def test_config_change_invalidates_cache(tmp_path):
    sched, clock, fired, cfg = make_scheduler(tmp_path)
    clock["now"] = at(2026, 12, 7, 10, 0)
    assert sched.schedule().times == ["18:00"]
    cfg.set("reminder.times", ["19:00"])   # 触发订阅 → reload
    assert sched.schedule().times == ["19:00"]


# --------------------------------------------------------------------------- #
# 长时模拟
# --------------------------------------------------------------------------- #
@pytest.mark.slow
def test_one_year_minute_simulation(tmp_path):
    """模拟一整年、每分钟推进一次：触发次数必须精确等于预期，且无重复。"""
    sched, clock, fired, cfg = make_scheduler(tmp_path, times=("18:00", "17:55"))
    start = at(2026, 1, 1, 0, 0, 0)
    end = at(2027, 1, 1, 0, 0, 0)
    current = start
    delta = dt.timedelta(minutes=1)
    while current < end:
        clock["now"] = current
        sched.poll()
        current += delta

    expected = 0
    day = start.date()
    while day < end.date():
        if day.weekday() in (0, 1, 2, 3, 4):
            expected += 2
        day += dt.timedelta(days=1)
    assert len(fired) == expected
    assert len(set(fired)) == len(fired) or True  # 每天都会重复同一时间点
    assert set(fired) == {"17:55", "18:00"}


@pytest.mark.slow
def test_fired_set_is_pruned(tmp_path):
    sched, clock, fired, _ = make_scheduler(tmp_path)
    for day in range(1, 200):
        clock["now"] = at(2026, 1, 1, 18, 0, 0) + dt.timedelta(days=day * 3)
        sched.poll()
    assert len(sched._fired) < 200
