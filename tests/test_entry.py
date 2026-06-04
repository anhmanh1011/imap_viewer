import pytest

from imap_viewer.__main__ import load_accounts


def test_load_accounts_reads_and_parses(tmp_path):
    f = tmp_path / "accounts.txt"
    f.write_text("a@x.com:p:h:993\nbad\n", encoding="utf-8")
    result = load_accounts(str(f))
    assert len(result.accounts) == 1
    assert result.skipped_lines == [2]


def test_load_accounts_missing_file_raises(tmp_path):
    with pytest.raises(OSError):
        load_accounts(str(tmp_path / "nope.txt"))
