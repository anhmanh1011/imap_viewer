from PySide6.QtCore import Qt

from imap_viewer.accounts.parser import Account
from imap_viewer.ui.top_bar import TopBar

A1 = Account("alice@gmail.com", "p", "h", 993, True)
A2 = Account("bob@yahoo.com", "p", "h", 993, True)


def test_emits_account_changed_on_selection(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    with qtbot.waitSignal(bar.account_changed) as blocker:
        bar.select_account_row(1)
    assert blocker.args[0].email == "bob@yahoo.com"


def test_selecting_same_account_twice_emits_once(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    with qtbot.waitSignal(bar.account_changed):
        bar.select_account_row(1)  # first time -> emits
    with qtbot.assertNotEmitted(bar.account_changed):
        bar.select_account_row(1)  # same account again -> no emit


def test_switching_then_back_emits_again(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.select_account_row(0)
    with qtbot.waitSignal(bar.account_changed) as blocker:
        bar.select_account_row(1)  # changed -> emits
    assert blocker.args[0].email == "bob@yahoo.com"


def test_tab_change_emits_folder_changed(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_folders(["INBOX", "Spam"])
    with qtbot.waitSignal(bar.folder_changed) as blocker:
        bar.select_folder_index(1)
    assert blocker.args == ["Spam"]


def test_completer_uses_substring_matching(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    completer = bar.completer()
    assert completer.filterMode() == Qt.MatchContains


def test_set_folders_populates_tabs(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_folders(["INBOX", "Spam"])
    assert bar.folder_count() == 2


def test_search_submit_emits_query(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    with qtbot.waitSignal(bar.search_submitted) as blocker:
        bar.submit_search("otp")
    assert blocker.args == ["otp"]


def test_clear_search_empties_box(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_search_text("otp")
    bar.clear_search()
    assert bar.search_text() == ""


def test_set_account_status_updates_model(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1])
    bar.set_account_status("alice@gmail.com", "error")
    assert bar.account_status("alice@gmail.com") == "error"
