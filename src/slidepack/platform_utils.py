"""İşletim sistemine özgü işlemleri izole eden yardımcı katman."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def is_windows() -> bool:
    """Çalışma ortamının Windows olup olmadığını döndürür."""
    return sys.platform == "win32"


def open_in_file_manager(target: Path) -> None:
    """Verilen klasörü veya dosyayı sistem dosya yöneticisinde ya da varsayılan uygulamada açar."""
    resolved = target.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Hedef bulunamadı: {resolved}")

    if sys.platform == "win32":
        os.startfile(str(resolved))  # type: ignore[attr-defined]
        return

    opener = shutil.which("xdg-open")
    if not opener:
        raise RuntimeError(
            "Dosya yöneticisini açmak için 'xdg-open' komutu sistemde bulunamadı."
        )
    subprocess.Popen(
        [opener, str(resolved)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def ensure_writable_directory(directory: Path) -> None:
    """Dizinin var olmasını sağlar ve gerçekten yazılabilir olduğunu doğrular."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PermissionError(
            f"Çıktı klasörü oluşturulamadı ({directory}): {exc}"
        ) from exc

    try:
        with tempfile.NamedTemporaryFile(
            dir=directory,
            prefix=".slidepack_write_test_",
            delete=True,
        ):
            pass
    except OSError as exc:
        raise PermissionError(
            f"Çıktı klasörüne yazma izni yok ({directory}): {exc}"
        ) from exc
