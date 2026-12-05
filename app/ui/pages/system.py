# -*- coding: utf-8 -*-
"""系统页：自启、语言、配置导入导出与恢复默认。"""
from __future__ import annotations

from PyQt6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox

from app.autostart import is_autostart_enabled, set_autostart
from app.i18n import available_languages, set_language, tr
from app.ui.components import Card, Row, Switch, button
from app.ui.pages import BasePage
from app.ui.theme import ACCENT, TEXT_FAINT


class SystemPage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._build_general()
        self._build_config()
        self.add_stretch()
        self.refresh()

    def _build_general(self) -> None:
        card = Card(tr("nav_system"), "", "sliders")

        self.switch_autostart = Switch(is_autostart_enabled())
        self.switch_autostart.toggled.connect(self._on_autostart)
        row = Row(tr("sys_autostart"))
        row.add(self.switch_autostart)
        card.add(row)

        self.combo_language = QComboBox(card)
        for code, name in available_languages().items():
            self.combo_language.addItem(name, code)
        self.combo_language.currentIndexChanged.connect(self._on_language)
        row = Row(tr("sys_language"), tr("sys_saved_body"))
        row.add(self.combo_language)
        card.add(row)

        self.switch_minimized = Switch(bool(self.cfg.get("system.start_minimized", True)))
        self.switch_minimized.toggled.connect(lambda v: self.write("system.start_minimized", bool(v)))
        row = Row(tr("sys_minimized"))
        row.add(self.switch_minimized)
        card.add(row)

        self.switch_updates = Switch(bool(self.cfg.get("system.check_updates", True)))
        self.switch_updates.toggled.connect(lambda v: self.write("system.check_updates", bool(v)))
        row = Row(tr("sys_updates"))
        row.add(self.switch_updates)
        card.add(row)
        self.add(card)

    def _build_config(self) -> None:
        card = Card(tr("sys_export") + " / " + tr("sys_import"), "", "folder")
        row = QHBoxLayout()
        row.setSpacing(10)
        export_btn = button(tr("sys_export"), "ghost", "download", card)
        export_btn.clicked.connect(self._export)
        row.addWidget(export_btn)
        import_btn = button(tr("sys_import"), "ghost", "upload", card)
        import_btn.clicked.connect(self._import)
        row.addWidget(import_btn)
        reset_btn = button(tr("sys_reset"), "danger", "refresh", card)
        reset_btn.clicked.connect(self._reset)
        row.addWidget(reset_btn)
        row.addStretch(1)
        card.add_layout(row)

        path_label = QLabel(self.cfg.path, card)
        path_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        path_label.setWordWrap(True)
        card.add(path_label)
        self.add(card)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        self.switch_autostart.setChecked(is_autostart_enabled())
        self.switch_minimized.setChecked(bool(self.cfg.get("system.start_minimized", True)))
        self.switch_updates.setChecked(bool(self.cfg.get("system.check_updates", True)))
        code = str(self.cfg.get("system.language") or "zh_CN")
        index = self.combo_language.findData(code)
        if index >= 0:
            self.combo_language.blockSignals(True)
            self.combo_language.setCurrentIndex(index)
            self.combo_language.blockSignals(False)

    # ------------------------------------------------------------------ #
    def _on_autostart(self, enabled: bool) -> None:
        if set_autostart(bool(enabled)):
            self.write("system.autostart", bool(enabled))
        else:
            self.switch_autostart.setChecked(not enabled)

    def _on_language(self, index: int) -> None:
        code = self.combo_language.itemData(index)
        if not code:
            return
        self.write("system.language", str(code))
        set_language(str(code))
        self.ctx.notify(tr("app_name"), tr("sys_saved_body"), "globe", ACCENT)

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("sys_export"), "workout-config.json", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.cfg.export_json())
            self.ctx.notify(tr("sys_export"), path, "check")
        except OSError as exc:
            self.ctx.notify(tr("sys_export"), str(exc), "alert")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("sys_import"), "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            self.ctx.notify(tr("sys_import"), str(exc), "alert")
            return
        if self.cfg.import_json(text):
            set_language(str(self.cfg.get("system.language") or "zh_CN"))
            self.ctx.apply()
            self.refresh()
            self.ctx.notify(tr("sys_import"), tr("sys_saved_body"), "check")
        else:
            self.ctx.notify(tr("sys_import"), tr("unknown"), "alert")

    def _reset(self) -> None:
        answer = QMessageBox.question(
            self, tr("sys_reset"), tr("sys_reset_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.cfg.reset()
        set_language(str(self.cfg.get("system.language") or "zh_CN"))
        self.ctx.apply()
        self.refresh()
        self.ctx.notify(tr("sys_reset"), tr("sys_saved_body"), "refresh")
