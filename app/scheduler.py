# -*- coding: utf-8 -*-
"""提醒调度引擎。

分成两层：
* :class:`WorkSchedule` —— **纯逻辑**，无 Qt 依赖、无系统时间依赖（时间由参数传入），
  可被单元测试 / 压测以「模拟时钟」方式快进校验；
* :class:`ReminderScheduler` —— Qt 包装，负责定时器、贪睡、暂停与信号。

调度策略：
* 每秒轻量检查一次（只有几次整数比较），CPU 占用约等于 0；
* 同一时间点每天只触发一次（按 ``YYYY-MM-DD HH:MM`` 去重）；
* 允许 **补提醒**：若因系统休眠/卡顿错过了整分，只要在 ``GRACE_SECONDS`` 内仍会触发；
* 非工作日、暂停状态、今天已全部过完等状态都有明确语义。
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Set

from app.config import normalize_times, normalize_workdays
from app.i18n import tr, weekday_name

GRACE_SECONDS = 120          # 错过整分后的补提醒宽限
SCAN_DAYS = 14               # 向后扫描天数
WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def parse_hhmm(text: str) -> Optional[_dt.time]:
    try:
        hour, minute = str(text).split(":")
        return _dt.time(int(hour), int(minute))
    except Exception:  # noqa: BLE001
        return None


@dataclass(frozen=True)
class DayStatus:
    """某一时刻的「下班状态」快照。"""

    phase: str                       # working | off_work | holiday | unset
    target: Optional[_dt.datetime]   # 下一个提醒时间点（working 时有效）
    target_label: str                # "18:00"
    remaining_seconds: int           # 距离目标秒数（已过则为 0）
    overtime_seconds: int            # 超过最后一个时间点的秒数
    progress: float                  # 今日工时进度 0..1
    countdown_text: str              # "01:23:45"
    sub_text: str                    # 人类可读的补充说明

    @property
    def is_working(self) -> bool:
        return self.phase == "working"


def format_countdown(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


class WorkSchedule:
    """纯逻辑的下班时间表。"""

    def __init__(
        self,
        times: Sequence[str] = ("18:00",),
        workdays: Sequence[int] = (0, 1, 2, 3, 4),
        work_start: str = "09:00",
    ) -> None:
        self.times: List[str] = normalize_times(times)
        self.workdays: List[int] = normalize_workdays(workdays)
        self.work_start: str = work_start if parse_hhmm(work_start) else "09:00"

    # ---- 基础查询 -------------------------------------------------------- #
    def is_workday(self, moment: _dt.datetime) -> bool:
        return moment.weekday() in self.workdays

    def today_targets(self, moment: _dt.datetime) -> List[_dt.datetime]:
        """今天所有提醒时间点（datetime 列表，已排序）。"""
        out: List[_dt.datetime] = []
        for text in self.times:
            t = parse_hhmm(text)
            if t is None:
                continue
            out.append(moment.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0))
        return sorted(out)

    def match(self, moment: _dt.datetime) -> Optional[str]:
        """若 ``moment`` 落在某个提醒时间点（同一分钟）且是工作日，返回该时间字符串。"""
        if not self.is_workday(moment):
            return None
        current = moment.strftime("%H:%M")
        return current if current in self.times else None

    def next_occurrence(self, moment: _dt.datetime, *, scan_days: int = SCAN_DAYS) -> Optional[_dt.datetime]:
        """从 ``moment`` 起（含）最近的一次提醒时间。"""
        if not self.times or not self.workdays:
            return None
        for offset in range(scan_days + 1):
            day = moment.date() + _dt.timedelta(days=offset)
            if day.weekday() not in self.workdays:
                continue
            for text in self.times:
                t = parse_hhmm(text)
                if t is None:
                    continue
                candidate = _dt.datetime.combine(day, t)
                if candidate >= moment.replace(second=0, microsecond=0):
                    return candidate
        return None

    # ---- 状态快照 -------------------------------------------------------- #
    def status(self, moment: _dt.datetime) -> DayStatus:
        if not self.times:
            return DayStatus("unset", None, "", 0, 0, 0.0, "--:--:--", tr("reminder_none"))

        if not self.is_workday(moment):
            return DayStatus("holiday", None, "", 0, 0, 1.0, tr("reminder_holiday"),
                             tr("reminder_holiday_sub"))

        targets = self.today_targets(moment)
        upcoming = [t for t in targets if t > moment]
        start_t = parse_hhmm(self.work_start) or _dt.time(9, 0)
        work_start = moment.replace(hour=start_t.hour, minute=start_t.minute, second=0, microsecond=0)

        if upcoming:
            target = upcoming[0]
            remaining = int((target - moment).total_seconds())
            total = max(1.0, (target - work_start).total_seconds())
            elapsed = (moment - work_start).total_seconds()
            progress = max(0.0, min(1.0, elapsed / total))
            hours, rem = divmod(remaining, 3600)
            minutes = rem // 60
            if hours > 0:
                sub = f"{tr('reminder_remaining')} {hours}h {minutes:02d}m"
            else:
                sub = f"{tr('reminder_remaining')} {minutes}m {rem % 60:02d}s"
            return DayStatus(
                phase="working",
                target=target,
                target_label=target.strftime("%H:%M"),
                remaining_seconds=remaining,
                overtime_seconds=0,
                progress=progress,
                countdown_text=format_countdown(remaining),
                sub_text=sub,
            )

        # 今天所有时间点都已过去
        last = targets[-1]
        overtime = max(0, int((moment - last).total_seconds()))
        return DayStatus(
            phase="off_work",
            target=None,
            target_label=last.strftime("%H:%M"),
            remaining_seconds=0,
            overtime_seconds=overtime,
            progress=1.0,
            countdown_text=tr("reminder_off_work"),
            sub_text=tr("reminder_off_work_sub"),
        )

    # ---- 文案 ------------------------------------------------------------ #
    def describe_next(self, moment: _dt.datetime) -> str:
        nxt = self.next_occurrence(moment)
        if nxt is None:
            return tr("reminder_none")
        delta_days = (nxt.date() - moment.date()).days
        if delta_days == 0:
            day_label = tr("today")
        elif delta_days == 1:
            day_label = tr("tomorrow")
        else:
            day_label = nxt.strftime("%m-%d")
        return f"{day_label} ({weekday_name(nxt.weekday())}) {nxt.strftime('%H:%M')}"


# --------------------------------------------------------------------------- #
# Qt 包装
# --------------------------------------------------------------------------- #
try:  # pragma: no cover - 仅在缺少 PyQt6 的环境下走 fallback
    from PyQt6.QtCore import QObject, QTimer, pyqtSignal

    _QT_AVAILABLE = True
except Exception:  # noqa: BLE001  # pragma: no cover
    _QT_AVAILABLE = False

    class QObject:  # type: ignore[no-redef]
        def __init__(self, parent=None):  # noqa: D107
            self._parent = parent

    def pyqtSignal(*_args, **_kwargs):  # type: ignore[no-redef]
        class _Sig:
            def __init__(self):
                self._subs: List[Callable] = []

            def connect(self, cb):
                self._subs.append(cb)

            def emit(self, *args):
                for cb in list(self._subs):
                    cb(*args)

        return _Sig()

    class QTimer:  # type: ignore[no-redef]
        def __init__(self, parent=None):
            self._interval = 1000
            self._cb = None
            self._active = False

        def setInterval(self, ms):
            self._interval = ms

        @property
        def timeout(self):
            class _T:
                def __init__(self, outer):
                    self.outer = outer

                def connect(self, cb):
                    self.outer._cb = cb

            return _T(self)

        def start(self, ms=None):
            if ms is not None:
                self._interval = ms
            self._active = True

        def stop(self):
            self._active = False

        def isActive(self):
            return self._active

        def _fire(self):
            if self._cb:
                self._cb()


class ReminderScheduler(QObject):
    """带 Qt 信号的下班提醒调度器。"""

    triggered = pyqtSignal(str)   # 参数：触发原因（时间点或 "snooze"）
    tick = pyqtSignal()           # 每秒一次，供 UI 刷新

    def __init__(
        self,
        config_store=None,
        parent=None,
        *,
        now_fn: Optional[Callable[[], _dt.datetime]] = None,
        interval_ms: int = 1000,
    ) -> None:
        super().__init__(parent)
        self._cfg = config_store
        self._now = now_fn or _dt.datetime.now
        self._fired: Set[str] = set()
        self._snooze_target: Optional[_dt.datetime] = None
        self._paused = False
        self._last_tick_second: Optional[int] = None

        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._on_tick)
        self._cached_schedule: Optional[WorkSchedule] = None
        self._unsubscribe = None
        if self._cfg is not None and hasattr(self._cfg, "subscribe"):
            try:
                self._unsubscribe = self._cfg.subscribe(lambda *_args: self.reload())
            except Exception:  # noqa: BLE001
                self._unsubscribe = None

    # ---- 生命周期 -------------------------------------------------------- #
    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    @property
    def is_paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        self._paused = bool(paused)
        if self._cfg is not None:
            self._cfg.set("reminder.paused", self._paused)

    # ---- 计划 ------------------------------------------------------------ #
    def schedule(self) -> WorkSchedule:
        if self._cached_schedule is None:
            if self._cfg is None:
                self._cached_schedule = WorkSchedule()
            else:
                self._cached_schedule = WorkSchedule(
                    self._cfg.get("reminder.times", ["18:00"]),
                    self._cfg.get("reminder.workdays", [0, 1, 2, 3, 4]),
                    self._cfg.get("reminder.work_start", "09:00"),
                )
        return self._cached_schedule

    def reload(self) -> None:
        """配置变更后调用：清空缓存的计划表。"""
        self._cached_schedule = None

    # ---- 贪睡 ------------------------------------------------------------ #
    def add_snooze(self, minutes: int) -> _dt.datetime:
        minutes = max(1, min(240, int(minutes)))
        self._snooze_target = self._now() + _dt.timedelta(minutes=minutes)
        return self._snooze_target

    def cancel_snooze(self) -> None:
        self._snooze_target = None

    @property
    def snooze_target(self) -> Optional[_dt.datetime]:
        return self._snooze_target

    # ---- 核心循环 -------------------------------------------------------- #
    def _on_tick(self) -> None:
        now = self._now()
        self._prune_fired(now)
        if not self._paused:
            self._check(now)
        try:
            self.tick.emit()
        except Exception:  # noqa: BLE001  # pragma: no cover
            pass

    def poll(self) -> Optional[str]:
        """手动推进一次（测试/压测用）。返回触发原因或 None。"""
        now = self._now()
        self._prune_fired(now)
        if self._paused:
            return None
        return self._check(now)

    def _check(self, now: _dt.datetime) -> Optional[str]:
        # 1) 贪睡优先
        if self._snooze_target is not None and now >= self._snooze_target:
            self._snooze_target = None
            key = f"snooze:{now.strftime('%Y-%m-%d %H:%M:%S')}"
            self._fired.add(key)
            self.triggered.emit("snooze")
            return "snooze"

        plan = self.schedule()
        if not plan.times or not plan.workdays:
            return None
        if not plan.is_workday(now):
            return None

        # 2) 当前分钟命中
        label = plan.match(now)
        if label:
            key = f"{now.strftime('%Y-%m-%d')} {label}"
            if key not in self._fired:
                self._fired.add(key)
                self.triggered.emit(label)
                return label

        # 3) 补提醒：最近一个已过时间点仍在宽限期内
        for target in reversed(plan.today_targets(now)):
            if target <= now:
                delta = (now - target).total_seconds()
                if 0 < delta <= GRACE_SECONDS:
                    key = f"{target.strftime('%Y-%m-%d %H:%M')}"
                    if key not in self._fired:
                        self._fired.add(key)
                        self.triggered.emit(target.strftime("%H:%M"))
                        return target.strftime("%H:%M")
                break
        return None

    def _prune_fired(self, now: _dt.datetime) -> None:
        if len(self._fired) < 64:
            return
        cutoff = (now - _dt.timedelta(days=3)).strftime("%Y-%m-%d")
        self._fired = {k for k in self._fired if k.split(" ")[0] >= cutoff or k.startswith("snooze:")}

    # ---- 对外查询 -------------------------------------------------------- #
    def status(self, now: Optional[_dt.datetime] = None) -> DayStatus:
        return self.schedule().status(now or self._now())

    def next_description(self, now: Optional[_dt.datetime] = None) -> str:
        moment = now or self._now()
        if self._paused:
            return tr("reminder_paused")
        if self._snooze_target and self._snooze_target > moment:
            left = int((self._snooze_target - moment).total_seconds())
            return f"{tr('reminder_snooze')} {self._snooze_target.strftime('%H:%M:%S')} ({left}s)"
        return self.schedule().describe_next(moment)
