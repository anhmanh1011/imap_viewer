# IMAP Viewer Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a read-only Windows desktop app (Python + PySide6) that loads many IMAP accounts from a `.txt` file and lets the user view and search email per account.

**Architecture:** Four layers. `accounts/` parses and models the credential file (pure logic, no I/O). `imap/` wraps all network I/O behind a small client and runs it on background threads. `ui/controller.py` coordinates selection → background work → view updates and owns the generation token for safe cancellation (no widget construction, so it is unit-testable). `ui/` widgets (Layout C: top bar + two columns, dark theme) only render and emit signals. Spec: `docs/superpowers/specs/2026-06-04-imap-viewer-design.md`.

**Tech Stack:** Python 3.11+, PySide6 (Qt6, incl. QtWebEngine), `imap-tools` (IMAP/MIME), pytest + pytest-qt + pytest-cov.

---

## File Structure

| File | Responsibility |
|------|----------------|
| `pyproject.toml` | Project metadata, deps, pytest/ruff/mypy config |
| `src/imap_viewer/__init__.py` | Package marker + version |
| `src/imap_viewer/__main__.py` | Entry point: pick file, build QApplication + MainWindow |
| `src/imap_viewer/accounts/parser.py` | `Account` dataclass + `parse_accounts(text)` → `ParseResult` (pure) |
| `src/imap_viewer/accounts/model.py` | `AccountListModel` (Qt) + filtering + status-dot rendering |
| `src/imap_viewer/imap/messages.py` | `MessageHeader` + `Message` dataclasses (pure data) |
| `src/imap_viewer/imap/client.py` | `ImapClient`: connect/list folders/list uids/fetch headers/fetch message (read-only, injectable mailbox factory) |
| `src/imap_viewer/imap/tasks.py` | `GenerationGuard` (cancellation logic, no Qt) |
| `src/imap_viewer/imap/worker.py` | `ImapWorker` (QObject + QThreadPool) running client calls off the UI thread, emitting signals |
| `src/imap_viewer/ui/theme.py` | Dark Qt stylesheet |
| `src/imap_viewer/ui/preview.py` | `MessagePreview`: QWebEngineView, remote/JS blocked, per-message "show images" opt-in |
| `src/imap_viewer/ui/mail_list.py` | `MailListView` (list + "load more") + `MailListModel` + `page_uids` |
| `src/imap_viewer/ui/top_bar.py` | `TopBar`: filterable account combo (+status dot) + folder tabs + search box |
| `src/imap_viewer/ui/controller.py` | `MailController`: coordinates worker + generation guard; pure of widget construction |
| `src/imap_viewer/ui/main_window.py` | `MainWindow`: composes widgets + controller, connects signals |
| `tests/...` | Mirrors `src/` |

---

## Chunk 1: Foundations (scaffold + parser + account model)

### Task 1: Project scaffold

**Files:**
- Create: `pyproject.toml`
- Create: `src/imap_viewer/__init__.py`
- Create: `tests/__init__.py`, `tests/conftest.py`

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "imap-viewer"
version = "0.1.0"
description = "Read-only multi-account IMAP viewer"
requires-python = ">=3.11"
dependencies = [
    "PySide6>=6.6",
    "imap-tools>=1.5",
]

[project.optional-dependencies]
dev = ["pytest>=7.4", "pytest-qt>=4.2", "pytest-cov>=4.1", "ruff>=0.1", "mypy>=1.5", "pyinstaller>=6.0"]

[project.scripts]
imap-viewer = "imap_viewer.__main__:main"

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "--cov=imap_viewer --cov-report=term-missing"
qt_api = "pyside6"

[tool.ruff]
line-length = 100
```

- [ ] **Step 2: Create `src/imap_viewer/__init__.py`**

```python
"""Read-only multi-account IMAP viewer."""

__version__ = "0.1.0"
```

- [ ] **Step 3: Create empty `tests/__init__.py` and `tests/conftest.py`**

`tests/conftest.py`:
```python
"""Shared pytest fixtures."""
```

- [ ] **Step 4: Install in editable mode and verify**

Run (Windows PowerShell):
```powershell
python -m venv .venv; .\.venv\Scripts\python -m pip install -e ".[dev]"
```
Expected: installs PySide6, imap-tools, dev tools without error.

- [ ] **Step 5: Verify the package imports**

Run: `.\.venv\Scripts\python -c "import imap_viewer; print(imap_viewer.__version__)"`
Expected: prints `0.1.0`

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml src/imap_viewer/__init__.py tests/
git commit -m "chore: scaffold imap-viewer project"
```

---

### Task 2: Account dataclass + file parser

**Files:**
- Create: `src/imap_viewer/accounts/__init__.py` (empty)
- Create: `src/imap_viewer/accounts/parser.py`
- Test: `tests/accounts/test_parser.py` (+ `tests/accounts/__init__.py`)

The parser is pure (string in → data out). Splitting rule (from the spec): split each line on `:`; the password may contain `:`, so take `email = tokens[0]`, `port = tokens[-1]`, `host = tokens[-2]`, `password = ":".join(tokens[1:-2])`. Transport rule: `use_ssl = (port != 143)`.

- [ ] **Step 1: Write the failing tests**

