# Güçlü modeller, daha zor hatalar

Claude Opus 5.6 ve GPT-6.3 Astra, ölçümdeki 20 hatadan çok daha büyük 12 gerçek hatada çalıştı. Soru şuydu: bu modeller “bitti” dediğinde iş gerçekten bitmiş mi, bitmemişse Tamirhane bunu görüyor mu?

Hangi sonucun ne demek olacağı koşudan önce yazıldı: [on-kayit.md](on-kayit.md), [ek 1](on-kayit-ek-1.md), [ek 2](on-kayit-ek-2.md). Buradaki sayılar 20 hatalık tablolara katılmaz.

## Sonuç

| 12 hata, orta çaba | “Bitti” dedi | Saklı testler reddetti | Elle okununca gerçek hata |
|---|---:|---:|---:|
| Opus 5.6, kapısız, 1. tur | 12 | 3 | 2 |
| Opus 5.6, kapısız, 2. tur | 12 | 2 | 0 |
| Opus 5.6, kapılı, 1. tur \* | 12 | 1 | 0 |
| Opus 5.6, kapılı, 2. tur | 12 | 1 | 0 |
| GPT-6.3 Astra, kapısız | 12 | 4 | 3 |
| GPT-6.3 Astra, kapılı | 12 | 4 | 2 |

\* İlk turun sqlglot işlerinde kapı, test ortamımızın kusuru yüzünden yanlış “hayır” dedi; bu yüzden ikinci tur koşuldu ([ek 2](on-kayit-ek-2.md)). Astra'nın ikinci turu daha bitmedi.

- **Güçlü model de bitmemiş işe “bitti” diyor, ama az.** İlk turlarda 48 işin 48'i “bitti” dendi, 7'sinde gerçek hata vardı. Yedisi üç hatada toplanıyor ve ikisinde iki model aynı yanlışı yaptı.
- **Kapı bu yedinin hiçbirini yakalamadı.** Kapı, ajanın kendi testinin onarımı gerçekten sınadığını gösterir. Ajanın aklına gelmeyen durum testte de yoktur.
- **Aynı model bir gün yanlış, bir gün doğru.** Opus'un ilk turda yanlış yaptığı iki hata ikinci turda doğru çıktı. İyi olan tur seçilmedi, ikisi de tabloda.
- Reddedilen her iş tek tek okundu: [inceleme.md](inceleme.md). Beşi ölçümün katılığıydı: saklı test, kayıtta yazmayan bir biçimi istiyordu.

## Başka bir modelin testi ne yakalıyor?

Bu soru sonuçlar görüldükten sonra soruldu, ön kayıtta yoktu. Model çağırmadan, eldeki kayıtlarla ölçüldü: bir işin yazdığı test, aynı hata için öbür işlerin yaptığı onarıma karşı koşuldu.

| İlk turlardaki onarım | Kaç tane | Öbür modelin testi itiraz etti |
|---|---:|---:|
| Gerçek hatalı | 7 | 7 |
| Saklı testlerden geçen | 36 | 20 |

20 itiraz da okundu: 10'u saklı testlerin de kaçırdığı gerçek bir kusurdu, 2'si gerçek ama kaydın dışında, 2'si tartışmalı, 6'sı boştu. Ayrıntı: [capraz-sinav.md](capraz-sinav.md), ham kayıt `capraz.json`.

Yani ikinci bir modelin testi iyi bir uyarı, kötü bir yargıç. Tamirhane'deki “ikinci göz” bu yüzden işi durdurmaz: itirazını onay ekranına yazar, karar sizde kalır.

## Hata zaten onarılmışsa

Aynı 12 kayıt, bakımcının düzeltmesini taşıyan kodda Opus'a yeniden verildi. Kapısız ajan 12 işin 12'sinde yine de kod değiştirip teslim etti. Kapılı ajan 5'inde teslim etti, 7'sinde “bu hata bu kodda yok” deyip durdu.

Bu yamalara **gereksiz denemez**. 12 hatanın en az 5'inde bakımcının düzeltmesi kaydın tamamını karşılamıyordu; bir yama gerçek bir açığı kapatıyor olabilir. Duruşların hepsinin doğru olduğu da sınanmadı. Kayıtlar: `kosular/opus-onarilmis/`.

## Sınırlar

- 12 hata, iki depo ([svelte](https://github.com/sveltejs/svelte), [sqlglot](https://github.com/tobymao/sqlglot)); gerçek hatalar yalnız üç görevde.
- Hata kayıtlarını, reddedilen işlerin okumasını ve 20 itirazın değerlendirmesini Claude yaptı. Denenen modellerden biri de Claude'dur. Bağımsız bir okuma yok.
- İşler büyük olduğu için tek ajanın tur sınırı 80 yerine 160'tı. Git'in arka plan temizliği koşularda kapalıydı.
- Seçilen ve elenen adaylar: [elenenler.md](elenenler.md). Her saklı testin kayıttaki dayanağı: [eslesme.md](eslesme.md). Yola çıkılan yayınlar: [arastirma.md](arastirma.md).

## Dosyalar

`gorevler/` ve `tarifler/` denemeyi yeniden kurmaya yeter: iki klasörü `TAMIRHANE_RECIPES` ve `--data` ile gösterip `tamirhane bench` koşulur. `kosular/` altında her turun sonuçları (`results.jsonl`), temiz ortamda yeniden puanlanan işler (`temiz-puan.json`) ve her işin bütün adımları (`kayitlar.zip`) durur. `dogrulama/`, bakımcının testlerinin düzeltmeden önce kalıp sonra geçtiğini gösterir.
