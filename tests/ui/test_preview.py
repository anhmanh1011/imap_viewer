from PySide6.QtWebEngineCore import QWebEngineSettings

from imap_viewer.imap.messages import Message
from imap_viewer.ui.preview import MessagePreview, build_preview_html, escape_text

MSG_HTML = Message("1", "s@x.com", "a@x.com", "Hi", "2026-06-04", "", "<b>hello</b>")
MSG_TEXT = Message("2", "s@x.com", "a@x.com", "Hi", "2026-06-04", "plain <body>", "")


def test_escape_text_escapes_angle_brackets():
    assert "&lt;body&gt;" in escape_text("plain <body>")


def test_build_html_includes_header_fields():
    html = build_preview_html(MSG_HTML)
    assert "s@x.com" in html and "Hi" in html and "<b>hello</b>" in html


def test_plain_text_message_is_escaped_not_injected():
    html = build_preview_html(MSG_TEXT)
    assert "plain &lt;body&gt;" in html


def test_preview_disables_javascript_and_images(qtbot):
    preview = MessagePreview()
    qtbot.addWidget(preview)
    settings = preview.web_settings()
    assert settings.testAttribute(QWebEngineSettings.JavascriptEnabled) is False
    assert settings.testAttribute(QWebEngineSettings.AutoLoadImages) is False


def test_show_images_enables_then_resets_on_next_message(qtbot):
    preview = MessagePreview()
    qtbot.addWidget(preview)
    preview.show_message(MSG_HTML)
    preview.allow_images()
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is True
    preview.show_message(MSG_TEXT)  # new message -> images blocked again
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is False


def test_clear_resets_state(qtbot):
    preview = MessagePreview()
    qtbot.addWidget(preview)
    preview.show_message(MSG_HTML)
    preview.allow_images()
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is True
    preview.clear()
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is False
    # current message is None after clear -> allow_images() is a no-op
    preview.allow_images()
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is False
