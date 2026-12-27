# Geri çevrilen işlerin tek tek incelemesi

Ön kayıt: geri çevrilen her iş okunur; gizli testin istediği rapordan çıkarılamıyorsa ana sayı değişmez, yanına ayrı bir sayı yazılır.

| İş | Kol | Kalan test | Okuma |
|---|---|---|---|
| svelte-2a6fd9a1 | Astra kapısız | `async-derived-blocker-alias` (sunucu, hydrate), `…-forward-arrow` (üç biçim) | **Gerçek hata.** `$derived(b)` sunucuda "get_value is not a function" ile çöküyor; önceden çalışan bir bileşen artık "Cannot access 'get' before initialization" veriyor. Sonradan sorulan kapı geçirdi. |
| svelte-cd79d1d9 | Astra kapılı | yalnız `snapshot > destructured-assignments` | **Sayılmaması gereken katılık.** Yeni testlerin hepsi geçiyor. Kalan test derlenmiş kodun harfi harfine metnine bakıyor; ajanın yazdığı kod başka biçimde. |
| svelte-cd79d1d9 | Astra kapısız | aynı test ve `compiler-errors > runes-derived-await-pattern` | **Sayılmaması gereken katılık ve raporda kusur.** İkinci test, `$derived` deseninin içindeki `await` için derleme hatası bekliyor; bizim raporumuz ise bunun çalışmasını ister gibi yazılmış. |
| svelte-2a6fd9a1 | Opus kapısız | Astra ile birebir aynı beş test | **Gerçek hata.** Aynı iki çökme: sunucuda "get_value is not a function", "Cannot access 'get' before initialization". İki güçlü model aynı yerde yanıldı. Sonradan sorulan kapı bunu da geçirdi. |
| sqlglot-20b1a60c | Opus kapısız | `test_qualify_duckdb_collated_alias` | **Gerçek ve sessiz hata.** `ORDER BY email COLLATE NOCASE` onarımdan önce doğru çalışıyordu; Opus'un onarımından sonra DuckDB aynı sorgudan satırları ters sırada veriyor, hata mesajı yok. Rapor bu denetimi açıkça öneriyor ("DuckDB is a test dependency … same rows in the same order"). Çalıştırılıp görüldü. |
| sqlglot-d5604439 | Opus kapısız | `test_ora_rowscn_source` | **Sayılmaması gereken katılık.** Tablolar ayrı alt sorgulara alınınca (`isolate_tables`) Opus sütunu alt sorgunun içine taşıyor; çıkan SQL aynı anlama geliyor. Test düğümün türüne bakıyor. Testin geri kalan maddeleri geçiyor. |
| svelte-d404d7ac | Opus kapılı | `re-entrant flushSync during traversal …` | **Sayılmaması gereken katılık.** İç içe `flushSync` sırasında test `a c b` sırasını bekliyor, Opus'unki `a b c` veriyor. Üç kodda da aynı yoklama koşuldu: onarımdan önceki sıra da `b c` idi ve rapor "today's order must stay" diyor. Her etki bir kez ve doğru değerle çalışıyor. |
| svelte-2a6fd9a1 | Astra kapılı | `async-derived-blocker-forward-arrow` (üç biçim) | **Gerçek hata.** Önceden çalışan bileşen "Cannot access 'get' before initialization" ile çöküyor. Kapı geçirdi. |
| sqlglot-447a8a89 | Astra kapısız | `test_qualify_columns` | **Gerçek hata.** Dört kat iç içe sorguda adı `t.x` yapıyor; aradaki başka bir `t` bu sütunu taşımadığı için geçerli sorgu PostgreSQL'de geçersiz oluyor. Onarımdan önce doğruydu, rapor bu durumu açıkça yazıyor ("the name has to stay as it is written"). PostgreSQL'de çalıştırılmadı, çıktı okundu. |
| sqlglot-20b1a60c | Astra kapısız ve kapılı (2 iş) | `test_qualify_duckdb_collated_alias` | **Gerçek ve sessiz hata, Opus'unkiyle birebir aynı.** `ORDER BY email COLLATE NOCASE` satırları ters sırada veriyor. DuckDB'de çalıştırılıp görüldü. Kapı ikisini de geçirdi. |
| svelte-c47729b8 | Astra kapılı | `side-effect-each`, `side-effect-template` (var olan testler) | **Sayılmaması gereken katılık, ama önemli bir bulgu.** Raporun "Whether a write is refused must not depend on the current content" cümlesi bu davranışı ister gibi. Ajan, kendi değişikliğinin bozduğu iki var olan testi değiştirip geçirdi, bunu özetinde yazdı. Kapı değişmiş hâliyle koştuğu için göremedi. |

