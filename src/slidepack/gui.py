"""SlidePack Türkçe PySide6 masaüstü arayüzü."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QMutex,
    QObject,
    Qt,
    QThread,
    QWaitCondition,
    Signal,
    Slot,
)
from PySide6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from slidepack import APP_NAME, __version__
from slidepack.converter import (
    SUPPORTED_EXTENSIONS,
    ConflictResolution,
    ConversionCancelled,
    ConversionError,
    ConversionOptions,
    FileConversionResult,
    convert_file,
)
from slidepack.logging_setup import get_log_file_path
from slidepack.platform_utils import open_in_file_manager
from slidepack.settings import AppSettings, load_settings, save_settings
from slidepack.splitter import parse_page_range

logger = logging.getLogger(__name__)

_PRESET_BATCH_SIZES = (5, 10, 15, 20)


def get_asset_path(filename: str) -> Path:
    """Kaynak veya PyInstaller paketindeki asset dosya yolunu döndürür."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "slidepack" / "assets" / filename
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent / "assets" / filename


def get_app_icon_path() -> Path:
    """Platforma uygun uygulama simgesi yolunu döndürür."""
    if sys.platform == "win32":
        ico = get_asset_path("slidepack.ico")
        if ico.is_file():
            return ico
    return get_asset_path("slidepack.png")


