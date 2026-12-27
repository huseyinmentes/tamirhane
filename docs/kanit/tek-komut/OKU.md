# Tek komutla kurulumun denemeleri

Ham çıktılar; elle değiştirilmedi.

- `bulut-denemesi.log`: temiz bir veri biriminde `docker compose build`, tarifler, imajın içindekiler, tek görevlik sınav (5 karar), MCP sunucusu, arayüz ve model listesi (25 Aralık 2026, 05:4x UTC, Claude'un bulut çalışma ortamı). İmaj boyutu bu dosyadadır (`tamirhane:0.1.0 2.24GB`). Sondaki canlı iş bölümü yarımdır: çalışma ortamı o sırada yeniden başladı.
- `bulut-canli-is.log`: yarıda kalan canlı işin aynı kurulumda yeniden koşusu (Gemini 3.5 Flash-Lite, iş `be99840fd4`, `loguru-e63fe537`). İş 06:30:56'da planlamaya girdi, 06:38:22'de “Onayınızı bekliyor” oldu. Kaydı: `data/kayitlar/be99840fd4.json`.
- `ornek-ve-guvenlik.log`: son kodla, yine temiz bir veri biriminde kurulum ve sonradan gelen iki komut: `example 92b80a2267` (kayıtlı işin hata kaydındaki örnek, onarımdan önce ve sonra; ilk koşuda ortamı da kurar, 11 saniye) ve `drill` (15 tuzak, 2 depo, 60 deneme; 53 saniye), ardından arayüzün yedi kayıtlı işi ve karneyi vermesi (25 Aralık 2026, 21:34 UTC). İkisi de model kullanmaz.
- `kendi-deponuz.log`: README'deki “Kendi deponuz” yolu, yine temiz bir veri biriminde ve kapının son haliyle (25 Aralık 2026, 17:45 UTC). `data/tarifler/benimki.toml` adında bir tarif ve `data/depolar/benimki.git` altında, başka bir kullanıcıya ait bir kopya kondu (içeriği loguru; herkese açık olmayan bir deponun yerine geçiyor). `recipes` onu hazır tariflerin yanında gösterdi, `prepare benimki` 1804 testi koştu. Ardından `prepare chi` (508 test) ve bir Go görevinin sınavı (5 kararın 5'i doğru). Model kullanılmadı.
- `github-kopyasi.log`: GitHub'dan indirilen temiz bir kopyada (`21aac28`) `docker compose up`, ardından README'deki tek görevlik sınav (5 kararın 5'i doğru) ve `example 1b185afed8` (27 Aralık 2026, 02:48 UTC, Claude'un bulut çalışma ortamı). Temel imajlar indirilmişti; ilk açılış yine de imajı baştan derledi ve arayüz 36 saniyede açıldı. Bu ortamın ağ vekili için depoda olmayan bir `compose.override.yaml` kullanıldı (vekilin adresi ve kök sertifikası).

Uyarı satırlarındaki `HTTPS_PROXY` bulut çalışma ortamına özgüdür; kullanıcının bilgisayarında görünmez.
