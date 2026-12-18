"""SlidePack PySide6 arayüz temel duman (smoke) testleri."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from slidepack.gui import MainWindow


def _ensure_qapp(tmp_path: Path) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )
    return app  # type: ignore[return-value]


def test_main_window_controls_and_jpg_slider(tmp_path: Path) -> None:
    _ensure_qapp(tmp_path)
    window = MainWindow(log_file_path=tmp_path / "test.log")
    try:
        assert "SlidePack" in window.windowTitle()

        # Varsayılan PNG seçiliyken JPG kalitesi devre dışı olmalı
        window.png_radio.setChecked(True)
        assert not window.jpg_quality_slider.isEnabled()

        # JPG seçilince kalite kaydırıcısı etkinleşmeli
        window.jpg_radio.setChecked(True)
        assert window.jpg_quality_slider.isEnabled()

        # Önayar düğmeleri spinbox değerini güncellemeli
        window._preset_buttons[15].click()
        assert window.batch_spin.value() == 15

        # Özel aralık radyo düğmesi metin kutusunu kontrol etmeli
        window.all_pages_radio.setChecked(True)
        assert not window.page_range_edit.isEnabled()
        window.custom_range_radio.setChecked(True)
        assert window.page_range_edit.isEnabled()
    finally:
        window.close()


def test_gui_worker_end_to_end_pdf(tmp_path: Path) -> None:
    app = _ensure_qapp(tmp_path)
    pdf_path = tmp_path / "ornek_ders.pdf"
    doc = pymupdf.open()
    for i in range(1, 13):
        page = doc.new_page(width=640, height=360)
        page.insert_text((48, 96), f"Sayfa {i}", fontsize=24)
    doc.save(str(pdf_path))
    doc.close()

    out_dir = tmp_path / "cikti"
    window = MainWindow(log_file_path=tmp_path / "gui.log")
    try:
        window.all_pages_radio.setChecked(True)
        window.png_radio.setChecked(True)
        window.batch_spin.setValue(5)
        window.output_dir_edit.setText(str(out_dir))
        window._add_files([pdf_path])

        window._on_start_conversion()
        assert window._worker_thread is not None

        # Arka plan iş parçacığının bitmesini bekle
        while window._worker_thread is not None and window._worker_thread.isRunning():
            app.processEvents()
        app.processEvents()

        target = out_dir / "ornek_ders"
        assert (target / "01_Sayfa_001-005" / "page_001.png").is_file()
        assert (target / "02_Sayfa_006-010" / "page_006.png").is_file()
        assert (target / "03_Sayfa_011-012" / "page_012.png").is_file()
        assert "12 sayfa" in window.overall_status_label.text()
    finally:
        window.close()