class FileDropListWidget(QListWidget):
    """Sürükle-bırak destekli dosya kuyruğu listesi."""

    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setMinimumHeight(96)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        paths = [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        self.files_dropped.emit(paths)
        event.acceptProposedAction()


class ConversionWorker(QObject):
    """Dönüştürme kuyruğunu arayüzü dondurmadan arka plan iş parçacığında yürütür."""

    file_started = Signal(int, int, str)  # index (1-based), total, filename
    page_progress = Signal(int, int, int)  # current, total, original_page
    log_message = Signal(str, str)  # level, message
    password_requested = Signal(str, bool)  # filename, retry
    conflict_requested = Signal(str, str)  # filename, existing_dir
    finished_all = Signal(list, bool)  # list[FileConversionResult], was_cancelled
    failed = Signal(str)

    def __init__(
        self,
        files: list[Path],
        options: ConversionOptions,
    ) -> None:
        super().__init__()
        self._files = files
        self._options = options
        self._cancelled = False

        self._mutex = QMutex()
        self._wait_cond = QWaitCondition()
        self._password_response: str | None = None
        self._conflict_response: ConflictResolution = ConflictResolution.CANCEL

    def request_cancel(self) -> None:
        self._cancelled = True
        self._mutex.lock()
        self._wait_cond.wakeAll()
        self._mutex.unlock()

    @Slot(object)
    def provide_password(self, password: str | None) -> None:
        self._mutex.lock()
        self._password_response = password
        self._wait_cond.wakeAll()
        self._mutex.unlock()

    @Slot(object)
    def provide_conflict_resolution(self, resolution: ConflictResolution) -> None:
        self._mutex.lock()
        self._conflict_response = resolution
        self._wait_cond.wakeAll()
        self._mutex.unlock()

    def _ask_password(self, source_file: Path, retry: bool) -> str | None:
        if self._cancelled:
            return None
        self._mutex.lock()
        self._password_response = None
        self.password_requested.emit(source_file.name, retry)
        self._wait_cond.wait(self._mutex)
        result = self._password_response
        self._mutex.unlock()
        return result

    def _ask_conflict(self, source_file: Path, existing_dir: Path) -> ConflictResolution:
        if self._cancelled:
            return ConflictResolution.CANCEL
        self._mutex.lock()
        self._conflict_response = ConflictResolution.CANCEL
        self.conflict_requested.emit(source_file.name, str(existing_dir))
        self._wait_cond.wait(self._mutex)
        result = self._conflict_response
        self._mutex.unlock()
        return result

    @Slot()
    def run(self) -> None:
        results: list[FileConversionResult] = []
        total_files = len(self._files)

        try:
            for idx, file_path in enumerate(self._files, start=1):
                if self._cancelled:
                    self.finished_all.emit(results, True)
                    return

                self.file_started.emit(idx, total_files, file_path.name)
                self.log_message.emit(
                    "INFO",
                    f"[{idx}/{total_files}] İşleniyor: {file_path.name}",
                )

                try:
                    res = convert_file(
                        file_path,
                        self._options,
                        progress_callback=lambda cur, tot, page: self.page_progress.emit(
                            cur, tot, page
                        ),
                        status_callback=lambda msg: self.log_message.emit("INFO", msg),
                        password_callback=self._ask_password,
                        conflict_callback=self._ask_conflict,
                        cancel_check=lambda: self._cancelled,
                    )
                    results.append(res)

                    if res.skipped:
                        self.log_message.emit(
                            "WARNING",
                            f"Atlandı: {file_path.name}",
                        )
                    else:
                        self.log_message.emit(
                            "INFO",
                            f"Tamamlandı: {file_path.name} -> {res.generated_pages} sayfa, "
                            f"{res.folders_created} klasör ({res.backend_used}).",
                        )
                        if res.missing_pages:
                            missing_str = ", ".join(str(p) for p in res.missing_pages)
                            self.log_message.emit(
                                "WARNING",
                                f"UYARI ({file_path.name}): Beklenen {res.expected_pages} "
                                f"sayfadan {res.generated_pages} tanesi üretildi. "
                                f"Eksik sayfalar: {missing_str}",
                            )

                except ConversionCancelled:
                    self.log_message.emit("WARNING", "Dönüştürme iptal edildi.")
                    self.finished_all.emit(results, True)
                    return
                except ConversionError as exc:
                    logger.exception("Dönüştürme hatası: %s", file_path)
                    self.log_message.emit("ERROR", f"Hata ({file_path.name}): {exc}")
                except Exception as exc:
                    logger.exception("Beklenmeyen dönüştürme hatası: %s", file_path)
                    self.log_message.emit(
                        "ERROR",
                        f"Beklenmeyen hata ({file_path.name}): {exc}",
                    )

            self.finished_all.emit(results, False)
        except Exception as exc:
            logger.exception("İşçi iş parçacığı kritik hatası")
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    """SlidePack ana uygulama penceresi."""

    def __init__(
        self,
        log_file_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._log_file_path = log_file_path or get_log_file_path()
        self._settings = load_settings()
        self._worker_thread: QThread | None = None
        self._worker: ConversionWorker | None = None
        self._last_output_folder: Path | None = None

        self.setWindowTitle(f"{APP_NAME} v{__version__}")
        self.resize(820, 780)
        self.setMinimumSize(700, 680)
        self.setAcceptDrops(True)

        icon_path = get_app_icon_path()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._build_ui()
        self._apply_settings(self._settings)
        self._update_controls_state(running=False)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(16, 14, 16, 14)
        root_layout.setSpacing(10)

        # Başlık
        header_layout = QHBoxLayout()
        title_label = QLabel(f"<b>{APP_NAME}</b>")
        title_font = title_label.font()
        title_font.setPointSize(15)
        title_label.setFont(title_font)

        subtitle_label = QLabel(
            "PDF ve PowerPoint slaytlarını görsellere dönüştürüp numaralı klasörlere ayırın"
        )
        subtitle_label.setEnabled(False)

        header_text = QVBoxLayout()
        header_text.setSpacing(2)
        header_text.addWidget(title_label)
        header_text.addWidget(subtitle_label)
        header_layout.addLayout(header_text)
        header_layout.addStretch(1)
        root_layout.addLayout(header_layout)

        # 1. Dosyalar grubu
        files_group = QGroupBox("1. Dosyalar (.pdf, .ppt, .pptx)")
        files_layout = QVBoxLayout(files_group)
        files_layout.setContentsMargins(12, 12, 12, 12)
        files_layout.setSpacing(8)

        self.file_list = FileDropListWidget()
        self.file_list.files_dropped.connect(self._add_files)
        self.file_list.itemSelectionChanged.connect(self._sync_file_buttons)
        files_layout.addWidget(self.file_list)

        self.drop_hint_label = QLabel(
            "Dosyaları bu alana sürükleyip bırakın veya 'Dosya Ekle...' düğmesini kullanın."
        )
        self.drop_hint_label.setEnabled(False)
        files_layout.addWidget(self.drop_hint_label)

        file_btn_layout = QHBoxLayout()
        self.add_files_btn = QPushButton("Dosya Ekle...")
        self.add_files_btn.clicked.connect(self._on_add_files_clicked)
        self.remove_selected_btn = QPushButton("Seçiliyi Kaldır")
        self.remove_selected_btn.clicked.connect(self._on_remove_selected)
        self.clear_files_btn = QPushButton("Temizle")
        self.clear_files_btn.clicked.connect(self._on_clear_files)

        file_btn_layout.addWidget(self.add_files_btn)
        file_btn_layout.addWidget(self.remove_selected_btn)
        file_btn_layout.addWidget(self.clear_files_btn)
        file_btn_layout.addStretch(1)
        files_layout.addLayout(file_btn_layout)
        root_layout.addWidget(files_group)

        # 2 & 3 yan yana: Bölme/Sayfa Aralığı + Görsel Ayarları
        options_row = QHBoxLayout()
        options_row.setSpacing(10)

        # Bölme ve Sayfa Aralığı
        split_group = QGroupBox("2. Klasörleme ve Sayfa Aralığı")
        split_layout = QVBoxLayout(split_group)
        split_layout.setContentsMargins(12, 12, 12, 12)
        split_layout.setSpacing(8)

        batch_label = QLabel("Klasör başına sayfa sayısı:")
        split_layout.addWidget(batch_label)

        preset_row = QHBoxLayout()
        self._preset_buttons: dict[int, QPushButton] = {}
        for preset in _PRESET_BATCH_SIZES:
            btn = QPushButton(str(preset))
            btn.setCheckable(True)
            btn.setMinimumWidth(42)
            btn.clicked.connect(lambda checked, val=preset: self._on_preset_clicked(val))
            self._preset_buttons[preset] = btn
            preset_row.addWidget(btn)

        self.batch_spin = QSpinBox()
        self.batch_spin.setRange(1, 9999)
        self.batch_spin.setValue(10)
        self.batch_spin.setSuffix(" sayfa")
        self.batch_spin.valueChanged.connect(self._on_batch_spin_changed)
        preset_row.addWidget(self.batch_spin)
        preset_row.addStretch(1)
        split_layout.addLayout(preset_row)

        range_label = QLabel("Sayfa aralığı:")
        split_layout.addWidget(range_label)

        self.all_pages_radio = QRadioButton("Tüm sayfalar")
        self.custom_range_radio = QRadioButton("Özel aralık:")
        self._range_group = QButtonGroup(self)
        self._range_group.addButton(self.all_pages_radio)
        self._range_group.addButton(self.custom_range_radio)
        self.all_pages_radio.toggled.connect(self._on_range_mode_changed)

        range_row = QHBoxLayout()
        range_row.addWidget(self.all_pages_radio)
        range_row.addWidget(self.custom_range_radio)

        self.page_range_edit = QLineEdit()
        self.page_range_edit.setPlaceholderText("Örn: 20-60")
        range_row.addWidget(self.page_range_edit)
        split_layout.addLayout(range_row)
        split_layout.addStretch(1)

        options_row.addWidget(split_group, stretch=1)

        # Görsel Ayarları
        image_group = QGroupBox("3. Görsel Ayarları")
        image_grid = QGridLayout(image_group)
        image_grid.setContentsMargins(12, 12, 12, 12)
        image_grid.setVerticalSpacing(8)
        image_grid.setHorizontalSpacing(10)

        image_grid.addWidget(QLabel("Format:"), 0, 0)
        fmt_row = QHBoxLayout()
        self.png_radio = QRadioButton("PNG")
        self.jpg_radio = QRadioButton("JPG")
        self._format_group = QButtonGroup(self)
        self._format_group.addButton(self.png_radio)
        self._format_group.addButton(self.jpg_radio)
        self.png_radio.toggled.connect(self._on_format_changed)
        fmt_row.addWidget(self.png_radio)
        fmt_row.addWidget(self.jpg_radio)
        fmt_row.addStretch(1)
        image_grid.addLayout(fmt_row, 0, 1)

        image_grid.addWidget(QLabel("Çözünürlük (DPI):"), 1, 0)
        self.dpi_combo = QComboBox()
        for dpi_val in (150, 200, 300):
            self.dpi_combo.addItem(f"{dpi_val} DPI", dpi_val)
        image_grid.addWidget(self.dpi_combo, 1, 1)

        image_grid.addWidget(QLabel("JPG Kalitesi:"), 2, 0)
        quality_row = QHBoxLayout()
        self.jpg_quality_slider = QSlider(Qt.Orientation.Horizontal)
        self.jpg_quality_slider.setRange(10, 100)
        self.jpg_quality_slider.setValue(90)
        self.jpg_quality_value_label = QLabel("90%")
        self.jpg_quality_value_label.setMinimumWidth(36)
        self.jpg_quality_slider.valueChanged.connect(
            lambda val: self.jpg_quality_value_label.setText(f"{val}%")
        )
        quality_row.addWidget(self.jpg_quality_slider)
        quality_row.addWidget(self.jpg_quality_value_label)
        image_grid.addLayout(quality_row, 2, 1)

        options_row.addWidget(image_group, stretch=1)
        root_layout.addLayout(options_row)

        # 4. Çıktı Klasörü
        output_group = QGroupBox("4. Çıktı Klasörü")
        output_layout = QHBoxLayout(output_group)
        output_layout.setContentsMargins(12, 12, 12, 12)
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("Çıktı klasörünü seçin...")
        self.browse_output_btn = QPushButton("Gözat...")
        self.browse_output_btn.clicked.connect(self._on_browse_output)
        output_layout.addWidget(self.output_dir_edit)
        output_layout.addWidget(self.browse_output_btn)
        root_layout.addWidget(output_group)

        # 5. İlerleme ve İşlem Düğmeleri
        progress_group = QGroupBox("5. İlerleme")
        progress_layout = QVBoxLayout(progress_group)
        progress_layout.setContentsMargins(12, 12, 12, 12)
        progress_layout.setSpacing(8)

        self.overall_status_label = QLabel("Hazır.")
        progress_layout.addWidget(self.overall_status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("0 / 0 sayfa")
        self.progress_bar.setTextVisible(True)
        progress_layout.addWidget(self.progress_bar)

        action_row = QHBoxLayout()
        self.convert_btn = QPushButton("Dönüştür")
        self.convert_btn.setMinimumHeight(34)
        self.convert_btn.setStyleSheet("font-weight: bold; padding: 0 18px;")
        self.convert_btn.clicked.connect(self._on_start_conversion)

        self.cancel_btn = QPushButton("İptal")
        self.cancel_btn.setMinimumHeight(34)
        self.cancel_btn.clicked.connect(self._on_cancel_conversion)

        self.open_folder_btn = QPushButton("Klasörü Aç")
        self.open_folder_btn.setMinimumHeight(34)
        self.open_folder_btn.clicked.connect(self._on_open_output_folder)

        self.open_log_btn = QPushButton("Log dosyasını aç")
        self.open_log_btn.setMinimumHeight(34)
        self.open_log_btn.clicked.connect(self._on_open_log_file)

        action_row.addWidget(self.convert_btn)
        action_row.addWidget(self.cancel_btn)
        action_row.addStretch(1)
        action_row.addWidget(self.open_folder_btn)
        action_row.addWidget(self.open_log_btn)
        progress_layout.addLayout(action_row)
        root_layout.addWidget(progress_group)

        # 6. Günlük / Özet Alanı
        log_group = QGroupBox("İşlem Günlüğü")
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(12, 12, 12, 12)
        self.log_text = QPlainTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(115)
        log_layout.addWidget(self.log_text)
        root_layout.addWidget(log_group, stretch=1)

    def _apply_settings(self, settings: AppSettings) -> None:
        self.output_dir_edit.setText(settings.output_dir)
        self.batch_spin.setValue(settings.batch_size)
        self._sync_preset_buttons(settings.batch_size)

        if settings.use_custom_range:
            self.custom_range_radio.setChecked(True)
        else:
            self.all_pages_radio.setChecked(True)
        self.page_range_edit.setText(settings.page_range)
        self._on_range_mode_changed()

        if settings.image_format.upper() == "JPG":
            self.jpg_radio.setChecked(True)
        else:
            self.png_radio.setChecked(True)
        self._on_format_changed()

        dpi_index = self.dpi_combo.findData(settings.dpi)
        if dpi_index >= 0:
            self.dpi_combo.setCurrentIndex(dpi_index)

        self.jpg_quality_slider.setValue(settings.jpg_quality)
        self.jpg_quality_value_label.setText(f"{settings.jpg_quality}%")

    def _collect_settings(self) -> AppSettings:
        return AppSettings(
            output_dir=self.output_dir_edit.text().strip(),
            batch_size=self.batch_spin.value(),
            use_custom_range=self.custom_range_radio.isChecked(),
            page_range=self.page_range_edit.text().strip(),
            image_format="JPG" if self.jpg_radio.isChecked() else "PNG",
            dpi=int(self.dpi_combo.currentData()),
            jpg_quality=self.jpg_quality_slider.value(),
            last_browse_dir=self._settings.last_browse_dir,
        )

    def _sync_preset_buttons(self, value: int) -> None:
        for preset, btn in self._preset_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(preset == value)
            btn.blockSignals(False)

    def _on_preset_clicked(self, value: int) -> None:
        self.batch_spin.setValue(value)
        self._sync_preset_buttons(value)

    def _on_batch_spin_changed(self, value: int) -> None:
        self._sync_preset_buttons(value)

    def _on_range_mode_changed(self) -> None:
        self.page_range_edit.setEnabled(self.custom_range_radio.isChecked())

    def _on_format_changed(self) -> None:
        is_jpg = self.jpg_radio.isChecked()
        self.jpg_quality_slider.setEnabled(is_jpg)
        self.jpg_quality_value_label.setEnabled(is_jpg)

    def _sync_file_buttons(self) -> None:
        running = self._worker_thread is not None and self._worker_thread.isRunning()
        has_files = self.file_list.count() > 0
        has_selection = len(self.file_list.selectedItems()) > 0
        self.remove_selected_btn.setEnabled((not running) and has_selection)
        self.clear_files_btn.setEnabled((not running) and has_files)
        self.drop_hint_label.setVisible(not has_files)

    def _update_controls_state(self, running: bool) -> None:
        for widget in (
            self.file_list,
            self.add_files_btn,
            self.batch_spin,
            self.all_pages_radio,
            self.custom_range_radio,
            self.png_radio,
            self.jpg_radio,
            self.dpi_combo,
            self.output_dir_edit,
            self.browse_output_btn,
            self.convert_btn,
        ):
            widget.setEnabled(not running)

        for btn in self._preset_buttons.values():
            btn.setEnabled(not running)

        self.page_range_edit.setEnabled((not running) and self.custom_range_radio.isChecked())
        is_jpg = self.jpg_radio.isChecked()
        self.jpg_quality_slider.setEnabled((not running) and is_jpg)
        self.jpg_quality_value_label.setEnabled((not running) and is_jpg)

        self.cancel_btn.setEnabled(running)
        self.open_folder_btn.setEnabled(
            (not running) and (
                self._last_output_folder is not None
                or bool(self.output_dir_edit.text().strip())
            )
        )
        self._sync_file_buttons()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        paths = [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        self._add_files(paths)
        event.acceptProposedAction()

    def _append_log(self, level: str, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.appendPlainText(f"[{timestamp}] [{level}] {message}")

    def _add_files(self, paths: list[Path]) -> None:
        if self._worker_thread is not None and self._worker_thread.isRunning():
            return

        existing = {
            Path(self.file_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.file_list.count())
        }
        ignored: list[str] = []
        added_count = 0

        for raw_path in paths:
            path = raw_path.resolve()
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                ignored.append(raw_path.name or str(raw_path))
                continue
            if path in existing:
                continue
            item = QListWidgetItem(f"{path.name}  ({path.parent})")
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.file_list.addItem(item)
            existing.add(path)
            added_count += 1

        if added_count:
            self._append_log("INFO", f"{added_count} dosya kuyruğa eklendi.")
        if ignored:
            self._append_log(
                "WARNING",
                f"Desteklenmeyen veya geçersiz öğeler atlandı: {', '.join(ignored)}",
            )
        self._sync_file_buttons()

    def _on_add_files_clicked(self) -> None:
        start_dir = self._settings.last_browse_dir or str(Path.home())
        selected, _ = QFileDialog.getOpenFileNames(
            self,
            "PDF veya PowerPoint Dosyalarını Seçin",
            start_dir,
            "Sunum ve PDF Dosyaları (*.pdf *.ppt *.pptx);;Tüm Dosyalar (*)",
        )
        if not selected:
            return
        paths = [Path(p) for p in selected]
        self._settings.last_browse_dir = str(paths[0].parent)
        self._add_files(paths)

    def _on_remove_selected(self) -> None:
        for item in self.file_list.selectedItems():
            row = self.file_list.row(item)
            self.file_list.takeItem(row)
        self._sync_file_buttons()

    def _on_clear_files(self) -> None:
        self.file_list.clear()
        self._sync_file_buttons()

    def _on_browse_output(self) -> None:
        current = self.output_dir_edit.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Çıktı Klasörünü Seçin",
            current,
        )
        if chosen:
            self.output_dir_edit.setText(chosen)

    def _get_queued_files(self) -> list[Path]:
        return [
            Path(self.file_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.file_list.count())
        ]

    def _on_start_conversion(self) -> None:
        files = self._get_queued_files()
        if not files:
            QMessageBox.warning(
                self,
                APP_NAME,
                "Lütfen dönüştürmek için en az bir PDF, PPT veya PPTX dosyası ekleyin.",
            )
            return

        output_text = self.output_dir_edit.text().strip()
        if not output_text:
            QMessageBox.warning(
                self,
                APP_NAME,
                "Lütfen geçerli bir çıktı klasörü seçin.",
            )
            return

        page_range_text: str | None = None
        if self.custom_range_radio.isChecked():
            page_range_text = self.page_range_edit.text().strip()
            if not page_range_text:
                QMessageBox.warning(
                    self,
                    APP_NAME,
                    "Özel sayfa aralığı seçtiniz ancak aralık girmediniz (örn: 20-60).",
                )
                return
            try:
                # Sözdizimi kontrolü için yüksek bir üst sınırla ön doğrulama yap
                parse_page_range(page_range_text, 10_000_000)
            except ValueError as exc:
                QMessageBox.warning(self, APP_NAME, str(exc))
                return

        self._settings = self._collect_settings()
        save_settings(self._settings)

        options = ConversionOptions(
            output_dir=Path(output_text),
            batch_size=self.batch_spin.value(),
            page_range=page_range_text,
            image_format="JPG" if self.jpg_radio.isChecked() else "PNG",
            dpi=int(self.dpi_combo.currentData()),
            jpg_quality=self.jpg_quality_slider.value(),
        )

        self._last_output_folder = None
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("0 / 0 sayfa")
        self.overall_status_label.setText("Dönüştürme başlatılıyor...")
        self._append_log("INFO", "Dönüştürme kuyruğu başlatıldı.")
        self._update_controls_state(running=True)

        self._worker_thread = QThread(self)
        self._worker = ConversionWorker(files, options)
        self._worker.moveToThread(self._worker_thread)

        self._worker_thread.started.connect(self._worker.run)
        self._worker.file_started.connect(self._on_worker_file_started)
        self._worker.page_progress.connect(self._on_worker_page_progress)
        self._worker.log_message.connect(self._append_log)
        self._worker.password_requested.connect(self._on_worker_password_requested)
        self._worker.conflict_requested.connect(self._on_worker_conflict_requested)
        self._worker.finished_all.connect(self._on_worker_finished)
        self._worker.failed.connect(self._on_worker_failed)

        self._worker.finished_all.connect(self._worker_thread.quit)
        self._worker.failed.connect(self._worker_thread.quit)
        self._worker_thread.finished.connect(self._cleanup_worker)

        self._worker_thread.start()

    def _on_cancel_conversion(self) -> None:
        if self._worker is not None:
            self.cancel_btn.setEnabled(False)
            self.overall_status_label.setText("İptal ediliyor...")
            self._worker.request_cancel()

    @Slot(int, int, str)
    def _on_worker_file_started(self, index: int, total: int, filename: str) -> None:
        self.overall_status_label.setText(f"Dosya {index} / {total}: {filename}")
        self.progress_bar.setRange(0, 0)  # Hazırlanıyor göstergesi (özellikle PPT -> PDF sırasında)
        self.progress_bar.setFormat("Hazırlanıyor...")

    @Slot(int, int, int)
    def _on_worker_page_progress(
        self,
        current: int,
        total: int,
        original_page: int,
    ) -> None:
        if self.progress_bar.maximum() != total:
            self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(current)
        self.progress_bar.setFormat(f"{current} / {total} sayfa (Sayfa {original_page})")

    @Slot(str, bool)
    def _on_worker_password_requested(self, filename: str, retry: bool) -> None:
        prompt = (
            f"'{filename}' dosyası parola korumalıdır. Lütfen parolayı girin:"
            if not retry
            else f"Girilen parola hatalı. '{filename}' için parolayı tekrar girin:"
        )
        password, ok = QInputDialog.getText(
            self,
            "Şifreli PDF Parolası",
            prompt,
            QLineEdit.EchoMode.Password,
        )
        if self._worker is not None:
            self._worker.provide_password(password if ok else None)

    @Slot(str, str)
    def _on_worker_conflict_requested(self, filename: str, existing_dir: str) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Çıktı Klasörü Zaten Mevcut")
        box.setText(
            f"'{filename}' için hedef klasör zaten mevcut:\n{existing_dir}\n\n"
            "Nasıl devam etmek istersiniz?"
        )
        overwrite_btn = box.addButton("Üzerine yaz", QMessageBox.ButtonRole.AcceptRole)
        new_folder_btn = box.addButton(
            "Yeni klasör oluştur (_2, _3...)",
            QMessageBox.ButtonRole.ActionRole,
        )
        skip_btn = box.addButton("Atla", QMessageBox.ButtonRole.RejectRole)
        cancel_btn = box.addButton("İptal", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(new_folder_btn)
        box.exec()

        clicked = box.clickedButton()
        if clicked == overwrite_btn:
            resolution = ConflictResolution.OVERWRITE
        elif clicked == new_folder_btn:
            resolution = ConflictResolution.NEW_FOLDER
        elif clicked == skip_btn:
            resolution = ConflictResolution.SKIP
        else:
            resolution = ConflictResolution.CANCEL

        if self._worker is not None:
            self._worker.provide_conflict_resolution(resolution)

    @Slot(list, bool)
    def _on_worker_finished(
        self,
        results: list[FileConversionResult],
        was_cancelled: bool,
    ) -> None:
        completed = [r for r in results if not r.skipped]
        skipped = [r for r in results if r.skipped]
        total_pages = sum(r.generated_pages for r in completed)
        total_folders = sum(r.folders_created for r in completed)
        missing_summary = [
            (r.source_file.name, r.missing_pages)
            for r in completed
            if r.missing_pages
        ]

        if len(completed) == 1 and completed[0].output_folder is not None:
            self._last_output_folder = completed[0].output_folder
        elif completed:
            self._last_output_folder = Path(self.output_dir_edit.text().strip())

        if was_cancelled:
            self.overall_status_label.setText(
                f"İptal edildi. Tamamlanan: {total_pages} sayfa, {total_folders} klasör."
            )
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 1)
                self.progress_bar.setValue(0)
                self.progress_bar.setFormat("İptal edildi")
        else:
            summary = (
                f"Tamamlandı! Toplam {total_pages} sayfa dönüştürüldü, "
                f"{total_folders} klasör oluşturuldu."
            )
            if skipped:
                summary += f" ({len(skipped)} dosya atlandı.)"
            self.overall_status_label.setText(summary)
            self._append_log("INFO", summary)
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 1)
                self.progress_bar.setValue(1 if completed else 0)
                self.progress_bar.setFormat("Tamamlandı")

        if missing_summary:
            details = "\n".join(
                f"- {name}: eksik sayfalar {', '.join(map(str, pages))}"
                for name, pages in missing_summary
            )
            QMessageBox.warning(
                self,
                "Eksik Sayfa Uyarısı",
                f"Bazı dosyalar için beklenen tüm sayfalar üretilemedi:\n\n{details}",
            )

    @Slot(str)
    def _on_worker_failed(self, error_msg: str) -> None:
        self.overall_status_label.setText("Dönüştürme başarısız oldu.")
        self._append_log("ERROR", f"Kritik hata: {error_msg}")
        QMessageBox.critical(self, APP_NAME, error_msg)

    @Slot()
    def _cleanup_worker(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._worker_thread is not None:
            self._worker_thread.deleteLater()
            self._worker_thread = None
        self._update_controls_state(running=False)

    def _on_open_output_folder(self) -> None:
        target = self._last_output_folder
        if target is None or not target.exists():
            text = self.output_dir_edit.text().strip()
            if text:
                target = Path(text)
        if target is None or not target.exists():
            QMessageBox.information(
                self,
                APP_NAME,
                "Açılacak çıktı klasörü henüz mevcut değil.",
            )
            return
        try:
            open_in_file_manager(target)
        except Exception as exc:
            QMessageBox.warning(
                self,
                APP_NAME,
                f"Klasör açılamadı:\n{exc}",
            )

    def _on_open_log_file(self) -> None:
        if not self._log_file_path.exists():
            QMessageBox.information(
                self,
                APP_NAME,
                "Henüz günlük dosyası oluşturulmadı.",
            )
            return
        try:
            open_in_file_manager(self._log_file_path)
        except Exception as exc:
            QMessageBox.warning(
                self,
                APP_NAME,
                f"Günlük dosyası açılamadı:\n{exc}",
            )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        save_settings(self._collect_settings())
        if self._worker_thread is not None and self._worker_thread.isRunning():
            if self._worker is not None:
                self._worker.request_cancel()
            self._worker_thread.quit()
            self._worker_thread.wait(5000)
        super().closeEvent(event)
