"""Dark Qt stylesheet for the whole app."""

DARK_STYLESHEET = """
QWidget { background-color: #1f2430; color: #c3ccdb; font-size: 13px; }
QLineEdit, QComboBox { background-color: #11151c; border: 1px solid #3a4253;
    border-radius: 6px; padding: 5px 9px; }
QListView { background-color: #1b2027; border: 1px solid #353c4a; border-radius: 8px; }
QListView::item:selected { background-color: #3b5bdb; color: #ffffff; }
QPushButton { background-color: #2d3340; border: none; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background-color: #3a4253; }
QPushButton:disabled { color: #5a6276; }
QTabBar::tab { background: #272e3c; padding: 6px 12px; border-radius: 6px; margin-right: 4px; }
QTabBar::tab:selected { background: #3b5bdb; color: #ffffff; }
"""
