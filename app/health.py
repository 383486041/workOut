# -*- coding: utf-8 -*-
"""健康引擎：久坐、喝水与身体水分状态（**纯逻辑，无 Qt 依赖**，可快进压测）。

三件事
------
1. **久坐** —— 记录连续久坐时长，到点提醒起身；检测到长时间无输入（离开座位）
   会自动判定为「已起身」。
2. **喝水** —— 记录每次饮水，间隔提醒，统计今日摄入与目标完成度。
3. **身体水分状态** —— 基于体重、性别、活动量、环境温度与当前摄入，
   估算「身体缺水程度」并给出补水量与多维度状态评分。

水分模型（科普级估算，非医疗诊断）
--------------------------------
* 每日基础需水量 ≈ ``体重(kg) × 35 ml``；
* 活动量加成：久坐 0 / 轻度 +300 / 中度 +600 / 高强度 +1000 ml；
* 高温加成：≥28℃ +400 ml，≥32℃ +700 ml；
* 总体液量 TBW ≈ ``体重 × 1000 × (男 0.60 / 女 0.55 / 其他 0.58)``；
* **缺水比例** = ``当前缺口 / TBW``，其中缺口 = 「按清醒时段应喝量」−「实际摄入」
  （再加上「距离上次喝水过久」的小幅惩罚）；
* 分级：<0.5% 充足 / <1.5% 良好 / <3% 轻度缺水 / <5% 中度缺水 / ≥5% 严重缺水。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
ML_PER_KG = 35.0
ACTIVITY_BONUS_ML: Dict[str, int] = {
    "sedentary": 0,
    "light": 300,
    "moderate": 600,
    "active": 1000,
}
ACTIVITY_LABELS = {
    "sedentary": "久坐（几乎不运动）",
    "light": "轻度活动（每周 1-3 次）",
    "moderate": "中度活动（每周 3-5 次）",
    "active": "高强度（每天运动）",
}
TBW_FRACTION = {"male": 0.60, "female": 0.55, "other": 0.58}
SEX_LABELS = {"female": "女", "male": "男", "other": "其他 / 不便透露"}

WAKE_START_HOUR = 7     # 07:00 起床
WAKE_END_HOUR = 23      # 23:00 睡前
MAX_SINGLE_DRINK_ML = 600     # 单次建议上限（避免短时间大量饮水）
MAX_HOURLY_ML = 1000          # 每小时上限
LONG_NO_DRINK_HOURS = 2.0     # 超过该时长未喝水开始扣分
IDLE_AWAY_SECONDS = 180       # 无输入超过该时长视为离开座位

LEVELS = ("optimal", "good", "mild", "moderate", "severe")
LEVEL_LABELS = {
    "optimal": "水分充足",
    "good": "状态良好",
    "mild": "轻度缺水",
    "moderate": "中度缺水",
    "severe": "严重缺水",
}
LEVEL_COLORS = {
    "optimal": "#34D399",
    "good": "#22D3EE",
    "mild": "#FBBF24",
    "moderate": "#FB923C",
    "severe": "#F87171",
}
LEVEL_ADVICE = {
    "optimal": "保持当前节奏即可，无需额外补水。",
    "good": "状态不错，再喝一小杯就能回到最佳区间。",
    "mild": "身体已经发出缺水信号：注意力与代谢都会轻微下降。",
    "moderate": "缺水较明显，建议立刻分次补水，并起身活动一下。",
    "severe": "严重缺水！请尽快补充水分，如伴随头晕请及时就医。",
}


# --------------------------------------------------------------------------- #
# 身体档案
# --------------------------------------------------------------------------- #
@dataclass
class BodyProfile:
    weight_kg: float = 62.0
    sex: str = "female"
    activity: str = "light"

    def __post_init__(self) -> None:
        self.weight_kg = max(25.0, min(250.0, float(self.weight_kg or 62.0)))
        if self.sex not in TBW_FRACTION:
            self.sex = "other"
        if self.activity not in ACTIVITY_BONUS_ML:
            self.activity = "light"

    @property
    def tbw_ml(self) -> float:
        """总体液量估算（ml）。"""
        return self.weight_kg * 1000.0 * TBW_FRACTION[self.sex]

    @property
    def base_need_ml(self) -> float:
        return self.weight_kg * ML_PER_KG


# --------------------------------------------------------------------------- #
# 水分评估
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class HydrationStatus:
    need_ml: int              # 今日总需水量
    expected_ml: int          # 按清醒时段到现在应喝量
    intake_ml: int            # 今日已摄入
    deficit_ml: int           # 当前缺口
    dehydration_pct: float    # 缺水比例（占总体液量）
    level: str                # optimal / good / mild / moderate / severe
    score: int                # 水分得分 0-100
    advice_ml: int            # 建议现在喝多少
    hours_since_drink: float  # 距离上次喝水小时数（无记录为 -1）
    remaining_ml: int         # 今日还需喝多少才能达标
    progress: float           # 目标完成度 0-1
    heat_bonus_ml: int = 0
    activity_bonus_ml: int = 0

    @property
    def label(self) -> str:
        return LEVEL_LABELS[self.level]

    @property
    def color(self) -> str:
        return LEVEL_COLORS[self.level]

    @property
    def advice(self) -> str:
        return LEVEL_ADVICE[self.level]

    def to_dict(self) -> Dict[str, object]:
        return {
            "need_ml": self.need_ml,
            "expected_ml": self.expected_ml,
            "intake_ml": self.intake_ml,
            "deficit_ml": self.deficit_ml,
            "dehydration_pct": round(self.dehydration_pct, 2),
            "level": self.level,
            "label": self.label,
            "color": self.color,
            "score": self.score,
            "advice_ml": self.advice_ml,
            "hours_since_drink": round(self.hours_since_drink, 2),
            "remaining_ml": self.remaining_ml,
            "progress": round(self.progress, 4),
            "heat_bonus_ml": self.heat_bonus_ml,
            "activity_bonus_ml": self.activity_bonus_ml,
        }


class HydrationModel:
    """身体水分评估模型。"""

    def __init__(self, profile: Optional[BodyProfile] = None) -> None:
        self.profile = profile or BodyProfile()

    # ---- 需水量 ---------------------------------------------------------- #
    def heat_bonus(self, temp_c: Optional[float], weather_type: str = "") -> int:
        bonus = 0
        if temp_c is not None:
            if temp_c >= 32:
                bonus = 700
            elif temp_c >= 28:
                bonus = 400
            elif temp_c <= 5:
                bonus = 0
        if any(k in (weather_type or "") for k in ("晴", "热")) and temp_c is not None and temp_c >= 26:
            bonus = max(bonus, 400)
        return bonus

    def daily_need(self, temp_c: Optional[float] = None, weather_type: str = "") -> int:
        activity = ACTIVITY_BONUS_ML[self.profile.activity]
        heat = self.heat_bonus(temp_c, weather_type)
        return int(round(self.profile.base_need_ml + activity + heat))

    @staticmethod
    def expected_by(moment: dt.datetime) -> float:
        """按清醒时段（07:00-23:00）线性分摊，返回「到现在应喝量」占全天需求的比例。"""
        hour = moment.hour + moment.minute / 60.0 + moment.second / 3600.0
        if hour <= WAKE_START_HOUR:
            return 0.0
        if hour >= WAKE_END_HOUR:
            return 1.0
        return (hour - WAKE_START_HOUR) / (WAKE_END_HOUR - WAKE_START_HOUR)

    # ---- 评估 ------------------------------------------------------------ #
    def evaluate(
        self,
        intake_ml: int,
        moment: Optional[dt.datetime] = None,
        last_drink_ts: Optional[float] = None,
        temp_c: Optional[float] = None,
        weather_type: str = "",
    ) -> HydrationStatus:
        moment = moment or dt.datetime.now()
        need = self.daily_need(temp_c, weather_type)
        expected = need * self.expected_by(moment)
        deficit = max(0.0, expected - float(intake_ml))

        hours_since = -1.0
        if last_drink_ts:
            hours_since = max(0.0, (moment.timestamp() - float(last_drink_ts)) / 3600.0)
            if hours_since > LONG_NO_DRINK_HOURS:
                # 长时间未饮水：即使总量够，也按每小时 0.25% 追加「浓缩」惩罚
                deficit += self.profile.tbw_ml * 0.0025 * (hours_since - LONG_NO_DRINK_HOURS)

        pct = (deficit / self.profile.tbw_ml) * 100.0 if self.profile.tbw_ml else 0.0
        pct = max(0.0, pct)
        level = self._level(pct)
        score = int(round(max(0.0, min(100.0, 100.0 - pct * 14.0))))
        remaining = max(0, need - int(intake_ml))
        advice = int(min(MAX_SINGLE_DRINK_ML, max(0.0, deficit)))
        if advice < 60 and level in ("optimal", "good"):
            advice = 0
        elif advice == 0 and level not in ("optimal", "good"):
            advice = 150

        return HydrationStatus(
            need_ml=need,
            expected_ml=int(round(expected)),
            intake_ml=int(intake_ml),
            deficit_ml=int(round(deficit)),
            dehydration_pct=pct,
            level=level,
            score=score,
            advice_ml=advice,
            hours_since_drink=hours_since,
            remaining_ml=remaining,
            progress=min(1.0, intake_ml / need) if need else 0.0,
            heat_bonus_ml=self.heat_bonus(temp_c, weather_type),
            activity_bonus_ml=ACTIVITY_BONUS_ML[self.profile.activity],
        )

    @staticmethod
    def _level(pct: float) -> str:
        if pct < 0.5:
            return "optimal"
        if pct < 1.5:
            return "good"
        if pct < 3.0:
            return "mild"
        if pct < 5.0:
            return "moderate"
        return "severe"

    # ---- 多维评分 -------------------------------------------------------- #
    @staticmethod
    def scores(hydration: HydrationStatus, sit_minutes: float, stands_today: int) -> Dict[str, int]:
        """把水分与久坐合成为 4 个直观指标（0-100）。"""
        sit_score = int(round(max(0.0, min(100.0, 100.0 - (sit_minutes / 90.0) * 100.0))))
        stand_bonus = min(15, stands_today * 3)
        sit_score = min(100, sit_score + stand_bonus)
        focus = int(round(hydration.score * 0.6 + sit_score * 0.4))
        metabolism = int(round(hydration.score * 0.5 + sit_score * 0.35 + min(15.0, stands_today * 2.5)))
        return {
            "hydration": hydration.score,
            "sedentary": sit_score,
            "focus": max(0, min(100, focus)),
            "metabolism": max(0, min(100, metabolism)),
        }


# --------------------------------------------------------------------------- #
# 状态存储
# --------------------------------------------------------------------------- #
@dataclass
class HealthState:
    date: str = ""
    sit_start_ts: float = 0.0
    last_drink_ts: float = 0.0
    last_sit_reminder_ts: float = 0.0
    last_water_reminder_ts: float = 0.0
    drinks: List[Dict[str, float]] = field(default_factory=list)   # [{"ts":..,"ml":..}]
    stands: List[Dict[str, float]] = field(default_factory=list)   # [{"ts":..,"minutes":..}]
    history: Dict[str, Dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "date": self.date,
            "sit_start_ts": self.sit_start_ts,
            "last_drink_ts": self.last_drink_ts,
            "last_sit_reminder_ts": self.last_sit_reminder_ts,
            "last_water_reminder_ts": self.last_water_reminder_ts,
            "drinks": self.drinks,
            "stands": self.stands,
            "history": self.history,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> HealthState:
        def _num(key: str) -> float:
            try:
                return float(data.get(key, 0) or 0)
            except (TypeError, ValueError):
                return 0.0

        drinks = data.get("drinks") if isinstance(data.get("drinks"), list) else []
        stands = data.get("stands") if isinstance(data.get("stands"), list) else []
        history = data.get("history") if isinstance(data.get("history"), dict) else {}
        return cls(
            date=str(data.get("date") or ""),
            sit_start_ts=_num("sit_start_ts"),
            last_drink_ts=_num("last_drink_ts"),
            last_sit_reminder_ts=_num("last_sit_reminder_ts"),
            last_water_reminder_ts=_num("last_water_reminder_ts"),
            drinks=[d for d in drinks if isinstance(d, dict)],
            stands=[d for d in stands if isinstance(d, dict)],
            history={str(k): v for k, v in history.items() if isinstance(v, dict)},
        )


class HealthStore:
    """健康数据的持久化（``health.json``），带跨天自动归档。"""

    def __init__(self, path: str, now_fn=None) -> None:  # noqa: ANN001
        self.path = path
        self._now = now_fn or time.time
        self._lock = threading.RLock()
        self.state = HealthState()
        self.load()

    # ---- 读写 ------------------------------------------------------------ #
    def load(self) -> HealthState:
        with self._lock:
            data: Dict[str, object] = {}
            if os.path.exists(self.path):
                try:
                    with open(self.path, encoding="utf-8") as fh:
                        loaded = json.load(fh)
                    if isinstance(loaded, dict):
                        data = loaded
                except Exception as exc:  # noqa: BLE001
                    print(f"[health] 读取健康数据失败，已重置: {exc}")
            self.state = HealthState.from_dict(data)
            self._roll_day()
            return self.state

    def save(self) -> bool:
        with self._lock:
            try:
                directory = os.path.dirname(self.path) or "."
                os.makedirs(directory, exist_ok=True)
                tmp = f"{self.path}.tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(self.state.to_dict(), fh, ensure_ascii=False, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self.path)
                return True
            except Exception as exc:  # noqa: BLE001
                print(f"[health] 写入健康数据失败: {exc}")
                return False

    # ---- 日期滚动 -------------------------------------------------------- #
    def _today(self) -> str:
        return dt.datetime.fromtimestamp(self._now()).strftime("%Y-%m-%d")

    def _roll_day(self) -> None:
        """跨天时把昨天的数据归档进 history，并重置当天记录。"""
        today = self._today()
        if self.state.date == today:
            return
        if self.state.date:
            self.state.history[self.state.date] = {
                "intake_ml": float(self.intake_today()),
                "stands": float(len(self.state.stands)),
                "drinks": float(len(self.state.drinks)),
            }
            # 只保留最近 30 天
            keys = sorted(self.state.history.keys())
            for key in keys[:-30]:
                self.state.history.pop(key, None)
        self.state.date = today
        self.state.drinks = []
        self.state.stands = []
        self.state.sit_start_ts = self._now()
        self.state.last_drink_ts = 0.0
        self.state.last_sit_reminder_ts = 0.0
        self.state.last_water_reminder_ts = 0.0
        self.save()

    # ---- 行为 ------------------------------------------------------------ #
    def add_drink(self, ml: int, ts: Optional[float] = None) -> Dict[str, float]:
        with self._lock:
            self._roll_day()
            ml = max(1, min(3000, int(ml)))
            stamp = float(ts if ts is not None else self._now())
            entry = {"ts": stamp, "ml": float(ml)}
            self.state.drinks.append(entry)
            self.state.last_drink_ts = stamp
            self.state.last_water_reminder_ts = stamp
            self.save()
            return entry

    def stand_up(self, ts: Optional[float] = None) -> Dict[str, float]:
        with self._lock:
            self._roll_day()
            stamp = float(ts if ts is not None else self._now())
            minutes = self.sit_minutes(stamp)
            entry = {"ts": stamp, "minutes": round(minutes, 1)}
            self.state.stands.append(entry)
            self.state.sit_start_ts = stamp
            self.state.last_sit_reminder_ts = stamp
            self.save()
            return entry

    def snooze_sit(self, minutes: int, ts: Optional[float] = None) -> None:
        with self._lock:
            self.state.last_sit_reminder_ts = float(ts if ts is not None else self._now())
            self.save()

    def snooze_water(self, minutes: int, ts: Optional[float] = None) -> None:
        with self._lock:
            self.state.last_water_reminder_ts = float(ts if ts is not None else self._now())
            self.save()

    def reset_sit_timer(self, ts: Optional[float] = None) -> None:
        """离开座位 / 睡眠后重置久坐计时（不计入起身次数）。"""
        with self._lock:
            self.state.sit_start_ts = float(ts if ts is not None else self._now())
            self.save()

    def clear_today(self) -> None:
        with self._lock:
            self.state.drinks = []
            self.state.stands = []
            self.state.last_drink_ts = 0.0
            self.state.sit_start_ts = self._now()
            self.save()

    # ---- 查询 ------------------------------------------------------------ #
    def intake_today(self, now: Optional[float] = None) -> int:
        with self._lock:
            return int(sum(float(d.get("ml", 0)) for d in self.state.drinks))

    def drinks_today(self) -> List[Dict[str, float]]:
        with self._lock:
            return list(self.state.drinks)

    def stands_today(self) -> List[Dict[str, float]]:
        with self._lock:
            return list(self.state.stands)

    def sit_minutes(self, now: Optional[float] = None) -> float:
        with self._lock:
            now = float(now if now is not None else self._now())
            start = self.state.sit_start_ts or now
            return max(0.0, (now - start) / 60.0)

    def hours_since_drink(self, now: Optional[float] = None) -> float:
        with self._lock:
            if not self.state.last_drink_ts:
                return -1.0
            now = float(now if now is not None else self._now())
            return max(0.0, (now - self.state.last_drink_ts) / 3600.0)

    def hourly_intake(self) -> Dict[int, int]:
        """按小时聚合今日饮水（0-23）。"""
        with self._lock:
            out: Dict[int, int] = dict.fromkeys(range(24), 0)
            for drink in self.state.drinks:
                try:
                    hour = dt.datetime.fromtimestamp(float(drink.get("ts", 0))).hour
                except (TypeError, ValueError, OSError):
                    continue
                out[hour] = out.get(hour, 0) + int(float(drink.get("ml", 0)))
            return out

    def history(self) -> Dict[str, Dict[str, float]]:
        with self._lock:
            return dict(self.state.history)

    def streak_days(self, goal_ml: int) -> int:
        """连续达标天数（今天达标才计入）。"""
        with self._lock:
            days = 0
            if self.intake_today() >= goal_ml:
                days += 1
            cursor = dt.date.today() - dt.timedelta(days=1)
            while True:
                key = cursor.strftime("%Y-%m-%d")
                record = self.state.history.get(key)
                if not record or float(record.get("intake_ml", 0)) < goal_ml:
                    break
                days += 1
                cursor -= dt.timedelta(days=1)
            return days


# --------------------------------------------------------------------------- #
# 提醒判定（纯函数，便于测试）
# --------------------------------------------------------------------------- #
def should_remind_sit(
    sit_minutes: float,
    interval_min: int,
    last_reminder_ts: float,
    now: float,
    snooze_min: int = 10,
) -> bool:
    """是否该提醒起身。"""
    if interval_min <= 0 or sit_minutes < interval_min:
        return False
    if last_reminder_ts <= 0:
        return True
    # 上次提醒后，至少再过一个「稍后提醒」间隔才再次打扰
    return (now - last_reminder_ts) >= max(60, snooze_min * 60)


def should_remind_water(
    hours_since_drink: float,
    interval_min: int,
    last_reminder_ts: float,
    now: float,
    intake_ml: int,
    goal_ml: int,
    snooze_min: int = 15,
) -> bool:
    """是否该提醒喝水（已达标则不再打扰）。"""
    if interval_min <= 0 or intake_ml >= goal_ml:
        return False
    if hours_since_drink < 0:
        # 今天还没喝过：只要距离上次提醒超过间隔就提醒
        if last_reminder_ts <= 0:
            return True
        return (now - last_reminder_ts) >= interval_min * 60
    if hours_since_drink * 60.0 < interval_min:
        return False
    if last_reminder_ts <= 0:
        return True
    return (now - last_reminder_ts) >= max(60, snooze_min * 60)


def build_advice(status: HydrationStatus, sit_minutes: float, stands: int) -> List[str]:
    """生成一组可执行建议。"""
    tips: List[str] = []
    if status.level in ("mild", "moderate", "severe"):
        tips.append(f"现在喝 {status.advice_ml} ml 温水（约 {max(1, round(status.advice_ml / 200))} 杯）。")
    elif status.advice_ml:
        tips.append(f"可以小口补 {status.advice_ml} ml。")
    else:
        tips.append("水分状态很好，继续保持。")

    if status.hours_since_drink >= LONG_NO_DRINK_HOURS:
        tips.append(f"已经 {status.hours_since_drink:.1f} 小时没喝水了，定个闹钟吧。")
    if sit_minutes >= 45:
        tips.append(f"已连续久坐 {sit_minutes:.0f} 分钟，起身活动 2 分钟。")
    elif sit_minutes >= 25:
        tips.append("再过一会儿就该起身了，起来接杯水正好。")
    if stands == 0:
        tips.append("今天还没有起身记录，久坐会让代谢变慢。")
    if status.remaining_ml > 0:
        tips.append(f"今天还需 {status.remaining_ml} ml 才能达标，分 4-6 次喝完最舒服。")
    if status.dehydration_pct >= 2:
        tips.append("缺水时注意力、反应速度都会下降，别等口渴了才喝。")
    return tips


def format_ml(value: float) -> str:
    if value >= 1000:
        return f"{value / 1000:.1f} L"
    return f"{int(value)} ml"
