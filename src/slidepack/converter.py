"""PDF ve PowerPoint belgelerini sayfa sayfa görsellere dönüştürüp klasörlere ayıran çekirdek modül."""

from __future__ import annotations

import logging
import shutil
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

import pymupdf

from slidepack.platform_utils import ensure_writable_directory
from slidepack.ppt_to_pdf import convert_ppt_to_pdf
from slidepack.ppt_to_pdf.base import PPTConversionError
from slidepack.splitter import (
    compute_batches,
    compute_page_number_width,
    format_image_filename,
    next_available_subfolder,
    parse_page_range,
    resolve_output_subfolder,
)

logger = logging.getLogger(__name__)

SUPPORTED_PDF_EXTENSIONS = {".pdf"}
SUPPORTED_PPT_EXTENSIONS = {".ppt", ".pptx"}
SUPPORTED_EXTENSIONS = SUPPORTED_PDF_EXTENSIONS | SUPPORTED_PPT_EXTENSIONS


class ConflictResolution(str, Enum):
    """Çıktı klasörü zaten mevcut olduğunda uygulanacak eylem."""

    OVERWRITE = "overwrite"
    SKIP = "skip"
    NEW_FOLDER = "new_folder"
    CANCEL = "cancel"


class ConversionCancelled(Exception):
    """Kullanıcı dönüştürmeyi iptal ettiğinde fırlatılır."""


class ConversionError(RuntimeError):
    """Dönüştürme sırasında kullanıcıya gösterilecek açıklayıcı hata."""


@dataclass(frozen=True)
class ConversionOptions:
    """Tek bir dönüştürme işi için kullanıcı ayarları."""

    output_dir: Path
    batch_size: int = 10
    page_range: str | None = None
    image_format: str = "PNG"
    dpi: int = 200
    jpg_quality: int = 90


@dataclass
class FileConversionResult:
    """Tek bir kaynak dosyanın dönüştürme sonucu."""

    source_file: Path
    output_folder: Path | None
    total_pages_in_doc: int = 0
    expected_pages: int = 0
    generated_pages: int = 0
    folders_created: int = 0
    missing_pages: list[int] = field(default_factory=list)
    skipped: bool = False
    backend_used: str = "PyMuPDF"


ProgressCallback = Callable[[int, int, int], None]
StatusCallback = Callable[[str], None]
PasswordCallback = Callable[[Path, bool], str | None]
ConflictCallback = Callable[[Path, Path], ConflictResolution]
CancelCheck = Callable[[], bool]


def _check_cancelled(cancel_check: CancelCheck | None) -> None:
    if cancel_check is not None and cancel_check():
        raise ConversionCancelled("İşlem kullanıcı tarafından iptal edildi.")


def _validate_source_file(source_file: Path) -> None:
    if not source_file.exists() or not source_file.is_file():
        raise ConversionError(f"Dosya bulunamadı: {source_file}")

    ext = source_file.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ConversionError(
            f"Desteklenmeyen dosya türü ({ext}): {source_file.name}. "
            "Desteklenen türler: .pdf, .ppt, .pptx"
        )

    if source_file.stat().st_size == 0:
        raise ConversionError(f"Dosya boş (0 bayt): {source_file.name}")


def _open_pdf_document(
    pdf_path: Path,
    source_file: Path,
    password_callback: PasswordCallback | None,
) -> pymupdf.Document:
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as exc:
        raise ConversionError(
            f"Dosya bozuk veya geçerli bir PDF değil ({source_file.name}): {exc}"
        ) from exc

    if doc.is_encrypted and doc.needs_pass:
        if password_callback is None:
            doc.close()
            raise ConversionError(
                f"Şifreli PDF dosyası açılamadı (parola gerekli): {source_file.name}"
            )

        retry = False
        while doc.needs_pass:
            password = password_callback(source_file, retry)
            if password is None:
                doc.close()
                raise ConversionError(
                    f"Şifreli PDF dosyası için parola girilmedi: {source_file.name}"
                )
            if doc.authenticate(password) > 0:
                break
            retry = True

    if doc.page_count < 1:
        doc.close()
        raise ConversionError(f"Belge hiç sayfa içermiyor: {source_file.name}")

    return doc


def _resolve_target_folder(
    base_output_dir: Path,
    source_file: Path,
    conflict_callback: ConflictCallback | None,
) -> tuple[Path | None, bool]:
    """Hedef çıktı alt klasörünü çakışma politikasına göre belirler.

    Returns:
        (hedef_klasor_yolu_veya_None, atlandi_mi)
    """
    target_dir = resolve_output_subfolder(base_output_dir, source_file)
    if not target_dir.exists():
        return target_dir, False

    resolution = ConflictResolution.NEW_FOLDER
    if conflict_callback is not None:
        resolution = conflict_callback(source_file, target_dir)

    if resolution == ConflictResolution.SKIP:
        return None, True
    if resolution == ConflictResolution.CANCEL:
        raise ConversionCancelled("İşlem kullanıcı tarafından iptal edildi.")
    if resolution == ConflictResolution.NEW_FOLDER:
        return next_available_subfolder(target_dir), False

    # OVERWRITE: eski yarım veya farklı sayıdaki klasörlerin karışmaması için temizle
    try:
        shutil.rmtree(target_dir)
    except OSError as exc:
        raise ConversionError(
            f"Mevcut çıktı klasörü temizlenemedi ({target_dir}): {exc}"
        ) from exc
    return target_dir, False


