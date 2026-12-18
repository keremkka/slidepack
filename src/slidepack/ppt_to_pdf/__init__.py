"""Platforma uygun PPT/PPTX -> PDF dönüştürme yönlendiricisi."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from slidepack.ppt_to_pdf.base import NoPPTConverterError, PPTConversionError
from slidepack.ppt_to_pdf.libreoffice import (
    convert_with_libreoffice,
    is_libreoffice_available,
)

logger = logging.getLogger(__name__)


def _missing_converter_message() -> str:
    if sys.platform == "win32":
        return (
            "PPT/PPTX dosyalarını dönüştürmek için Microsoft PowerPoint veya LibreOffice bulunamadı.\n"
            "Çözüm önerileri:\n"
            "1. Microsoft PowerPoint veya ücretsiz LibreOffice (https://www.libreoffice.org) kurun.\n"
            "2. Veya sunumunuzu PowerPoint/Google Slides içinden elle PDF olarak dışa aktarıp "
            "SlidePack'e PDF dosyasını verin."
        )
    return (
        "PPT/PPTX dosyalarını dönüştürmek için sistemde LibreOffice ('soffice') bulunamadı.\n"
        "Çözüm önerileri:\n"
        "1. LibreOffice'i kurun (örn. Ubuntu/Debian: sudo apt install libreoffice).\n"
        "2. Veya sunumunuzu elle PDF olarak dışa aktarıp SlidePack'e PDF dosyasını verin."
    )


def convert_ppt_to_pdf(input_path: Path, output_pdf: Path) -> tuple[Path, str]:
    """PPT/PPTX dosyasını platforma en uygun arka uçla PDF'e dönüştürür.

    Returns:
        (pdf_yolu, kullanilan_arka_uc_adi)
    """
    if sys.platform == "win32":
        from slidepack.ppt_to_pdf.windows_com import (
            convert_with_powerpoint_com,
            is_powerpoint_available,
        )

        if is_powerpoint_available():
            try:
                pdf_path = convert_with_powerpoint_com(input_path, output_pdf)
                return pdf_path, "Microsoft PowerPoint (COM)"
            except PPTConversionError as exc:
                logger.warning(
                    "PowerPoint COM dönüştürmesi başarısız oldu: %s", exc
                )
                if is_libreoffice_available():
                    logger.info("LibreOffice yedek dönüştürücüsüne geçiliyor.")
                    pdf_path = convert_with_libreoffice(input_path, output_pdf)
                    return pdf_path, "LibreOffice (yedek)"
                raise

        if is_libreoffice_available():
            logger.info("PowerPoint bulunamadı; LibreOffice kullanılıyor.")
            pdf_path = convert_with_libreoffice(input_path, output_pdf)
            return pdf_path, "LibreOffice"

        raise NoPPTConverterError(_missing_converter_message())

    if is_libreoffice_available():
        pdf_path = convert_with_libreoffice(input_path, output_pdf)
        return pdf_path, "LibreOffice"

    raise NoPPTConverterError(_missing_converter_message())
