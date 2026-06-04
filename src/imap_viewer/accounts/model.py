"""Qt model + pure filtering + status-dot rendering for the account selector."""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from imap_viewer.accounts.parser import Account

StatusRole = Qt.UserRole + 1

_STATUS_COLORS = {
    "idle": "#6b7689",
    "connecting": "#f0a52e",
    "ok": "#37b24d",
    "error": "#e03131",
}


def filter_accounts(accounts: list[Account], query: str) -> list[Account]:
    """Case-insensitive substring filter on the email address."""
    q = query.strip().lower()
    if not q:
        return list(accounts)
    return [a for a in accounts if q in a.email.lower()]


# One QIcon per status, built lazily on first use (a QPixmap needs a live
# QGuiApplication, so we cannot build these at import time). The model's
# DecorationRole is queried once per visible row on every repaint/scroll, so
# reusing the icons avoids rebuilding a pixmap + painter on the UI thread.
_ICON_CACHE: dict[str, QIcon] = {}


def status_icon(status: str) -> QIcon:
    """A small colored dot representing the connection status (cached per status)."""
    icon = _ICON_CACHE.get(status)
    if icon is None:
        icon = _build_status_icon(status)
        _ICON_CACHE[status] = icon
    return icon


def _build_status_icon(status: str) -> QIcon:
    pix = QPixmap(12, 12)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(_STATUS_COLORS.get(status, _STATUS_COLORS["idle"])))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(1, 1, 10, 10)
    painter.end()
    return QIcon(pix)


class AccountListModel(QAbstractListModel):
    """Exposes accounts (email + connection status) to the combo box."""

    def __init__(self, accounts: list[Account] | None = None) -> None:
        super().__init__()
        self._accounts: list[Account] = list(accounts or [])
        self._status: dict[str, str] = {}  # email -> "idle"|"connecting"|"ok"|"error"

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._accounts)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        account = self._accounts[index.row()]
        if role == Qt.DisplayRole:
            return account.email
        if role == Qt.DecorationRole:
            return status_icon(self._status.get(account.email, "idle"))
        if role == StatusRole:
            return self._status.get(account.email, "idle")
        return None

    def account_at(self, row: int) -> Account:
        return self._accounts[row]

    def status_for(self, email: str) -> str:
        return self._status.get(email, "idle")

    def set_status(self, email: str, status: str) -> None:
        self._status[email] = status
        for row, account in enumerate(self._accounts):
            if account.email == email:
                idx = self.index(row)
                self.dataChanged.emit(idx, idx, [Qt.DecorationRole, StatusRole])
                break
