from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from imap_viewer.accounts.parser import Account
from imap_viewer.accounts.model import filter_accounts, status_icon, AccountListModel

A1 = Account("alice@gmail.com", "p", "h", 993, True)
A2 = Account("bob@yahoo.com", "p", "h", 993, True)


def test_filter_is_case_insensitive_substring():
    assert filter_accounts([A1, A2], "GMA") == [A1]


def test_empty_query_returns_all():
    assert filter_accounts([A1, A2], "") == [A1, A2]


def test_status_icon_returns_icon_for_each_status(qtbot):
    for status in ("idle", "connecting", "ok", "error"):
        assert isinstance(status_icon(status), QIcon)


def test_status_icon_is_cached_per_status(qtbot):
    """Repeated calls reuse one QIcon per status (no per-row reallocation)."""
    assert status_icon("ok") is status_icon("ok")


def test_status_icon_distinct_per_status(qtbot):
    assert status_icon("ok") is not status_icon("error")


def test_model_reports_row_count_and_email(qtbot):
    model = AccountListModel([A1, A2])
    assert model.rowCount() == 2
    assert model.data(model.index(0), Qt.DisplayRole) == "alice@gmail.com"


def test_model_exposes_status_as_decoration(qtbot):
    model = AccountListModel([A1])
    icon = model.data(model.index(0), Qt.DecorationRole)
    assert isinstance(icon, QIcon)


def test_model_set_status_updates_account_row(qtbot):
    model = AccountListModel([A1, A2])
    model.set_status(A1.email, "error")
    assert model.status_for(A1.email) == "error"
