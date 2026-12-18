# Contributing to SlidePack

Katkılarınız için teşekkürler! / Thank you for contributing to SlidePack!

## Geliştirme Ortamı / Development Setup

1. Depoyu klonlayın ve Python 3.11+ sanal ortamı oluşturun:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux:
   source .venv/bin/activate
   ```
2. Bağımlılıkları kurun:
   ```bash
   pip install -e ".[dev]"
   ```
3. Testleri çalıştırın:
   ```bash
   pytest
   ```

## Kurallar / Guidelines

- Platforma özel kodları (`pywin32`, `os.startfile` vb.) `platform_utils.py` veya `ppt_to_pdf/` altındaki ilgili modülde izole tutun; Linux'ta Windows bağımlılıkları olmadan çalışabilmelidir.
- Yeni mantık eklerken `tests/` altına birim testleri ekleyin.
- Commit mesajlarında açıklayıcı önekler kullanın (`feat:`, `fix:`, `docs:`, `ci:`, `test:`).
