"""SlidePack için dönen dosya günlüğü (rotating log) yapılandırması."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from slidepack import APP_NAME

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_app_data_dir() -> Path:
    """Kullanıcıya uygun uygulama veri dizinini döndürür."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
        return root / APP_NAME

    base = os.environ.get("XDG_STATE_HOME") or os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / APP_NAME.lower()


def get_log_file_path() -> Path:
    """Dönen günlük dosyasının tam yolunu döndürür."""
    return get_app_data_dir() / "logs" / "slidepack.log"


def setup_logging(level: int = logging.INFO) -> Path:
    """Uygulama genelinde dönen dosya günlüğünü başlatır ve dosya yolunu döndürür."""
    log_path = get_log_file_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger("slidepack")
    root_logger.setLevel(level)

    # Tekrar çağrıldığında yinelenen handler eklenmesini önle
    for existing in root_logger.handlers:
        if isinstance(existing, RotatingFileHandler) and Path(existing.baseFilename) == log_path:
            return log_path

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    return log_path
