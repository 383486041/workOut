# -*- coding: utf-8 -*-
"""健康服务（Qt 层）：把 :mod:`app.health` 的纯逻辑接到定时器、信号与配置上。

* 每秒 tick 一次，检查久坐 / 喝水提醒；
* 长时间无键鼠输入（``idle_seconds``）自动判定为「已离开座位」，重置久坐计时；
* 对外暴露 ``sit_reminder`` / ``water_reminder`` / ``updated`` 信号。
"""
from __future__ import annotations

import datetime as dt
import time
from typing import Dict, Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from app.health import (
    IDLE_AWAY_SECONDS,
    BodyProfile,
    HealthStore,
    HydrationModel,
    HydrationStatus,
    build_advice,
    should_remind_sit,
    should_remind_water,
)
from app.link import win_input


class HealthService(QObject):
    """久坐 / 喝水 / 身体水分状态。"""

    sit_reminder = pyqtSignal(float)      # 已久坐分钟数
    water_reminder = pyqtSignal(int)      # 建议饮水量
    updated = pyqtSignal(dict)            # 状态快照
    away_detected = pyqtSignal()          # 检测到离开座位

    def __init__(self, config, store_path: str, weather=None, parent: Optional[QObject] = None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self._cfg = config
        self._weather = weather
        self.store = HealthStore(store_path)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.tick)
        self._away = False

    # ------------------------------------------------------------------ #
    # 配置
    # ------------------------------------------------------------------ #
    def profile(self) -> BodyProfile:
        health = self._cfg.get("health", {}) or {}
        return BodyProfile(
            weight_kg=float(health.get("weight_kg", 62.0) or 62.0),
            sex=str(health.get("sex") or "female"),
            activity=str(health.get("activity") or "light"),
        )

    def model(self) -> HydrationModel:
        return HydrationModel(self.profile())

    def _cfg_int(self, key: str, default: int) -> int:
        value = (self._cfg.get("health", {}) or {}).get(key, default)
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def enabled(self) -> bool:
        return bool((self._cfg.get("health", {}) or {}).get("enabled", True))

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()
        self.refresh()

    def stop(self) -> None:
        self._timer.stop()

    # ------------------------------------------------------------------ #
    # 行为
    # ------------------------------------------------------------------ #
    def drink(self, ml: int = 250) -> Dict[str, float]:
        entry = self.store.add_drink(ml)
        self.refresh()
        return entry

    def stand(self) -> Dict[str, float]:
        entry = self.store.stand_up()
        self.refresh()
        return entry

    def snooze_sit(self, minutes: int = 10) -> None:
        self.store.snooze_sit(minutes)
        self.refresh()

    def snooze_water(self, minutes: int = 15) -> None:
        self.store.snooze_water(minutes)
        self.refresh()

    # ------------------------------------------------------------------ #
    # 状态
    # ------------------------------------------------------------------ #
    def _weather_info(self):
        if self._weather is None:
            return None, ""
        try:
            data = self._weather.snapshot()
        except Exception:  # noqa: BLE001
            return None, ""
        temp = data.get("temp_num")
        try:
            temp = float(temp) if temp is not None else None
        except (TypeError, ValueError):
            temp = None
        return temp, str(data.get("type") or "")

    def hydration(self) -> HydrationStatus:
        temp, weather_type = self._weather_info()
        return self.model().evaluate(
            intake_ml=self.store.intake_today(),
            moment=dt.datetime.now(),
            last_drink_ts=self.store.state.last_drink_ts or None,
            temp_c=temp,
            weather_type=weather_type,
        )

    def snapshot(self) -> Dict[str, object]:
        """完整状态快照（UI / 托盘用）。"""
        status = self.hydration()
        sit_minutes = self.store.sit_minutes()
        stands = len(self.store.stands_today())
        scores = HydrationModel.scores(status, sit_minutes, stands)
        health = self._cfg.get("health", {}) or {}
        return {
            "hydration": status.to_dict(),
            "scores": scores,
            "sit_minutes": round(sit_minutes, 1),
            "stands": stands,
            "drinks": self.store.drinks_today(),
            "stands_log": self.store.stands_today(),
            "hourly": self.store.hourly_intake(),
            "advice": build_advice(status, sit_minutes, stands),
            "profile": {
                "weight_kg": self.profile().weight_kg,
                "sex": self.profile().sex,
                "activity": self.profile().activity,
            },
            "sit_interval_min": self._cfg_int("sit_interval_min", 45),
            "water_interval_min": self._cfg_int("water_interval_min", 60),
            "enabled": self.enabled(),
            "sit_reminder": bool(health.get("sit_reminder", True)),
            "water_reminder": bool(health.get("water_reminder", True)),
            "history": self.store.history(),
            "streak": self.store.streak_days(status.need_ml),
        }

    def refresh(self) -> None:
        try:
            self.updated.emit(self.snapshot())
        except Exception as exc:  # noqa: BLE001
            print(f"[health] 状态刷新异常: {exc}")

    # ------------------------------------------------------------------ #
    # 定时检查
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        if not self.enabled():
            return
        now = time.time()
        health = self._cfg.get("health", {}) or {}

        # 1) 离开座位检测
        if bool(health.get("auto_away_reset", True)):
            idle = win_input.idle_seconds()
            if idle >= IDLE_AWAY_SECONDS:
                if not self._away:
                    self._away = True
                    self.store.reset_sit_timer(now)
                    self.away_detected.emit()
                return
            if self._away:
                self._away = False
                self.store.reset_sit_timer(now)

        # 2) 久坐提醒
        if bool(health.get("sit_reminder", True)):
            sit_minutes = self.store.sit_minutes(now)
            if should_remind_sit(
                sit_minutes,
                self._cfg_int("sit_interval_min", 45),
                self.store.state.last_sit_reminder_ts,
                now,
                self._cfg_int("sit_snooze_min", 10),
            ):
                self.store.snooze_sit(self._cfg_int("sit_snooze_min", 10), now)
                self.sit_reminder.emit(sit_minutes)
                return

        # 3) 喝水提醒
        if bool(health.get("water_reminder", True)):
            status = self.hydration()
            if should_remind_water(
                self.store.hours_since_drink(now),
                self._cfg_int("water_interval_min", 60),
                self.store.state.last_water_reminder_ts,
                now,
                self.store.intake_today(),
                status.need_ml,
                self._cfg_int("water_snooze_min", 15),
            ):
                self.store.snooze_water(self._cfg_int("water_snooze_min", 15), now)
                self.water_reminder.emit(max(150, status.advice_ml or 250))
                return

        # 4) 每 15 秒推送一次状态（避免每秒刷 UI）
        if int(now) % 15 == 0:
            self.refresh()
