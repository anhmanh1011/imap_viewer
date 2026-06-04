"""Application entry point."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

from imap_viewer.accounts.parser import ParseResult, parse_accounts

DEFAULT_ACCOUNT_FILENAME = "mail.txt"


def load_accounts(path: str) -> ParseResult:
    with open(path, encoding="utf-8", errors="replace") as f:
        return parse_accounts(f.read())


def find_default_account_file(dirs: Iterable[Path]) -> str | None:
    """Return the first ``mail.txt`` found in ``dirs``, or ``None``.

    Only a regular file counts (a directory named ``mail.txt`` is ignored), so
    the app can auto-load an account list sitting next to it without prompting.
    """
    for directory in dirs:
        candidate = directory / DEFAULT_ACCOUNT_FILENAME
        if candidate.is_file():
            return str(candidate)
    return None


def _candidate_dirs() -> list[Path]:
    """Where to look for a bundled ``mail.txt``: next to the app, then the cwd.

    When frozen by PyInstaller, ``sys.executable`` is the app's .exe, so its
    folder is the natural "next to the exe" location; otherwise fall back to the
    current working directory only.
    """
    dirs: list[Path] = []
    if getattr(sys, "frozen", False):
        dirs.append(Path(sys.executable).resolve().parent)
    dirs.append(Path.cwd())
    # Drop duplicates (e.g. launched from the exe's own folder) but keep order.
    return list(dict.fromkeys(dirs))


def main() -> int:
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    app = QApplication(sys.argv)

    from imap_viewer.ui.theme import DARK_STYLESHEET
    app.setStyleSheet(DARK_STYLESHEET)

    # 1) explicit path argument; 2) a mail.txt sitting next to the app;
    # 3) otherwise ask the user to pick one.
    path = sys.argv[1] if len(sys.argv) > 1 else find_default_account_file(
        _candidate_dirs()
    )
    if not path:
        path = QFileDialog.getOpenFileName(
            None, "Chọn file tài khoản (.txt)", "", "Text files (*.txt);;All files (*)"
        )[0]
    if not path:
        return 0

    try:
        result = load_accounts(path)
    except OSError as exc:
        QMessageBox.critical(
            None, "IMAP Viewer",
            f"Không đọc được file tài khoản:\n{exc.strerror or 'unknown error'}",
        )
        return 1
    if not result.accounts:
        QMessageBox.critical(None, "IMAP Viewer", "Không nạp được tài khoản hợp lệ nào.")
        return 1
    if result.skipped_lines or result.duplicates_removed:
        QMessageBox.information(
            None, "IMAP Viewer",
            f"Đã nạp {len(result.accounts)} tài khoản. "
            f"Bỏ qua {len(result.skipped_lines)} dòng lỗi, "
            f"{result.duplicates_removed} trùng lặp.\n\n"
            "Lưu ý: file chứa mật khẩu dạng văn bản thuần — hãy bảo mật file này.",
        )

    from imap_viewer.ui.main_window import MainWindow
    window = MainWindow(accounts=result.accounts)
    window.resize(1100, 720)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
