# Build a single-folder Windows app (one-folder is more reliable for QtWebEngine)
.\.venv\Scripts\pyinstaller `
    --name imap-viewer `
    --windowed `
    --noconfirm `
    --collect-all PySide6 `
    --collect-all PySide6.QtWebEngineCore `
    --collect-all imap_tools `
    src\imap_viewer\__main__.py
