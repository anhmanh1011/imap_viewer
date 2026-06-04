# IMAP Viewer — Design Spec

- **Date:** 2026-06-04
- **Status:** Approved (pending spec review)
- **Platform:** Windows desktop (Python 3.11+ / PySide6)

## 1. Purpose

A read-only desktop application to **view** and **search** email across **many IMAP accounts** (dozens to hundreds) loaded from a single plain-text file. The user manages multiple inboxes, switches between them quickly, reads message content (including HTML), and searches within the currently open account.

Non-goals (explicitly out of scope): writing back to the server (delete, mark-read, move, reply), exporting/downloading attachments, cross-account search, offline message caching.

## 2. Input format

A `.txt` file with one account per line:

```
mail:pass:imapserver:port
```

- The password may itself contain `:`. The parser therefore splits **from the end**: the last `:`-separated token is `port`, the second-to-last is `imapserver`, the first is `mail`, and everything in between is `pass`. Concretely: `email = tokens[0]`, `port = tokens[-1]`, `server = tokens[-2]`, `password = ":".join(tokens[1:-2])`.
- Blank lines and lines that fail validation (fewer than 4 tokens, non-numeric port, empty email/server) are skipped. The app reports a summary: "loaded X accounts, Y lines skipped" and which line numbers were skipped.
- Port determines transport. Canonical rule: `use_ssl = (port != 143)` — i.e. `143` → STARTTLS, every other port (including `993`) → implicit TLS/SSL. Parser tests must include a non-993/non-143 port to lock this in.
- Duplicate emails are de-duplicated (first occurrence wins); the count of duplicates removed is reported.

## 3. UI design

**Layout C — top bar + two columns** (dark theme):

- **Top bar:**
  - Account selector: a filterable combo box (searchable, since there can be hundreds of accounts). Each entry shows a connection-status dot (grey = not connected, green = connected, red = login/connection failed, spinner = connecting).
  - Folder tabs/list: `Inbox` selected by default, plus other folders discovered on the server (Spam/Junk, Sent, Trash, All Mail, etc.). Inbox is shown first.
  - Search box: free-text search scoped to the current account + current folder.
- **Left column:** message list (sender · subject · date, unread visually marked). Virtualized; loads the most recent N (default **50**) headers, with a "load more" action at the bottom for pagination.
- **Right column:** message preview. HTML is rendered in `QWebEngineView`; plain-text messages rendered as text.

## 4. Architecture

```
src/imap_viewer/
  __main__.py            # entry point, builds QApplication + MainWindow
  accounts/
    parser.py            # parse & validate the txt file -> list[Account]
    model.py             # Qt model for the account list (with filtering)
  imap/
    client.py            # IMAP wrapper: connect / login / list folders / fetch headers / fetch body / search (read-only)
    worker.py            # runs all network I/O on a background QThread, emits Qt signals with results/errors
  ui/
    main_window.py       # Layout C shell
    top_bar.py           # account combo (filterable) + folder tabs + search box
    mail_list.py         # left column: message list (virtualized, load-more)
    preview.py           # right column: QWebEngineView (remote content blocked, JS disabled)
    theme.py             # dark color palette
tests/
pyproject.toml
```

**Boundaries:**
- All network I/O lives in `imap/` and runs on background threads. `ui/` never calls the network directly; it reacts to signals. This keeps the UI thread responsive.
- `accounts/parser.py` is pure (string in → data out), independently testable with no I/O.
- A thin controller (in `main_window.py`) wires selection events to worker tasks and routes results to views.

**Data model:**
```python
@dataclass(frozen=True)
class Account:
    email: str
    password: str   # held in memory only
    host: str
    port: int
    use_ssl: bool   # True for 993, False (STARTTLS) for 143
```

**Library choice:** use **`imap-tools`** (a maintained wrapper over `imaplib`) for clean envelope/MIME/charset parsing and search — committed as the single IMAP dependency for this plan (no stdlib `imaplib` fallback path, to avoid doubling the client surface). `QWebEngineView` for HTML rendering.

## 5. Data flow

1. **Startup** → open file → parse → populate the account combo. **No connections are opened** (lazy).
2. **Select account** → worker connects + logs in → lists folders → opens INBOX → fetches the most recent N headers → populates the left column. Status dot updates (connecting → green/red).
3. **Select message** → worker fetches the full message using `BODY.PEEK[...]` so the `\Seen` flag is **not** set (true read-only, non-intrusive) → renders in the preview pane.
4. **Switch folder** (tab) → fetch that folder's recent headers.
5. **Search** → IMAP `SEARCH` in the current folder (by from / subject / body / date) → populate the left column with results. "Load more" paginates search results the same way as a normal listing. Switching folders or accounts clears the active search and returns to the default recent-headers view.
6. **Load more** at the end of the list → fetch the next page of headers.

**Pagination strategy:** list/search results are ordered by UID descending; each page fetches the next window of UIDs below the lowest one already shown. New mail arriving mid-session is picked up on an explicit refresh, not auto-inserted, so paging stays stable.

**Cancellation:** each account/folder/search selection is tagged with a monotonically increasing generation token. The worker attaches the token to its results; the UI ignores any result whose token is not the current one. This is race-safe with a single worker thread and avoids hard task cancellation.

## 6. Error handling

- Malformed/missing file fields → skip the line, continue, report the summary.
- Login failure / timeout / server rejection → mark that account's status dot red with a tooltip explaining the reason; never crash the app.
- Per-operation network timeout; in-flight operations are cancelable when the user switches accounts.
- MIME headers and bodies are decoded with correct charset handling (Unicode/Vietnamese subjects must render correctly), with a safe fallback when charset is missing or wrong.

## 7. Security

(Applies the security-review skill — the app handles credentials and network connections.)

- Passwords are kept **in memory only**: never logged, never written to disk or any cache; masked in the UI.
- HTML email: **remote content (images, resources) is blocked by default** to avoid tracking pixels and leaking that an account is live; **JavaScript is disabled** in the preview. An explicit "show images" action lets the user opt in per message.
- Connections prefer TLS/SSL; certificate validation is on by default.
- The plain-text credential file is the user's responsibility; the app warns that storing credentials in plain text is insecure.

## 8. Testing

(Applies the python-testing skill.)

- `parser.py`: valid lines; malformed lines; missing port; non-numeric port; password containing `:`; blank lines; duplicate emails.
- `imap/client.py`: tested against a mocked IMAP backend — no real network calls.
- UI: `pytest-qt` covering the select-account → select-message flow and the search flow.
- Target: meaningful coverage of parser and client logic; UI smoke tests for the core flows.

## 9. Packaging

- Distributed as a Windows `.exe` via PyInstaller.
- `pyproject.toml` defines dependencies (`PySide6`, `imap-tools`) and the entry point.
- **Packaging risk:** bundling `QWebEngineView` with PyInstaller on Windows is heavy and finicky (large binary, extra data files/resources). The implementation plan should allocate explicit time to get a working packaged `.exe`.

## 10. Open questions / future work

- Cross-account search (currently out of scope) could be added later as a separate "search all" mode.
- Optional light theme toggle (currently dark only).
- Attachment download/export (currently out of scope).
