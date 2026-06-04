from types import SimpleNamespace

import pytest

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.client import ImapClient, _build_search

ACCOUNT = Account("a@x.com", "pw", "imap.x.com", 993, use_ssl=True)


def _uids_from_criteria(criteria) -> list[str]:
    """Extract uids from the real imap-tools ``AND(uid=...)`` the client passes.

    The criteria stringifies to e.g. ``(UID 10,9)`` — mirror how a real IMAP
    server resolves the requested uids.
    """
    text = str(criteria)
    if "UID" not in text:
        return []
    inner = text.strip("()").split("UID", 1)[1].strip()
    return [u for u in inner.split(",") if u]


class FakeFolder:
    def __init__(self):
        self.current = "INBOX"
        self.set_calls = []  # records every SELECT so tests can assert no redundancy

    def list(self):
        return [SimpleNamespace(name="INBOX"), SimpleNamespace(name="Spam")]

    def set(self, name):
        self.current = name
        self.set_calls.append(name)


class FakeMsg:
    def __init__(self, uid, subject, seen=False, html="", text="body"):
        self.uid = uid
        self.from_ = "sender@x.com"
        self.to = ("a@x.com",)
        self.subject = subject
        self.date_str = "2026-06-04 09:42"
        self.flags = ("\\Seen",) if seen else ()
        self.html = html
        self.text = text


class FakeMailBox:
    def __init__(self):
        self.folder = FakeFolder()
        self.logged_in = False
        self.fetch_calls = []
        self._msgs = {
            "10": FakeMsg("10", "newest"),
            "9": FakeMsg("9", "older", seen=True),
        }

    def login(self, user, password, initial_folder="INBOX"):
        self.logged_in = True
        return self

    def uids(self, criteria="ALL"):
        return ["9", "10"]  # imap-tools returns ascending

    def fetch(self, criteria=None, *, mark_seen=True, headers_only=False, bulk=True, **kwargs):
        self.fetch_calls.append(
            {"mark_seen": mark_seen, "headers_only": headers_only, "criteria": criteria}
        )
        # The real client builds an AND(uid=...) criteria; resolve the requested
        # uids from it, just like a real server would, and return in server
        # order (ascending) so the client must re-order to the requested order.
        requested = _uids_from_criteria(criteria)
        uids = requested or list(self._msgs)
        return [self._msgs[u] for u in sorted(uids, key=int) if u in self._msgs]

    def logout(self):
        self.logged_in = False


@pytest.fixture
def fake_box():
    return FakeMailBox()


@pytest.fixture
def client(fake_box):
    return ImapClient(ACCOUNT, mailbox_factory=lambda account: fake_box)


def test_connect_logs_in(client, fake_box):
    client.connect()
    assert fake_box.logged_in is True


def test_list_folders_returns_names_inbox_first(client):
    client.connect()
    assert client.list_folders() == ["INBOX", "Spam"]


def test_list_folders_reorders_inbox_first(client, fake_box):
    fake_box.folder.list = lambda: [
        SimpleNamespace(name="Spam"),
        SimpleNamespace(name="inbox"),
        SimpleNamespace(name="Archive"),
    ]
    client.connect()
    # INBOX-equivalent (original case) first, then the rest case-insensitively sorted.
    assert client.list_folders() == ["inbox", "Archive", "Spam"]


def test_list_uids_is_descending(client):
    client.connect()
    assert client.list_uids("INBOX") == ["10", "9"]


def test_fetch_headers_never_marks_seen(client, fake_box):
    client.connect()
    headers = client.fetch_headers("INBOX", ["10"])
    assert headers[0].uid == "10"
    assert headers[0].subject == "newest"
    assert all(call["mark_seen"] is False for call in fake_box.fetch_calls)


def test_fetch_headers_preserves_requested_order(client):
    client.connect()
    headers = client.fetch_headers("INBOX", ["10", "9"])
    assert [h.uid for h in headers] == ["10", "9"]


def test_fetch_message_never_marks_seen(client, fake_box):
    client.connect()
    msg = client.fetch_message("INBOX", "9")
    assert msg.subject == "older"
    assert all(call["mark_seen"] is False for call in fake_box.fetch_calls)


def test_same_folder_selected_once_across_list_and_fetch(client, fake_box):
    """list_uids + fetch_headers on the same folder must SELECT it only once."""
    client.connect()
    client.list_uids("INBOX")
    client.fetch_headers("INBOX", ["10"])
    assert fake_box.folder.set_calls == ["INBOX"]


def test_load_more_same_folder_skips_select(client, fake_box):
    """A follow-up fetch (load-more page) on the current folder skips re-SELECT."""
    client.connect()
    client.list_uids("INBOX")
    client.fetch_headers("INBOX", ["10"])
    fake_box.folder.set_calls.clear()
    client.fetch_headers("INBOX", ["9"])
    assert fake_box.folder.set_calls == []


def test_changing_folder_issues_new_select(client, fake_box):
    """Switching folders must issue a fresh SELECT for the new folder."""
    client.connect()
    client.list_uids("INBOX")
    client.list_uids("Spam")
    assert fake_box.folder.set_calls == ["INBOX", "Spam"]


def test_reconnect_reselects_folder(client, fake_box):
    """After close()+connect() the folder cache resets, forcing a new SELECT."""
    client.connect()
    client.list_uids("INBOX")
    client.close()
    fake_box.folder.set_calls.clear()
    client.connect()
    client.list_uids("INBOX")
    assert fake_box.folder.set_calls == ["INBOX"]


def test_build_search_all_when_empty():
    assert _build_search(None) == "ALL"
    assert _build_search("") == "ALL"
