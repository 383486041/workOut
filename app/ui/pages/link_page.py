# -*- coding: utf-8 -*-
"""跨屏协作页：角色、配对、布局、共享项、传输列表。"""
from __future__ import annotations

import os
from typing import Dict

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr
from app.link import discovery
from app.link.files import default_receive_dir
from app.ui.components import (
    Card,
    EmptyState,
    Row,
    SegmentedControl,
    Slider,
    Switch,
    button,
    icon_pixmap,
    remember_icon,
    status_color,
)
from app.ui.pages import BasePage
from app.ui.theme import ACCENT, ACCENT_2, BORDER, SURFACE_2, TEXT, TEXT_DIM, TEXT_FAINT


def _format_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"


class LinkPage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._transfer_rows: Dict[int, Dict[str, object]] = {}
        self._devices: Dict[str, Dict[str, object]] = {}
        self._build_status()
        self._build_role()
        self._build_host()
        self._build_client()
        self._build_layout()
        self._build_share()
        self._build_transfers()
        self.add_stretch()
        self._bind_link()
        self.refresh()

    # ------------------------------------------------------------------ #
    def _bind_link(self) -> None:
        link = self.ctx.link
        if link is None:
            return
        link.state_changed.connect(self._on_state)
        link.peer_changed.connect(lambda _p: self.refresh())
        link.device_found.connect(self._on_device_found)
        link.device_lost.connect(self._on_device_lost)
        link.mode_changed.connect(lambda _m, _r: self._refresh_status())
        link.latency_changed.connect(lambda _ms: self._refresh_status())
        link.transfer_started.connect(self._on_transfer_started)
        link.transfer_progress.connect(self._on_transfer_progress)
        link.transfer_finished.connect(self._on_transfer_finished)

    # ------------------------------------------------------------------ #
    def _build_status(self) -> None:
        card = Card(tr("link_status"), tr("link_sub"), "link")
        row = QHBoxLayout()
        row.setSpacing(14)
        self.state_label = QLabel(tr("link_status_idle"), card)
        self.state_label.setStyleSheet(f"color: {TEXT}; font-size: 18px; font-weight: 700;")
        row.addWidget(self.state_label)
        self.peer_label = QLabel("", card)
        self.peer_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        row.addWidget(self.peer_label)
        row.addStretch(1)
        self.btn_grab = button(tr("link_return_hint"), "ghost", "mouse", card)
        self.btn_grab.clicked.connect(lambda: self.ctx.link and self.ctx.link.grab_back())
        row.addWidget(self.btn_grab)
        self.btn_disconnect = button(tr("link_disconnect"), "ghost", "x", card)
        self.btn_disconnect.clicked.connect(lambda: self.ctx.link and self.ctx.link.disconnect())
        row.addWidget(self.btn_disconnect)
        card.add_layout(row)

        tips = QLabel(tr("link_drag_tip") + "  ·  " + tr("link_copy_files_tip"), card)
        tips.setWordWrap(True)
        tips.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        card.add(tips)
        self.add(card)

    def _build_role(self) -> None:
        card = Card(tr("link_role"), "", "monitor")
        self.switch_enable = Switch(bool(self.cfg.get("link.enabled", False)))
        self.switch_enable.toggled.connect(self._on_enable)
        row = Row(tr("link_enable"))
        row.add(self.switch_enable)
        card.add(row)

        self.role_segmented = SegmentedControl([tr("link_role_host"), tr("link_role_client")], 0, card)
        self.role_segmented.currentChanged.connect(self._on_role)
        row = Row(tr("link_role"))
        row.add(self.role_segmented)
        card.add(row)

        self.edit_name = QLineEdit(card)
        self.edit_name.setMaximumWidth(240)
        self.edit_name.editingFinished.connect(
            lambda: self.write("link.device_name", self.edit_name.text().strip() or "PC")
        )
        row = Row(tr("link_device_name"))
        row.add(self.edit_name)
        card.add(row)
        self.add(card)

    def _build_host(self) -> None:
        self.host_card = Card(tr("link_role_host"), "", "shield")
        self.spin_port = QSpinBox(self.host_card)
        self.spin_port.setRange(1024, 65535)
        self.spin_port.valueChanged.connect(lambda v: self.write("link.port", int(v)))
        row = Row(tr("link_port"))
        row.add(self.spin_port)
        self.host_card.add(row)

        self.switch_pin = Switch(bool(self.cfg.get("link.require_pin", False)))
        self.switch_pin.toggled.connect(lambda v: self.write("link.require_pin", bool(v)))
        row = Row(tr("link_require_pin"))
        row.add(self.switch_pin)
        self.host_card.add(row)

        self.edit_pin = QLineEdit(self.host_card)
        self.edit_pin.setMaxLength(8)
        self.edit_pin.setMaximumWidth(160)
        self.edit_pin.setPlaceholderText(tr("link_pin_hint"))
        self.edit_pin.editingFinished.connect(
            lambda: self.write("link.pin", "".join(ch for ch in self.edit_pin.text() if ch.isdigit()))
        )
        row = Row(tr("link_pin"))
        row.add(self.edit_pin)
        self.host_card.add(row)

        self.ip_label = QLabel("", self.host_card)
        self.ip_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        self.ip_label.setWordWrap(True)
        self.host_card.add(self.ip_label)
        self.add(self.host_card)

    def _build_client(self) -> None:
        self.client_card = Card(tr("link_role_client"), "", "wifi")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.edit_host = QLineEdit(self.client_card)
        self.edit_host.setPlaceholderText("192.168.1.10")
        self.edit_host.editingFinished.connect(
            lambda: self.write("link.host_ip", self.edit_host.text().strip())
        )
        row.addWidget(self.edit_host, 1)
        self.spin_host_port = QSpinBox(self.client_card)
        self.spin_host_port.setRange(1024, 65535)
        self.spin_host_port.valueChanged.connect(lambda v: self.write("link.host_port", int(v)))
        row.addWidget(self.spin_host_port)
        self.btn_connect = button(tr("link_connect"), "primary", "link", self.client_card)
        self.btn_connect.clicked.connect(self._on_connect)
        row.addWidget(self.btn_connect)
        self.client_card.add_layout(row)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel(tr("link_discovered"), self.client_card)
        title.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        header.addWidget(title)
        header.addStretch(1)
        self.btn_scan = button(tr("link_discover"), "ghost", "search", self.client_card)
        self.btn_scan.clicked.connect(self._on_scan)
        header.addWidget(self.btn_scan)
        self.client_card.add_layout(header)

        self.device_box = QVBoxLayout()
        self.device_box.setSpacing(8)
        self.device_empty = EmptyState("wifi", tr("link_no_transfers"), tr("link_discover"))
        self.device_box.addWidget(self.device_empty)
        self.client_card.add_layout(self.device_box)
        self.add(self.client_card)

    def _build_layout(self) -> None:
        card = Card(tr("link_layout"), tr("link_layout_sub"), "layout")
        grid = QGridLayout()
        grid.setSpacing(8)
        self.side_buttons = {}
        positions = {"up": (0, 1), "left": (1, 0), "right": (1, 2), "down": (2, 1)}
        labels = {
            "up": tr("link_side_up"),
            "left": tr("link_side_left"),
            "right": tr("link_side_right"),
            "down": tr("link_side_down"),
        }
        for side, (r, c) in positions.items():
            btn = button(labels[side], "ghost", "", card)
            btn.setCheckable(True)
            btn.setFixedWidth(110)
            btn.clicked.connect(lambda _c=False, s=side: self._set_side(s))
            grid.addWidget(btn, r, c)
            self.side_buttons[side] = btn
        center = QLabel(card)
        center.setPixmap(icon_pixmap("monitor", ACCENT, 42))
        remember_icon(center, "monitor", ACCENT, 42)
        center.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(center, 1, 1)
        card.add_layout(grid)
        self.add(card)

    def _build_share(self) -> None:
        card = Card(tr("link_share_mouse") + " / " + tr("link_share_keyboard"), "", "mouse")
        self.share_switches = {}
        for key, label, icon_name in (
            ("share_mouse", tr("link_share_mouse"), "mouse"),
            ("share_keyboard", tr("link_share_keyboard"), "keyboard"),
            ("share_clipboard", tr("link_share_clipboard"), "clipboard"),
            ("share_files", tr("link_share_files"), "file"),
        ):
            switch = Switch(bool(self.cfg.get(f"link.{key}", True)))
            switch.toggled.connect(lambda v, k=key: self.write(f"link.{k}", bool(v)))
            row = Row(label, icon_name=icon_name)
            row.add(switch)
            card.add(row)
            self.share_switches[key] = switch

        self.slider_dwell = Slider(0, 600, 110, card)
        self.slider_dwell.valueChanged.connect(lambda v: self.write("link.dwell_ms", int(v)))
        self.dwell_value = QLabel("110 ms", card)
        self.dwell_value.setFixedWidth(64)
        self.dwell_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        row = Row(tr("link_dwell"))
        row.add(self.slider_dwell)
        row.add(self.dwell_value)
        card.add(row)

        self.dir_label = QLabel("", card)
        self.dir_label.setStyleSheet(
            f"color: {TEXT_DIM}; font-size: 12px; background: {SURFACE_2};"
            f" border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 10px;"
        )
        self.dir_label.setWordWrap(True)
        self.dir_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        browse = button(tr("browse"), "ghost", "folder", card)
        browse.clicked.connect(self._pick_dir)
        open_btn = button(tr("link_open_folder"), "ghost", "external", card)
        open_btn.clicked.connect(self._open_dir)
        row = Row(tr("link_receive_dir"))
        row.add(browse)
        row.add(open_btn)
        card.add(row)
        card.add(self.dir_label)
        self.add(card)

    def _build_transfers(self) -> None:
        card = Card(tr("link_transfers"), "", "download")
        self.transfer_box = QVBoxLayout()
        self.transfer_box.setSpacing(8)
        self.transfer_empty = EmptyState("download", tr("link_no_transfers"), tr("link_drag_tip"))
        self.transfer_box.addWidget(self.transfer_empty)
        card.add_layout(self.transfer_box)
        self.add(card)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        self.switch_enable.setChecked(bool(self.cfg.get("link.enabled", False)))
        role = str(self.cfg.get("link.role") or "host")
        self.role_segmented.set_current(0 if role == "host" else 1)
        self.host_card.setVisible(role == "host")
        self.client_card.setVisible(role == "client")

        self.edit_name.setText(str(self.cfg.get("link.device_name") or ""))
        self.spin_port.blockSignals(True)
        self.spin_port.setValue(int(self.cfg.get("link.port", 24800) or 24800))
        self.spin_port.blockSignals(False)
        self.switch_pin.setChecked(bool(self.cfg.get("link.require_pin", False)))
        self.edit_pin.setText(str(self.cfg.get("link.pin") or ""))
        ips = discovery.lan_ips()
        self.ip_label.setText(" / ".join(ips) if ips else tr("unknown"))

        self.edit_host.setText(str(self.cfg.get("link.host_ip") or ""))
        self.spin_host_port.blockSignals(True)
        self.spin_host_port.setValue(int(self.cfg.get("link.host_port", 24800) or 24800))
        self.spin_host_port.blockSignals(False)

        side = str(self.cfg.get("link.side") or "right")
        for key, btn in self.side_buttons.items():
            btn.setChecked(key == side)
            btn.setStyleSheet(
                f"QPushButton {{ border-radius: 10px; padding: 8px 14px;"
                f" background: {'rgba(91,140,255,0.22)' if key == side else SURFACE_2};"
                f" border: 1px solid {ACCENT if key == side else BORDER};"
                f" color: {TEXT if key == side else TEXT_DIM}; }}"
            )

        for key, switch in self.share_switches.items():
            switch.setChecked(bool(self.cfg.get(f"link.{key}", True)))
        dwell = int(self.cfg.get("link.dwell_ms", 110) or 110)
        self.slider_dwell.blockSignals(True)
        self.slider_dwell.setValue(dwell)
        self.slider_dwell.blockSignals(False)
        self.dwell_value.setText(f"{dwell} ms")
        receive_dir = str(self.cfg.get("link.receive_dir") or "") or default_receive_dir()
        self.dir_label.setText(receive_dir)

        self._refresh_status()
        self._refresh_devices()

    def _refresh_status(self) -> None:
        link = self.ctx.link
        if link is None:
            self.state_label.setText(tr("link_status_idle"))
            return
        state = link.state
        self.state_label.setText({
            "idle": tr("link_status_idle"),
            "waiting": tr("link_status_waiting"),
            "connecting": tr("link_status_connecting"),
            "connected": tr("link_status_connected"),
            "error": tr("link_status_error"),
        }.get(state, state))
        self.state_label.setStyleSheet(
            f"color: {status_color(state)}; font-size: 18px; font-weight: 700;"
        )
        peer = link.peer or {}
        parts = []
        if peer:
            parts.append(f"{peer.get('name', '')} ({peer.get('ip', '')})")
        conn = getattr(link.session, "_conn", None)
        if conn is not None and not conn.closed:
            parts.append(tr("link_latency", ms=int(conn.latency_ms)))
        if link.mode != "local":
            parts.append(link.mode)
        self.peer_label.setText(" · ".join(p for p in parts if p))
        self.btn_grab.setVisible(link.mode != "local")
        self.btn_disconnect.setVisible(state in ("connected", "connecting"))

    def _refresh_devices(self) -> None:
        link = self.ctx.link
        devices = link.discovered_devices() if link is not None else []
        self._devices = {d["id"]: d for d in devices}
        for index in reversed(range(self.device_box.count())):
            item = self.device_box.itemAt(index)
            widget = item.widget() if item else None
            if widget is not None and widget is not self.device_empty:
                widget.deleteLater()
        self.device_empty.setVisible(not devices)
        for device in devices:
            self.device_box.addWidget(self._make_device_row(device))

    def _make_device_row(self, device: Dict[str, object]) -> QWidget:
        row = QFrame(self)
        row.setStyleSheet(
            f"QFrame {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 10px; }}"
        )
        layout = QHBoxLayout(row)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        icon_label = QLabel(row)
        icon_label.setPixmap(icon_pixmap("monitor", ACCENT_2, 16))
        remember_icon(icon_label, "monitor", ACCENT_2, 16)
        layout.addWidget(icon_label)
        text = QLabel(f"{device.get('name', '')}  ·  {device.get('ip', '')}:{device.get('port', '')}", row)
        text.setStyleSheet(f"color: {TEXT}; font-size: 12px;")
        layout.addWidget(text)
        if device.get("pin"):
            pin_label = QLabel("PIN", row)
            pin_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
            layout.addWidget(pin_label)
        layout.addStretch(1)
        connect_btn = button(tr("link_connect"), "ghost", "link", row)
        connect_btn.clicked.connect(
            lambda _c=False, d=device: self._connect_device(d)
        )
        layout.addWidget(connect_btn)
        return row

    # ------------------------------------------------------------------ #
    def _on_state(self, _state: str) -> None:
        self._refresh_status()

    def _on_device_found(self, _device: dict) -> None:
        self._refresh_devices()

    def _on_device_lost(self, _device_id: str) -> None:
        self._refresh_devices()

    def _on_enable(self, enabled: bool) -> None:
        self.write("link.enabled", bool(enabled))
        link = self.ctx.link
        if link is None:
            return
        if enabled:
            link.start()
        else:
            link.stop()
        self._refresh_status()

    def _on_role(self, index: int) -> None:
        self.write("link.role", "host" if index == 0 else "client")
        self.refresh()
        link = self.ctx.link
        if link is not None and bool(self.cfg.get("link.enabled", False)):
            link.restart()

    def _on_connect(self) -> None:
        host = self.edit_host.text().strip()
        if not host:
            self.ctx.notify(tr("link_title"), tr("link_host_ip"), "alert")
            return
        self.write("link.host_ip", host)
        if self.ctx.link is not None:
            self.ctx.link.connect_to(host, int(self.spin_host_port.value()), str(self.cfg.get("link.pin") or ""))

    def _connect_device(self, device: Dict[str, object]) -> None:
        host = str(device.get("ip") or "")
        port = int(device.get("port") or 24800)
        self.edit_host.setText(host)
        self.write("link.host_ip", host)
        if self.ctx.link is not None:
            self.ctx.link.connect_to(host, port, str(self.cfg.get("link.pin") or ""))

    def _on_scan(self) -> None:
        if self.ctx.link is not None:
            self._refresh_devices()
            self.ctx.notify(tr("link_title"), tr("link_discover"), "search")

    def _set_side(self, side: str) -> None:
        self.write("link.side", side)
        self.refresh()

    def _pick_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("link_receive_dir"), self.dir_label.text())
        if path:
            self.write("link.receive_dir", path)
            self.refresh()

    def _open_dir(self) -> None:
        path = self.dir_label.text() or default_receive_dir()
        os.makedirs(path, exist_ok=True)
        try:
            os.startfile(path)  # noqa: S606 - Windows 打开文件夹
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ #
    def _on_transfer_started(self, transfer) -> None:  # noqa: ANN001
        if transfer is None:
            return
        row = QFrame(self)
        row.setStyleSheet(
            f"QFrame {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 10px; }}"
        )
        layout = QVBoxLayout(row)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        top = QHBoxLayout()
        icon_name = "upload" if transfer.direction == "send" else "download"
        icon_label = QLabel(row)
        transfer_color = ACCENT if transfer.direction == "send" else ACCENT_2
        icon_label.setPixmap(icon_pixmap(icon_name, transfer_color, 16))
        remember_icon(icon_label, icon_name, transfer_color, 16)
        top.addWidget(icon_label)
        name_label = QLabel(transfer.name, row)
        name_label.setStyleSheet(f"color: {TEXT}; font-size: 12px; font-weight: 600;")
        top.addWidget(name_label)
        top.addStretch(1)
        info_label = QLabel(_format_size(transfer.size), row)
        info_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 11px;")
        top.addWidget(info_label)
        cancel_btn = button("", "ghost", "x", row)
        cancel_btn.setFixedWidth(32)
        cancel_btn.clicked.connect(lambda _c=False, tid=transfer.id: self._cancel(tid))
        top.addWidget(cancel_btn)
        layout.addLayout(top)

        bar = QProgressBar(row)
        bar.setRange(0, 1000)
        bar.setValue(0)
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        bar.setStyleSheet(f"""
            QProgressBar {{ background: rgba(255,255,255,0.08); border: none; border-radius: 3px; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {ACCENT}, stop:1 {ACCENT_2});
                border-radius: 3px;
            }}
        """)
        layout.addWidget(bar)

        self.transfer_empty.setVisible(False)
        self.transfer_box.addWidget(row)
        self._transfer_rows[transfer.id] = {
            "row": row, "bar": bar, "info": info_label, "cancel": cancel_btn,
        }

    def _on_transfer_progress(self, transfer) -> None:  # noqa: ANN001
        if transfer is None:
            return
        entry = self._transfer_rows.get(transfer.id)
        if not entry:
            return
        entry["bar"].setValue(int(transfer.percent * 1000))
        entry["info"].setText(f"{_format_size(transfer.done)} / {_format_size(transfer.size)}")

    def _on_transfer_finished(self, transfer) -> None:  # noqa: ANN001
        if transfer is None:
            return
        entry = self._transfer_rows.get(transfer.id)
        if not entry:
            return
        entry["bar"].setValue(1000 if transfer.status == "done" else int(transfer.percent * 1000))
        status_text = {
            "done": tr("link_file_sent") if transfer.direction == "send" else tr("link_file_received"),
            "error": transfer.error,
            "cancelled": transfer.error or "cancelled",
        }.get(transfer.status, transfer.status)
        entry["info"].setText(status_text)
        entry["cancel"].setVisible(False)
        if transfer.status == "error":
            entry["info"].setStyleSheet("color: #F87171; font-size: 11px;")
        QTimer = __import__("PyQt6.QtCore", fromlist=["QTimer"]).QTimer
        QTimer.singleShot(6000, lambda tid=transfer.id: self._remove_transfer_row(tid))

    def _remove_transfer_row(self, transfer_id: int) -> None:
        entry = self._transfer_rows.pop(transfer_id, None)
        if entry is None:
            return
        row = entry["row"]
        row.setParent(None)
        row.deleteLater()
        if not self._transfer_rows:
            self.transfer_empty.setVisible(True)

    def _cancel(self, transfer_id: int) -> None:
        if self.ctx.link is not None:
            self.ctx.link.cancel_transfer(transfer_id)
