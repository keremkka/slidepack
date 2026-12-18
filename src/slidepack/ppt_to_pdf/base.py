"""PPT/PPTX dosyalarını PDF formatına dönüştürme arayüzü ve temel hata sınıfları."""

from __future__ import annotations


class PPTConversionError(RuntimeError):
    """PPT/PPTX dönüştürme sırasında oluşan genel hata."""


class NoPPTConverterError(PPTConversionError):
    """Sistemde kullanılabilir bir PowerPoint/LibreOffice dönüştürücüsü bulunamadığında fırlatılır."""
