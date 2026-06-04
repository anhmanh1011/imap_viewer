"""Application entry point."""

from __future__ import annotations

import sys

from imap_viewer.accounts.parser import ParseResult, parse_accounts


def load_accounts(path: str) -> ParseResult:
    with open(path, encoding="utf-8", errors="replace") as f:
        return parse_accounts(f.read())


def main() -> int:
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    app = QApplication(sys.argv)

    from imap_viewer.ui.theme import DARK_STYLESHEET
    app.setStyleSheet(DARK_STYLESHEET)

    path = sys.argv[1] if len(sys.argv) > 1 else QFileDialog.getOpenFileName(
        None, "Chọn file tài khoản (.txt)", "", "Text files (*.txt);;All files (*)"
    )[0]
    if not path:
        return 0

    try:
        result = load_accounts(path)
    except OSError as exc:
        QMessageBox.critical(
            None, "IMAP Viewer",
            f"Không đọc được file tài khoản:\n{exc.strerror or exc}",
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
