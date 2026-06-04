from PySide6.QtCore import QModelIndex, Qt

from imap_viewer.imap.messages import MessageHeader
from imap_viewer.ui.mail_list import MailListModel, MailListView, page_uids

H1 = MessageHeader("10", "a@x", "newest", "09:42", seen=False)
H2 = MessageHeader("9", "b@x", "older", "09:30", seen=True)


def test_page_uids_returns_next_slice():
    uids = ["10", "9", "8", "7"]
    assert page_uids(uids, loaded_count=0, page_size=2) == ["10", "9"]
    assert page_uids(uids, loaded_count=2, page_size=2) == ["8", "7"]


def test_page_uids_empty_when_exhausted():
    assert page_uids(["10"], loaded_count=1, page_size=50) == []


def test_model_append_and_rowcount(qtbot):
    model = MailListModel()
    model.append_headers([H1, H2])
    assert model.rowCount() == 2
    assert model.uid_at(0) == "10"


def test_model_reset_clears_rows(qtbot):
    model = MailListModel()
    model.append_headers([H1])
    model.reset()
    assert model.rowCount() == 0


def test_view_emits_load_more_when_button_clicked(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.set_load_more_enabled(True)
    with qtbot.waitSignal(view.load_more_requested):
        view.click_load_more()  # test helper triggers the button


def test_set_load_more_enabled_toggles_button(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.set_load_more_enabled(False)
    assert view.load_more_enabled() is False
    view.set_load_more_enabled(True)
    assert view.load_more_enabled() is True


def test_reload_disabled_by_default(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    assert view.reload_enabled() is False


def test_set_reload_enabled_toggles_button(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.set_reload_enabled(True)
    assert view.reload_enabled() is True
    view.set_reload_enabled(False)
    assert view.reload_enabled() is False


def test_view_emits_reload_when_button_clicked(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.set_reload_enabled(True)
    with qtbot.waitSignal(view.reload_requested):
        view.click_reload()  # test helper triggers the button


def test_data_displayrole_marks_unread_and_seen(qtbot):
    model = MailListModel()
    model.append_headers([H1, H2])
    row0 = model.data(model.index(0), Qt.DisplayRole)  # H1 unseen
    row1 = model.data(model.index(1), Qt.DisplayRole)  # H2 seen
    assert row0.startswith("●")
    assert not row1.startswith("●")
    assert "newest" in row0 and "older" in row1


def test_list_uses_uniform_item_sizes(qtbot):
    """Uniform item sizes let the view skip per-row size hints when scrolling."""
    view = MailListView()
    qtbot.addWidget(view)
    assert view._list.uniformItemSizes() is True


def test_data_returns_none_for_invalid_index(qtbot):
    model = MailListModel()
    assert model.data(QModelIndex(), Qt.DisplayRole) is None


def test_clicking_row_emits_uid_selected(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.list_model.append_headers([H1, H2])
    with qtbot.waitSignal(view.uid_selected) as blocker:
        view._on_clicked(view.list_model.index(0))
    assert blocker.args == ["10"]
