# Tek komutla kurulumun denemeleri

Ham çıktılar; elle değiştirilmedi.

- `bulut-denemesi.log`: temiz bir veri biriminde `docker compose build`, tarifler, imajın içindekiler, tek görevlik sınav (5 karar), MCP sunucusu, arayüz ve model listesi (25 Aralık 2026, 05:4x UTC, Claude'un bulut çalışma ortamı). İmaj boyutu bu dosyadadır (`tamirhane:0.1.0 2.24GB`). Sondaki canlı iş bölümü yarımdır: çalışma ortamı o sırada yeniden başladı.
- `bulut-canli-is.log`: yarıda kalan canlı işin aynı kurulumda yeniden koşusu (Gemini 3.5 Flash-Lite, iş `be99840fd4`, `loguru-e63fe537`). İş 06:30:56'da planlamaya girdi, 06:38:22'de “Onayınızı bekliyor” oldu. Kaydı: `data/kayitlar/be99840fd4.json`.

Uyarı satırlarındaki `HTTPS_PROXY` bulut çalışma ortamına özgüdür; kullanıcının bilgisayarında görünmez.
