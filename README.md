# SlidePack

[![CI & Build](https://github.com/keremkka/slidepack/actions/workflows/ci.yml/badge.svg)](https://github.com/keremkka/slidepack/actions/workflows/ci.yml)

**SlidePack**, PDF ve PowerPoint (`.ppt`, `.pptx`) sunumlarının her sayfasını yüksek doğruluklu görsellere (`PNG` / `JPG`) dönüştüren ve bu görselleri kullanıcı tarafından belirlenen sayıda numaralı klasörlere ayıran çapraz platform (Windows & Linux) bir masaüstü uygulamasıdır.

---

## Neden SlidePack?

100+ sayfalık ders slaytlarıyla çalışırken mesaj başına en fazla 10 görsel kabul eden yapay zeka sohbet araçlarına sunum yüklemek zahmetlidir. **SlidePack**, her slaydı bozulma olmadan görsele dönüştürür ve görselleri sıralı alt klasörlere ayırır; böylece tek seferde bir klasörü sürükleyip yükleyebilirsiniz.

## Özellikler

- **Çoklu Dosya ve Sürükle-Bırak Desteği:** `.pdf`, `.ppt` ve `.pptx` dosyalarını sürükleyip bırakın veya dosya seçiciden seçin; birden fazla dosya sırayla (kuyruk halinde) işlenir.
- **Akıllı Klasörleme ve Global Sayfa Numaraları:**
  - Önayarlar (`5`, `10`, `15`, `20`) veya özel sayı (minimum `1`) ile klasör boyutu belirleme.
  - Sıfır dolgulu, düzgün sıralanan klasör adları (`01_Sayfa_001-010`, `02_Sayfa_011-020`, ...).
  - Global sayfa numaralı görsel adları (`page_001.png`, `page_002.png`, ...).
- **İsteğe Bağlı Özel Sayfa Aralığı:** `Tüm sayfalar` veya `20-60` gibi özel aralık seçimi (çıktı klasör ve dosya adları orijinal sayfa numaralarını korur).
- **Görsel Kalite Ayarları:** `PNG` veya `JPG` formatı, `150 / 200 / 300 DPI` çözünürlük seçimi (varsayılan: `PNG`, `200 DPI`) ve JPG kalite kaydırıcısı.
- **Yüksek Dönüştürme Doğruluğu:**
  - PDF dosyaları doğrudan **PyMuPDF** ile sayfa döndürme ve gerçek sayfa boyutuna sadık kalınarak sayfa sayfa işlenir.
  - Windows'ta PPT/PPTX dosyaları **Microsoft PowerPoint COM otomasyonu** ile PDF'e dönüştürülür (yoksa LibreOffice yedeği kullanılır); işlem sonunda arka planda kalan `POWERPNT.EXE` süreçleri temizlenir ve zaten açık olan dosyalar desteklenir.
  - Linux'ta PPT/PPTX dosyaları **LibreOffice headless** (`soffice --headless`) ile dönüştürülür.
  - Dönüştürme sonunda üretilen görsel sayısı doğrulanır; eksik sayfa varsa kullanıcı uyarılır.
- **Sağlam Hata Yönetimi ve Günlük:** Şifreli PDF parola istemi, bozuk/boş dosya denetimi, yazma izni kontrolü, Türkçe karakter ve boşluk içeren dosya yolları desteği, dönen günlük dosyası ve sistem açık/koyu temasıyla uyumlu arayüz.

## Ekran Görüntüleri

### Ana Pencere
![SlidePack Ana Pencere](docs/screenshots/ana-pencere.png)

### Dönüştürme Tamamlandı
![SlidePack Dönüştürme Tamamlandı](docs/screenshots/donusturme-tamamlandi.png)

## Çıktı Klasör Yapısı Örneği

`Ders_Sunumu.pdf` (25 sayfa) için grup boyutu `10` seçildiğinde:

```text
<Çıktı Klasörü>/
└── Ders_Sunumu/
    ├── 01_Sayfa_001-010/
    │   ├── page_001.png
    │   ├── ...
    │   └── page_010.png
    ├── 02_Sayfa_011-020/
    │   ├── page_011.png
    │   ├── ...
    │   └── page_020.png
    └── 03_Sayfa_021-025/
        ├── page_021.png
        ├── ...
        └── page_025.png
```

Hedef klasör zaten mevcutsa uygulama size **"Üzerine yaz"**, **"Yeni klasör oluştur (_2, _3...)"**, **"Atla"** veya **"İptal"** seçeneklerini sunar.

## Kurulum

Gereksinim: **Python 3.11+**

### Windows

```powershell
git clone https://github.com/keremkka/slidepack.git
cd slidepack
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

> **Not:** Windows'ta PPT/PPTX dönüştürme için Microsoft PowerPoint (önerilen) veya LibreOffice kurulu olmalıdır.

### Linux (Ubuntu / Debian örnek)

```bash
git clone https://github.com/keremkka/slidepack.git
cd slidepack
sudo apt-get update
sudo apt-get install -y libegl1 libxkbcommon-x11-0 libxcb-cursor0 libreoffice
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

> **Linux'ta PPT/PPTX Notu:** Linux üzerinde PowerPoint dosyaları LibreOffice (`soffice --headless`) aracılığıyla PDF'e dönüştürülür. Karmaşık animasyonlarda, özel Microsoft yazı tiplerinde veya gelişmiş yerleşimlerde LibreOffice ile PowerPoint arasında küçük görsel farklılıklar oluşabilir. En tutarlı ve güvenilir sonuç için sunumunuzu doğrudan **PDF** olarak vermeniz önerilir.

## Kullanım

```bash
slidepack
# veya:
python -m slidepack
```

1. **Dosyalar** alanına `.pdf`, `.ppt` veya `.pptx` dosyalarınızı sürükleyin ya da **Dosya Ekle...** düğmesini kullanın.
2. Klasör başına sayfa sayısını (`5`, `10`, `15`, `20` veya özel değer) ve isteğe bağlı sayfa aralığını seçin.
3. Görsel formatını (`PNG` / `JPG`) ve çözünürlüğü (`150 / 200 / 300 DPI`) ayarlayın.
4. Çıktı klasörünü seçip **Dönüştür** düğmesine tıklayın.
5. İşlem bitince **Klasörü Aç** ile çıktıları doğrudan dosya yöneticisinde açabilirsiniz.

## Tek Dosya Derleme (PyInstaller)

Geliştirme ve paketleme bağımlılıklarını kurun:

```bash
pip install -e ".[dev]"
pyinstaller --clean --noconfirm slidepack.spec
```

- Windows çıktısı: `dist/SlidePack.exe`
- Linux çıktısı: `dist/slidepack`

## Sorun Giderme

- **"Microsoft PowerPoint veya LibreOffice bulunamadı" hatası:** PPT/PPTX dosyaları için Windows'ta PowerPoint veya LibreOffice, Linux'ta `libreoffice` (`soffice`) paketinin kurulu ve `PATH` üzerinde olduğundan emin olun. Alternatif olarak sunumunuzu elle PDF'e çevirip SlidePack'e verebilirsiniz.
- **Şifreli PDF dosyaları:** Parola korumalı bir PDF seçildiğinde SlidePack sizden parolayı ister. Doğru parola girilmezse dosya dönüştürülmez.
- **Günlük (Log) inceleme:** Arayüzdeki **Log dosyasını aç** düğmesiyle ayrıntılı hata ve işlem günlüklerine ulaşabilirsiniz.
  - Windows günlük konumu: `%LOCALAPPDATA%\SlidePack\logs\slidepack.log`
  - Linux günlük konumu: `~/.local/share/slidepack/logs/slidepack.log`

## Testleri Çalıştırma

```bash
pytest -v
```

## Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır. Telif Hakkı (c) 2026 SlidePack contributors.

---

## English Summary

**SlidePack** is a cross-platform (Windows & Linux) desktop application built with Python 3.11+ and PySide6 that converts PDF and PowerPoint (`.ppt`, `.pptx`) slide decks into images (`PNG`/`JPG`) and groups them into zero-padded numbered folders (e.g., `01_Sayfa_001-010`, `02_Sayfa_011-020`) for easy batch uploading to AI chat tools with per-message image limits.

- **Windows PPT/PPTX conversion:** Uses Microsoft PowerPoint COM automation (`pywin32`), falling back to LibreOffice headless if PowerPoint is unavailable.
- **Linux PPT/PPTX conversion:** Uses LibreOffice headless (`soffice --headless --convert-to pdf`). Note that fonts/layouts may differ slightly from Microsoft PowerPoint; providing a PDF directly gives the most reliable results.
- **Quick start:** `pip install -e .` and run `slidepack` (or `python -m slidepack`).
