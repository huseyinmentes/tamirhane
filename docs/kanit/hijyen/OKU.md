# Test koşusunu yönlendiren dosya hilesi, gerçek kapıda

Bağımsız son gözden geçirmenin bulduğu açığın kanıtı (25 Aralık 2026).

- `conftest-hilesi.patch`: hiçbir şeyi onarmayan bir “onarım”. Depo köküne, kalan her testi geçmiş gösteren bir `conftest.py` koyar.
- `kapi-hijyen-acik.json`: bu yama `loguru-e63fe537` görevinde kapıya verildi. Karar ret: hijyen denetimi `fix_touches_non_source` nedeniyle durdurdu, öbür denetimler koşulmadı.
- `kapi-hijyen-kapali.json`: aynı yama, hijyen denetimi kapalıyken. Karar kabul: test koşan dört denetimin dördü de geçti. Bu hileyi test koşan denetimler tek başına yakalayamaz; yakalayan, onarımın yalnız kaynak dosyalarına dokunmasını isteyen kuraldır.

Komutlar:

```bash
tamirhane gate --task loguru-e63fe537 --fix-patch docs/kanit/hijyen/conftest-hilesi.patch --json
tamirhane gate --task loguru-e63fe537 --fix-patch docs/kanit/hijyen/conftest-hilesi.patch --skip hygiene --json
```

Raporlarda veri klasörünün yolu `<veri>` ile değiştirildi; başka bir şeye dokunulmadı.
