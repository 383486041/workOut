# -*- coding: utf-8 -*-
"""健康引擎测试：水分模型、久坐/喝水状态、提醒判定与持久化。"""
from __future__ import annotations

import datetime as dt
import time

import pytest

from app.health import (
    IDLE_AWAY_SECONDS,
    BodyProfile,
    HealthStore,
    HydrationModel,
    build_advice,
    format_ml,
    should_remind_sit,
    should_remind_water,
)


# --------------------------------------------------------------------------- #
# 身体档案
# --------------------------------------------------------------------------- #
def test_body_profile_clamping():
    profile = BodyProfile(weight_kg=5, sex="weird", activity="nope")
    assert profile.weight_kg == 25.0
    assert profile.sex == "other"
    assert profile.activity == "light"
    assert BodyProfile(weight_kg=1000).weight_kg == 250.0


def test_body_profile_tbw_and_need():
    male = BodyProfile(70, "male", "light")
    female = BodyProfile(70, "female", "light")
    assert male.tbw_ml == pytest.approx(70 * 1000 * 0.60)
    assert female.tbw_ml == pytest.approx(70 * 1000 * 0.55)
    assert male.base_need_ml == pytest.approx(70 * 35)


# --------------------------------------------------------------------------- #
# 水分模型
# --------------------------------------------------------------------------- #
def test_daily_need_with_activity_and_heat():
    model = HydrationModel(BodyProfile(60, "female", "sedentary"))
    base = model.daily_need()
    assert base == int(round(60 * 35))

    active = HydrationModel(BodyProfile(60, "female", "active"))
    assert active.daily_need() == base + 1000

    hot = HydrationModel(BodyProfile(60, "female", "sedentary"))
    assert hot.daily_need(33.0) == base + 700
    assert hot.daily_need(29.0) == base + 400
    assert hot.daily_need(10.0) == base


def test_expected_by_wake_window():
    assert HydrationModel.expected_by(dt.datetime(2026, 12, 5, 6, 0)) == 0.0
    assert HydrationModel.expected_by(dt.datetime(2026, 12, 5, 7, 0)) == 0.0
    assert HydrationModel.expected_by(dt.datetime(2026, 12, 5, 23, 30)) == 1.0
    mid = HydrationModel.expected_by(dt.datetime(2026, 12, 5, 15, 0))
    assert 0.4 < mid < 0.6


def test_evaluate_levels():
    model = HydrationModel(BodyProfile(62, "female", "light"))
    moment = dt.datetime(2026, 12, 5, 15, 0)   # 应喝约一半
    need = model.daily_need()
    half = int(need * HydrationModel.expected_by(moment))

    full = model.evaluate(half + 400, moment)
    assert full.level in ("optimal", "good")
    assert full.dehydration_pct < 1.5

    none = model.evaluate(0, moment)
    assert none.level in ("moderate", "severe")
    assert none.dehydration_pct > 3.0
    assert none.advice_ml > 0
    assert none.remaining_ml == need


def test_evaluate_advice_bounds():
    model = HydrationModel(BodyProfile(62, "female", "light"))
    status = model.evaluate(0, dt.datetime(2026, 12, 5, 20, 0))
    assert 0 < status.advice_ml <= 600


def test_long_time_without_drink_penalises():
    model = HydrationModel(BodyProfile(62, "female", "light"))
    moment = dt.datetime(2026, 12, 5, 15, 0)
    need = model.daily_need()
    intake = int(need * HydrationModel.expected_by(moment)) + 200

    recent = model.evaluate(intake, moment, last_drink_ts=moment.timestamp() - 600)
    stale = model.evaluate(intake, moment, last_drink_ts=moment.timestamp() - 6 * 3600)
    assert stale.dehydration_pct > recent.dehydration_pct
    assert stale.hours_since_drink == pytest.approx(6.0, abs=0.01)


def test_scores_range():
    model = HydrationModel(BodyProfile(62, "female", "light"))
    status = model.evaluate(0, dt.datetime(2026, 12, 5, 18, 0))
    scores = HydrationModel.scores(status, sit_minutes=120, stands_today=0)
    assert all(0 <= v <= 100 for v in scores.values())
    assert scores["sedentary"] == 0
    good = HydrationModel.scores(status, sit_minutes=0, stands_today=5)
    assert good["sedentary"] == 100


def test_build_advice_and_format():
    model = HydrationModel(BodyProfile(62, "female", "light"))
    status = model.evaluate(0, dt.datetime(2026, 12, 5, 18, 0))
    tips = build_advice(status, sit_minutes=60, stands=0)
    assert len(tips) >= 2
    assert any("久坐" in tip for tip in tips)
    assert format_ml(500) == "500 ml"
    assert format_ml(1500) == "1.5 L"


# --------------------------------------------------------------------------- #
# 提醒判定
# --------------------------------------------------------------------------- #
def test_should_remind_sit():
    now = time.time()
    assert should_remind_sit(50, 45, 0, now) is True
    assert should_remind_sit(30, 45, 0, now) is False
    assert should_remind_sit(50, 45, now - 60, now, snooze_min=10) is False
    assert should_remind_sit(50, 45, now - 700, now, snooze_min=10) is True
    assert should_remind_sit(500, 0, 0, now) is False


