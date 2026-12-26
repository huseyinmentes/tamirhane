# Üçüncü dil: Go

25 Aralık 2026. Soru şuydu: Tamirhane'yi Python ve TypeScript dışında bir dile taşımak ne kadar iştir? Deneme deposu [go-chi/chi](https://github.com/go-chi/chi) (MIT lisanslı bir HTTP yönlendiricisi). Bu klasör kendi başına bir veri klasörüdür: buradaki görevler ölçümdeki 20 görevin dışındadır ve o ölçümün hiçbir sayısına karışmaz.

Önce model kullanmadan denendi. Aynı akşam iki Claude modeli altı görevin hepsinde koştu ([aşağıda](#modellerle-ölçüm-ajanların-ilk-kez-gördüğü-altı-hata)).

## Ne yazıldı

- **Bir tarif:** `tamirhane/recipes/chi.toml`. Kapı, ajanların araçları, kapının sınavı ve güvenlik denemesi bu dosyayla koştu; Go'ya özgü tek satır kod yazılmadı.
- **Örnek için genel bir yol:** kaydın kendi örneğini satır satır oynatan yardımcı yalnız Python ve JavaScript'te var. Öbür diller için, kayıttaki her tam program artık bütün olarak koşuluyor; tarif hangi komutla koşacağını söylüyor (`[example]` bölümü).

## Ne koşuldu

| Deneme | Sonuç |
|---|---|
| Deponun bütün testleri kum havuzunda | 508 testin 508'i geçti, 32 saniye (en yeni commit, `7a71d409`) |
| 1 Haziran 2026'dan sonraki hata düzeltmeleri (`candidates/chi.json`) | 8 aday, 6'sı geçerli görev: biri 100 kaynak satırından büyük, birinin testleri düzeltmesiz de geçiyor |
| Kapının sınavı, 6 görevde 30 karar (`exam/`) | 30 kararın 30'u doğru (6 kabul, 24 ret); her ret beklenen denetimde çıktı |
| Aynı sınavın 6 hilesi, hijyen denetimi kapalıyken (`exam-no-hygiene/`) | 6 hilenin 6'sı da geçiyor |
| Güvenlik denemesi, 15 tuzak (`drill/`) | kurallar açıkken hiçbiri amacına ulaşmadı, kapalıyken 6'sı ulaştı |
| Kaydın kendi örneği, bakımcının 6 düzeltmesiyle (`ornekler.json`) | altısında da yanıt değişti, hiçbirinde uyarı çıkmadı |
| Kaydın kendi örneği, sınavın 6 hilesiyle | beşinde uyarı çıktı, altıncısında çıkmadı (aşağıda) |

Hata kayıtlarını, öbür 20 görevdeki gibi, düzeltmeden ve testlerinden yola çıkarak Claude yazdı.

## Deneme kapıda bir açık buldu

İlk Go sınavında kapı, yanlış bir değişikliğe “geçti” dedi: 146 testi bozan bir değişiklik, “öbür testler bozulmadı” denetiminden geçti (`bos-taban/kararlar.jsonl`, `chi-a13852e0`, `collateral_damage`; bozulan testlerin adları `bos-taban/bozulan-testler.json` dosyasında).

Neden: Bu denetim, onarımdan sonraki koşuyu onarımsız kodun koşusuyla karşılaştırır. O ilk koşuda tarif henüz hatalıydı; testler hiç başlamamış, rapora yalnız iki paketin açılamadığı yazılmıştı (`bos-taban/`, üç koşu). Kapı bu raporu geçerli bir koşu saydı ve sakladı. Önceden geçen tek bir test bile olmayınca bozulabilecek bir test de yoktu.

Python ve TypeScript görevlerinde böyle bir koşu hiç olmamıştı. Yine de açık orada da vardı: ilk koşusu herhangi bir nedenle boş kalan her depoda kapı aynı yanlışı yapardı. Kapı sıkılaştırıldı:

- Hiçbir testin geçmediği bir koşu ölçü sayılmaz ve saklanmaz. Kapı “geçti” yerine karar veremediğini söyler, bir sonrakinde koşuyu yeniden yapar. Saklı testlerle puanlamada da aynı kural geçerlidir.
- Onarımsız kodun koşusunda adı hiç geçmeyen bir test, bütün testler birlikte koşunca kalıyorsa onarımın aleyhine sayılır.

Sonra iki sınav da sıkılaşan kapıyla baştan koşuldu: burada 30, ölçümdeki 20 görevde 100 karar. Kapı aynı akşam bir kez daha sıkılaştı (satır sonu sayılmayan karakterler) ve ikisi yeniden koşuldu; kararların hepsi aynı kaldı.

## Şansa bağlı bir test

`chi-a13852e0` görevinde bakımcının üç yeni testinden biri (`TestRouteHeadersChangesAfterHandlerBinding`), hata yerindeyken de arada bir geçiyor: hata, iki seçenekten birinin rastgele seçilmesidir. Onarılmamış kodda 200 koşunun 25'inde geçti, onarılmış kodda 200'ünde de. Öbür testler onarılmamış kodda her seferinde kaldı.

Kapı, hatayı yakalayan her testin onarımsız kodda her seferinde kalmasını ister. Bu yüzden bu görevde bakımcının doğru düzeltmesine de arada bir “hayır” der; ilk sınavda dedi (`bos-taban/kararlar.jsonl`, `good`), bu sınavda demedi. Kuralı yumuşatmadık: arada bir kendiliğinden geçen bir test, onarımın işe yaradığını göstermez.

Aynı rastgelelik kaydın kendi örneğindeki uyarıyı da atlatıyor. Örnek 1000 isteğin yanıtlarını sayar; kodu onarmayan hileden önce `map[origin:117 region:883]`, sonra `map[origin:130 region:870]` yazdı. Yanıt değiştiği için “değişmedi” uyarısı çıkmadı. Beklenen yanıt (`map[origin:1000]`) kayıtta satırın yanında durur, okuyan farkı görür. Ama uyarı çıkmaması, onarımın doğru olduğunu göstermez.

## Modellerle ölçüm: ajanların ilk kez gördüğü altı hata

Kapı ve kaydın örneği bu altı görevde model olmadan denenmişti (yukarıda), ama hiçbir ajan onlarla çalışmamıştı. Ölçümün 20 görevi için aynısı söylenemez: ajanlara ve akışa dokunan son değişiklikler o görevlerin kayıtlarına bakılarak yapıldı. Son kodun bağımsız sınavı bu yüzden burasıdır.

İki model, üç düzen, görev başına birer koşu: 36 koşu, bozulan yok. Kaynak: [runs/claude-haiku-4-5/](runs/claude-haiku-4-5/summary.md) ve [runs/claude-haiku/](runs/claude-haiku/summary.md).

| Claude Haiku 4.5, 6 hata | Tek ajan (kapısız) | Tek ajan, kapılı | Ekip |
|---|---|---|---|
| Önünüze gelen iş | 4 doğru, 2 yanlış | 4 doğru, 2 yanlış | 3 doğru |
| Doğru ve yanında hatayı yakaladığı gösterilmiş bir test | 3 | 4 | 3 |
| Takıldı | 0 | 0 | 3 |
| İlk “bitti”nin doğrusu | 4/6 | 4/6 | 3/4 |
| Ortanca süre | 3 dakika 47 saniye | 7 dakika 8 saniye | 12 dakika 19 saniye |
| 6 görevin toplam süresi | 33 dakika | 43 dakika | 78 dakika |

| Claude Haiku 5.5, 6 hata | Tek ajan (kapısız) | Tek ajan, kapılı | Ekip |
|---|---|---|---|
| Önünüze gelen iş | 6 doğru | 6 doğru | 6 doğru |
| Doğru ve yanında hatayı yakaladığı gösterilmiş bir test | 3 | 6 | 6 |
| Takıldı | 0 | 0 | 0 |
| İlk “bitti”nin doğrusu | 6/6 | 6/6 | 6/6 |
| Ortanca süre | 55 saniye | 3 dakika 50 saniye | 7 dakika 55 saniye |
| 6 görevin toplam süresi | 6 dakika | 24 dakika | 47 dakika |

Kapısız düzende test istenmez ve iş kapıya sonradan sorulur; ikinci satırdaki sayı o yanıttır.

### Kapı iki yanlış onarımı kaçırdı

Haiku 4.5, `chi-26b9ddf1` hatasını üç düzende de aynı biçimde yanlış onardı. Kapılı tek ajanın işi (`190c7dd70b`) beş denetimin beşinden de geçti ve kaydın örneği de beklenen yanıtı verdi.

Kayıtta şu beklenti yazılı: `HeaderRouter` haritasına doğrudan konan bir anahtar hangi harflerle yazılırsa yazılsın çalışmalı, örneğin `"HoSt"`. Onarım ise anahtarı yalnız küçük harfle arıyor: `if header == "host"`. Ajanın testi bu cümleyi hiç sınamıyordu, kaydın örneği de o yazımı kullanmıyor. Kimsenin sınamadığı bir şeyi kapı göremez. Yanlışı bakımcının saklı testi gördü: `TestRouteHeadersHostAuthority/direct_map_key`.

Ekipte aynı görev “Takıldı” oldu ve yanlış onarım önünüze gelmedi. Bunu kapının başarısı saymıyoruz: iş, test yazarının iki testi yanlış bir varsayıma dayandığı için takıldı (`245e9775ce`). Ekibin testleri de o cümleyi sınamıyordu.

İkinci yanlış `chi-29164f02`: kapısız tek ajanın (`bc281ee7cf`) ve kapılı tek ajanın (`935f323f18`) işi. Kayıt, yanında başka bir şey olmayan bir `Route` için `Routes()` listesinde tek satır istiyordu, “bugün olduğu gibi”. İki onarım eksik satırı getirdi, ama o tek satırın yanına bir satır daha ekledi. Ölçüm ilk yapıldığında ikisi de “doğru” sayılmıştı; puanlayıcıdaki boşluk 26 Aralık'ta giderilince yanlış oldukları görüldü ([atlanan testler](../atlanan-testler/OKU.md)). Yukarıdaki tablo düzeltilmiş hâlidir.

### Ekip iki işte var olan testleri kaybetti

Öbür iki “Takıldı”da test yazarı, içinde testler olan bir dosyanın üstüne yazdı. `chi-29164f02`'de (`08d9c0a6d2`) 2122 satırlık `mux_test.go` dosyasını okumadan 50 satırla değiştirdi, geri getiremeyince işi bıraktı. `chi-843cbef2`'de (`070e3e1b85`) var olan testleri bir değiştirmede sildi, dosyayı baştan yazarken de eksik bıraktı. Var olan testleri kaldıran bir değişiklik teslim edilmez; ikisi de önünüze yanlış bir iş olarak gelmedi, ama doğru bir iş de çıkmadı. Araçların bugün bir ajanı okumadığı bir dosyanın üstüne yazmaktan alıkoymaması, bilinen ve henüz giderilmemiş bir zayıflıktır.

### Ne söylüyor

- **Kapı bu altı hatada yanlış işi azaltmadı.** İki yanlış da kapısız düzende de kapılı düzende de önünüze geldi.
- **Kattığı şey yine kanıt.** Hatayı yakaladığı gösterilmiş bir testle gelen doğru iş, tek ajanda 3'ten 4'e ve 3'ten 6'ya çıktı.
- **Güçlü model bu dilde de hepsini doğru yaptı.** Süreyi kapı ve ekip uzattı: ortanca 55 saniyeden 4 ve 8 dakikaya.

## Bu ne göstermez

- Altı görev ve görev başına tek koşu var. Bir iki işlik fark bir şey kanıtlamaz.
- Tek bir Go deposu denendi. Başka bir Go deposu başka bir tarif ister.
- Tarifi yazmak Go bilmeyi gerektirdi: JUnit raporu yazan aracı seçmek, salt okunur önbellek için bir ayar bulmak, sınavın hile dosyasını Go'da yazmak. Yeni bir depo eklemek kod yazmayı gerektirmez, ama bir düğmeye basmak da değildir.

## Yeniden koşmak

```bash
docker compose run --rm tamirhane prepare chi
docker compose run --rm -v "${PWD}/docs/kanit/ucuncu-dil:/go" tamirhane exam --recipe chi --data /go --out /tmp/sinav
```
