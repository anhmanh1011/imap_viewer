"""Top bar: filterable account combo (+status) + folder tabs + search box."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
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

        self._combo = QComboBox()
        self._combo.setEditable(True)
        self._combo.setInsertPolicy(QComboBox.NoInsert)
        self._combo.setModel(self._model)
        self._combo.activated.connect(self.select_account_row)
        self._configure_completer()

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

    def _configure_completer(self) -> None:
        completer = QCompleter(self._model, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self._combo.setCompleter(completer)
        completer.activated.connect(self._on_completer_activated)

    def completer(self) -> QCompleter:
        return self._combo.completer()

    def set_accounts(self, accounts: list[Account]) -> None:
        self._accounts = list(accounts)
        self._current_email = None
        self._model = AccountListModel(self._accounts)
        self._combo.setModel(self._model)
        self._configure_completer()

    def select_account_row(self, row: int) -> None:
        if not (0 <= row < len(self._accounts)):
            return
        account = self._accounts[row]
        self._combo.setCurrentIndex(row)
        if account.email == self._current_email:
            return  # already the active account -> don't re-emit (dedupes double-fire)
        self._current_email = account.email
        self.account_changed.emit(account)

    def _on_completer_activated(self, text: str) -> None:
        for row, account in enumerate(self._accounts):
            if account.email == text:
                self.select_account_row(row)
                break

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