def test_should_remind_water():
    now = time.time()
    assert should_remind_water(-1, 60, 0, now, 0, 2000) is True
    assert should_remind_water(0.2, 60, 0, now, 0, 2000) is False
    assert should_remind_water(1.5, 60, 0, now, 0, 2000) is True
    assert should_remind_water(1.5, 60, now - 60, now, 0, 2000, snooze_min=15) is False
    assert should_remind_water(1.5, 60, 0, now, 2000, 2000) is False   # 已达标
    assert should_remind_water(1.5, 0, 0, now, 0, 2000) is False


# --------------------------------------------------------------------------- #
# 持久化
# --------------------------------------------------------------------------- #
@pytest.fixture()
def store(tmp_path):
    clock = {"now": dt.datetime(2026, 12, 5, 9, 0).timestamp()}
    return HealthStore(str(tmp_path / "health.json"), now_fn=lambda: clock["now"]), clock


def test_store_drink_and_intake(store):
    health, clock = store
    health.add_drink(250)
    clock["now"] += 600
    health.add_drink(500)
    assert health.intake_today() == 750
    assert len(health.drinks_today()) == 2
    assert health.hours_since_drink() == pytest.approx(0.0, abs=0.01)


def test_store_stand_resets_sit(store):
    health, clock = store
    clock["now"] += 50 * 60
    assert health.sit_minutes() == pytest.approx(50, abs=0.5)
    entry = health.stand_up()
    assert entry["minutes"] == pytest.approx(50, abs=0.5)
    assert health.sit_minutes() == pytest.approx(0, abs=0.1)
    assert len(health.stands_today()) == 1


def test_store_hourly_intake(store):
    health, clock = store
    health.add_drink(200)
    clock["now"] += 3600
    health.add_drink(300)
    hourly = health.hourly_intake()
    assert sum(hourly.values()) == 500
    assert hourly[9] == 200
    assert hourly[10] == 300


def test_store_rolls_day_and_archives(store):
    health, clock = store
    health.add_drink(800)
    health.stand_up()
    clock["now"] += 24 * 3600
    health.load()          # 触发跨天归档
    assert health.intake_today() == 0
    history = health.history()
    assert "2026-12-05" in history
    assert history["2026-12-05"]["intake_ml"] == 800


def test_store_persistence(tmp_path):
    path = str(tmp_path / "health.json")
    clock = {"now": dt.datetime(2026, 12, 5, 9, 0).timestamp()}
    first = HealthStore(path, now_fn=lambda: clock["now"])
    first.add_drink(250)
    second = HealthStore(path, now_fn=lambda: clock["now"])
    assert second.intake_today() == 250


def test_store_streak(store):
    health, clock = store
    health.add_drink(2500)
    assert health.streak_days(2000) >= 1
    assert health.streak_days(5000) == 0


def test_store_clear_today(store):
    health, _clock = store
    health.add_drink(250)
    health.clear_today()
    assert health.intake_today() == 0


def test_idle_threshold_constant():
    assert IDLE_AWAY_SECONDS >= 60


# --------------------------------------------------------------------------- #
# Qt 服务
# --------------------------------------------------------------------------- #
@pytest.mark.gui
def test_health_service_snapshot_and_actions(tmp_path, qapp):
    from app.config import ConfigStore
    from app.health_service import HealthService

    cfg = ConfigStore(path=str(tmp_path / "config.json"))
    cfg.set("health.auto_away_reset", False, notify=False)
    service = HealthService(cfg, str(tmp_path / "health.json"))
    try:
        snapshot = service.snapshot()
        assert "hydration" in snapshot and "scores" in snapshot
        assert snapshot["profile"]["weight_kg"] == 62.0

        service.drink(500)
        assert service.store.intake_today() == 500
        service.stand()
        assert len(service.store.stands_today()) == 1
        service.snooze_sit(10)
        service.snooze_water(15)

        # 手动把久坐起点拨回过去，tick 应触发久坐提醒
        service.store.state.sit_start_ts = time.time() - 60 * 60
        service.store.state.last_sit_reminder_ts = 0
        fired = []
        service.sit_reminder.connect(lambda m: fired.append(m))
        service.tick()
        assert fired, "应触发久坐提醒"
        assert fired[0] > 45
    finally:
        service.stop()


@pytest.mark.gui
def test_health_service_water_reminder(tmp_path, qapp):
    from app.config import ConfigStore
    from app.health_service import HealthService

    cfg = ConfigStore(path=str(tmp_path / "config.json"))
    cfg.set("health.auto_away_reset", False, notify=False)
    cfg.set("health.sit_reminder", False, notify=False)
    cfg.set("health.water_interval_min", 10, notify=False)
    service = HealthService(cfg, str(tmp_path / "health.json"))
    try:
        fired = []
        service.water_reminder.connect(lambda ml: fired.append(ml))
        service.store.state.last_water_reminder_ts = 0
        service.tick()
        assert fired, "今天还没喝水时应提醒"
        assert fired[0] >= 150
    finally:
        service.stop()


@pytest.mark.gui
def test_health_service_disabled(tmp_path, qapp):
    from app.config import ConfigStore
    from app.health_service import HealthService

    cfg = ConfigStore(path=str(tmp_path / "config.json"))
    cfg.set("health.enabled", False, notify=False)
    service = HealthService(cfg, str(tmp_path / "health.json"))
    try:
        fired = []
        service.sit_reminder.connect(lambda m: fired.append(m))
        service.water_reminder.connect(lambda m: fired.append(m))
        service.store.state.sit_start_ts = time.time() - 3600
        service.tick()
        assert fired == []
    finally:
        service.stop()
