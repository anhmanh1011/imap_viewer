import pytest

from imap_viewer.accounts.parser import Account
from imap_viewer.ui.controller import MailController
from imap_viewer.ui.main_window import MainWindow
# Reuse the deterministic doubles from the controller test module.
from tests.ui.test_controller import FakeClient, ManualWorker

A1 = Account("a@x.com", "p", "h", 993, True)


@pytest.fixture
def window(qtbot):
    worker = ManualWorker()
    controller = MailController(client_factory=FakeClient, worker=worker, page_size=2)
    w = MainWindow(accounts=[A1], controller=controller)
    qtbot.addWidget(w)
    return w, worker


def test_selecting_account_loads_folders_and_headers(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    assert w.mail_list.list_model.rowCount() == 2
    assert w.top_bar.folder_count() == 2


def test_listing_reset_replaces_rows(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    # A second listing (e.g. search) must replace, not append.
    w.controller.search("subj3")
    worker.run(1)
    assert w.mail_list.list_model.rowCount() == 2


def test_opening_message_shows_preview(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    w.mail_list.uid_selected.emit("2")
    worker.run(1)
    # Preview received a message (no exception); current message is set.
    assert w.preview._current is not None


def test_account_switch_clears_search_box(window):
    w, worker = window
    w.top_bar.set_search_text("otp")
    w.top_bar.select_account_row(0)
    assert w.top_bar.search_text() == ""


def test_reload_button_enabled_after_connect(window):
    w, worker = window
    assert w.mail_list.reload_enabled() is False  # disabled until connected
    w.top_bar.select_account_row(0)
    worker.run(0)
    assert w.mail_list.reload_enabled() is True


def test_reload_button_refetches_listing(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    assert w.mail_list.list_model.rowCount() == 2
    w.mail_list.click_reload()
    worker.run(1)
    assert w.mail_list.list_model.rowCount() == 2  # refreshed, not duplicated
