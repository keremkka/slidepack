"""SlidePack sayfa aralığı, gruplama ve adlandırma birim testleri."""

from __future__ import annotations

from pathlib import Path

import pytest

from slidepack.splitter import (
    compute_batches,
    compute_page_number_width,
    format_image_filename,
    next_available_subfolder,
    parse_page_range,
    resolve_output_subfolder,
)


class TestComputeBatches:
    """Klasörleme ve adlandırma mantığı testleri."""

    def test_100_pages_batch_10(self) -> None:
        pages = list(range(1, 101))
        batches = compute_batches(pages, batch_size=10, total_pages_in_doc=100)

        assert len(batches) == 10
        assert batches[0].folder_name == "01_Sayfa_001-010"
        assert batches[0].pages == tuple(range(1, 11))
        assert batches[1].folder_name == "02_Sayfa_011-020"
        assert batches[-1].folder_name == "10_Sayfa_091-100"
        assert batches[-1].pages == tuple(range(91, 101))

    def test_95_pages_batch_10(self) -> None:
        pages = list(range(1, 96))
        batches = compute_batches(pages, batch_size=10, total_pages_in_doc=95)

        assert len(batches) == 10
        assert batches[-2].folder_name == "09_Sayfa_081-090"
        assert batches[-1].folder_name == "10_Sayfa_091-095"
        assert batches[-1].pages == (91, 92, 93, 94, 95)

    def test_7_pages_batch_10(self) -> None:
        pages = list(range(1, 8))
        batches = compute_batches(pages, batch_size=10, total_pages_in_doc=7)

        assert len(batches) == 1
        assert batches[0].folder_name == "01_Sayfa_001-007"
        assert batches[0].pages == (1, 2, 3, 4, 5, 6, 7)

    def test_1_page(self) -> None:
        batches = compute_batches([1], batch_size=10, total_pages_in_doc=1)

        assert len(batches) == 1
        assert batches[0].folder_name == "01_Sayfa_001-001"
        assert batches[0].pages == (1,)

    def test_batch_size_larger_than_page_count(self) -> None:
        pages = list(range(1, 26))
        batches = compute_batches(pages, batch_size=100, total_pages_in_doc=25)

        assert len(batches) == 1
        assert batches[0].folder_name == "01_Sayfa_001-025"
        assert len(batches[0].pages) == 25

    def test_custom_range_20_to_60_batch_10(self) -> None:
        selected = parse_page_range("20-60", total_pages=100)
        batches = compute_batches(selected, batch_size=10, total_pages_in_doc=100)

        assert [b.folder_name for b in batches] == [
            "01_Sayfa_020-029",
            "02_Sayfa_030-039",
            "03_Sayfa_040-049",
            "04_Sayfa_050-059",
            "05_Sayfa_060-060",
        ]
        assert batches[0].pages[0] == 20
        assert batches[0].pages[-1] == 29
        assert batches[-1].pages == (60,)

        # Global dosya adları da orijinal sayfa numarasını kullanmalı
        width = compute_page_number_width(100)
        assert format_image_filename(20, "PNG", page_width=width) == "page_020.png"
        assert format_image_filename(60, "JPG", page_width=width) == "page_060.jpg"

    def test_four_digit_padding_for_1000_plus_pages(self) -> None:
        pages = list(range(1, 1051))
        batches = compute_batches(pages, batch_size=10, total_pages_in_doc=1050)

        assert len(batches) == 105
        assert batches[0].folder_name == "001_Sayfa_0001-0010"
        assert batches[-1].folder_name == "105_Sayfa_1041-1050"
        assert format_image_filename(1050, "png", page_width=4) == "page_1050.png"

    def test_invalid_batch_size_raises(self) -> None:
        with pytest.raises(ValueError):
            compute_batches([1, 2], batch_size=0)


class TestParsePageRange:
    """Sayfa aralığı ayrıştırma testleri."""

    def test_none_or_empty_returns_all_pages(self) -> None:
        assert parse_page_range(None, 5) == [1, 2, 3, 4, 5]
        assert parse_page_range("   ", 3) == [1, 2, 3]

    def test_mixed_ranges_and_singles(self) -> None:
        assert parse_page_range("1-3, 7, 10-12", 15) == [1, 2, 3, 7, 10, 11, 12]

    @pytest.mark.parametrize(
        "spec",
        ["0-5", "10-5", "1-20", "abc", "1-", "-5", "1--3", "1, "],
    )
    def test_invalid_ranges_raise(self, spec: str) -> None:
        with pytest.raises(ValueError):
            parse_page_range(spec, total_pages=10)


class TestFolderNaming:
    """Alt klasör oluşturma ve çakışma adlandırma testleri."""

    def test_turkish_characters_and_spaces_preserved(self, tmp_path: Path) -> None:
        src = Path("Ders Notları - Türkçe Öğretim ğüşiöç.pdf")
        target = resolve_output_subfolder(tmp_path, src)
        assert target == tmp_path / "Ders Notları - Türkçe Öğretim ğüşiöç"

    def test_next_available_subfolder(self, tmp_path: Path) -> None:
        base = tmp_path / "Sunum"
        assert next_available_subfolder(base) == base

        base.mkdir()
        assert next_available_subfolder(base) == tmp_path / "Sunum_2"

        (tmp_path / "Sunum_2").mkdir()
        assert next_available_subfolder(base) == tmp_path / "Sunum_3"
