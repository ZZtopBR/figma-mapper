"""Figma Mapper — Entry Point with logging and crash handler."""
import sys
import os
import logging
import traceback
from datetime import datetime

# Ensure app directory is in path for imports
app_dir = os.path.dirname(os.path.abspath(__file__))
if app_dir not in sys.path:
    sys.path.insert(0, app_dir)

from config import APP_DIR, APP_NAME, APP_USER_MODEL_ID

# Setup logging to file
LOG_FILE = os.path.join(APP_DIR, "figma_mapper.log")
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stderr),
    ],
)
log = logging.getLogger("mapper")


def exception_hook(exc_type, exc_value, exc_tb):
    """Global exception handler — log and show dialog."""
    msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    log.critical(f"UNHANDLED EXCEPTION:\n{msg}")
    # Try to show a dialog
    try:
        from PyQt6.QtWidgets import QMessageBox, QApplication
        app = QApplication.instance()
        if app:
            dlg = QMessageBox()
            dlg.setIcon(QMessageBox.Icon.Critical)
            dlg.setWindowTitle("Figma Mapper — Crash")
            dlg.setText("O app encontrou um erro fatal.")
            dlg.setDetailedText(msg)
            dlg.exec()
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc_value, exc_tb)


sys.excepthook = exception_hook


def main():
    log.info(f"=== {APP_NAME} starting ===")
    log.info(f"Python {sys.version}")
    log.info(f"App dir: {app_dir}")

    # Set AppUserModelID for Windows taskbar grouping
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        log.debug("AppUserModelID set")
    except Exception as e:
        log.warning(f"AppUserModelID failed: {e}")

    # High DPI support
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

    try:
        from PyQt6.QtWidgets import QApplication
        log.debug("PyQt6 imported")

        app = QApplication(sys.argv)
        app.setApplicationName(APP_NAME)
        log.debug("QApplication created")

        from ui.main_window import MainWindow
        log.debug("MainWindow imported")

        window = MainWindow()
        log.info("MainWindow created")
        window.show()
        log.info("Window shown — entering event loop")

        sys.exit(app.exec())
    except Exception:
        log.critical(f"FATAL:\n{traceback.format_exc()}")
        raise


if __name__ == "__main__":
    main()
