"""SlidePack ana giriş noktası."""

from __future__ import annotations

import logging
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from slidepack import APP_NAME, __version__
from slidepack.gui import MainWindow, get_app_icon_path
from slidepack.logging_setup import setup_logging


def main() -> int:
    """SlidePack masaüstü uygulamasını başlatır."""
    log_path = setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("%s v%s başlatılıyor...", APP_NAME, __version__)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_NAME)

    icon_path = get_app_icon_path()
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow(log_file_path=log_path)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
