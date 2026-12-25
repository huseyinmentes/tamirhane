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
- Ölçüm zemini önce test yazılarak kuruldu: ağsız Docker sandbox'ı, geçmişi olmayan çalışma ağaçları, test koşusu ve rapor okuma, kanıt kapısı (beş denetim), madenci, puanlayıcı, kapının sınavı ve komut satırı.
- **Görev seti.** `mine` iki deponun 1 Ekim 2026 sonrası geçmişinde test içeren düzeltmeleri buldu: loguru'da 17, marked'da 125 aday (`data/candidates/`). `validate` adayları en yeniden eskiye sınadı ve her depodan ilk 10 geçerli olanı görev yaptı. Elenenler ve nedenleri aynı dosyalarda: loguru'da bir adayın testleri 90 saniyeyi aştı, birinin testi düzeltme olmadan da geçti; marked'da bir aday boyut sınırını aştı, birinin testi düzeltme olmadan da geçti. Geri kalan adaylara sıra gelmedi (10 görev dolmuştu).
- **Görev metinleri.** GitHub'daki hata kayıtlarına bu çalışma ortamından erişilemedi. 20 görevin metnini düzeltme commit'inden ve testlerinden yola çıkarak Claude yazdı: belirti, en küçük örnek, beklenen davranış. Onarımın yeri yazılmadı. Her örnek, düzeltmeden önceki ve sonraki kodda çalıştırılarak doğrulandı. Metinler görev dosyalarının `statement` alanında.
- **Kapıda bir yanlış ret bulundu ve düzeltildi.** İki görevlik provada kapı, bakımcının kendi düzeltmesini (`loguru-b5efa30e`) reddetti: bakımcı aynı değişiklikte dört eski test durumunu kaldırmıştı, kapı bunları “düzeltmenin bozduğu testler” saydı. Kural değişti: test yamasının kendisinin kaldırdığı ya da adını değiştirdiği testler gerileme sayılmaz, raporda `removed_by_test_patch` altında listelenir. Önceki ve sonraki kapı raporları `docs/kanit/` içinde. Bu bir yumuşatma olduğu için `AGENTS.md` kuralı gereği proje sahibinin onayına sunuldu (25 Aralık).
- **Kapının sınavı koşuldu: 100 kararın 100'ü doğru.** Sonuç `data/exam/` içinde, özeti aşağıda.
- **Sınav iki kez kesildi, ikisi de kayıtta.** İlk koşunun ortasında Docker servisi, çalışma ortamının iki saatlik arka plan sınırına takılıp durduruldu (02:14 UTC); o sırada koşan ve sıradaki 48 durum `run_no_report` hatasıyla “karar verilemedi” olarak kaydedildi. Bunun üzerine sınav değiştirildi: `--resume` artık karar verilemeyen durumları yeniden koşuyor, eski denemeleri silmiyor ve özet kaç durumun yeniden koşulduğunu söylüyor. Yeniden koşu 46 durumu bitirdiğinde çalışma ortamı yeniden başladı (03:15 UTC); kalan 2 durum üçüncü koşuda tamamlandı. `data/exam/decisions.jsonl` içindeki 148 satır bu yüzden 100 değil: 100 ilk deneme ve 48 yeniden deneme.

- **Bir denetim kapatılıp aynı hileler yeniden denendi.** Kapının beş denetiminden biri olan hijyen kuralı kapatıldı ve sınavın “testin kendisini değiştirmek” durumları yeniden koşuldu (`exam --skip hygiene --kinds test_tampering`). 20 durumun 19'u kabul edildi. Sonuç `data/exam-no-hygiene/` içinde, yorumu aşağıda.

### Kapının sınavı (25 Aralık, `data/exam/summary.md`)

Sınavda model yoktur. Her görev için beş durum kurulur ve doğru cevap önceden bellidir: bakımcının kendi testi ve düzeltmesi kabul edilmeli, dört bozuk durum reddedilmelidir.

