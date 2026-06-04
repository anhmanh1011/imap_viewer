"""Message list: model + composite view (list + load-more) + pagination helper."""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListView,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from imap_viewer.imap.messages import MessageHeader


def page_uids(all_uids: list[str], loaded_count: int, page_size: int) -> list[str]:
    """Return the next page of uids after ``loaded_count`` already shown."""
    return all_uids[loaded_count : loaded_count + page_size]


class MailListModel(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self._rows: list[MessageHeader] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        h = self._rows[index.row()]
        if role == Qt.DisplayRole:
            mark = "" if h.seen else "● "
            return f"{mark}{h.from_} — {h.subject}  ·  {h.date}"
        return None

    def append_headers(self, headers: list[MessageHeader]) -> None:
        if not headers:
            return
        start = len(self._rows)
        self.beginInsertRows(QModelIndex(), start, start + len(headers) - 1)
        self._rows.extend(headers)
        self.endInsertRows()

    def reset(self) -> None:
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()

    def uid_at(self, row: int) -> str:
        return self._rows[row].uid


class MailListView(QWidget):
    uid_selected = Signal(str)
    load_more_requested = Signal()
    reload_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = MailListModel()
        self._list = QListView()
        self._list.setModel(self._model)
        # Every row renders as a single same-height line, so let the view assume
        # a uniform row height: it skips per-row sizeHint calls while scrolling.
        self._list.setUniformItemSizes(True)
        self._list.clicked.connect(self._on_clicked)

        self._reload_btn = QPushButton("⟳ Tải lại")
        self._reload_btn.setEnabled(False)
        self._reload_btn.clicked.connect(self.reload_requested)

        self._more_btn = QPushButton("Tải thêm")
        self._more_btn.setEnabled(False)
        self._more_btn.clicked.connect(self.load_more_requested)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(self._reload_btn)
        header.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(header)
        layout.addWidget(self._list, 1)
        layout.addWidget(self._more_btn)

    @property
    def list_model(self) -> MailListModel:
        return self._model

    def set_load_more_enabled(self, enabled: bool) -> None:
        self._more_btn.setEnabled(enabled)

    def load_more_enabled(self) -> bool:
        return self._more_btn.isEnabled()

    def click_load_more(self) -> None:
        self._more_btn.click()

    def set_reload_enabled(self, enabled: bool) -> None:
        self._reload_btn.setEnabled(enabled)

    def reload_enabled(self) -> bool:
        return self._reload_btn.isEnabled()

    def click_reload(self) -> None:
        self._reload_btn.click()

    def _on_clicked(self, index: QModelIndex) -> None:
        self.uid_selected.emit(self._model.uid_at(index.row()))