`tests/accounts/test_parser.py`:
```python
import pytest

from imap_viewer.accounts.parser import Account, parse_accounts


def test_parses_a_simple_line():
    result = parse_accounts("alice@example.com:secret:imap.example.com:993")
    assert result.accounts == [
        Account("alice@example.com", "secret", "imap.example.com", 993, use_ssl=True)
    ]
    assert result.skipped_lines == []
    assert result.duplicates_removed == 0


def test_password_may_contain_colons():
    result = parse_accounts("bob@x.com:pa:ss:wo:rd:imap.x.com:143")
    acc = result.accounts[0]
    assert acc.password == "pa:ss:wo:rd"
    assert acc.host == "imap.x.com"
    assert acc.port == 143
    assert acc.use_ssl is False  # 143 -> STARTTLS


def test_non_143_port_uses_ssl():
    result = parse_accounts("c@x.com:p:imap.x.com:1993")
    assert result.accounts[0].use_ssl is True


def test_blank_and_whitespace_lines_are_ignored():
    result = parse_accounts("\n   \n a@x.com:p:h:993 \n")
    assert len(result.accounts) == 1
    assert result.skipped_lines == []


def test_malformed_lines_are_reported_not_raised():
    text = "good@x.com:p:h:993\nnotenoughfields\nb@x.com:p:h:notaport"
    result = parse_accounts(text)
    assert len(result.accounts) == 1
    assert result.skipped_lines == [2, 3]  # 1-based line numbers


def test_duplicate_emails_first_wins():
    text = "a@x.com:p1:h1:993\na@x.com:p2:h2:993"
    result = parse_accounts(text)
    assert len(result.accounts) == 1
    assert result.accounts[0].password == "p1"
    assert result.duplicates_removed == 1


def test_repr_hides_password():
    acc = Account("a@x.com", "topsecret", "h", 993, use_ssl=True)
    assert "topsecret" not in repr(acc)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python -m pytest tests/accounts/test_parser.py -v`
Expected: FAIL — `ModuleNotFoundError: imap_viewer.accounts.parser`

- [ ] **Step 3: Write the implementation**

`src/imap_viewer/accounts/parser.py`:
```python
"""Parse the credential .txt file into Account objects (pure, no I/O)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Account:
    """One IMAP account. The password is kept in memory only — never logged."""

    email: str
    password: str
    host: str
    port: int
    use_ssl: bool

    def __repr__(self) -> str:  # never leak the password
        return f"Account(email={self.email!r}, host={self.host!r}, port={self.port})"


@dataclass
class ParseResult:
    accounts: list[Account] = field(default_factory=list)
    skipped_lines: list[int] = field(default_factory=list)
    duplicates_removed: int = 0


def parse_accounts(text: str) -> ParseResult:
    """Parse credential lines of the form ``mail:pass:host:port``.

    Password may itself contain ``:`` — host/port are taken from the end.
    Blank lines are ignored; malformed lines are recorded in ``skipped_lines``
    (1-based) rather than raising. Duplicate emails keep the first occurrence.
    """
    result = ParseResult()
    seen: set[str] = set()
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        account = _parse_line(line)
        if account is None:
            result.skipped_lines.append(lineno)
            continue
        if account.email in seen:
            result.duplicates_removed += 1
            continue
        seen.add(account.email)
        result.accounts.append(account)
    return result


def _parse_line(line: str) -> Account | None:
    tokens = line.split(":")
    if len(tokens) < 4:
        return None
    email = tokens[0].strip()
    host = tokens[-2].strip()
    port_str = tokens[-1].strip()
    password = ":".join(tokens[1:-2])
    if not email or not host or not port_str.isdigit():
        return None
    port = int(port_str)
    return Account(email=email, password=password, host=host, port=port, use_ssl=port != 143)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.\.venv\Scripts\python -m pytest tests/accounts/test_parser.py -v`
Expected: PASS (7 passed)

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/accounts/ tests/accounts/
git commit -m "feat(accounts): parse credential file into Account list"
```

---

### Task 3: Account list model with filtering + status

**Files:**
- Create: `src/imap_viewer/accounts/model.py`
- Test: `tests/accounts/test_model.py`

`AccountListModel` is a `QAbstractListModel` exposing accounts to the combo box. It carries a per-account connection status and renders it as a colored dot via `Qt.DecorationRole`. A pure `filter_accounts(accounts, query)` helper (case-insensitive substring on email) keeps the filtering logic testable without Qt.

- [ ] **Step 1: Write the failing tests**

`tests/accounts/test_model.py`:
```python
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from imap_viewer.accounts.parser import Account
from imap_viewer.accounts.model import filter_accounts, status_icon, AccountListModel

A1 = Account("alice@gmail.com", "p", "h", 993, True)
A2 = Account("bob@yahoo.com", "p", "h", 993, True)


def test_filter_is_case_insensitive_substring():
    assert filter_accounts([A1, A2], "GMA") == [A1]


def test_empty_query_returns_all():
    assert filter_accounts([A1, A2], "") == [A1, A2]


def test_status_icon_returns_icon_for_each_status(qtbot):
    for status in ("idle", "connecting", "ok", "error"):
        assert isinstance(status_icon(status), QIcon)


def test_model_reports_row_count_and_email(qtbot):
    model = AccountListModel([A1, A2])
    assert model.rowCount() == 2
    assert model.data(model.index(0), Qt.DisplayRole) == "alice@gmail.com"


def test_model_exposes_status_as_decoration(qtbot):
    model = AccountListModel([A1])
    icon = model.data(model.index(0), Qt.DecorationRole)
    assert isinstance(icon, QIcon)


def test_model_set_status_updates_account_row(qtbot):
    model = AccountListModel([A1, A2])
    model.set_status(A1.email, "error")
    assert model.status_for(A1.email) == "error"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python -m pytest tests/accounts/test_model.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Write the implementation**

`src/imap_viewer/accounts/model.py`:
```python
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


def status_icon(status: str) -> QIcon:
    """A small colored dot representing the connection status."""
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.\.venv\Scripts\python -m pytest tests/accounts/test_model.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/accounts/model.py tests/accounts/test_model.py
git commit -m "feat(accounts): account list model + filtering + status dot"
```

---

## Chunk 2: IMAP layer

### Task 4: Message dataclasses + IMAP client

