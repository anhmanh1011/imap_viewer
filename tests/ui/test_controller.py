import pytest
from PySide6.QtCore import QObject, Signal

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.messages import Message, MessageHeader
from imap_viewer.ui.controller import MailController

A1 = Account("a@x.com", "p", "h", 993, True)
A2 = Account("b@x.com", "p", "h", 993, True)


class FakeClient:
    def __init__(self, account):
        self.account = account
    def connect(self): pass
    def list_folders(self): return ["INBOX", "Spam"]
    def list_uids(self, folder, search=None): return ["3", "2", "1"]
    def fetch_headers(self, folder, uids):
        return [MessageHeader(u, "s@x", f"subj{u}", "09:00", False) for u in uids]
    def fetch_message(self, folder, uid):
        return Message(uid, "s@x", "a@x", f"subj{uid}", "09:00", "body", "")
    def close(self): pass


class ManualWorker(QObject):
    """Worker double: queues jobs; the test runs them in a chosen order."""
    succeeded = Signal(int, object)
    failed = Signal(int, str)
    def __init__(self):
        super().__init__()
        self.jobs = {}
    def submit(self, token, fn):
        self.jobs[token] = fn
    def run(self, token):
        fn = self.jobs.pop(token)
        try:
            result = fn()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(token, str(exc))
            return
        self.succeeded.emit(token, result)
    def run_in_order(self, tokens):
        for t in tokens:
            self.run(t)


@pytest.fixture
def setup(qtbot):
    worker = ManualWorker()
    ctrl = MailController(client_factory=FakeClient, worker=worker, page_size=2)
    return ctrl, worker


def test_select_account_emits_folders_and_listing(setup, qtbot):
    ctrl, worker = setup
    folders, listing = [], []
    ctrl.folders_ready.connect(folders.extend)
    ctrl.listing_ready.connect(listing.extend)
    ctrl.select_account(A1)
    worker.run(0)
    assert folders == ["INBOX", "Spam"]
    assert [h.uid for h in listing] == ["3", "2"]  # page_size=2, newest first


def test_status_transitions_connecting_then_ok(setup):
    ctrl, worker = setup
    seen = []
    ctrl.status_changed.connect(lambda email, s: seen.append((email, s)))
    ctrl.select_account(A1)
    worker.run(0)
    assert ("a@x.com", "connecting") in seen
    assert ("a@x.com", "ok") in seen


def test_failed_connect_emits_error_and_error_status(setup):
    ctrl, worker = setup
    class Boom(FakeClient):
        def connect(self): raise RuntimeError("login failed")
    ctrl._factory = Boom  # inject failing client
    errors, statuses = [], []
    ctrl.error.connect(errors.append)
    ctrl.status_changed.connect(lambda e, s: statuses.append((e, s)))
    ctrl.select_account(A1)
    worker.run(0)
    assert "login failed" in errors[0]
    assert ("a@x.com", "error") in statuses


def test_stale_account_result_is_dropped(setup):
    ctrl, worker = setup
    listings = []
    ctrl.listing_ready.connect(lambda hs: listings.append([h.uid for h in hs]))
    ctrl.select_account(A1)  # token 0 (listing), generation 1
    # token 1 = fire-and-forget close(A1 client); token 2 = A2 listing
    ctrl.select_account(A2)  # generation 2
    worker.run_in_order([2, 0])  # newest (A2) finishes first, then the stale A1
    assert listings == [["3", "2"]]  # only the current (A2) listing applied


def test_load_more_appends_next_page_and_toggles_has_more(setup, qtbot):
    ctrl, worker = setup
    appended, has_more = [], []
    ctrl.headers_appended.connect(lambda hs: appended.append([h.uid for h in hs]))
    ctrl.has_more_changed.connect(has_more.append)
    ctrl.select_account(A1)
    worker.run(0)            # first page ["3","2"], has_more True
    ctrl.load_more()
    worker.run(1)            # next page ["1"], has_more False
    assert appended == [["1"]]
    assert has_more[-1] is False