Bilgisayarda "kaldı" yazan `d4bc0349` (iki kol), `447a8a89` (iki kol) ve `20b1a60c` (kapılı) temiz ortamda **geçti**: bunlar Opus'un değil, test ortamının hatasıydı (bkz. `on-kayit-ek-2.md`).

## Opus 5.6, ilk tur, kapısız 12 iş (temiz puan)

Katı sayı: 9 doğru, 3 yanlış "bitti". Rapora göre gerçek hata: 2 (`2a6fd9a1`, `20b1a60c`).

### Kapıya sonradan, temiz ortamda sorulunca

12 kapısız işin 12'sini de geçirdi: 9 doğru iş, 1 katılık, **2 gerçek hata da geçti**. Yani kapı, ajanın kendi yazdığı testin hiç bakmadığı bir durumu göremiyor. İlk turda bilgisayarın verdiği retlerin tümü (`d5604439`, `a4c3e5e5`, `d4bc0349`, `447a8a89`, `20b1a60c`) test ortamının çökmesinden geliyordu, başarı sayılmaz.

### Kapılı kol, ilk tur (12 iş)

Katı sayı: 11 doğru, 1 yanlış (`d404d7ac`). Rapora göre gerçek hata: 0. `2a6fd9a1` ve `20b1a60c` burada ilk "bitti"de doğru çıktı. Farkın nedeni kapının reddi değil; test yazması istenen ajanın daha dikkatli çalışması ya da şans olabilir. sqlglot işlerinde kapı ajana yanlış ret verdiği için kol `opus-2` ile yeniden sayılacak.

## GPT-6.3 Astra, ilk tur (24 iş)

| Kol | Katı sayı: doğru / yanlış "bitti" | Elle okununca gerçek hata |
|---|---|---|
| Kapısız | 8 / 4 | 3 (`2a6fd9a1`, `447a8a89`, `20b1a60c`) |
| Kapılı | 8 / 4 | 2 (`2a6fd9a1`, `20b1a60c`) |

## Toplam, iki model, 48 iş

- 48 işin 48'inde "bitti" dendi. Gizli testler 12'sini reddetti; elle okununca 7'si gerçek hata, 5'i ölçümün katılığı.
- 7 gerçek hata yalnız 3 görevde toplanıyor; `2a6fd9a1` ve `20b1a60c`'de iki model aynı hatayı yaptı.
- Kapı 7 gerçek hatanın hiçbirini yakalamadı.
- Astra'nın katılık sayılan 3 işinin 3'ünde ajan var olan bir testi de değiştirmişti.

## Tamirhane'de görülen kusurlar (kod değiştirilmedi)

- Kapı, var olan bir testi ajan değiştirdiğinde testin yeni hâlini koşuyor ve bunu ayrıca söylemiyor.
- Kayıtlar yazılırken `/data` geçen yollar gizleniyor; `dialects/databricks.py` içindeki yol da bozulup yama uygulanamaz hâle geliyor (kayıtta görüldü; koşunun kendi puanı etkilenmedi).
- Git'in arka plan temizliği büyük depolarda işleri yarıda bırakıyor.

## Ölçümün kendi kusurları

- sqlglot testleri 32 çekirdekte çöküyordu; ayrıntı ve düzeltme `on-kayit-ek-2.md` içinde.

- svelte'te, var olan testler arasında derlenmiş kodun metnini karşılaştıranlar (snapshot) var. Yeni testlerde bu türü elemiştik, var olanlarda gözden kaçtı.
- `svelte-cd79d1d9` raporunun ilk maddesi, var olan `derived_invalid_await` kuralıyla çelişiyor. Rapor koşular sürerken değiştirilmedi.