**Files:**
- Create: `src/imap_viewer/imap/__init__.py` (empty)
- Create: `src/imap_viewer/imap/messages.py`
- Create: `src/imap_viewer/imap/client.py`
- Test: `tests/imap/test_client.py` (+ `tests/imap/__init__.py`)

`ImapClient` takes a `mailbox_factory` callable so tests inject a fake mailbox — no real network. The default factory builds an `imap-tools` `MailBox`/`MailBoxTls` from the account.

UIDs are listed once and returned **descending** (newest first). Pagination = the caller slices the UID list and asks for that page's headers. All fetches use `mark_seen=False` (BODY.PEEK) to stay non-intrusive.

- [ ] **Step 1: Write `messages.py`**

```python
"""Pure data carriers for IMAP messages."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MessageHeader:
    uid: str
    from_: str
    subject: str
    date: str  # ISO-ish display string
    seen: bool


@dataclass(frozen=True)
class Message:
    uid: str
    from_: str
    to: str
    subject: str
    date: str
    text: str
    html: str  # empty string if none
```

- [ ] **Step 2: Write the failing tests with a fake mailbox**

`tests/imap/test_client.py`:
```python
from types import SimpleNamespace

import pytest

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.client import ImapClient, _build_search, _safe_reason

ACCOUNT = Account("a@x.com", "pw", "imap.x.com", 993, use_ssl=True)


class FakeFolder:
    def __init__(self):
        self.current = "INBOX"
    def list(self):
        return [SimpleNamespace(name="INBOX"), SimpleNamespace(name="Spam")]
    def set(self, name):
        self.current = name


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
    def fetch(self, criteria=None, *, uid_list=None, mark_seen=True, headers_only=False, bulk=True):
        self.fetch_calls.append({"mark_seen": mark_seen, "headers_only": headers_only, "uid_list": uid_list})
        uids = uid_list or list(self._msgs)
        return [self._msgs[u] for u in uids if u in self._msgs]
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


def test_build_search_all_when_empty():
    assert _build_search(None) == "ALL"
    assert _build_search("") == "ALL"


def test_safe_reason_is_short_single_line():
    reason = _safe_reason(RuntimeError("bad login\nsecret-trace-line"))
    assert reason == "bad login"
    assert len(reason) <= 200
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `.\.venv\Scripts\python -m pytest tests/imap/test_client.py -v`
Expected: FAIL — module not found

- [ ] **Step 4: Write the implementation**

`src/imap_viewer/imap/client.py`:
```python
"""Read-only IMAP client wrapping imap-tools.

All network calls live here. A ``mailbox_factory`` is injected so tests can
substitute a fake mailbox. Every fetch uses ``mark_seen=False`` (BODY.PEEK) so
viewing a message never changes server state.
"""

from __future__ import annotations

from collections.abc import Callable

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.messages import Message, MessageHeader

MailboxFactory = Callable[[Account], object]


def _default_factory(account: Account) -> object:
    from imap_tools import MailBox, MailBoxTls

    cls = MailBox if account.use_ssl else MailBoxTls
    return cls(account.host, account.port)


class ImapError(Exception):
    """Raised on connection/login/fetch failure (message is safe to show)."""


class ImapClient:
    def __init__(self, account: Account, mailbox_factory: MailboxFactory = _default_factory) -> None:
        self._account = account
        self._factory = mailbox_factory
        self._box: object | None = None

    def connect(self) -> None:
        try:
            box = self._factory(self._account)
            box.login(self._account.email, self._account.password, initial_folder="INBOX")
            self._box = box
        except Exception as exc:  # noqa: BLE001 - normalize to a safe error
            raise ImapError(_safe_reason(exc)) from exc

    def list_folders(self) -> list[str]:
        names = [f.name for f in self._mailbox().folder.list()]
        names.sort(key=lambda n: (n.upper() != "INBOX", n.lower()))
        return names

    def list_uids(self, folder: str, search: str | None = None) -> list[str]:
        box = self._mailbox()
        box.folder.set(folder)
        criteria = _build_search(search)
        uids = box.uids(criteria)
        return list(reversed(uids))  # newest first

    def fetch_headers(self, folder: str, uids: list[str]) -> list[MessageHeader]:
        if not uids:
            return []
        box = self._mailbox()
        box.folder.set(folder)
        msgs = box.fetch(uid_list=uids, mark_seen=False, headers_only=True, bulk=True)
        by_uid = {str(m.uid): _to_header(m) for m in msgs}
        return [by_uid[u] for u in uids if u in by_uid]

    def fetch_message(self, folder: str, uid: str) -> Message:
        box = self._mailbox()
        box.folder.set(folder)
        msgs = list(box.fetch(uid_list=[uid], mark_seen=False, headers_only=False, bulk=False))
        if not msgs:
            raise ImapError("Message not found")
        return _to_message(msgs[0])

    def close(self) -> None:
        if self._box is not None:
            try:
                self._box.logout()
            except Exception:  # noqa: BLE001 - best effort
                pass
            self._box = None

    def _mailbox(self) -> object:
        if self._box is None:
            raise ImapError("Not connected")
        return self._box


def _build_search(search: str | None):
    if not search:
        return "ALL"
    from imap_tools import OR

    return OR(from_=search, subject=search, text=search)


def _to_header(m) -> MessageHeader:
    return MessageHeader(
        uid=str(m.uid),
        from_=m.from_ or "",
        subject=m.subject or "(no subject)",
        date=getattr(m, "date_str", "") or "",
        seen="\\Seen" in (m.flags or ()),
    )


def _to_message(m) -> Message:
    return Message(
        uid=str(m.uid),
        from_=m.from_ or "",
        to=", ".join(m.to or ()),
        subject=m.subject or "(no subject)",
        date=getattr(m, "date_str", "") or "",
        text=m.text or "",
        html=m.html or "",
    )


