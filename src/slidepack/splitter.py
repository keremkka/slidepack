"""Sayfa aralığı ayrıştırma, gruplama ve klasör/dosya adlandırma mantığı."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(frozen=True)
class PageBatch:
    """Tek bir çıktı alt klasörüne karşılık gelen sayfa grubu."""

    index: int
    pages: tuple[int, ...]
    folder_name: str

    @property
    def start_page(self) -> int:
        return self.pages[0]

    @property
    def end_page(self) -> int:
        return self.pages[-1]


def parse_page_range(range_spec: str | None, total_pages: int) -> list[int]:
    """Kullanıcının girdiği sayfa aralığını 1 tabanlı sıralı sayfa numaralarına dönüştürür.

    Örnekler:
        None veya "" -> [1, 2, ..., total_pages]
        "20-60" -> [20, 21, ..., 60]
        "1-5, 10, 15-17" -> [1, 2, 3, 4, 5, 10, 15, 16, 17]
    """
    if total_pages < 1:
        raise ValueError("Belge hiç sayfa içermiyor.")

    if range_spec is None or not range_spec.strip():
        return list(range(1, total_pages + 1))

    selected: set[int] = set()
    parts = [part.strip() for part in range_spec.split(",")]

    for part in parts:
        if not part:
            raise ValueError(
                f"Geçersiz sayfa aralığı biçimi: '{range_spec}'. Örnek: 20-60"
            )

        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2 or not bounds[0].strip() or not bounds[1].strip():
                raise ValueError(
                    f"Geçersiz sayfa aralığı parçası: '{part}'. Örnek: 20-60"
                )
            start_str, end_str = bounds[0].strip(), bounds[1].strip()
            if not (start_str.isdigit() and end_str.isdigit()):
                raise ValueError(
                    f"Sayfa numaraları pozitif tam sayı olmalıdır: '{part}'"
                )
            start, end = int(start_str), int(end_str)
            if start < 1 or end < 1:
                raise ValueError(
                    f"Sayfa numaraları 1 veya daha büyük olmalıdır: '{part}'"
                )
            if start > end:
                raise ValueError(
                    f"Başlangıç sayfası bitiş sayfasından büyük olamaz: '{part}'"
                )
            if end > total_pages:
                raise ValueError(
                    f"Sayfa aralığı ({start}-{end}) belgedeki toplam sayfa sayısını ({total_pages}) aşıyor."
                )
            selected.update(range(start, end + 1))
        else:
            if not part.isdigit():
                raise ValueError(
                    f"Geçersiz sayfa numarası: '{part}'. Örnek: 20-60"
                )
            page = int(part)
            if page < 1:
                raise ValueError(
                    f"Sayfa numarası 1 veya daha büyük olmalıdır: '{part}'"
                )
            if page > total_pages:
                raise ValueError(
                    f"Seçilen sayfa ({page}) belgedeki toplam sayfa sayısını ({total_pages}) aşıyor."
                )
            selected.add(page)

    if not selected:
        raise ValueError("Seçilen sayfa aralığı boş.")

    return sorted(selected)


def compute_page_number_width(max_page: int) -> int:
    """Sayfa numaraları için sıfır dolgu genişliğini hesaplar (en az 3 hane)."""
    return max(3, len(str(max(1, max_page))))


def compute_batches(
    pages: Sequence[int],
    batch_size: int,
    total_pages_in_doc: int | None = None,
) -> list[PageBatch]:
    """Seçilen sayfa listesini belirtilen boyutta numaralı klasör gruplarına ayırır.

    Klasör ve sayfa numaraları her zaman belgedeki ORİJİNAL sayfa numaralarını korur.
    """
    if batch_size < 1:
        raise ValueError("Klasör başına sayfa sayısı en az 1 olmalıdır.")
    if not pages:
        raise ValueError("Gruplanacak en az bir sayfa olmalıdır.")

    ordered_pages = list(pages)
    max_page = max(total_pages_in_doc or 0, max(ordered_pages))
    page_width = compute_page_number_width(max_page)

    chunks = [
        tuple(ordered_pages[i : i + batch_size])
        for i in range(0, len(ordered_pages), batch_size)
    ]
    index_width = max(2, len(str(len(chunks))))

    batches: list[PageBatch] = []
    for idx, chunk in enumerate(chunks, start=1):
        start_str = f"{chunk[0]:0{page_width}d}"
        end_str = f"{chunk[-1]:0{page_width}d}"
        folder_name = f"{idx:0{index_width}d}_Sayfa_{start_str}-{end_str}"
        batches.append(
            PageBatch(
                index=idx,
                pages=chunk,
                folder_name=folder_name,
            )
        )
    return batches


def format_image_filename(
    page_number: int,
    image_format: str,
    page_width: int = 3,
) -> str:
    """Global sayfa numarasını kullanarak çıktı görsel dosya adını oluşturur."""
    ext = image_format.lower().lstrip(".")
    if ext == "jpeg":
        ext = "jpg"
    return f"page_{page_number:0{page_width}d}.{ext}"


def sanitize_folder_name(name: str) -> str:
    """Türkçe karakterleri ve boşlukları koruyarak geçersiz dosya sistemi karakterlerini temizler."""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", name).strip().rstrip(".")
    return cleaned or "SlidePack_Output"


def resolve_output_subfolder(base_output_dir: Path, source_file: Path) -> Path:
    """Kaynak dosya adından ana çıktı alt klasör yolunu türetir."""
    safe_stem = sanitize_folder_name(source_file.stem)
    return base_output_dir / safe_stem


def next_available_subfolder(target_dir: Path) -> Path:
    """Mevcut klasör varsa _2, _3, ... şeklinde ilk boş klasör yolunu döndürür."""
    if not target_dir.exists():
        return target_dir

    counter = 2
    while True:
        candidate = target_dir.parent / f"{target_dir.name}_{counter}"
        if not candidate.exists():
            return candidate
        counter += 1
