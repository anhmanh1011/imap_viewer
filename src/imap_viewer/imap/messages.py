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