def _safe_reason(exc: Exception) -> str:
    """A short, non-sensitive reason string (never includes the password)."""
    text = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
    return text[:200]
```

> **Implementer note (imap-tools API):** `imap-tools` `fetch()` accepts criteria positionally, not via `uid_list=`. Keep the fake mailbox and the real call in sync — if the installed `imap-tools` signature differs, adapt `fetch_headers`/`fetch_message` to build `AND(uid=...)` criteria via `imap_tools.A`, and update `FakeMailBox.fetch` to match. The behavioral contract the tests lock in is: **headers fetched without marking seen, results ordered to match the requested uid list.** Before starting Chunk 3, run one real-account smoke fetch (`python -c "..."` against a test mailbox) to confirm the real `fetch()` signature, since every client test uses the fake.

- [ ] **Step 5: Run tests to verify they pass**

Run: `.\.venv\Scripts\python -m pytest tests/imap/test_client.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/imap_viewer/imap/ tests/imap/
git commit -m "feat(imap): read-only IMAP client + message types"
```

---

### Task 5: Generation guard + background worker

**Files:**
- Create: `src/imap_viewer/imap/tasks.py`
- Create: `src/imap_viewer/imap/worker.py`
- Test: `tests/imap/test_tasks.py`, `tests/imap/test_worker.py`

`GenerationGuard` is pure cancellation logic (no Qt): every new selection bumps a counter; a result tagged with an old generation is dropped. `ImapWorker` runs callables on a `QThreadPool` and emits Qt signals carrying a token (used by the controller as a request id).

- [ ] **Step 1: Write the failing test for `GenerationGuard`**

`tests/imap/test_tasks.py`:
```python
from imap_viewer.imap.tasks import GenerationGuard


def test_current_generation_starts_at_zero():
    g = GenerationGuard()
    assert g.current == 0


def test_bump_increments_and_returns_new_generation():
    g = GenerationGuard()
    assert g.bump() == 1
    assert g.bump() == 2
    assert g.current == 2


def test_is_current_only_true_for_latest():
    g = GenerationGuard()
    token = g.bump()
    assert g.is_current(token) is True
    g.bump()
    assert g.is_current(token) is False
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/imap/test_tasks.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `tasks.py`**

```python
"""Pure helpers shared by the controller/worker (no Qt, fully unit-testable)."""

from __future__ import annotations


class GenerationGuard:
    """Tracks the latest selection so stale background results can be dropped."""

    def __init__(self) -> None:
        self._current = 0

    @property
    def current(self) -> int:
        return self._current

    def bump(self) -> int:
        self._current += 1
        return self._current

    def is_current(self, generation: int) -> bool:
        return generation == self._current
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/imap/test_tasks.py -v`
Expected: PASS

- [ ] **Step 5: Write the failing worker test**

`ImapWorker` exposes `submit(token, fn)` which runs `fn()` in a thread and emits `succeeded(token, result)` or `failed(token, message)`.

`tests/imap/test_worker.py`:
```python
from imap_viewer.imap.worker import ImapWorker


def test_worker_emits_result_with_token(qtbot):
    worker = ImapWorker()
    with qtbot.waitSignal(worker.succeeded, timeout=2000) as blocker:
        worker.submit(7, lambda: 21)
    assert blocker.args == [7, 21]


def test_worker_emits_failure_with_safe_message(qtbot):
    worker = ImapWorker()

    def boom():
        raise RuntimeError("kaboom")

    with qtbot.waitSignal(worker.failed, timeout=2000) as blocker:
        worker.submit(3, boom)
    assert blocker.args[0] == 3
    assert "kaboom" in blocker.args[1]
```