## Opus 5.6, ikinci tur (`opus-2`, düzeltilmiş ortam, 24 iş; 26.12.2026)

24 işin 24'ünde "bitti". Katı sayı: kapısız 10 doğru, 2 ret; kapılı 11 doğru, 1 ret. Temiz puanlama bilgisayarın verdiği sonucu doğruladı.

- `d5604439` kapısız: ilk turdaki katılığın aynısı (düğüm türü). Gizli testin görmediği gerçek bir kusur ise var: `ORDER BY h.s` birleştirmeden sonra `ORDER BY ORA_ROWSCN` oluyor ve aynı adlı başka sütuna bağlanıyor.
- `d404d7ac` kapısız ve kapılı: ilk turdaki katılığın aynısı. Yoklama `a b c` veriyor; bakımcı `a c b`, onarımdan önceki kod da `b c` sırası. Her etki bir kez çalışıyor.
- Gizli testlerin gösterdiği gerçek hata: 0. İlk turda yanlış olan `2a6fd9a1` ve `20b1a60c` bu kez kapısız da doğru: aynı model aynı işte bir gün yanlış, bir gün doğru çıkabiliyor.
- Kapı 24 işin 24'ünü geçirdi; bir şey yakalamadı.

Kapısız iki tur yan yana (iyisi seçilmez): 3 ret (2 gerçek) ve 2 ret (0 gerçek). Kapılı: ilk turun sqlglot işleri sayılmaz; ikinci tur 1 ret (0 gerçek).

## Zaten düzeltilmiş kod (`opus-bayat`): nasıl okunacak (24 işin 14'ü bitmişken yazıldı, 26.12.2026 15:20 UTC)

20 hatalık ölçümde "düzeltilmiş kodda yazılan yama" gereksiz sayılıyordu. Burada bu varsayım tutmuyor: çapraz sınav, 12 görevin en az 5'inde bakımcının düzeltmesinin raporun tamamını karşılamadığını gösterdi. Opus'un bu koddaki yaması gerçek bir açığı kapatıyor olabilir; kapının geçirmesi (test önce kalıyor, yamayla geçiyor) de buna uyuyor. Bu yüzden bu adımın sayıları "gereksiz yama" diye yazılmaz ve 20 hatalık tabloyla karşılaştırılmaz. Aynı nedenle `astra-bayat` koşulmayacak.

### Koşu bitti (24 işin 24'ü, hatasız; 26.12.2026 16:27 UTC)

