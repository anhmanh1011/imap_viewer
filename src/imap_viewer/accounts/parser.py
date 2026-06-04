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
