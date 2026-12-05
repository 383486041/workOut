# -*- coding: utf-8 -*-
"""关于页：版本、仓库、协议与致谢。"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout

from app.i18n import tr
from app.ui.assets import create_app_icon
from app.ui.components import Card, Chip, button
from app.ui.pages import BasePage
from app.ui.theme import ACCENT_2, TEXT, TEXT_DIM, TEXT_FAINT
from app.version import DOCS_URL, REPO_URL, __version__


class AboutPage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._build_hero()
        self._build_links()
        self._build_tech()
        self.add_stretch()

    def _build_hero(self) -> None:
        card = Card("", "", "")
        row = QHBoxLayout()
        row.setSpacing(20)
        logo = QLabel(card)
        logo.setPixmap(create_app_icon(96).pixmap(96, 96))
        row.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

        text_box = QVBoxLayout()
        text_box.setSpacing(6)
        name = QLabel(tr("app_name"), card)
        name.setStyleSheet(f"color: {TEXT}; font-size: 28px; font-weight: 700;")
        text_box.addWidget(name)
        tagline = QLabel(f"{tr('app_tagline')}  ·  v{__version__}", card)
        tagline.setStyleSheet(f"color: {ACCENT_2}; font-size: 13px; font-weight: 600;")
        text_box.addWidget(tagline)
        desc = QLabel(tr("about_desc"), card)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        text_box.addWidget(desc)
        row.addLayout(text_box, 1)
        card.add_layout(row)
        self.add(card)

    def _build_links(self) -> None:
        card = Card(tr("about_repo"), "", "external")
        row = QHBoxLayout()
        row.setSpacing(10)
        star_btn = button(tr("about_star"), "primary", "star", card)
        star_btn.clicked.connect(lambda: self._open(f"{REPO_URL}/stargazers"))
        row.addWidget(star_btn)
        repo_btn = button(tr("about_repo"), "ghost", "github", card)
        repo_btn.clicked.connect(lambda: self._open(REPO_URL))
        row.addWidget(repo_btn)
        docs_btn = button(tr("about_docs"), "ghost", "external", card)
        docs_btn.clicked.connect(lambda: self._open(DOCS_URL))
        row.addWidget(docs_btn)
        issue_btn = button(tr("about_issue"), "ghost", "alert", card)
        issue_btn.clicked.connect(lambda: self._open(f"{REPO_URL}/issues/new"))
        row.addWidget(issue_btn)
        row.addStretch(1)
        card.add_layout(row)

        license_label = QLabel(f"{tr('about_license')}：MIT", card)
        license_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        card.add(license_label)
        self.add(card)

    def _build_tech(self) -> None:
        card = Card(tr("about_tech"), "", "zap")
        row = QHBoxLayout()
        row.setSpacing(8)
        for text in ("Python 3", "PyQt6", "Win32 API", "ctypes", "OLE Drag & Drop", "UDP Discovery", "SHA-256"):
            chip = Chip(text, False, card)
            chip.setCheckable(False)
            row.addWidget(chip)
        row.addStretch(1)
        card.add_layout(row)

        thanks = QLabel(
            "灵感来自 Input Leap / Barrier / Mouse without Borders 等开源项目；"
            "图标与插画均为项目内原创矢量与美术资源。",
            card,
        )
        thanks.setWordWrap(True)
        thanks.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        card.add(thanks)
        self.add(card)

    @staticmethod
    def _open(url: str) -> None:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(url))
