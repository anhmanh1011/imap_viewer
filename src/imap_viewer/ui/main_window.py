"""Main window: composes widgets + controller and connects their signals."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QSplitter, QVBoxLayout, QWidget

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.client import ImapClient
from imap_viewer.imap.messages import MessageHeader
from imap_viewer.ui.controller import MailController
from imap_viewer.ui.mail_list import MailListView
from imap_viewer.ui.preview import MessagePreview
from imap_viewer.ui.top_bar import TopBar


class MainWindow(QMainWindow):
    def __init__(
        self,
        accounts: list[Account],
        client_factory=ImapClient,
        controller: MailController | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("IMAP Viewer")
        self.controller = controller or MailController(client_factory=client_factory)

        self.top_bar = TopBar()
        self.mail_list = MailListView()
        self.preview = MessagePreview()

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.mail_list)
        splitter.addWidget(self.preview)
        splitter.setSizes([420, 580])

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self.top_bar)
        layout.addWidget(splitter, 1)
        self.setCentralWidget(central)

        self.top_bar.set_accounts(accounts)
        self._wire()

    def _wire(self) -> None:
        c = self.controller
        # view -> controller
        self.top_bar.account_changed.connect(c.select_account)
        self.top_bar.folder_changed.connect(c.change_folder)
        self.top_bar.search_submitted.connect(c.search)
        self.mail_list.uid_selected.connect(c.open_message)
        self.mail_list.load_more_requested.connect(c.load_more)
        self.mail_list.reload_requested.connect(c.reload)
        # clear the search box when switching account/folder
        self.top_bar.account_changed.connect(lambda *_: self.top_bar.clear_search())
        self.top_bar.folder_changed.connect(lambda *_: self.top_bar.clear_search())
        # controller -> view
        c.folders_ready.connect(self.top_bar.set_folders)
        # an account is connected once folders arrive -> allow manual refresh
        c.folders_ready.connect(lambda *_: self.mail_list.set_reload_enabled(True))
        c.listing_ready.connect(self._reset_list)
        c.headers_appended.connect(self.mail_list.list_model.append_headers)
        c.message_ready.connect(self.preview.show_message)
        c.status_changed.connect(self.top_bar.set_account_status)
        c.has_more_changed.connect(self.mail_list.set_load_more_enabled)
        c.error.connect(lambda msg: self.statusBar().showMessage(f"Lỗi: {msg}", 8000))

    def closeEvent(self, event):  # noqa: N802 - Qt override
        self.controller.shutdown()
        super().closeEvent(event)

    def _reset_list(self, headers: list[MessageHeader]) -> None:
        self.mail_list.list_model.reset()
        self.mail_list.list_model.append_headers(headers)
