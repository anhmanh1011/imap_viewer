"""Runs blocking IMAP work off the UI thread and reports back via signals."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from imap_viewer.imap.tasks import safe_reason


class ImapWorker(QObject):
    succeeded = Signal(int, object)  # (token, result)
    failed = Signal(int, str)        # (token, safe message)

    def __init__(self, pool: QThreadPool | None = None) -> None:
        super().__init__()
        if pool is None:
            # A private, bounded pool: IMAP work is sequential per account, so a
            # couple of threads (one in-flight op + one fire-and-forget close)
            # is plenty. Bounding it also keeps a burst of account switches from
            # opening dozens of concurrent sockets via the shared global pool.
            pool = QThreadPool()
            pool.setMaxThreadCount(2)
        self._pool = pool

    def submit(self, token: int, fn: Callable[[], Any]) -> None:
        self._pool.start(_Job(token, fn, self.succeeded, self.failed))


class _Job(QRunnable):
    def __init__(self, token, fn, succeeded, failed) -> None:
        super().__init__()
        self._token = token
        self._fn = fn
        self._succeeded = succeeded
        self._failed = failed

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001 - report safely, never crash
            self._failed.emit(self._token, safe_reason(exc))
            return
        self._succeeded.emit(self._token, result)
