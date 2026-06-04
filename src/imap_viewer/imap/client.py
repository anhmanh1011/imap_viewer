"""Read-only IMAP client built on imap-tools 1.13.0.

All network calls live here; the UI never touches the network. Every fetch
uses ``mark_seen=False`` (BODY.PEEK) so viewing a message never changes server
state (it will not set the ``\\Seen`` flag). The injectable ``mailbox_factory``
keeps the client unit-testable without a real server.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from imap_tools import AND, OR, MailBox, MailBoxStartTls

from imap_viewer.accounts.parser import Account
from imap_viewer.imap.messages import Message, MessageHeader
from imap_viewer.imap.tasks import safe_reason

_NO_SUBJECT = "(no subject)"


class ImapError(Exception):
    """Raised for any IMAP failure. Carries a short, password-safe message."""


def _default_factory(account: Account) -> Any:
    """Build the imap-tools mailbox for ``account``.

    SSL (the default, port 993) uses ``MailBox``; otherwise STARTTLS over
    ``MailBoxStartTls``. Certificate validation is left at imap-tools' secure
    default — verification is never disabled.
    """
    if account.use_ssl:
        return MailBox(host=account.host, port=account.port)
    return MailBoxStartTls(host=account.host, port=account.port)


def _build_search(search: str | None) -> Any:
    """Return ``"ALL"`` when ``search`` is falsy, else an OR over the common
    text fields (from / subject / body text)."""
    if not search:
        return "ALL"
    return OR(from_=search, subject=search, text=search)


def _to_header(msg: Any) -> MessageHeader:
    return MessageHeader(
        uid=msg.uid or "",
        from_=msg.from_ or "",
        subject=msg.subject or _NO_SUBJECT,
        date=msg.date_str or "",
        seen="\\Seen" in (msg.flags or ()),
    )


def _to_message(msg: Any) -> Message:
    return Message(
        uid=msg.uid or "",
        from_=msg.from_ or "",
        to=", ".join(msg.to or ()),
        subject=msg.subject or _NO_SUBJECT,
        date=msg.date_str or "",
        text=msg.text or "",
        html=msg.html or "",
    )


class ImapClient:
    """Read-only wrapper over an imap-tools mailbox.

    A ``mailbox_factory`` callable builds the underlying mailbox so tests can
    inject a fake (no real network). UIDs are returned newest-first
    (descending); pagination is the caller's job (slice the uid list).
    """

    def __init__(
        self,
        account: Account,
        mailbox_factory: Callable[[Account], Any] = _default_factory,
    ) -> None:
        self._account = account
        self._mailbox_factory = mailbox_factory
        self._box: Any | None = None
        # Folder currently SELECTed on the server, so repeated ops on the same
        # folder (list + fetch + load-more pages) skip the redundant round-trip.
        self._current_folder: str | None = None

    def connect(self) -> None:
        """Open the mailbox and log in. Failures become :class:`ImapError`."""
        try:
            box = self._mailbox_factory(self._account)
            box.login(self._account.email, self._account.password)
        except Exception as exc:  # noqa: BLE001 - normalize at the boundary
            raise ImapError(safe_reason(exc)) from exc
        self._box = box
        self._current_folder = None

    def _require_box(self) -> Any:
        if self._box is None:
            raise ImapError("not connected")
        return self._box

    def _select(self, box: Any, folder: str) -> None:
        """SELECT ``folder`` only if it is not already the current one."""
        if folder != self._current_folder:
            box.folder.set(folder)
            self._current_folder = folder

    def list_folders(self) -> list[str]:
        """Folder names, INBOX first then the rest alphabetically (case-insensitive)."""
        box = self._require_box()
        try:
            names = [f.name for f in box.folder.list()]
        except Exception as exc:  # noqa: BLE001
            raise ImapError(safe_reason(exc)) from exc
        rest = sorted((n for n in names if n.upper() != "INBOX"), key=str.lower)
        ordered: list[str] = []
        if any(n.upper() == "INBOX" for n in names):
            ordered.append(next(n for n in names if n.upper() == "INBOX"))
        ordered.extend(rest)
        return ordered

    def list_uids(self, folder: str, search: str | None = None) -> list[str]:
        """UIDs in ``folder`` matching ``search``, newest-first (descending)."""
        box = self._require_box()
        try:
            self._select(box, folder)
            uids = box.uids(criteria=_build_search(search))
        except Exception as exc:  # noqa: BLE001
            raise ImapError(safe_reason(exc)) from exc
        return sorted(uids, key=int, reverse=True)

    def fetch_headers(self, folder: str, uids: Sequence[str]) -> list[MessageHeader]:
        """Headers for ``uids`` (no mark-seen), re-ordered to match ``uids``."""
        if not uids:
            return []
        msgs = self._fetch_uids(folder, uids, headers_only=True)
        by_uid = {m.uid: m for m in msgs}
        return [_to_header(by_uid[u]) for u in uids if u in by_uid]

    def fetch_message(self, folder: str, uid: str) -> Message:
        """Full message body for ``uid`` (no mark-seen)."""
        msgs = self._fetch_uids(folder, [uid], headers_only=False)
        if not msgs:
            raise ImapError(f"message {uid} not found")
        return _to_message(msgs[0])

    def _fetch_uids(
        self, folder: str, uids: Iterable[str], *, headers_only: bool
    ) -> list[Any]:
        box = self._require_box()
        criteria = AND(uid=",".join(uids))
        try:
            self._select(box, folder)
            return list(
                box.fetch(
                    criteria,
                    mark_seen=False,  # BODY.PEEK: never set \Seen
                    headers_only=headers_only,
                    bulk=True,
                )
            )
        except Exception as exc:  # noqa: BLE001
            raise ImapError(safe_reason(exc)) from exc

    def close(self) -> None:
        """Log out of the mailbox if connected. Errors are swallowed."""
        if self._box is None:
            return
        try:
            self._box.logout()
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass
        finally:
            self._box = None
            self._current_folder = None
