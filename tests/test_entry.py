import sys
from pathlib import Path

import pytest

from imap_viewer.__main__ import (
    _candidate_dirs,
    find_default_account_file,
    load_accounts,
)


def test_find_default_account_file_returns_path_when_present(tmp_path):
    (tmp_path / "mail.txt").write_text("a@x.com:p:h:993\n", encoding="utf-8")
    assert find_default_account_file([tmp_path]) == str(tmp_path / "mail.txt")


def test_find_default_account_file_returns_none_when_absent(tmp_path):
    assert find_default_account_file([tmp_path]) is None


def test_find_default_account_file_prefers_first_dir(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "mail.txt").write_text("a@x.com:p:h:993\n", encoding="utf-8")
    (second / "mail.txt").write_text("b@x.com:p:h:993\n", encoding="utf-8")
    assert find_default_account_file([first, second]) == str(first / "mail.txt")


def test_find_default_account_file_skips_dirs_without_the_file(tmp_path):
    empty = tmp_path / "empty"
    has = tmp_path / "has"
    empty.mkdir()
    has.mkdir()
    (has / "mail.txt").write_text("a@x.com:p:h:993\n", encoding="utf-8")
    assert find_default_account_file([empty, has]) == str(has / "mail.txt")


def test_find_default_account_file_ignores_a_directory_named_mail_txt(tmp_path):
    (tmp_path / "mail.txt").mkdir()  # a dir, not a file -> must be ignored
    assert find_default_account_file([tmp_path]) is None


def test_candidate_dirs_dev_mode_is_cwd_only(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert _candidate_dirs() == [Path.cwd()]


def test_candidate_dirs_frozen_prepends_exe_dir(monkeypatch, tmp_path):
    exe_dir = tmp_path / "install"
    exe_dir.mkdir()
    monkeypatch.chdir(tmp_path)  # cwd differs from the exe folder
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "imap-viewer.exe"), raising=False)
    dirs = _candidate_dirs()
    assert dirs[0] == exe_dir.resolve()
    assert len(dirs) == 2


def test_candidate_dirs_dedupes_exe_dir_and_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # launched from the exe's own folder
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "imap-viewer.exe"), raising=False)
    assert len(_candidate_dirs()) == 1


def test_load_accounts_reads_and_parses(tmp_path):
    f = tmp_path / "accounts.txt"
    f.write_text("a@x.com:p:h:993\nbad\n", encoding="utf-8")
    result = load_accounts(str(f))
    assert len(result.accounts) == 1
    assert result.skipped_lines == [2]


def test_load_accounts_missing_file_raises(tmp_path):
    with pytest.raises(OSError):
        load_accounts(str(tmp_path / "nope.txt"))
