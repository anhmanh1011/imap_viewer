"""Secure message preview: HTML rendered with JS off and remote content blocked.

Images are blocked per message; an explicit button opts in for the current
message only (spec §7).
"""

from __future__ import annotations

from html import escape

from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from imap_viewer.imap.messages import Message


def escape_text(text: str) -> str:
    return escape(text)


def build_preview_html(message: Message) -> str:
    header = (
        f"<div style='font-family:sans-serif;padding:12px;border-bottom:1px solid #353c4a'>"
        f"<div style='font-size:16px;font-weight:600'>{escape(message.subject)}</div>"
        f"<div style='color:#7c8aa5;font-size:12px'>{escape(message.from_)} &middot; "
        f"{escape(message.date)}</div></div>"
    )
    if message.html:
        body = message.html  # rendered with remote content + JS disabled
    else:
        body = (
            "<pre style='white-space:pre-wrap;font-family:sans-serif;padding:12px'>"
            f"{escape(message.text)}</pre>"
        )
    return f"<html><body style='margin:0;background:#1b2027;color:#c3ccdb'>{header}{body}</body></html>"


class MessagePreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current: Message | None = None

        self._show_images_btn = QPushButton("Hiển thị ảnh")
        self._show_images_btn.setEnabled(False)
        self._show_images_btn.clicked.connect(self.allow_images)

        self._view = QWebEngineView(self)
        self._harden(self._view.settings())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._show_images_btn)
        layout.addWidget(self._view)

    @staticmethod
    def _harden(settings: QWebEngineSettings) -> None:
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, False)
        settings.setAttribute(QWebEngineSettings.AutoLoadImages, False)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, False)

    def web_settings(self) -> QWebEngineSettings:
        return self._view.settings()

    def show_message(self, message: Message) -> None:
        self._current = message
        # Reset to blocked for every new message (per-message opt-in).
        self._view.settings().setAttribute(QWebEngineSettings.AutoLoadImages, False)
        self._show_images_btn.setEnabled(True)
        self._view.setHtml(build_preview_html(message))

    def allow_images(self) -> None:
        if self._current is None:
            return
        self._view.settings().setAttribute(QWebEngineSettings.AutoLoadImages, True)
        self._view.setHtml(build_preview_html(self._current))  # reload with images

    def clear(self) -> None:
        self._current = None
        self._show_images_btn.setEnabled(False)
        self._view.settings().setAttribute(QWebEngineSettings.AutoLoadImages, False)
        self._view.setHtml("")
