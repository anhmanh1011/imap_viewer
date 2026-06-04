import pytest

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


def test_typing_filters_account_dropdown_substring_case_insensitive(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])  # alice@gmail.com, bob@yahoo.com
    bar.set_account_filter("GMA")  # case-insensitive substring on the email
    assert bar.visible_account_count() == 1
    assert bar.visible_account_at(0).email == "alice@gmail.com"


def test_typing_in_combo_lineedit_filters_dropdown(qtbot):
    """End-to-end: real keystrokes drive the filter via the signal wiring."""
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    line_edit = bar._combo.lineEdit()
    line_edit.clear()
    qtbot.keyClicks(line_edit, "gma")
    assert bar.visible_account_count() == 1
    assert bar.visible_account_at(0).email == "alice@gmail.com"


def test_clearing_account_filter_shows_all(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("gma")
    bar.set_account_filter("")
    assert bar.visible_account_count() == 2


def test_selecting_filtered_account_emits_correct_account(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("yahoo")  # only bob@yahoo.com remains, at visible row 0
    with qtbot.waitSignal(bar.account_changed) as blocker:
        bar.select_visible_row(0)  # simulate clicking the first dropdown item
    assert blocker.args[0].email == "bob@yahoo.com"


def test_selecting_account_resets_filter(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("yahoo")
    bar.select_visible_row(0)
    assert bar.visible_account_count() == 2  # filter cleared after a pick


def test_enter_selects_first_visible_match(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("gma")
    with qtbot.waitSignal(bar.account_changed) as blocker:
        bar.submit_account_filter()  # simulate Enter in the account box
    assert blocker.args[0].email == "alice@gmail.com"


def test_submit_account_filter_without_matches_is_noop(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("nomatch-zzz")
    with qtbot.assertNotEmitted(bar.account_changed):
        bar.submit_account_filter()


def test_visible_account_at_out_of_range_raises(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("gma")  # only alice is visible
    with pytest.raises(IndexError):
        bar.visible_account_at(5)


def test_set_accounts_clears_stale_filter_text(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar._combo.lineEdit().setText("leftover search")  # simulate prior typing
    bar.set_accounts([A1, A2])  # reload
    assert bar._combo.lineEdit().text() == ""


def test_reselecting_active_account_preserves_filter(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.select_account_row(0)  # alice becomes active
    bar.set_account_filter("gma")  # user starts a new search
    with qtbot.assertNotEmitted(bar.account_changed):
        bar.select_account_row(0)  # re-pick the active account -> pure no-op
    assert bar.visible_account_count() == 1  # the typed filter survives


def test_abandoning_search_restores_active_account(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.select_account_row(0)  # alice active, box shows alice
    bar.set_account_filter("yah")  # narrow to bob, but do not pick
    bar._on_account_editing_finished()  # focus-out / Esc abandons the search
    assert bar.visible_account_count() == 2  # filter cleared
    assert bar._combo.lineEdit().text() == "alice@gmail.com"  # box restored


def test_abandoning_search_with_no_selection_clears_box(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    bar.set_account_filter("yah")  # type but never pick, no account active yet
    bar._on_account_editing_finished()
    assert bar.visible_account_count() == 2
    assert bar._combo.lineEdit().text() == ""


def test_zero_match_keystroke_preserves_typed_text(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    le = bar._combo.lineEdit()
    le.setText("zzz")
    bar._on_account_filter("zzz")  # no matches -> popup hidden
    assert bar.visible_account_count() == 0
    assert le.text() == "zzz"  # the search box is not silently wiped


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
