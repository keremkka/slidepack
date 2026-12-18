"""SlidePack kullanıcı ayarlarını QSettings ile kalıcı olarak saklama katmanı."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings

from slidepack import APP_NAME


@dataclass
class AppSettings:
    """Arayüzde hatırlanan son kullanıcı tercihleri."""

    output_dir: str = ""
    batch_size: int = 10
    use_custom_range: bool = False
    page_range: str = ""
    image_format: str = "PNG"
    dpi: int = 200
    jpg_quality: int = 90
    last_browse_dir: str = ""


def _default_output_dir() -> str:
    return str(Path.home() / "Documents" / "SlidePack")


def load_settings() -> AppSettings:
    """Kayıtlı kullanıcı ayarlarını okur; yoksa güvenli varsayılanları döndürür."""
    qs = QSettings(APP_NAME, APP_NAME)
    default_out = _default_output_dir()

    batch_size = qs.value("batch_size", 10, type=int)
    if batch_size < 1:
        batch_size = 10

    dpi = qs.value("dpi", 200, type=int)
    if dpi not in {150, 200, 300}:
        dpi = 200

    jpg_quality = qs.value("jpg_quality", 90, type=int)
    jpg_quality = max(10, min(100, jpg_quality))

    image_format = str(qs.value("image_format", "PNG")).upper()
    if image_format not in {"PNG", "JPG"}:
        image_format = "PNG"

    return AppSettings(
        output_dir=str(qs.value("output_dir", default_out)) or default_out,
        batch_size=batch_size,
        use_custom_range=bool(qs.value("use_custom_range", False, type=bool)),
        page_range=str(qs.value("page_range", "")),
        image_format=image_format,
        dpi=dpi,
        jpg_quality=jpg_quality,
        last_browse_dir=str(qs.value("last_browse_dir", str(Path.home()))),
    )


def save_settings(settings: AppSettings) -> None:
    """Kullanıcı ayarlarını QSettings içine kaydeder."""
    qs = QSettings(APP_NAME, APP_NAME)
    qs.setValue("output_dir", settings.output_dir)
    qs.setValue("batch_size", settings.batch_size)
    qs.setValue("use_custom_range", settings.use_custom_range)
    qs.setValue("page_range", settings.page_range)
    qs.setValue("image_format", settings.image_format)
    qs.setValue("dpi", settings.dpi)
    qs.setValue("jpg_quality", settings.jpg_quality)
    qs.setValue("last_browse_dir", settings.last_browse_dir)
    qs.sync()
