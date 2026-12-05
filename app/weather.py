# -*- coding: utf-8 -*-
"""天气服务。

* 数据源：wttr.in（全球，按城市名）+ 中国城市编码接口（可选，``city_code``）；
* 后台线程拉取，绝不阻塞 UI；
* 结果落地到本地缓存（``weather.json``），断网/接口异常时使用缓存或占位数据；
* 通过 Qt 信号 ``updated`` 通知订阅者。
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

try:
    from PyQt6.QtCore import QObject, QTimer, pyqtSignal

    _QT = True
except Exception:  # noqa: BLE001  # pragma: no cover
    _QT = False

    class QObject:  # type: ignore[no-redef]
        def __init__(self, parent=None):
            self._parent = parent

    def pyqtSignal(*_a, **_k):  # type: ignore[no-redef]
        class _Sig:
            def __init__(self):
                self._subs = []

            def connect(self, cb):
                self._subs.append(cb)

            def emit(self, *args):
                for cb in list(self._subs):
                    cb(*args)

        return _Sig()

    class QTimer:  # type: ignore[no-redef]
        def __init__(self, parent=None):
            self._cb = None

        @property
        def timeout(self):
            outer = self

            class _T:
                def connect(self, cb):
                    outer._cb = cb

            return _T()

        def start(self, *_a):
            pass

        def stop(self):
            pass


PLACEHOLDER: Dict[str, Any] = {
    "city": "",
    "temp": "--",
    "temp_num": None,
    "type": "未知",
    "high": None,
    "low": None,
    "text": "天气获取中…",
    "updated_at": 0,
    "ok": False,
}


class WeatherService(QObject):
    """异步天气服务。"""

    updated = pyqtSignal(dict)

    def __init__(
        self,
        city: str = "南京浦口",
        city_code: str = "",
        cache_path: Optional[str] = None,
        refresh_minutes: int = 30,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.city = city
        self.city_code = city_code
        self.cache_path = cache_path
        self.current: Dict[str, Any] = dict(PLACEHOLDER, city=city)
        self._lock = threading.Lock()
        self._inflight = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(max(5, refresh_minutes) * 60 * 1000)

        self._load_cache()

    # ---- 对外 API -------------------------------------------------------- #
    def start(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        """异步刷新（同一时刻只允许一个请求在途）。"""
        with self._lock:
            if self._inflight:
                return
            self._inflight = True
        threading.Thread(target=self._worker, name="weather", daemon=True).start()

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.current)

    # ---- 内部 ------------------------------------------------------------ #
    def _worker(self) -> None:
        try:
            data = self._fetch()
            if data:
                self._publish(data)
        finally:
            with self._lock:
                self._inflight = False

    def _fetch(self) -> Optional[Dict[str, Any]]:
        for provider in (self._fetch_city_code, self._fetch_wttr):
            try:
                data = provider()
            except Exception:  # noqa: BLE001
                data = None
            if data:
                return data
        return None

    def _fetch_city_code(self) -> Optional[Dict[str, Any]]:
        if not self.city_code:
            return None
        url = f"http://t.weather.itboy.net/api/weather/city/{self.city_code}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (WorkOut)"})
        with urllib.request.urlopen(req, timeout=6) as resp:  # noqa: S310 - 固定可信主机
            payload = json.loads(resp.read().decode("utf-8"))
        if payload.get("status") != 200:
            return None
        info = payload["data"]
        forecast = info["forecast"][0]
        temp = _to_float(info.get("wendu"))
        return {
            "city": self.city,
            "temp": f"{info.get('wendu', '--')}℃",
            "temp_num": temp,
            "type": forecast.get("type", "未知"),
            "high": _to_float(str(forecast.get("high", "")).replace("高温", "").replace("℃", "")),
            "low": _to_float(str(forecast.get("low", "")).replace("低温", "").replace("℃", "")),
            "updated_at": int(time.time()),
            "ok": True,
        }

    def _fetch_wttr(self) -> Optional[Dict[str, Any]]:
        query = urllib.parse.quote(self.city or "")
        url = f"https://wttr.in/{query}?format=j1&lang=zh"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0 (WorkOut)"})
        with urllib.request.urlopen(req, timeout=8) as resp:  # noqa: S310 - 固定可信主机
            payload = json.loads(resp.read().decode("utf-8"))
        current = payload["current_condition"][0]
        day = payload["weather"][0]
        desc = current.get("lang_zh") or current.get("weatherDesc") or [{"value": "未知"}]
        return {
            "city": self.city,
            "temp": f"{current.get('temp_C', '--')}℃",
            "temp_num": _to_float(current.get("temp_C")),
            "type": desc[0].get("value", "未知"),
            "high": _to_float(day.get("maxtempC")),
            "low": _to_float(day.get("mintempC")),
            "updated_at": int(time.time()),
            "ok": True,
        }

    def _publish(self, data: Dict[str, Any]) -> None:
        data.setdefault("city", self.city)
        data["text"] = f"{data.get('city', '')} {data.get('type', '')} {data.get('temp', '')}".strip()
        with self._lock:
            self.current = data
        self._save_cache(data)
        try:
            self.updated.emit(dict(data))
        except Exception:  # noqa: BLE001  # pragma: no cover
            pass

    def _load_cache(self) -> None:
        if not self.cache_path or not os.path.exists(self.cache_path):
            return
        try:
            with open(self.cache_path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and data.get("city") == self.city:
                data["ok"] = False  # 缓存数据标记为非实时
                data["text"] = f"{data.get('city', '')} {data.get('type', '')} {data.get('temp', '')}".strip()
                with self._lock:
                    self.current = data
        except Exception:  # noqa: BLE001
            pass

    def _save_cache(self, data: Dict[str, Any]) -> None:
        if not self.cache_path:
            return
        try:
            os.makedirs(os.path.dirname(self.cache_path) or ".", exist_ok=True)
            with open(self.cache_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
        except Exception:  # noqa: BLE001
            pass


def _to_float(value: Any) -> Optional[float]:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None
