# Canlı işlerden kanıtlar

- `54736cfdeb-ilk-bitti-puani.json`, `be99840fd4-ilk-bitti-puani.json`: teslim edilen iki canlı işte (Gemini 3.5 Flash-Lite, `loguru-e63fe537`) kodlayıcının ilk “bitti”sindeki onarımın, bakımcının saklı testleriyle puanı (`tamirhane score`). İkisi de `resolved`. İşlerin kayıtları `data/kayitlar/` içinde.
- `model-denemesi-claude-haiku-1.txt`: proje sahibinin bilgisayarındaki ilk `model-check claude-haiku` çıktısı (25 Aralık 2026). Model yanıt verdi, deneme kendi hatası yüzünden kaldı; ayrıntı `PROGRESS.md` günlüğünde. Çıktı o bilgisayardaki oturumun raporundan aktarıldı.
- `deneme-claude-haiku-1.txt`: proje sahibinin bilgisayarında Claude ile koşan ilk işin (`54951c0aeb`, `loguru-e63fe537`, claude-haiku) konsol çıktısı, 25 Aralık 2026. Teslim edildi; ilk “bitti”si de teslim edilen hâli de bakımcının saklı testlerini geçti. Çıktı o bilgisayardan metin olarak aktarıldı, SHA-256 özeti orada hesaplananla aynı (`538fffea1601…`).
- `model-denemesi-claude-haiku-2.txt`: düzeltilmiş koddaki `model-check claude-haiku` çıktısı (25 Aralık 2026, 09:25 UTC). Aynı konuşmada iki ileti, hata satırı yok.
