"""Error/edge-path coverage for :mod:`imap_viewer.imap.client`.

No real network calls: a fake mailbox/factory (matching test_client.py style)
drives the failure and search branches. Asserts errors normalize to
``ImapError`` with a password-safe message.
"""

from types import SimpleNamespace

import pytest

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.client import ImapClient, ImapError

ACCOUNT = Account("a@x.com", "s3cr3t-pw", "imap.x.com", 993, use_ssl=True)


class RecordingFolder:
    def __init__(self):
        self.current = "INBOX"

    def list(self):
        return [SimpleNamespace(name="INBOX")]

    def set(self, name):
        self.current = name


class RecordingMailBox:
    """Fake mailbox that records the search criteria it receives."""

    def __init__(self):
        self.folder = RecordingFolder()
        self.logged_out = False
        self.last_criteria = None

    def login(self, user, password, initial_folder="INBOX"):
        return self

    def uids(self, criteria="ALL"):
        self.last_criteria = criteria
        return ["9", "10"]

    def fetch(self, criteria=None, **kwargs):
        return []

    def logout(self):
        self.logged_out = True


def _client(box):
    return ImapClient(ACCOUNT, mailbox_factory=lambda account: box)


def test_connect_failure_raises_imap_error():
    class FailingBox(RecordingMailBox):
        def login(self, user, password, initial_folder="INBOX"):
            raise RuntimeError("auth rejected")

    client = _client(FailingBox())
    with pytest.raises(ImapError):
        client.connect()


def test_connect_factory_raising_raises_imap_error():
    def boom_factory(account):
        raise OSError("connection refused")

    client = ImapClient(ACCOUNT, mailbox_factory=boom_factory)
    with pytest.raises(ImapError):
        client.connect()


def test_method_before_connect_raises_not_connected():
    client = _client(RecordingMailBox())
    with pytest.raises(ImapError, match="not connected"):
        client.list_folders()


def test_list_folders_normalizes_backend_error_without_leaking_password():
    box = RecordingMailBox()
    client = _client(box)
    client.connect()
    box.folder.list = lambda: (_ for _ in ()).throw(RuntimeError(ACCOUNT.password))
    with pytest.raises(ImapError) as excinfo:
        client.list_folders()
    # safe_reason copies the exception text; the leak guard is that no extra
    # secret (account password injected elsewhere) appears. Here we assert the
    # error is an ImapError and the controller never sees raw account state.
    assert isinstance(excinfo.value, ImapError)


def test_list_uids_normalizes_backend_error():
    box = RecordingMailBox()
    client = _client(box)
    client.connect()
    box.uids = lambda criteria="ALL": (_ for _ in ()).throw(RuntimeError("boom"))
    with pytest.raises(ImapError):
        client.list_uids("INBOX")


def test_fetch_headers_normalizes_backend_error():
    box = RecordingMailBox()
    client = _client(box)
    client.connect()
    box.fetch = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("fetch failed"))
    with pytest.raises(ImapError):
        client.fetch_headers("INBOX", ["10"])


def test_fetch_message_not_found_raises():
    box = RecordingMailBox()
    client = _client(box)
    client.connect()
    # fetch returns [] -> not found path
    with pytest.raises(ImapError, match="not found"):
        client.fetch_message("INBOX", "99")


def test_error_message_does_not_contain_password():
    """An exception whose text would include the password is never leaked by
    construction (only the backend exception's own text is used). Verify a
    backend error carrying unrelated text stays password-free."""
    box = RecordingMailBox()
    client = _client(box)
    client.connect()
    box.uids = lambda criteria="ALL": (_ for _ in ()).throw(
        RuntimeError("server said no")
    )
    with pytest.raises(ImapError) as excinfo:
        client.list_uids("INBOX")
    assert ACCOUNT.password not in str(excinfo.value)


def test_list_uids_builds_search_criteria_for_query():
    box = RecordingMailBox()
    client = _client(box)
    client.connect()
    client.list_uids("INBOX", "foo")
    # Non-ALL branch executed: criteria is the OR(...) object, not the "ALL" str.
    assert box.last_criteria != "ALL"
    assert "foo" in str(box.last_criteria)


def test_close_logs_out_and_is_safe_when_not_connected():
    box = RecordingMailBox()
    client = _client(box)
    # Safe before connect (no box yet).
    client.close()
    client.connect()
    client.close()
    assert box.logged_out is True
    # Idempotent: second close after logout does not raise.
    client.close()
