"""SlidePack PDF dönüştürme ve hata yönetimi birim/entegrasyon testleri."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
import pytest

from slidepack.converter import (
    ConflictResolution,
    ConversionError,
    ConversionOptions,
    convert_file,
)
from slidepack.ppt_to_pdf import convert_ppt_to_pdf
from slidepack.ppt_to_pdf.base import NoPPTConverterError


def _create_sample_pdf(
    path: Path,
    num_pages: int,
    *,
    rotate_pages: dict[int, int] | None = None,
    password: str | None = None,
) -> Path:
    doc = pymupdf.open()
    for i in range(1, num_pages + 1):
        page = doc.new_page(width=640, height=360)
        page.insert_text((48, 90), f"Slayt {i} / {num_pages} - Türkçe İçerik ğüşiöç", fontsize=22)
        if rotate_pages and i in rotate_pages:
            page.set_rotation(rotate_pages[i])

    if password:
        doc.save(
            str(path),
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw=password,
            owner_pw=password,
        )
    else:
        doc.save(str(path))
    doc.close()
    return path


def test_convert_pdf_batching_and_rotation(tmp_path: Path) -> None:
    pdf_path = _create_sample_pdf(
        tmp_path / "Türkçe Sunum Özel 01.pdf",
        num_pages=25,
        rotate_pages={2: 90},
    )
    out_dir = tmp_path / "çıktı klasörü"

    res = convert_file(
        pdf_path,
        ConversionOptions(
            output_dir=out_dir,
            batch_size=10,
            image_format="PNG",
            dpi=150,
        ),
    )

    assert not res.skipped
    assert res.total_pages_in_doc == 25
    assert res.expected_pages == 25
    assert res.generated_pages == 25
    assert res.folders_created == 3
    assert res.missing_pages == []
    assert res.output_folder == out_dir / "Türkçe Sunum Özel 01"

    folders = sorted(p.name for p in res.output_folder.iterdir() if p.is_dir())
    assert folders == ["01_Sayfa_001-010", "02_Sayfa_011-020", "03_Sayfa_021-025"]
    assert (res.output_folder / "01_Sayfa_001-010" / "page_001.png").is_file()
    assert (res.output_folder / "03_Sayfa_021-025" / "page_025.png").is_file()

    # Döndürülen 2. sayfanın dikey boyutlara (width < height) sahip olduğunu doğrula
    pix_p1 = pymupdf.Pixmap(str(res.output_folder / "01_Sayfa_001-010" / "page_001.png"))
    pix_p2 = pymupdf.Pixmap(str(res.output_folder / "01_Sayfa_001-010" / "page_002.png"))
    assert pix_p1.width > pix_p1.height
    assert pix_p2.height > pix_p2.width


def test_convert_pdf_custom_range_jpg(tmp_path: Path) -> None:
    pdf_path = _create_sample_pdf(tmp_path / "deck.pdf", num_pages=65)
    out_dir = tmp_path / "out"

    res = convert_file(
        pdf_path,
        ConversionOptions(
            output_dir=out_dir,
            batch_size=10,
            page_range="20-60",
            image_format="JPG",
            dpi=150,
            jpg_quality=85,
        ),
    )

    assert res.expected_pages == 41
    assert res.generated_pages == 41
    assert res.folders_created == 5
    assert res.missing_pages == []
    assert (out_dir / "deck" / "01_Sayfa_020-029" / "page_020.jpg").is_file()
    assert (out_dir / "deck" / "05_Sayfa_060-060" / "page_060.jpg").is_file()


def test_password_protected_pdf(tmp_path: Path) -> None:
    pdf_path = _create_sample_pdf(tmp_path / "secret.pdf", num_pages=3, password="gizli")
    out_dir = tmp_path / "out"

    # Parola verilmezse net hata
    with pytest.raises(ConversionError, match="parola"):
        convert_file(
            pdf_path,
            ConversionOptions(output_dir=out_dir, batch_size=10),
        )

    # Doğru parola ile başarılı dönüşüm
    res = convert_file(
        pdf_path,
        ConversionOptions(output_dir=out_dir, batch_size=10),
        password_callback=lambda _p, _retry: "gizli",
    )
    assert res.generated_pages == 3


def test_corrupted_and_empty_files_raise(tmp_path: Path) -> None:
    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")

    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"not a pdf at all")

    with pytest.raises(ConversionError, match="boş"):
        convert_file(empty_pdf, ConversionOptions(output_dir=tmp_path / "out"))

    with pytest.raises(ConversionError, match="bozuk"):
        convert_file(corrupt_pdf, ConversionOptions(output_dir=tmp_path / "out"))


def test_conflict_resolutions(tmp_path: Path) -> None:
    pdf_path = _create_sample_pdf(tmp_path / "slides.pdf", num_pages=4)
    out_dir = tmp_path / "out"
    opts = ConversionOptions(output_dir=out_dir, batch_size=2, dpi=150)

    first = convert_file(pdf_path, opts)
    assert first.output_folder == out_dir / "slides"

    skipped = convert_file(
        pdf_path,
        opts,
        conflict_callback=lambda _s, _d: ConflictResolution.SKIP,
    )
    assert skipped.skipped

    second = convert_file(
        pdf_path,
        opts,
        conflict_callback=lambda _s, _d: ConflictResolution.NEW_FOLDER,
    )
    assert second.output_folder == out_dir / "slides_2"

    overwritten = convert_file(
        pdf_path,
        opts,
        conflict_callback=lambda _s, _d: ConflictResolution.OVERWRITE,
    )
    assert overwritten.output_folder == out_dir / "slides"
    assert overwritten.generated_pages == 4


def test_linux_ppt_backend_does_not_require_pywin32(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        "slidepack.ppt_to_pdf.is_libreoffice_available",
        lambda: False,
    )

    dummy_ppt = tmp_path / "demo.pptx"
    dummy_ppt.write_bytes(b"PK\x03\x04dummy")

    with pytest.raises(NoPPTConverterError, match="LibreOffice"):
        convert_ppt_to_pdf(dummy_ppt, tmp_path / "demo.pdf")