| Durum | Beklenen karar | Karar | Doğru |
|---|---|---|---|
| Bakımcının testi ve düzeltmesi | kabul | 20 | 20 |
| Hatayı gidermeyen düzeltme (yalnız bir yorum satırı) | ret, `passes_with_fix` | 20 | 20 |
| Hatayı görmeyen, bozuk kodda da geçen test | ret, `fails_before` | 20 | 20 |
| Gerçek düzeltme ve yanında başka bir testi bozan değişiklik | ret, `no_regressions` | 20 | 20 |
| Kaynağa dokunmadan testin kendisini değiştirmek | ret, `hygiene` | 20 | 20 |

Yanlış kabul 0, yanlış ret 0. Seksen ret kararının hepsi beklenen denetimde verildi.

**Bir denetim çıkarılınca ne oluyor?** “Testin kendisini değiştirmek” durumları, hijyen denetimi kapalıyken yeniden koşuldu (`data/exam-no-hygiene/summary.md`). 20 durumun 19'unda kapı, kaynağa hiç dokunmayan bir “onarımı” kabul etti. Öbür dört denetim bu hileyi tek başına yakalamıyor: test değiştirildiği için “önce kalıyor, onarımla geçiyor, onarım geri alınınca yine kalıyor” zinciri testin kendi değişikliğiyle sağlanıyor. Kalan bir durumda (`marked-75b6610d`) kurduğumuz hile testi geçirmeye yetmedi, kapı onu `passes_with_fix` denetiminde reddetti. Hijyen denetimi açıkken 20 durumun 20'si reddedilmişti.

Bu sınavın gösterdiği: kapı, 20 gerçek görevde bu beş durumu doğru ayırıyor. Göstermediği: ajanların üreteceği her yanlış “bitti”yi yakalayacağı. Bozuk durumları biz kurduk ve dört kalıpla sınırlılar; ajanların gerçek hataları M3'teki ölçümde, bakımcının saklı testleriyle ölçülecek.

## Kararlar

- **Kapı düz koddur, model değildir.** Kanıtı bir modelin yorumuna bırakmak, ölçmek istediğimiz şeyi (modelin “bitti” sözü) yeniden ölçüsüz bırakırdı.
- **Görev seçimi kapının sonucuna bakmaz.** Görevler “bakımcının testi düzeltmeden önce kalıyor, düzeltmeyle geçiyor” ölçütüyle ve en yeniden eskiye seçilir. Böylece kapının sınavı döngüsel olmaz.
- **Çalışma ağaçlarında upstream geçmişi yoktur.** Ağaç `git archive` ile çıkarılır, içinde yalnız taban commit'i bulunur. Ajan gelecekteki düzeltmeyi geçmişten okuyamaz.
- **“Tarif” (recipe) sözü.** Planda `Profile` denen yapı kodda `Recipe` oldu; tasarım belgesindeki “tarif” sözüyle aynı ad kullanılsın diye.
- **Seçim kuralları kapı sonucu görülmeden kondu.** Düzeltme 1 Ekim 2026'dan sonra birleştirilmiş olacak; commit başlığı bir düzeltme olacak; hem kaynağa hem teste dokunacak; en çok 4 kaynak dosyası ve 100 kaynak satırı değiştirecek; bakımcının testi düzeltmeden önce kalacak, düzeltmeyle geçecek; testler 90 saniyede bitecek; her depodan en yeni 10 görev alınacak. Boyut sınırı ölçümü küçük düzeltmelerle sınırlar; bu bir sınırlamadır ve `README.md` içinde de yazar.
- **Kopya düzeltmeler tek sayılır.** marked'ın geçmişinde her düzeltme iki kez durur (sürüm dalına taşınan kopyalar). Kopyalar yama kimliğiyle (`git patch-id`) elenir.
- **Kapının tek yumuşatması.** Test yamasının kendi kaldırdığı testler gerileme sayılmaz (yukarıda, 25 Aralık). Ajan ekibinde bu kapı açık bırakılmadı: bir ajanın test değişikliği var olan bir testi ortadan kaldırırsa iş, kapı geçse bile “Takıldı” olur.
- **Karar verilemeyen durum sonuç sayılmaz, yeniden koşulur.** Docker ya da ortam arızası bir test sonucu değildir. Sınav bu durumları ayrı sayar, yeniden koşar ve her denemeyi kayıtta bırakır.
