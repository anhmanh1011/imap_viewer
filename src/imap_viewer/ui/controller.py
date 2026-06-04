"""Coordinates account/folder/search selection with background IMAP work.

Owns the generation guard (stale listings are dropped) and routes worker
results through a single dispatch table keyed by request id (no per-call signal
connections, so no handler accumulation).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.client import ImapClient
from imap_viewer.imap.tasks import GenerationGuard
from imap_viewer.imap.worker import ImapWorker
from imap_viewer.ui.mail_list import page_uids

DEFAULT_PAGE_SIZE = 50
ClientFactory = Callable[[Account], ImapClient]


class MailController(QObject):
    folders_ready = Signal(list)       # list[str]
    listing_ready = Signal(list)       # list[MessageHeader] (replaces the list)
    headers_appended = Signal(list)    # list[MessageHeader] (load-more)
    message_ready = Signal(object)     # Message
    status_changed = Signal(str, str)  # (email, status)
    has_more_changed = Signal(bool)
    error = Signal(str)

    def __init__(
        self,
        client_factory: ClientFactory = ImapClient,
        worker: ImapWorker | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> None:
        super().__init__()
        self._factory = client_factory
        self.worker = worker or ImapWorker()
        self.generation = GenerationGuard()
        self._page_size = page_size
        self._pending: dict[int, tuple[Callable, Callable]] = {}
        self._next_id = 0

        self._client: ImapClient | None = None
        self._folder = "INBOX"
        self._search: str | None = None
        self._all_uids: list[str] = []
        self._loaded = 0
        self._loading_more = False

        self.worker.succeeded.connect(self._on_succeeded)
        self.worker.failed.connect(self._on_failed)

    # --- public API --------------------------------------------------------
    def select_account(self, account: Account) -> None:
        gen = self.generation.bump()
        self._search = None
        self._folder = "INBOX"
        self.status_changed.emit(account.email, "connecting")
        old = self._client
        if old is not None:
            # Fire-and-forget the logout I/O on the worker so it never blocks
            # the UI thread; no-op callbacks swallow any failure.
            self._submit(old.close, lambda _: None, lambda _: None)
        self._client = self._factory(account)
        client = self._client
        page = self._page_size

        def work():
            client.connect()
            folders = client.list_folders()
            uids = client.list_uids("INBOX")
            headers = client.fetch_headers("INBOX", page_uids(uids, 0, page))
            return folders, uids, headers

        def done(payload):
            if not self.generation.is_current(gen):
                return
            folders, uids, headers = payload
            self._all_uids = uids
            self._loaded = len(headers)
            self.folders_ready.emit(folders)
            self.listing_ready.emit(headers)
            self.has_more_changed.emit(self._loaded < len(uids))
            self.status_changed.emit(account.email, "ok")

        def fail(msg):
            if self.generation.is_current(gen):
                self.status_changed.emit(account.email, "error")
                self.error.emit(msg)

        self._submit(work, done, fail)

    def change_folder(self, folder: str) -> None:
        self._folder = folder
        self._search = None
        self._reload_listing()

    def search(self, query: str) -> None:
        self._search = query or None
        self._reload_listing()

    def load_more(self) -> None:
        if self._client is None:
            return
        if self._loading_more:  # one load-more in flight at a time
            return
        gen = self.generation.current  # same listing, no bump
        client = self._client
        folder = self._folder
        next_uids = page_uids(self._all_uids, self._loaded, self._page_size)
        if not next_uids:
            return

        def work():
            return client.fetch_headers(folder, next_uids)

        def done(headers):
            self._loading_more = False
            if not self.generation.is_current(gen):
                return
            self._loaded += len(headers)
            self.headers_appended.emit(headers)
            self.has_more_changed.emit(self._loaded < len(self._all_uids))

        def fail(msg):
            self._loading_more = False
            if self.generation.is_current(gen):
                self.error.emit(msg)

        self._loading_more = True
        self._submit(work, done, fail)

    def reload(self) -> None:
        """Re-fetch the current folder+search listing (explicit refresh)."""
        self._reload_listing()

    def open_message(self, uid: str) -> None:
        if self._client is None:
            return
        gen = self.generation.current
        client = self._client
        folder = self._folder

        def work():
            return client.fetch_message(folder, uid)

        def done(msg):
            if self.generation.is_current(gen):
                self.message_ready.emit(msg)

        self._submit(work, done, self._fail_current(gen))

    def shutdown(self) -> None:
        """Close the active client best-effort at app exit (event loop stopping)."""
        client = self._client
        self._client = None
        if client is not None:
            try:
                client.close()
            except Exception:  # noqa: BLE001 - best effort on shutdown
                pass

    # --- internals ---------------------------------------------------------
    def _reload_listing(self) -> None:
        if self._client is None:
            return
        gen = self.generation.bump()
        client = self._client
        folder = self._folder
        search = self._search
        page = self._page_size

        def work():
            uids = client.list_uids(folder, search)
            headers = client.fetch_headers(folder, page_uids(uids, 0, page))
            return uids, headers

        def done(payload):
            if not self.generation.is_current(gen):
                return
            uids, headers = payload
            self._all_uids = uids
            self._loaded = len(headers)
            self.listing_ready.emit(headers)
            self.has_more_changed.emit(self._loaded < len(uids))

        self._submit(work, done, self._fail_current(gen))

    def _fail_current(self, gen: int) -> Callable[[str], None]:
        def fail(msg: str) -> None:
            if self.generation.is_current(gen):
                self.error.emit(msg)
        return fail

    def _submit(self, fn: Callable, on_done: Callable, on_fail: Callable) -> None:
        rid = self._next_id
        self._next_id += 1
        self._pending[rid] = (on_done, on_fail)
        self.worker.submit(rid, fn)

    def _on_succeeded(self, rid: int, result: object) -> None:
        entry = self._pending.pop(rid, None)
        if entry is not None:
            entry[0](result)

    def _on_failed(self, rid: int, msg: str) -> None:
        entry = self._pending.pop(rid, None)
        if entry is not None:
            entry[1](msg)
