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
