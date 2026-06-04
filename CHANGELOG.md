# Changelog

All notable changes to this project are documented here. Dates are in
`YYYY-MM-DD`.

## [Unreleased]

### Added
- **Searchable account picker.** The account combo box is now editable: typing
  filters its dropdown live (case-insensitive substring on the email) via a
  `QSortFilterProxyModel`. Click or press Enter to open the first match.
- **Manual reload** button on the message list to re-fetch the current folder.

### Changed / Performance
- **Cached status icons** — the colored status dot for each account is built once
  per status and reused, instead of repainting a pixmap on every list repaint.
- **Folder SELECT cache** — `ImapClient` only issues an IMAP `SELECT` when the
  folder changes, so list + fetch + load-more on one folder share a round-trip.
- **Bounded worker pool** — IMAP work runs on a private 2-thread `QThreadPool`
  instead of the shared global pool, so a burst of account switches can't open
  dozens of concurrent sockets.
- **Uniform list rows** — the message list uses `setUniformItemSizes(True)` to
  skip per-row size hints while scrolling large mailboxes.

### Fixed (account picker robustness)
- Abandoning a search (Esc / focus-out / Tab away) without picking an account no
  longer leaves the dropdown silently filtered — the box restores the active
  account (or the placeholder) and clears the proxy filter.
- Re-selecting the already-active account is now a pure no-op and keeps any
  in-progress search text.
- `set_accounts` clears stale search text on reload.
- A zero-match keystroke no longer wipes the text the user typed.
- `visible_account_at` raises `IndexError` on an out-of-range row instead of
  silently returning the last account.
- Enter handling guards against the combo's `activated` signal double-firing.

### Notes
- These changes were developed test-first; the offline suite covers the account
  picker, controller, IMAP client (via a fake mailbox), and preview hardening.
- The post-change adversarial review confirmed no password-exposure paths: the
  account model exposes only the email address through its display/decoration
  roles.
