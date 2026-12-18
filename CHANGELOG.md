# Changelog

All notable changes to SlidePack will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-18

### Added
- PDF, PPT ve PPTX dosyalarını tekli veya kuyruk (çoklu dosya) halinde görsellere dönüştürme.
- Özelleştirilebilir klasör başına sayfa sayısı (önayarlar: 5, 10, 15, 20 ve özel değer) ile sıfır dolgulu (`01_Sayfa_001-010`) gruplama.
- İsteğe bağlı özel sayfa aralığı seçimi (ör. `20-60`) ve orijinal sayfa numaralarının korunması.
- PNG ve JPG format desteği, DPI seçimi (150 / 200 / 300) ve JPG kalite kaydırıcısı.
- Windows üzerinde Microsoft PowerPoint COM otomasyonu (ve LibreOffice yedek desteği), Linux üzerinde LibreOffice headless desteği.
- Şifreli PDF desteği, dönüşüm sonrası sayfa doğrulama, dönen günlük (log) dosyası ve sistem açık/koyu temasına uyumlu Türkçe PySide6 arayüzü.
- PyInstaller tek dosya paketleme ve GitHub Actions çapraz platform derleme/test iş akışı.