def test_load_more_twice_before_completion_does_not_duplicate(setup, qtbot):
    ctrl, worker = setup
    appended = []
    ctrl.headers_appended.connect(lambda hs: appended.append([h.uid for h in hs]))
    ctrl.select_account(A1)
    worker.run(0)              # first page ["3","2"], _loaded=2
    ctrl.load_more()           # submits job for page ["1"]
    ctrl.load_more()           # second call must be a no-op (in-flight guard)
    # only one load-more job should have been queued (token 1); token 2 must not exist
    assert 2 not in worker.jobs
    worker.run(1)              # completes the single load-more
    assert appended == [["1"]] # page fetched exactly once, not duplicated


def test_reload_refetches_current_listing(setup):
    ctrl, worker = setup
    listings = []
    ctrl.listing_ready.connect(lambda hs: listings.append([h.uid for h in hs]))
    ctrl.select_account(A1)
    worker.run(0)              # initial listing ["3","2"]
    ctrl.reload()             # explicit refresh, same folder + search
    worker.run(1)
    assert listings == [["3", "2"], ["3", "2"]]  # listing re-emitted from page 0


def test_reload_preserves_folder_and_search(setup):
    ctrl, worker = setup
    seen = []

    class RecordingClient(FakeClient):
        def list_uids(self, folder, search=None):
            seen.append((folder, search))
            return ["3", "2", "1"]

    ctrl._factory = RecordingClient
    ctrl.select_account(A1)
    worker.run(0)
    ctrl.change_folder("Spam")
    worker.run(1)
    ctrl.search("hello")
    worker.run(2)
    seen.clear()
    ctrl.reload()
    worker.run(3)
    assert seen == [("Spam", "hello")]  # reload keeps current folder + query


def test_reload_without_client_is_noop(setup):
    ctrl, worker = setup
    ctrl.reload()  # no account selected yet
    assert worker.jobs == {}


def test_open_message_emits_message(setup):
    ctrl, worker = setup
    got = []
    ctrl.message_ready.connect(got.append)
    ctrl.select_account(A1)
    worker.run(0)
    ctrl.open_message("2")
    worker.run(1)
    assert got[0].uid == "2"


class TrackingClient(FakeClient):
    """FakeClient that counts close() calls so tests can assert logout."""
    def __init__(self, account):
        super().__init__(account)
        self.closed = 0
    def close(self):
        self.closed += 1


def _tracking_factory():
    """Factory that records every client it builds for later inspection."""
    created = []
    def factory(account):
        client = TrackingClient(account)
        created.append(client)
        return client
    return factory, created


def test_switching_account_closes_previous_client(qtbot):
    worker = ManualWorker()
    factory, created = _tracking_factory()
    ctrl = MailController(client_factory=factory, worker=worker, page_size=2)
    ctrl.select_account(A1)  # builds created[0], queues job 0 (connect/list)
    worker.run(0)
    ctrl.select_account(A2)  # builds created[1]; queues close(created[0]) + load job
    first = created[0]
    # The close() of the previous client is dispatched as a fire-and-forget job.
    close_token = next(t for t, fn in worker.jobs.items() if t != 0)
    # Run every queued job so the close job executes regardless of token order.
    for token in list(worker.jobs):
        worker.run(token)
    assert first.closed == 1
    assert close_token in (1, 2)


def test_shutdown_closes_current_client(qtbot):
    worker = ManualWorker()
    factory, created = _tracking_factory()
    ctrl = MailController(client_factory=factory, worker=worker, page_size=2)
    ctrl.select_account(A1)
    worker.run(0)
    current = created[0]
    ctrl.shutdown()
    assert current.closed == 1
    assert ctrl._client is None


def test_open_message_stale_result_is_dropped(setup):
    ctrl, worker = setup
    got = []
    ctrl.message_ready.connect(got.append)
    ctrl.select_account(A1)  # token 0, generation 1
    worker.run(0)
    ctrl.open_message("2")   # queues the open-message job at the current generation
    open_token = next(iter(worker.jobs))
    ctrl.select_account(A2)  # bumps generation -> the open result is now stale
    worker.run(open_token)   # run the stale open-message job
    assert got == []         # stale message body dropped, not emitted
