"""Windows üzerinde Microsoft PowerPoint COM otomasyonu ile PPT/PPTX -> PDF dönüştürücü."""

from __future__ import annotations

import gc
import logging
import os
import sys
from pathlib import Path

from slidepack.ppt_to_pdf.base import PPTConversionError

logger = logging.getLogger(__name__)

# PowerPoint COM sabitleri (pywin32 tip kütüphanesi gerekmeden güvenli kullanım için)
_PP_SAVE_AS_PDF = 32
_PP_ALERTS_NONE = 1


def is_powerpoint_available() -> bool:
    """Windows sisteminde PowerPoint COM otomasyonunun kullanılabilir olup olmadığını kontrol eder."""
    if sys.platform != "win32":
        return False

    try:
        import winreg
        import win32com.client  # noqa: F401
    except ImportError:
        return False

    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\POWERPNT.EXE",
        ):
            return True
    except OSError:
        pass

    # Bazı Office/Click-to-Run kurulumlarında ProgID kaydı mevcut olabilir
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "PowerPoint.Application"):
            return True
    except OSError:
        return False


def _find_open_presentation(app: object, target_path: Path) -> object | None:
    """Zaten açık olan PowerPoint oturumunda hedef dosyanın açık olup olmadığını kontrol eder."""
    target_norm = os.path.normcase(str(target_path.resolve()))
    try:
        presentations = app.Presentations  # type: ignore[attr-defined]
        count = presentations.Count
        for idx in range(1, count + 1):
            pres = presentations.Item(idx)
            full_name = getattr(pres, "FullName", "")
            if full_name and os.path.normcase(str(Path(full_name).resolve())) == target_norm:
                return pres
    except Exception:
        return None
    return None


def convert_with_powerpoint_com(input_path: Path, output_pdf: Path) -> Path:
    """Microsoft PowerPoint COM kullanarak sunumu PDF dosyasına aktarır.

    - Dosya zaten açık bir PowerPoint penceresinde açıksa doğrudan o oturumdan dışa aktarır
      ve kullanıcının açık sunumunu/PowerPoint'ini kapatmaz.
    - Aksi halde izole bir PowerPoint COM örneği başlatır, pencere açmadan dönüştürür
      ve işlem sonunda POWERPNT.EXE sürecini temiz biçimde kapatır.
    """
    if sys.platform != "win32":
        raise PPTConversionError("PowerPoint COM yalnızca Windows üzerinde desteklenir.")

    try:
        import pythoncom
        import pywintypes
        import win32com.client
    except ImportError as exc:
        raise PPTConversionError(
            "pywin32 paketi yüklü değil; PowerPoint COM otomasyonu başlatılamadı."
        ) from exc

    resolved_input = input_path.resolve()
    resolved_output = output_pdf.resolve()
    resolved_output.parent.mkdir(parents=True, exist_ok=True)

    pythoncom.CoInitialize()
    created_app = False
    opened_presentation = False
    active_app = None
    app = None
    presentation = None

    try:
        # Önce halihazırda çalışan PowerPoint içinde aynı dosyanın açık olup olmadığına bak
        try:
            active_app = win32com.client.GetActiveObject("PowerPoint.Application")
        except pywintypes.com_error:
            active_app = None

        if active_app is not None:
            existing_pres = _find_open_presentation(active_app, resolved_input)
            if existing_pres is not None:
                logger.info(
                    "Dosya açık PowerPoint oturumunda bulundu, doğrudan dışa aktarılıyor: %s",
                    resolved_input,
                )
                presentation = existing_pres

        if presentation is None:
            active_app = None
            app = win32com.client.DispatchEx("PowerPoint.Application")
            created_app = True
            try:
                app.DisplayAlerts = _PP_ALERTS_NONE
            except Exception:
                pass

            presentation = app.Presentations.Open(
                str(resolved_input),
                ReadOnly=True,
                Untitled=False,
                WithWindow=False,
            )
            opened_presentation = True

        presentation.SaveAs(str(resolved_output), _PP_SAVE_AS_PDF)
    except pywintypes.com_error as exc:
        raise PPTConversionError(
            f"PowerPoint dosyası PDF'e dönüştürülemedi ({input_path.name}): {exc}"
        ) from exc
    except Exception as exc:
        raise PPTConversionError(
            f"PowerPoint COM dönüştürme hatası ({input_path.name}): {exc}"
        ) from exc
    finally:
        if opened_presentation and presentation is not None:
            try:
                presentation.Close()
            except Exception as close_exc:
                logger.warning("PowerPoint sunumu kapatılırken uyarı: %s", close_exc)
        presentation = None
        active_app = None
        gc.collect()

        if created_app and app is not None:
            try:
                app.Quit()
            except Exception as quit_exc:
                logger.warning("PowerPoint uygulaması kapatılırken uyarı: %s", quit_exc)
        app = None
        gc.collect()
        pythoncom.CoUninitialize()

    if not resolved_output.exists() or resolved_output.stat().st_size == 0:
        raise PPTConversionError(
            f"PowerPoint çıktı PDF dosyasını oluşturamadı: {resolved_output}"
        )

    return resolved_output