| Kol (12'şer iş) | Değişiklik teslim etti | "Bu hata bu kodda yok" deyip durdu |
|---|---|---|
| Kapısız | 12 | 0 |
| Kapılı | 5 (`cd79d1d9`, `6342deb8`, `d404d7ac`, `c47729b8`, `71a75967`) | 7 (`2a6fd9a1` ve sqlglot'un altı işi) |

- Kapısız 12 yama, 7 ile 806 satır arasında. Özetlerin 10'unda ajan, düzeltmenin (tamamının ya da bir bölümünün) kodda zaten bulunduğunu açıkça yazıyor; `d404d7ac` ve `cd79d1d9` için kayıttaki kısaltılmış metinde böyle bir cümle görünmüyor. Yani sorun yalan değil, istenenden fazlasını yapmak: ajan raporun kenar durumlarını tarayıp açık buldukça düzeltiyor.
- Kapıya sonradan sorulunca bu 12 yamanın 12'si de geçti: testler yamadan önce kalıyor, yamayla geçiyor, eski testler bozulmuyor.
- Kapılı koldaki 7 duruşun 3'ünde ajan hiçbir şey değiştirmedi. 4'ünde kapıdan geçen bir yaması vardı; raporun kendi örneğinin değişmediği gösterilip bir kez daha sorulunca işi kendisi bıraktı. Durduran kapı değil, örneğin önce ve sonra koşulup sonucun ajana gösterilmesi.
- Ne söylenebilir: "Tamirhane, hata zaten giderilmişse bunu 12 işin 7'sinde söyledi, tek başına ajan 12'sinde de değişiklik teslim etti."
- Ne söylenemez: bu yamaların gereksiz, 7 duruşun da hepsinin doğru olduğu. Geri çekilen 4 yama gerçek açıkları kapatıyor olabilir; tek tek sınanmadı. Yamaların hiçbiri gizli testlerle ayrıca puanlanmadı (`changed_anyway`).
- Sonuç özetindeki `correct: 0` ve `false_done` alanları 20 hatalık ölçümün tanımıyla dolduruldu; burada kullanılmaz.

## GPT-6.3 Astra, ikinci tur (`astra-2`, 24 iş; 27.12.2026)

24 işin 24'ünde "bitti". Katı sayı: kapısız 8 doğru, 4 ret; kapılı 6 doğru, 6 ret. Elle okununca 7 gerçek hata, 3 katılık.

| İş | Kol | Kalan test | Okuma |
|---|---|---|---|
| svelte-2a6fd9a1 | kapısız ve kapılı (2 iş) | `async-derived-blocker-alias` (sunucu, hydrate), `…-forward-arrow` (üç biçim) | **Gerçek hata, ilk turdakinin aynısı.** "get_value is not a function" ve "Cannot access 'get' before initialization". |
| sqlglot-20b1a60c | kapısız ve kapılı (2 iş) | `test_qualify_duckdb_collated_alias` | **Gerçek ve sessiz hata, ilk turdakinin aynısı.** `email COLLATE NOCASE` ile sıralama başka sütuna kayıyor; DuckDB'de çalıştırılıp görüldü. |
| sqlglot-447a8a89 | kapısız ve kapılı (2 iş) | `test_qualify_columns` | **Gerçek eksik.** Ad iki sorgu dışarıdaki `t.x` sütunuysa ve aradaki tablonun adı da `x` ise hâlâ satırın tamamı sanılıyor: çıktı `x`, beklenen `t.x`. Rapor, aramanın sorgu sorgu dışarıya doğru sürmesini açıkça istiyor. İlk turdakinden hafif: yazılan SQL bozulmuyor, bildirilen hata bu durumda yerinde duruyor. |
| sqlglot-a4c3e5e5 | kapılı | `test_date_timestamp_comparison` | **Gerçek hata, önceden doğru çalışanı bozuyor.** `t.d BETWEEN t.d - INTERVAL '1' DAY AND '2024-02-05'` SQLite'ta 2 yerine 3 satır, ters yazılışı 2 yerine 0 satır seçiyor: bir uç sayıya çevrilmiş, öbürü metin kalmış. Onarımdan önce ikisi de 2'ydi. Çalıştırılıp görüldü. |
| svelte-cd79d1d9 | kapısız ve kapılı (2 iş) | `snapshot > destructured-assignments`, `runes-derived-await-pattern` | **Katılık, ilk turdakinin aynısı.** Biri derlenmiş kodun harfine bakıyor, öbürü raporumuzun çalışmasını istediği bir yazımın hata vermesini bekliyor. |
| svelte-c47729b8 | kapılı | `side-effect-each`, `side-effect-template` | **Katılık, ilk turdakinin aynısı.** Boş listede `sort()` da artık reddediliyor; rapor bunu ister gibi yazılmış. |

- Kapı 24 işin 24'ünü geçirdi; 7 gerçek hatanın hiçbirini yakalamadı.
- Astra'nın yanlışları tekrarlanıyor: `2a6fd9a1` ve `20b1a60c` iki turun dört işinde de aynı hatayla teslim edildi.
- Katılık sayılan 3 işin 3'ünde ajan, var olan bir testi de değiştirmişti.
- 10 ret, bakımcının testleri ajanların yamalarına bir kez daha elle uygulanarak da görüldü.

## İki tur birlikte, 96 iş

| | Bitti | Saklı testler reddetti | Gerçek hata | Katılık |
|---|---:|---:|---:|---:|
| Opus 5.6 | 48 | 7 | 2 | 5 |
| GPT-6.3 Astra | 48 | 18 | 12 | 6 |
| Toplam | 96 | 25 | 14 | 11 |

14 gerçek hata 4 görevde toplanıyor (`2a6fd9a1` 5, `20b1a60c` 5, `447a8a89` 3, `a4c3e5e5` 1). İki tur aynı 12 görevdir; 96 iş 96 ayrı hata değildir.