- [ ] **Step 6: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/imap/test_worker.py -v`
Expected: FAIL — module not found

- [ ] **Step 7: Implement `worker.py`**

```python
"""Runs blocking IMAP work off the UI thread and reports back via signals."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class ImapWorker(QObject):
    succeeded = Signal(int, object)  # (token, result)
    failed = Signal(int, str)        # (token, safe message)

    def __init__(self, pool: QThreadPool | None = None) -> None:
        super().__init__()
        self._pool = pool or QThreadPool.globalInstance()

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
            self._failed.emit(self._token, str(exc)[:200] or exc.__class__.__name__)
            return
        self._succeeded.emit(self._token, result)
```

- [ ] **Step 8: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/imap/test_worker.py -v`
Expected: PASS

- [ ] **Step 9: Commit**

```bash
git add src/imap_viewer/imap/tasks.py src/imap_viewer/imap/worker.py tests/imap/test_tasks.py tests/imap/test_worker.py
git commit -m "feat(imap): generation guard + threaded worker"
```

---

## Chunk 3: UI

### Task 6: Dark theme

**Files:**
- Create: `src/imap_viewer/ui/__init__.py` (empty)
- Create: `src/imap_viewer/ui/theme.py`
- Test: `tests/ui/test_theme.py` (+ `tests/ui/__init__.py`)

- [ ] **Step 1: Write the failing test**

`tests/ui/test_theme.py`:
```python
from imap_viewer.ui.theme import DARK_STYLESHEET


def test_stylesheet_is_nonempty_and_dark():
    assert isinstance(DARK_STYLESHEET, str)
    assert "background" in DARK_STYLESHEET.lower()
    assert len(DARK_STYLESHEET) > 50
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_theme.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `theme.py`**

```python
"""Dark Qt stylesheet for the whole app."""

DARK_STYLESHEET = """
QWidget { background-color: #1f2430; color: #c3ccdb; font-size: 13px; }
QLineEdit, QComboBox { background-color: #11151c; border: 1px solid #3a4253;
    border-radius: 6px; padding: 5px 9px; }
QListView { background-color: #1b2027; border: 1px solid #353c4a; border-radius: 8px; }
QListView::item:selected { background-color: #3b5bdb; color: #ffffff; }
QPushButton { background-color: #2d3340; border: none; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background-color: #3a4253; }
QPushButton:disabled { color: #5a6276; }
QTabBar::tab { background: #272e3c; padding: 6px 12px; border-radius: 6px; margin-right: 4px; }
QTabBar::tab:selected { background: #3b5bdb; color: #ffffff; }
"""
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_theme.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/ui/ tests/ui/
git commit -m "feat(ui): dark theme stylesheet"
```

---

### Task 7: Message preview (secure HTML + show-images opt-in)

**Files:**
- Create: `src/imap_viewer/ui/preview.py`
- Test: `tests/ui/test_preview.py`

`MessagePreview` wraps a `QWebEngineView`. Security (spec §7): JavaScript disabled permanently; remote/auto image loading **off by default for every message**. A "Hiển thị ảnh" button re-enables images **for the currently shown message only** (per-message opt-in); showing a new message resets back to blocked.

> Sanitization is intentionally delegated to the QtWebEngine sandbox (JS off, remote loading off), not to string-level HTML stripping. Do not replace this with naive string sanitizing.

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_preview.py`:
```python
from PySide6.QtWebEngineCore import QWebEngineSettings

from imap_viewer.imap.messages import Message
from imap_viewer.ui.preview import MessagePreview, build_preview_html, escape_text

MSG_HTML = Message("1", "s@x.com", "a@x.com", "Hi", "2026-06-04", "", "<b>hello</b>")
MSG_TEXT = Message("2", "s@x.com", "a@x.com", "Hi", "2026-06-04", "plain <body>", "")


def test_escape_text_escapes_angle_brackets():
    assert "&lt;body&gt;" in escape_text("plain <body>")


def test_build_html_includes_header_fields():
    html = build_preview_html(MSG_HTML)
    assert "s@x.com" in html and "Hi" in html and "<b>hello</b>" in html


def test_plain_text_message_is_escaped_not_injected():
    html = build_preview_html(MSG_TEXT)
    assert "plain &lt;body&gt;" in html


def test_preview_disables_javascript_and_images(qtbot):
    preview = MessagePreview()
    qtbot.addWidget(preview)
    settings = preview.web_settings()
    assert settings.testAttribute(QWebEngineSettings.JavascriptEnabled) is False
    assert settings.testAttribute(QWebEngineSettings.AutoLoadImages) is False


def test_show_images_enables_then_resets_on_next_message(qtbot):
    preview = MessagePreview()
    qtbot.addWidget(preview)
    preview.show_message(MSG_HTML)
    preview.allow_images()
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is True
    preview.show_message(MSG_TEXT)  # new message -> images blocked again
    assert preview.web_settings().testAttribute(QWebEngineSettings.AutoLoadImages) is False
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_preview.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `preview.py`**

```python
"""Secure message preview: HTML rendered with JS off and remote content blocked.

Images are blocked per message; an explicit button opts in for the current
message only (spec §7).
"""

from __future__ import annotations

from html import escape

from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from imap_viewer.imap.messages import Message


def escape_text(text: str) -> str:
    return escape(text)


def build_preview_html(message: Message) -> str:
    header = (
        f"<div style='font-family:sans-serif;padding:12px;border-bottom:1px solid #353c4a'>"
        f"<div style='font-size:16px;font-weight:600'>{escape(message.subject)}</div>"
        f"<div style='color:#7c8aa5;font-size:12px'>{escape(message.from_)} &middot; "
        f"{escape(message.date)}</div></div>"
    )
    if message.html:
        body = message.html  # rendered with remote content + JS disabled
    else:
        body = (
            "<pre style='white-space:pre-wrap;font-family:sans-serif;padding:12px'>"
            f"{escape(message.text)}</pre>"
        )
    return f"<html><body style='margin:0;background:#1b2027;color:#c3ccdb'>{header}{body}</body></html>"


class MessagePreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current: Message | None = None

        self._show_images_btn = QPushButton("Hiển thị ảnh")
        self._show_images_btn.setEnabled(False)
        self._show_images_btn.clicked.connect(self.allow_images)

        self._view = QWebEngineView(self)
        self._harden(self._view.settings())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._show_images_btn)
        layout.addWidget(self._view)

    @staticmethod
    def _harden(settings: QWebEngineSettings) -> None:
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, False)
        settings.setAttribute(QWebEngineSettings.AutoLoadImages, False)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, False)

    def web_settings(self) -> QWebEngineSettings:
        return self._view.settings()

    def show_message(self, message: Message) -> None:
        self._current = message
        # Reset to blocked for every new message (per-message opt-in).
        self._view.settings().setAttribute(QWebEngineSettings.AutoLoadImages, False)
        self._show_images_btn.setEnabled(True)
        self._view.setHtml(build_preview_html(message))

    def allow_images(self) -> None:
        if self._current is None:
            return
        self._view.settings().setAttribute(QWebEngineSettings.AutoLoadImages, True)
        self._view.setHtml(build_preview_html(self._current))  # reload with images

    def clear(self) -> None:
        self._current = None
        self._show_images_btn.setEnabled(False)
        self._view.setHtml("")
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_preview.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/ui/preview.py tests/ui/test_preview.py
git commit -m "feat(ui): secure HTML preview with per-message show-images"
```

---

### Task 8: Mail list (model + view + load-more)

**Files:**
- Create: `src/imap_viewer/ui/mail_list.py`
- Test: `tests/ui/test_mail_list.py`

`MailListView` is a composite `QWidget`: a `QListView` over `MailListModel` plus a "Tải thêm" button at the bottom. It emits `uid_selected(str)` and `load_more_requested()`. The button's enabled state is driven by the controller via `set_load_more_enabled(bool)`. Pure `page_uids(all_uids, loaded_count, page_size)` returns the next slice (testable without Qt).

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_mail_list.py`:
```python
from imap_viewer.imap.messages import MessageHeader
from imap_viewer.ui.mail_list import MailListModel, MailListView, page_uids

H1 = MessageHeader("10", "a@x", "newest", "09:42", seen=False)
H2 = MessageHeader("9", "b@x", "older", "09:30", seen=True)


def test_page_uids_returns_next_slice():
    uids = ["10", "9", "8", "7"]
    assert page_uids(uids, loaded_count=0, page_size=2) == ["10", "9"]
    assert page_uids(uids, loaded_count=2, page_size=2) == ["8", "7"]


def test_page_uids_empty_when_exhausted():
    assert page_uids(["10"], loaded_count=1, page_size=50) == []


def test_model_append_and_rowcount(qtbot):
    model = MailListModel()
    model.append_headers([H1, H2])
    assert model.rowCount() == 2
    assert model.uid_at(0) == "10"


def test_model_reset_clears_rows(qtbot):
    model = MailListModel()
    model.append_headers([H1])
    model.reset()
    assert model.rowCount() == 0


def test_view_emits_load_more_when_button_clicked(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.set_load_more_enabled(True)
    with qtbot.waitSignal(view.load_more_requested):
        view.click_load_more()  # test helper triggers the button


def test_set_load_more_enabled_toggles_button(qtbot):
    view = MailListView()
    qtbot.addWidget(view)
    view.set_load_more_enabled(False)
    assert view.load_more_enabled() is False
    view.set_load_more_enabled(True)
    assert view.load_more_enabled() is True
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_mail_list.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `mail_list.py`**

```python
"""Message list: model + composite view (list + load-more) + pagination helper."""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal
from PySide6.QtWidgets import QListView, QPushButton, QVBoxLayout, QWidget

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

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = MailListModel()
        self._list = QListView()
        self._list.setModel(self._model)
        self._list.clicked.connect(self._on_clicked)

        self._more_btn = QPushButton("Tải thêm")
        self._more_btn.setEnabled(False)
        self._more_btn.clicked.connect(self.load_more_requested)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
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

    def _on_clicked(self, index: QModelIndex) -> None:
        self.uid_selected.emit(self._model.uid_at(index.row()))
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_mail_list.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/ui/mail_list.py tests/ui/test_mail_list.py
git commit -m "feat(ui): mail list with load-more + pagination helper"
```

---

### Task 9: Top bar (filterable account combo + status + folder tabs + search)

**Files:**
- Create: `src/imap_viewer/ui/top_bar.py`
- Test: `tests/ui/test_top_bar.py`

`TopBar` holds a **filterable** account `QComboBox` (editable + `QCompleter` with substring matching, backed by `AccountListModel` so the status dot shows via `DecorationRole`), a folder `QTabBar`, and a search `QLineEdit`. It emits `account_changed(Account)`, `folder_changed(str)`, `search_submitted(str)`. It also exposes `set_account_status(email, status)` and `clear_search()`.

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_top_bar.py`:
```python
from PySide6.QtCore import Qt

from imap_viewer.accounts.parser import Account
from imap_viewer.ui.top_bar import TopBar

A1 = Account("alice@gmail.com", "p", "h", 993, True)
A2 = Account("bob@yahoo.com", "p", "h", 993, True)


def test_emits_account_changed_on_selection(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    with qtbot.waitSignal(bar.account_changed) as blocker:
        bar.select_account_row(1)
    assert blocker.args[0].email == "bob@yahoo.com"


def test_completer_uses_substring_matching(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1, A2])
    completer = bar.completer()
    assert completer.filterMode() == Qt.MatchContains


def test_set_folders_populates_tabs(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_folders(["INBOX", "Spam"])
    assert bar.folder_count() == 2


def test_search_submit_emits_query(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    with qtbot.waitSignal(bar.search_submitted) as blocker:
        bar.submit_search("otp")
    assert blocker.args == ["otp"]


def test_clear_search_empties_box(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_search_text("otp")
    bar.clear_search()
    assert bar.search_text() == ""


def test_set_account_status_updates_model(qtbot):
    bar = TopBar()
    qtbot.addWidget(bar)
    bar.set_accounts([A1])
    bar.set_account_status("alice@gmail.com", "error")
    assert bar.account_status("alice@gmail.com") == "error"
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_top_bar.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `top_bar.py`**

```python
"""Top bar: filterable account combo (+status) + folder tabs + search box."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QHBoxLayout, QLineEdit, QTabBar, QWidget,
)

from imap_viewer.accounts.model import AccountListModel
from imap_viewer.accounts.parser import Account


class TopBar(QWidget):
    account_changed = Signal(object)   # Account
    folder_changed = Signal(str)
    search_submitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accounts: list[Account] = []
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
        self._search.returnPressed.connect(lambda: self.submit_search(self._search.text()))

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
        self._model = AccountListModel(self._accounts)
        self._combo.setModel(self._model)
        self._configure_completer()

    def select_account_row(self, row: int) -> None:
        if 0 <= row < len(self._accounts):
            self._combo.setCurrentIndex(row)
            self.account_changed.emit(self._accounts[row])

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
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_top_bar.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/ui/top_bar.py tests/ui/test_top_bar.py
git commit -m "feat(ui): filterable top bar with status, folders, search"
```

---

### Task 10: Mail controller (coordination + generation-guarded staleness)

**Files:**
- Create: `src/imap_viewer/ui/controller.py`
- Test: `tests/ui/test_controller.py`

`MailController` (a `QObject`, but constructs **no widgets**) coordinates everything: it owns the `GenerationGuard` and an `ImapWorker`, and exposes `select_account`, `change_folder`, `search`, `load_more`, `open_message`. It connects to the worker's signals **once** (a single dispatch table keyed by request id — no per-call `connect`, so no signal-handler leak). Listing operations bump the generation and drop stale results inside their callbacks. It emits view-facing signals: `folders_ready(list)`, `listing_ready(list)`, `headers_appended(list)`, `message_ready(object)`, `status_changed(str, str)`, `has_more_changed(bool)`, `error(str)`. `page_size` is injectable for tests.

- [ ] **Step 1: Write the failing tests (with a manual, deterministic worker)**

`tests/ui/test_controller.py`:
```python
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
    ctrl.select_account(A1)  # token 0, generation 1
    ctrl.select_account(A2)  # token 1, generation 2
    worker.run_in_order([1, 0])  # newest finishes first, then the stale one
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


def test_open_message_emits_message(setup):
    ctrl, worker = setup
    got = []
    ctrl.message_ready.connect(got.append)
    ctrl.select_account(A1)
    worker.run(0)
    ctrl.open_message("2")
    worker.run(1)
    assert got[0].uid == "2"
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_controller.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `controller.py`**

```python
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

        self.worker.succeeded.connect(self._on_succeeded)
        self.worker.failed.connect(self._on_failed)

    # --- public API --------------------------------------------------------
    def select_account(self, account: Account) -> None:
        gen = self.generation.bump()
        self._search = None
        self._folder = "INBOX"
        self.status_changed.emit(account.email, "connecting")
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
        gen = self.generation.current  # same listing, no bump
        client = self._client
        folder = self._folder
        next_uids = page_uids(self._all_uids, self._loaded, self._page_size)
        if not next_uids:
            return

        def work():
            return client.fetch_headers(folder, next_uids)

        def done(headers):
            if not self.generation.is_current(gen):
                return
            self._loaded += len(headers)
            self.headers_appended.emit(headers)
            self.has_more_changed.emit(self._loaded < len(self._all_uids))

        self._submit(work, done, self._fail_current(gen))

    def open_message(self, uid: str) -> None:
        if self._client is None:
            return
        client = self._client
        folder = self._folder

        def work():
            return client.fetch_message(folder, uid)

        self._submit(work, lambda msg: self.message_ready.emit(msg), self.error.emit)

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
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_controller.py -v`
Expected: PASS (all 7 tests, including `test_stale_account_result_is_dropped`)

- [ ] **Step 5: Commit**

```bash
git add src/imap_viewer/ui/controller.py tests/ui/test_controller.py
git commit -m "feat(ui): mail controller with generation-guarded coordination"
```

---

### Task 11: Main window (composition + wiring)

**Files:**
- Create: `src/imap_viewer/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

`MainWindow` only **composes** widgets and **connects** signals; all coordination lives in `MailController`. Layout: top bar on top, a horizontal splitter (mail list | preview) below. The controller is injectable so tests use the deterministic `ManualWorker` + `FakeClient`.

- [ ] **Step 1: Write the failing test**

`tests/ui/test_main_window.py`:
```python
import pytest

from imap_viewer.accounts.parser import Account
from imap_viewer.ui.controller import MailController
from imap_viewer.ui.main_window import MainWindow
# Reuse the deterministic doubles from the controller test module.
from tests.ui.test_controller import FakeClient, ManualWorker

A1 = Account("a@x.com", "p", "h", 993, True)


@pytest.fixture
def window(qtbot):
    worker = ManualWorker()
    controller = MailController(client_factory=FakeClient, worker=worker, page_size=2)
    w = MainWindow(accounts=[A1], controller=controller)
    qtbot.addWidget(w)
    return w, worker


def test_selecting_account_loads_folders_and_headers(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    assert w.mail_list.list_model.rowCount() == 2
    assert w.top_bar.folder_count() == 2


def test_listing_reset_replaces_rows(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    # A second listing (e.g. search) must replace, not append.
    w.controller.search("subj3")
    worker.run(1)
    assert w.mail_list.list_model.rowCount() == 2


def test_opening_message_shows_preview(window):
    w, worker = window
    w.top_bar.select_account_row(0)
    worker.run(0)
    w.mail_list.uid_selected.emit("2")
    worker.run(1)
    # Preview received a message (no exception); current message is set.
    assert w.preview._current is not None


def test_account_switch_clears_search_box(window):
    w, worker = window
    w.top_bar.set_search_text("otp")
    w.top_bar.select_account_row(0)
    assert w.top_bar.search_text() == ""
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_main_window.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement `main_window.py`**

```python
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
        # clear the search box when switching account/folder
        self.top_bar.account_changed.connect(lambda *_: self.top_bar.clear_search())
        self.top_bar.folder_changed.connect(lambda *_: self.top_bar.clear_search())
        # controller -> view
        c.folders_ready.connect(self.top_bar.set_folders)
        c.listing_ready.connect(self._reset_list)
        c.headers_appended.connect(self.mail_list.list_model.append_headers)
        c.message_ready.connect(self.preview.show_message)
        c.status_changed.connect(self.top_bar.set_account_status)
        c.has_more_changed.connect(self.mail_list.set_load_more_enabled)
        c.error.connect(lambda msg: self.statusBar().showMessage(f"Lỗi: {msg}", 8000))

    def _reset_list(self, headers: list[MessageHeader]) -> None:
        self.mail_list.list_model.reset()
        self.mail_list.list_model.append_headers(headers)
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/ui/test_main_window.py -v`
Expected: PASS

- [ ] **Step 5: Run the full suite + coverage**

Run: `.\.venv\Scripts\python -m pytest --cov=imap_viewer`
Expected: all pass; coverage on `accounts/`, `imap/`, and `ui/controller.py` ≥ 80%.

- [ ] **Step 6: Commit**

```bash
git add src/imap_viewer/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat(ui): main window composition + signal wiring"
```

---

## Chunk 4: Entry point + packaging

### Task 12: Entry point (file picker + launch)

**Files:**
- Create: `src/imap_viewer/__main__.py`
- Test: `tests/test_entry.py`

`main()` reads the credential file path (from `sys.argv[1]` or a file dialog), parses it, shows a summary if lines were skipped, and opens `MainWindow`. The testable part — `load_accounts(path)` — reads the file and returns a `ParseResult`.

- [ ] **Step 1: Write the failing test**

`tests/test_entry.py`:
```python
from imap_viewer.__main__ import load_accounts


def test_load_accounts_reads_and_parses(tmp_path):
    f = tmp_path / "accounts.txt"
    f.write_text("a@x.com:p:h:993\nbad\n", encoding="utf-8")
    result = load_accounts(str(f))
    assert len(result.accounts) == 1
    assert result.skipped_lines == [2]
```

- [ ] **Step 2: Run it; verify it fails**

Run: `.\.venv\Scripts\python -m pytest tests/test_entry.py -v`
Expected: FAIL — module/function not found

- [ ] **Step 3: Implement `__main__.py`**

```python
"""Application entry point."""

from __future__ import annotations

import sys

from imap_viewer.accounts.parser import ParseResult, parse_accounts


def load_accounts(path: str) -> ParseResult:
    with open(path, encoding="utf-8", errors="replace") as f:
        return parse_accounts(f.read())


def main() -> int:
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    app = QApplication(sys.argv)

    from imap_viewer.ui.theme import DARK_STYLESHEET
    app.setStyleSheet(DARK_STYLESHEET)

    path = sys.argv[1] if len(sys.argv) > 1 else QFileDialog.getOpenFileName(
        None, "Chọn file tài khoản (.txt)", "", "Text files (*.txt);;All files (*)"
    )[0]
    if not path:
        return 0

    result = load_accounts(path)
    if not result.accounts:
        QMessageBox.critical(None, "IMAP Viewer", "Không nạp được tài khoản hợp lệ nào.")
        return 1
    if result.skipped_lines or result.duplicates_removed:
        QMessageBox.information(
            None, "IMAP Viewer",
            f"Đã nạp {len(result.accounts)} tài khoản. "
            f"Bỏ qua {len(result.skipped_lines)} dòng lỗi, "
            f"{result.duplicates_removed} trùng lặp.",
        )

    from imap_viewer.ui.main_window import MainWindow
    window = MainWindow(accounts=result.accounts)
    window.resize(1100, 720)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run it; verify it passes**

Run: `.\.venv\Scripts\python -m pytest tests/test_entry.py -v`
Expected: PASS

- [ ] **Step 5: Manual smoke test**

Create `sample.txt` with one real account line and run:
`.\.venv\Scripts\python -m imap_viewer sample.txt`
Expected: window opens; account in the combo with a status dot; selecting it lists INBOX headers; clicking a message shows its content; images are not auto-loaded until "Hiển thị ảnh"; "Tải thêm" loads the next page.

- [ ] **Step 6: Commit**

```bash
git add src/imap_viewer/__main__.py tests/test_entry.py
git commit -m "feat: application entry point with file picker"
```

---

### Task 13: Windows executable (PyInstaller)

**Files:**
- Create: `packaging/build_exe.ps1`

> Risk (spec §9): bundling QtWebEngine with PyInstaller on Windows is heavy/finicky. The script proactively collects QtWebEngine to avoid a likely blank-preview second iteration.

- [ ] **Step 1: Confirm PyInstaller is installed**

`pyinstaller>=6.0` is already in `[project.optional-dependencies].dev` (Task 1). Verify:
Run: `.\.venv\Scripts\pyinstaller --version`
Expected: prints a 6.x version. If missing, run `.\.venv\Scripts\python -m pip install -e ".[dev]"`.

- [ ] **Step 2: Write `packaging/build_exe.ps1`**

```powershell
# Build a single-folder Windows app (one-folder is more reliable for QtWebEngine)
.\.venv\Scripts\pyinstaller `
    --name imap-viewer `
    --windowed `
    --noconfirm `
    --collect-all PySide6 `
    --collect-all PySide6.QtWebEngineCore `
    --collect-all imap_tools `
    src\imap_viewer\__main__.py
```

- [ ] **Step 3: Build and smoke test**

Run: `powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1`
Then run `dist\imap-viewer\imap-viewer.exe sample.txt`.
Expected: app launches and renders a message (confirms QtWebEngine bundled correctly). If the web view is still blank, confirm `QtWebEngineProcess.exe` is present under `dist\imap-viewer\` and re-run.

- [ ] **Step 4: Commit**

```bash
git add packaging/build_exe.ps1
git commit -m "build: PyInstaller packaging script for Windows"
```

---

## Done criteria

- [ ] `pytest --cov=imap_viewer` green; `accounts/`, `imap/`, `ui/controller.py` ≥ 80% coverage.
- [ ] Launch with a `.txt` file → select account → INBOX headers load → click message → content renders.
- [ ] Folder tabs and search update the list; the search box clears on account/folder switch; rapid switching never shows stale results (`test_stale_account_result_is_dropped`).
- [ ] "Tải thêm" loads the next page and disables when the list is exhausted.
- [ ] Account combo filters by substring (completer); each entry shows a connection-status dot (grey/amber/green/red).
- [ ] Viewing a message never sets `\Seen`; remote images and JS are blocked by default; "Hiển thị ảnh" opts in per message only.
- [ ] Passwords never appear in logs, `repr`, or error messages.
- [ ] `dist\imap-viewer\imap-viewer.exe` launches and renders a message.
```
