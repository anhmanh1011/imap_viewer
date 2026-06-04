"""Top bar: searchable account combo (+status) + folder tabs + search box."""

from __future__ import annotations

from PySide6.QtCore import QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QTabBar,
    QWidget,
)

from imap_viewer.accounts.model import AccountListModel
from imap_viewer.accounts.parser import Account


class TopBar(QWidget):
    account_changed = Signal(object)  # Account
    folder_changed = Signal(str)
    search_submitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accounts: list[Account] = []
        self._current_email: str | None = None
        self._model = AccountListModel([])
        # A proxy sits between the account model and the combo so typing in the
        # combo filters its dropdown live (case-insensitive substring on email).
        self._proxy = QSortFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self._proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)

        self._combo = QComboBox()
        self._combo.setEditable(True)
        self._combo.setInsertPolicy(QComboBox.NoInsert)
        self._combo.setModel(self._proxy)
        self._combo.lineEdit().setPlaceholderText("Gõ để tìm tài khoản…")
        self._combo.lineEdit().textEdited.connect(self._on_account_filter)
        self._combo.lineEdit().returnPressed.connect(self.submit_account_filter)
        # Restore the box if the user types a search then walks away (Esc, Tab,
        # click elsewhere) without picking anyone, so the dropdown isn't left
        # silently narrowed for the rest of the session.
        self._combo.lineEdit().editingFinished.connect(
            self._on_account_editing_finished
        )
        self._combo.activated.connect(self.select_visible_row)

        self._tabs = QTabBar()
        self._tabs.currentChanged.connect(self._on_tab_changed)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Tìm theo người gửi, tiêu đề, nội dung…")
        self._search.returnPressed.connect(
            lambda: self.submit_search(self._search.text())
        )

        layout = QHBoxLayout(self)
        layout.addWidget(self._combo, 2)
        layout.addWidget(self._tabs, 3)
        layout.addWidget(self._search, 3)

    def set_accounts(self, accounts: list[Account]) -> None:
        self._accounts = list(accounts)
        self._current_email = None
        self._model = AccountListModel(self._accounts)
        self._proxy.setSourceModel(self._model)
        self._proxy.setFilterFixedString("")
        # Wipe any leftover search text from a previous list so the placeholder
        # shows; block signals so clearing doesn't re-trigger the filter.
        self._set_line_edit_text("")
        self._combo.setCurrentIndex(-1)  # nothing selected -> show the placeholder

    def set_account_filter(self, text: str) -> None:
        """Narrow the account dropdown to emails containing ``text``."""
        self._proxy.setFilterFixedString(text.strip())

    def visible_account_count(self) -> int:
        """Number of accounts currently passing the dropdown filter."""
        return self._proxy.rowCount()

    def visible_account_at(self, visible_row: int) -> Account:
        """Account shown at ``visible_row`` of the (possibly filtered) dropdown."""
        return self._accounts[self._to_source_row(visible_row)]

    def select_visible_row(self, visible_row: int) -> None:
        """Select the account at ``visible_row`` of the filtered dropdown."""
        source = self._proxy.mapToSource(self._proxy.index(visible_row, 0))
        if source.isValid():
            self.select_account_row(source.row())

    def submit_account_filter(self) -> None:
        """Enter in the account box: open the first matching account, if any."""
        # With the popup open the combo's own ``activated`` signal already
        # handled the Enter; running here too would re-pick row 0 and clobber an
        # arrow-key selection. Only act on a closed popup.
        if self._combo.view().isVisible():
            return
        if self._proxy.rowCount() > 0:
            self.select_visible_row(0)

    def select_account_row(self, row: int) -> None:
        """Select by source-model row (index into the full account list)."""
        if not (0 <= row < len(self._accounts)):
            return
        account = self._accounts[row]
        if account.email == self._current_email:
            return  # already active -> pure no-op (keep any in-progress search)
        # Clear the filter so the full list is restored and the combo shows the
        # picked account (not the leftover search text).
        self._proxy.setFilterFixedString("")
        self._set_line_edit_text("")
        visible = self._proxy.mapFromSource(self._model.index(row))
        self._combo.setCurrentIndex(visible.row())
        self._current_email = account.email
        self.account_changed.emit(account)

    def _to_source_row(self, visible_row: int) -> int:
        source = self._proxy.mapToSource(self._proxy.index(visible_row, 0))
        if not source.isValid():
            raise IndexError(f"visible_row {visible_row} is out of range")
        return source.row()

    def _on_account_filter(self, text: str) -> None:
        """Live-filter the dropdown as the user types and keep it open on matches."""
        self.set_account_filter(text)
        if self._proxy.rowCount() > 0:
            self._combo.showPopup()
        else:
            self._combo.hidePopup()
            # Qt clears the lineEdit when the proxy empties (rowsRemoved); put
            # the typed text back so a zero-match keystroke isn't silently wiped.
            if self._combo.lineEdit().text() != text:
                self._set_line_edit_text(text)
                self._combo.lineEdit().end(False)

    def _on_account_editing_finished(self) -> None:
        """Recover from an abandoned search (Esc / focus-out with no pick)."""
        if not self._proxy.filterRegularExpression().pattern():
            return  # nothing typed, or a selection already cleared the filter
        self._proxy.setFilterFixedString("")
        self._set_line_edit_text(self._current_email or "")

    def _set_line_edit_text(self, text: str) -> None:
        """Set the combo's text without re-triggering the ``textEdited`` filter."""
        line_edit = self._combo.lineEdit()
        line_edit.blockSignals(True)
        line_edit.setText(text)
        line_edit.blockSignals(False)

    def set_folders(self, folders: list[str]) -> None:
        self._tabs.blockSignals(True)
        while self._tabs.count():
            self._tabs.removeTab(0)
        for name in folders:
            self._tabs.addTab(name)
        self._tabs.blockSignals(False)

    def folder_count(self) -> int:
        return self._tabs.count()

    def select_folder_index(self, index: int) -> None:
        self._tabs.setCurrentIndex(index)

    def submit_search(self, query: str) -> None:
        self.search_submitted.emit(query.strip())

    def set_search_text(self, text: str) -> None:
        self._search.setText(text)

    def search_text(self) -> str:
        return self._search.text()

    def clear_search(self) -> None:
        self._search.clear()

    def set_account_status(self, email: str, status: str) -> None:
        self._model.set_status(email, status)

    def account_status(self, email: str) -> str:
        return self._model.status_for(email)

    def _on_tab_changed(self, index: int) -> None:
        if index >= 0:
            self.folder_changed.emit(self._tabs.tabText(index))