def _save_pixmap(
    pix: pymupdf.Pixmap,
    output_path: Path,
    image_format: str,
    jpg_quality: int,
) -> None:
    fmt = image_format.upper()
    if fmt in {"JPG", "JPEG"}:
        pix.save(str(output_path), jpg_quality=jpg_quality)
    else:
        pix.save(str(output_path))


def convert_file(
    source_file: Path,
    options: ConversionOptions,
    *,
    progress_callback: ProgressCallback | None = None,
    status_callback: StatusCallback | None = None,
    password_callback: PasswordCallback | None = None,
    conflict_callback: ConflictCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> FileConversionResult:
    """Tek bir PDF veya PPT/PPTX dosyasını sayfa sayfa görsellere dönüştürür."""
    _check_cancelled(cancel_check)
    _validate_source_file(source_file)
    ensure_writable_directory(options.output_dir)

    ext = source_file.suffix.lower()
    image_format = options.image_format.upper()
    if image_format == "JPEG":
        image_format = "JPG"
    if image_format not in {"PNG", "JPG"}:
        raise ConversionError(f"Desteklenmeyen görsel formatı: {options.image_format}")

    target_root, skipped = _resolve_target_folder(
        options.output_dir,
        source_file,
        conflict_callback,
    )
    if skipped or target_root is None:
        logger.info("Kullanıcı seçimiyle dosya atlandı: %s", source_file)
        return FileConversionResult(
            source_file=source_file,
            output_folder=None,
            skipped=True,
        )

    backend_used = "PyMuPDF"
    temp_dir_obj: tempfile.TemporaryDirectory[str] | None = None

    try:
        if ext in SUPPORTED_PPT_EXTENSIONS:
            _check_cancelled(cancel_check)
            if status_callback:
                status_callback(
                    f"Sunum PDF'e dönüştürülüyor: {source_file.name}..."
                )
            temp_dir_obj = tempfile.TemporaryDirectory(prefix="slidepack_pdf_")
            temp_pdf = Path(temp_dir_obj.name) / f"{source_file.stem}.pdf"
            try:
                pdf_to_render, ppt_backend = convert_ppt_to_pdf(source_file, temp_pdf)
                backend_used = f"{ppt_backend} + PyMuPDF"
            except PPTConversionError as exc:
                raise ConversionError(str(exc)) from exc
        else:
            pdf_to_render = source_file

        _check_cancelled(cancel_check)
        doc = _open_pdf_document(pdf_to_render, source_file, password_callback)
        try:
            total_pages = doc.page_count
            try:
                selected_pages = parse_page_range(options.page_range, total_pages)
            except ValueError as exc:
                raise ConversionError(f"{source_file.name}: {exc}") from exc

            batches = compute_batches(
                selected_pages,
                options.batch_size,
                total_pages_in_doc=total_pages,
            )
            page_width = compute_page_number_width(total_pages)

            target_root.mkdir(parents=True, exist_ok=True)
            expected_files: list[tuple[int, Path]] = []
            total_selected = len(selected_pages)
            processed = 0

            logger.info(
                "Dönüştürme başladı: %s | toplam=%d | seçilen=%d | klasör=%d | format=%s | dpi=%d",
                source_file,
                total_pages,
                total_selected,
                len(batches),
                image_format,
                options.dpi,
            )

            for batch in batches:
                _check_cancelled(cancel_check)
                batch_dir = target_root / batch.folder_name
                batch_dir.mkdir(parents=True, exist_ok=True)

                for page_num in batch.pages:
                    _check_cancelled(cancel_check)
                    page = doc.load_page(page_num - 1)
                    try:
                        # alpha=False: sayfa döndürme/boyutu korunur, saydam arkaplan sorunları önlenir
                        pix = page.get_pixmap(dpi=options.dpi, alpha=False)
                        try:
                            filename = format_image_filename(
                                page_num,
                                image_format,
                                page_width=page_width,
                            )
                            out_path = batch_dir / filename
                            _save_pixmap(pix, out_path, image_format, options.jpg_quality)
                            expected_files.append((page_num, out_path))
                        finally:
                            pix = None
                    finally:
                        page = None

                    processed += 1
                    if progress_callback:
                        progress_callback(processed, total_selected, page_num)

            missing_pages = [
                page_num
                for page_num, path in expected_files
                if not path.is_file() or path.stat().st_size == 0
            ]
            generated_pages = len(expected_files) - len(missing_pages)

            if missing_pages:
                logger.warning(
                    "Bazı sayfalar eksik üretildi (%s): %s",
                    source_file.name,
                    missing_pages,
                )

            return FileConversionResult(
                source_file=source_file,
                output_folder=target_root,
                total_pages_in_doc=total_pages,
                expected_pages=total_selected,
                generated_pages=generated_pages,
                folders_created=len(batches),
                missing_pages=missing_pages,
                skipped=False,
                backend_used=backend_used,
            )
        finally:
            doc.close()
    finally:
        if temp_dir_obj is not None:
            temp_dir_obj.cleanup()
