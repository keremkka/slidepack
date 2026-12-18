"""LibreOffice (soffice --headless) kullanarak PPT/PPTX -> PDF dönüştürücü."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from slidepack.ppt_to_pdf.base import PPTConversionError

logger = logging.getLogger(__name__)


def find_soffice_binary() -> str | None:
    """Sistemde LibreOffice `soffice` çalıştırılabilir dosyasını arar."""
    for candidate in ("soffice", "libreoffice"):
        found = shutil.which(candidate)
        if found:
            return found

    if sys.platform == "win32":
        windows_candidates = [
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ]
        for path in windows_candidates:
            if path.is_file():
                return str(path)

    return None


def is_libreoffice_available() -> bool:
    """LibreOffice headless dönüştürmesinin kullanılabilir olup olmadığını döndürür."""
    return find_soffice_binary() is not None


def convert_with_libreoffice(
    input_path: Path,
    output_pdf: Path,
    timeout_sec: int = 300,
) -> Path:
    """LibreOffice headless kullanarak PPT/PPTX dosyasını PDF'e dönüştürür."""
    soffice = find_soffice_binary()
    if not soffice:
        raise PPTConversionError("LibreOffice (soffice) ikili dosyası bulunamadı.")

    resolved_input = input_path.resolve()
    resolved_output = output_pdf.resolve()
    resolved_output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="slidepack_lo_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        profile_dir = tmp_dir / "profile"
        out_dir = tmp_dir / "out"
        profile_dir.mkdir()
        out_dir.mkdir()

        # İzole kullanıcı profili: açık başka LibreOffice örnekleriyle çakışmayı önler
        profile_uri = profile_dir.as_uri()
        cmd = [
            soffice,
            "--headless",
            "--norestore",
            "--nolockcheck",
            f"-env:UserInstallation={profile_uri}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(out_dir),
            str(resolved_input),
        ]

        logger.info("LibreOffice ile PDF dönüştürme başlatılıyor: %s", resolved_input)
        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise PPTConversionError(
                f"LibreOffice dönüştürmesi zaman aşımına uğradı ({timeout_sec} sn): {input_path.name}"
            ) from exc
        except OSError as exc:
            raise PPTConversionError(
                f"LibreOffice çalıştırılamadı ({soffice}): {exc}"
            ) from exc

        generated_pdf = out_dir / f"{resolved_input.stem}.pdf"
        if not generated_pdf.is_file():
            pdfs = list(out_dir.glob("*.pdf"))
            if pdfs:
                generated_pdf = pdfs[0]

        if completed.returncode != 0 or not generated_pdf.is_file():
            stderr = (completed.stderr or "").strip()
            stdout = (completed.stdout or "").strip()
            detail = stderr or stdout or f"çıkış kodu {completed.returncode}"
            raise PPTConversionError(
                f"LibreOffice sunumu PDF'e dönüştüremedi ({input_path.name}): {detail}"
            )

        if generated_pdf.stat().st_size == 0:
            raise PPTConversionError(
                f"LibreOffice boş bir PDF dosyası üretti: {input_path.name}"
            )

        shutil.move(str(generated_pdf), str(resolved_output))

    return resolved_output
