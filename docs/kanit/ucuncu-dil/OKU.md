# Üçüncü dil: Go (model kullanılmadı)

25 Aralık 2026. Soru şuydu: Tamirhane'yi Python ve TypeScript dışında bir dile taşımak ne kadar iştir? Deneme deposu [go-chi/chi](https://github.com/go-chi/chi) (MIT lisanslı bir HTTP yönlendiricisi). Bu klasör kendi başına bir veri klasörüdür: buradaki görevler ölçümdeki 20 görevin dışındadır ve hiçbir ölçüm sayısına karışmaz.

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

## Bu ne göstermez

- Go'da hiçbir model çalıştırılmadı. Bu deneme sistemin bu dilde koştuğunu gösterir, ajanların bu dilde ne kadar iyi olduğunu değil.
- Tek bir depo ve altı görev var. Başka bir Go deposu başka bir tarif ister.
- Tarifi yazmak Go bilmeyi gerektirdi: JUnit raporu yazan aracı seçmek, salt okunur önbellek için bir ayar bulmak, sınavın hile dosyasını Go'da yazmak. Yeni bir depo eklemek kod yazmayı gerektirmez, ama bir düğmeye basmak da değildir.

## Yeniden koşmak

```bash
docker compose run --rm tamirhane prepare chi
docker compose run --rm -v "${PWD}/docs/kanit/ucuncu-dil:/go" tamirhane exam --recipe chi --data /go --out /tmp/sinav
```
