# Çapraz sınav: sonradan akla gelen ek deney

Yazıldığı an: 2026-12-26 11:49:02 UTC, iki modelin 48 işi bittikten sonra, bu deney koşmadan önce. Ön kayıtta yoktu; ana sonuca karışmaz.

**Neden:** Kapı 7 gerçek hatanın hiçbirini yakalamadı, çünkü ajanın testi ajanın düşünmediği durumu sınamıyor. Soru: başka bir işin aynı rapor için yazdığı test bunları yakalar mı, doğru onarımları boş yere reddeder mi?

**Kural:** Bir test, onarımsız kodda kalıyor ve kendi onarımıyla geçiyorsa kabul edilir. Kabul edilen test, aynı hatanın öbür üç onarımında koşulur. Testlerinden biri geçmezse "ret" yazılır. Yeni model çağrısı yok; yalnız eldeki kayıtlar kullanılır.

**Yazılacak sayılar:** gerçek hatalı onarımların kaçını en az bir başka test reddetti; doğru onarımların kaçı boş yere reddedildi. İkisi de başka model ve aynı modelin öbür işi için ayrı.

## Sonuç (26.12.2026, 14:30 UTC)

48 testin 48'i kabul edildi (onarımsız kodda kaldı, kendi onarımıyla geçti). Ham kayıt: `capraz.json`.

| Hangi onarımlar | En az bir başka test reddetti | Öbür modelin **kapıdan geçmiş** testi reddetti | Aynı modelin öbür işinin testi reddetti |
|---|---|---|---|
| Gerçek hatalı 7 | 7 | **7** | 5 |
| Yalnız ölçümün katılığına takılan 5 | 5 | 4 | 3 |
| Gizli testleri geçen 36 | 29 | **20** | 14 |

Opus'un testleri çok, Astra'nın testleri az itiraz ediyor (36 doğru onarımda tek tek: Opus 43/52, Astra 11/56).

### Doğru sayılan onarımlara gelen 20 itiraz (öbür modelin kapıdan geçmiş testi), elle okundu

| Hata | İtiraz edilen onarım | Karar | Ne görüldü |
|---|---|---|---|
| sqlglot-a4c3e5e5 | Astra, iki kol | **gerçek kusur** (2) | `IN`, `CASE`, iki aralığın farkı: SQLite'ta çalıştırıldı; yanlış satır sayısı ya da söz dizimi hatası. Rapor "every kind of comparison" diyor |
| sqlglot-d5604439 | Astra, iki kol | **gerçek kusur** (2) | Takma ad `"b_2"` iken `b_2.ORA_ROWSCN` yazıyor; ayrıca sıralama başka sütuna kayıyor. Oracle'da çalıştırılmadı, çıktı okundu |
| svelte-6342deb8 | Astra, iki kol | **gerçek kusur** (2) | Üretecin `finally` bölümünde bileşen bağlamı yok; rapor bunu adıyla istiyor |
| svelte-71a75967 | Astra, iki kol | **gerçek kusur** (2) | Öğenin yeri 6 satırlık `Wrapper.svelte` dosyasının 30. satırı görünüyor |
| svelte-d404d7ac | Astra, iki kol | **gerçek kusur** (2) | İç içe `flushSync` kökü ayırınca sırada bekleyen etki hiç çalışmıyor |
| sqlglot-d0f0023c | Astra, iki kol | gerçek, raporun dışında (2) | `x'FF' & x'0F'` DuckDB'de hata veriyor; rapor yalnız Postgres'i anlatıyor |
| svelte-c47729b8 | Astra kapısız | tartışmalı (1) | Şablonda hiçbir şey değiştirmeyen `map.delete(2)` artık hata veriyor |
| svelte-cd79d1d9 | Opus kapısız | tartışmalı (1) | Tembel `$derived` içinde varsayılanların sırası |
| svelte-cd79d1d9 | Opus kapılı | boş itiraz (1) | Tembel değerlendirme; sıra doğru |
| sqlglot-20b1a60c | Opus kapılı | boş itiraz (1) | Yalnız tür bilgisi, sorgu aynı |
| sqlglot-447a8a89 | Astra kapılı | boş itiraz (1) | Aynı anlama gelen iki yazım |
| sqlglot-d4bc0349 | Opus kapısız; Astra, iki kol | boş itiraz (3) | Geçersiz ya da aynı sonucu veren sorgular |

Toplam: 10 gerçek kusur, 2 gerçek ama rapor dışı, 2 tartışmalı, 6 boş.

Bakımcının kendi düzeltmesi de a4c3e5e5, d5604439, 6342deb8, 71a75967 ve d404d7ac için bu testlerden geçemiyor. Yani gizli testleri geçmek "rapordaki her şey tamam" demek değil; modellerin gerçek hata sayısı ana tablodakinden yüksek.

### Sınırlar

- Sonradan akla gelen deney; ön kayıtta yok, ana tabloya katılmaz.
- 12 görev, iki model. 7 gerçek hata yalnız 3 görevde.
- 20 itirazı ben (Claude) okudum; gerçek kusurların onu da Astra'nın işinde ve Opus'un testiyle bulundu. Bağımsız bir okuma yok.
- Boş itirazlar yüzünden kendi başına "geçti/kaldı" kapısı olamaz. İtirazı ajana geri vermek ya da insana göstermek denenmedi.

## İkinci tur (27.12.2026)

Aynı soru ikinci turun 48 işiyle yinelendi. Kural koşudan önce yazıldı ([capraz-2-kural.txt](capraz-2-kural.txt)); bu kez yalnız öbür modelin **kapılı** işinin testi koşuldu. Model çağrısı yok. 24 testin 24'ü kabul edildi. Ham kayıt: `capraz-2.json`.

| Hangi onarımlar | Kaç tane | Öbür modelin testi reddetti |
|---|---:|---:|
| Gerçek hatalı (hepsi Astra) | 7 | **7** |
| Yalnız ölçümün katılığına takılan | 6 | 3 |
| Gizli testleri geçen | 35 | **20** |

- İlk turun sonucu değişmedi: 7'de 7 ve 36'da 20 idi.
- Opus'un testleri yine daha çok itiraz etti: gizli testleri geçen 14 Astra onarımının 13'üne. Astra'nın testleri 21 Opus onarımının 7'sine.
- Geçen onarımlara gelen 20 itiraz **okunmadı**. İlk turdaki gibi bir bölümü gerçek kusur, bir bölümü boş olabilir; oranı bilinmiyor.
- Görevler aynı 12 görev, gerçek hatalar yine 4 görevde. Bu bir yinelemedir, yeni hatalarda bağımsız bir sınama değildir.
