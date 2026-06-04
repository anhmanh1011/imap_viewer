from imap_viewer.imap.worker import ImapWorker


def test_default_pool_is_bounded(qtbot):
    """The default worker uses a private, bounded pool (not the global one)."""
    worker = ImapWorker()
    assert worker._pool.maxThreadCount() == 2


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
