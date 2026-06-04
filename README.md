# IMAP Viewer

A **read-only**, multi-account desktop client for browsing and searching IMAP
mailboxes. Point it at a plain-text list of accounts (`mail:pass:host:port`),
pick an account, and read full messages — HTML and plain text — with remote
content blocked by default.

> **Read-only by design.** The app never deletes, moves, replies to, or marks
> mail as seen, and never downloads attachments. Every fetch uses `BODY.PEEK`,
> so opening a message does **not** set the `\Seen` flag on the server.

---

## Features

- **Many accounts at once** — load dozens to hundreds of accounts from one
  `.txt` file. Each account shows a colored status dot (idle / connecting / ok /
  error).
- **Searchable account picker** — type in the account box to filter the dropdown
  live (case-insensitive substring on the email); click or press Enter to open.
- **Folder tabs** — `INBOX` first, then the rest alphabetically.
- **Paginated message list** — newest first, 50 per page, with a **Load more**
  button. Unread messages are marked with a dot.
- **Secure HTML preview** — messages render with JavaScript disabled and remote
  images blocked. A per-message **"Hiển thị ảnh" (Show images)** button opts in
  to loading images for the current message only.
- **In-folder search** — search the current account+folder by sender, subject,
  or body text (server-side IMAP search). Switching account or folder clears it.
- **Manual reload** — re-fetch the current folder listing on demand.
- **Dark theme**, responsive split-pane layout (list ↔ preview).

## Security model

This project treats the account file as containing **real plaintext
credentials** and is built to protect them:

- Passwords live **in memory only** — never logged, never written to disk or a
  cache. `Account.__repr__` hides the password.
- Connections prefer **TLS/SSL** with certificate validation left at the
  library's secure default (verification is never disabled). Port `143` uses
  `STARTTLS`; everything else uses SSL.
- HTML mail renders with **JavaScript off**, **remote content blocked**, and
  no local file/remote URL access — images are an explicit, per-message opt-in.
- Error messages are normalized at the IMAP boundary so a failure never leaks
  the password.
- **The credential file is git-ignored** (`*.txt`). Never commit `mail.txt`,
  `sample.txt`, or any account list.

## Requirements

- **Python ≥ 3.11**
- [PySide6](https://pypi.org/project/PySide6/) ≥ 6.6 (Qt 6, incl. QtWebEngine)
- [imap-tools](https://pypi.org/project/imap-tools/) ≥ 1.5

## Installation

```powershell
# from the project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Windows PowerShell
# source .venv/bin/activate          # Linux/macOS

pip install -e ".[dev]"              # runtime + test/lint tooling
# or, runtime only:
pip install -e .
```

## Account file format

One account per line:

```
mail:pass:host:port
```

- The **password may itself contain `:`** — host and port are always taken from
  the last two fields.
- Blank lines are ignored; malformed lines are skipped and reported (not fatal).
- Duplicate emails keep the first occurrence.
- `port == 143` is treated as STARTTLS; any other port uses SSL.

Example:

```
alice@example.com:s3cr3t:imap.example.com:993
bob@mail.test:pa:ss:wo:rd:imap.mail.test:993     # password contains colons
```

## Running

```powershell
# pass the account file directly
python -m imap_viewer mail.txt

# or launch with no argument and pick the file in a dialog
python -m imap_viewer
```

If installed as a script (`pip install -e .`), you can also run `imap-viewer`.

## Usage

1. **Choose an account** — type to filter the dropdown, then click/Enter. The
   status dot turns amber while connecting, green on success, red on error.
2. **Switch folders** with the tabs. The list reloads for the selected folder.
3. **Read a message** by clicking it in the list. The preview shows the header
   plus the HTML (or plain-text) body with images blocked.
4. **Show images** for the current message with the button above the preview.
5. **Search** the current folder via the search box (Enter to run). Clearing the
   box or switching account/folder resets it.
6. **Load more** to fetch the next page; **⟳ Tải lại** to refresh the listing.

## Architecture

The UI never touches the network; all blocking IMAP I/O runs on a bounded
background thread pool and reports back through Qt signals.

```
__main__.py            entry point: parse file -> build MainWindow
accounts/
  parser.py            mail:pass:host:port -> Account (frozen, password-safe repr)
  model.py             QAbstractListModel for the account combo + status dots
imap/
  client.py            read-only imap-tools wrapper (BODY.PEEK, folder SELECT cache)
  worker.py            QThreadPool runner (bounded to 2 threads)
  tasks.py             GenerationGuard + safe_reason (password-safe errors)
  messages.py          MessageHeader / Message value objects
ui/
  main_window.py       composes widgets + controller, wires signals
  controller.py        MailController: generation guard + dispatch table
  top_bar.py           searchable account combo + folder tabs + search box
  mail_list.py         paginated message list (model + view)
  preview.py           hardened QWebEngine HTML preview
  theme.py             dark stylesheet
```

**Key patterns**

- **Generation guard** — every account/folder/search change bumps a generation;
  stale background results are dropped so a slow response can't overwrite a newer
  view.
- **Single dispatch table** — worker results route by request id through one
  pair of slots (no per-call signal connections, so no handler accumulation).
- **Bounded thread pool** — IMAP work is sequential per account, so the worker
  uses a private 2-thread pool; a burst of account switches can't open dozens of
  concurrent sockets.
- **Folder SELECT cache** — the client only issues an IMAP `SELECT` when the
  folder actually changes, so list + fetch + load-more on one folder share a
  single round-trip.
- **Cached status icons** and **uniform list row heights** keep the UI smooth
  with large account/message counts.

## Testing

```powershell
python -m pytest            # full suite with coverage (uses pytest-qt)
python -m ruff check .      # lint
```

The suite is fully offline — IMAP is exercised through an injected fake mailbox
factory, so no real server or network is required.

## Limitations (non-goals)

By design, this tool does **not**:

- delete, move, flag, or reply to mail, or mark messages as seen;
- download or open attachments;
- search across accounts (search is scoped to the current account + folder);
- cache mail offline.

---

**Reminder:** keep your account `.txt` file private. It contains real
passwords and is intentionally excluded from version control.
