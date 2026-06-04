from imap_viewer.imap.tasks import GenerationGuard, safe_reason


def test_safe_reason_is_short_single_line():
    reason = safe_reason(RuntimeError("bad login\nsecret-trace-line"))
    assert reason == "bad login"
    assert len(reason) <= 200


def test_safe_reason_collapses_multiline_to_first_line():
    assert safe_reason(RuntimeError("line1\nline2")) == "line1"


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
