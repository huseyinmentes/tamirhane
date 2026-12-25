# PROGRESS

Geliştirme günlüğü. Plan en üstte, günlük altında, kararlar en altta durur. Bu proje bir yapay zekâ ajanıyla (Claude Code) yazılıyor; proje sahibi yönü ve onayı verir.

## Plan

Sıra kılavuzdaki gibi: önce `INTENT.md`, sonra plan, sonra kod. Tasarımın tamamı [docs/tasarim.md](docs/tasarim.md) içinde.

| Aşama | İçerik | Durum |
| --- | --- | --- |
| M0 | Fikir, tasarım, `INTENT.md`, onay | Tamam (25 Aralık) |
| M1 | Ölçüm zemini: sandbox, görev seti, puanlayıcı, kanıt kapısı, kapının sınavı. Ayrıntılı plan: [docs/planlar/2026-12-25-olcum-zemini.md](docs/planlar/2026-12-25-olcum-zemini.md) | Sürüyor |
| M2 | Ajan ekibi (dört rol), hook'lar, iş panosu, kanıt sayfası, kontrol odası | Sırada |
| M3 | Tam ölçüm, karne, ikinci model çalıştırıcısı, kapının MCP sunucusu | Sırada |
| M4 | Belgeler, tek komutla çalıştırma, tanıtım videosu, yayın | Sırada |

Her aşamanın sonunda çalışan ve ölçülen bir şey kalır. M1 tek başına da ayakta duran bir ölçüm aracıdır.

## Günlük

### 24 Aralık 2026

- Fikir seçildi: kılavuzdaki “Otonom bakım ekibi” örneğinin kanıt kapılı hali.
- Kod yazmadan önce ön denemeler yapıldı (atılacak betiklerle): Docker'da ağsız sandbox, 25 açık kaynak deponun geçmişinde düzeltme taraması, 41 adayın “önce kalır, sonra geçer” denemesi (40'ı geçerli). Sonuçlar `docs/tasarim.md` içinde.
- Tasarım ve `INTENT.md` taslağı proje sahibine sunuldu.

### 25 Aralık 2026

- Tasarım ve `INTENT.md` onaylandı, yapım başladı.
- M1 planı yazıldı. Depo iskeleti, ayarlar ve iki tarif (loguru, marked) kuruldu.

## Kararlar

- **Kapı düz koddur, model değildir.** Kanıtı bir modelin yorumuna bırakmak, ölçmek istediğimiz şeyi (modelin “bitti” sözü) yeniden ölçüsüz bırakırdı.
- **Görev seçimi kapının sonucuna bakmaz.** Görevler “bakımcının testi düzeltmeden önce kalıyor, düzeltmeyle geçiyor” ölçütüyle ve en yeniden eskiye seçilir. Böylece kapının sınavı döngüsel olmaz.
- **Çalışma ağaçlarında upstream geçmişi yoktur.** Ağaç `git archive` ile çıkarılır, içinde yalnız taban commit'i bulunur. Ajan gelecekteki düzeltmeyi geçmişten okuyamaz.
- **“Tarif” (recipe) sözü.** Planda `Profile` denen yapı kodda `Recipe` oldu; tasarım belgesindeki “tarif” sözüyle aynı ad kullanılsın diye.
