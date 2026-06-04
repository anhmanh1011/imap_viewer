from imap_viewer.ui.theme import DARK_STYLESHEET


def test_stylesheet_is_nonempty_and_dark():
    assert isinstance(DARK_STYLESHEET, str)
    assert "background" in DARK_STYLESHEET.lower()
    assert len(DARK_STYLESHEET) > 50
