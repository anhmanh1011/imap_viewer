"""Pure helpers shared by the controller/worker (no Qt, fully unit-testable)."""

from __future__ import annotations

_MAX_REASON_LEN = 200


def safe_reason(exc: BaseException) -> str:
    """First line of the exception text, truncated. Never includes secrets:
    only the exception's own message is used, and it is clipped to one line."""
    text = str(exc).strip()
    first_line = text.splitlines()[0] if text else exc.__class__.__name__
    return first_line[:_MAX_REASON_LEN]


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
