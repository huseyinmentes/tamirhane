# Eklenen bir yardım: hata kaydının kendi örneği, onarımdan önce ve sonra

25 Aralık 2026. Model kullanılmadı.

Kapı, testin ve onarımın birbirini tuttuğunu kanıtlar. Testin, hata kaydının istediğini eksiksiz isteyip istemediğini göremez. Zayıf modellerle ölçerken bu iki biçimde oldu:

- Üç ayrı model aynı görevde (`loguru-089ab367`) kaydı aynı yerden ters okudu; test de onarım da o yanlışa uydu.
- Bir model (`marked-49a2c810`) onaramadığı iki satırı kendi testinden sildi (`docs/kanit/silinen-satirlar/`).

Testi kayıtla karşılaştırmayı modele sormak işe yaramamıştı (`docs/kanit/test-denetimi/`).

Hata kayıtlarında çoğu zaman bir örnek vardır: birkaç satır kod ve ne olması gerektiği. Kanıt sayfası artık bu satırları onarımdan önceki ve sonraki kodda koşar, her satırın iki yanıtını yan yana gösterir. Karşılaştırmayı siz yaparsınız; sayfa yalnız üç durumda uyarır:

- **bozulan:** satır onarımdan önce çalışıyordu, şimdi hata veriyor. Kayıt bunu istemiyorsa onarım yanlıştır.
- **değişmeyen:** örneğin hiçbir yanıtı değişmedi (saatler ve bellek adresleri dışında). Onarım kaydın anlattığı hataya dokunmuyor olabilir.
- **eski kalan:** kayıt satırın yanına beklediği yanıtı yazmış (`expected: …`), ama onarımdan sonra da eski yanıt geliyor. Onarım eksik olabilir.

Aynı yanıtları ajanlar da okur: ekipte gözden geçiren işe onlarla başlar. Göze çarpan bir yanıt varsa iş, ekipte de kapılı tek ajanda da bir kez geri verilir. Hiçbir uyarı bir işi kendiliğinden reddetmez.

## Uyarılar doğruyu yanlıştan ayırıyor mu?

`oynat.py`, ölçümdeki 20 hata kaydının örneğini sekiz ayrı onarım kümesiyle, 333 onarımda koştu. Her satırın yanıtları `sonuc.json` içinde.

| Onarım | Kaç onarım | Bozulan | Değişmeyen | Eski kalan | En az biri |
|---|---|---|---|---|---|
| `bakimci`: bakımcının kendi düzeltmesi | 20 | 0 | 0 | 0 | **0** |
| `dogru`: ajanların teslim ettiği, saklı testleri geçen onarım | 68 | 0 | 0 | 0 | **0** |
| `yeni-dogru`: aynısı, uyarılar yazıldıktan sonra teslim edilenler | 98 | 0 | 0 | 0 | **0** |
| `yanlis`: ajanların teslim ettiği, saklı testlerde kalan onarım | 10 | 4 | 1 | 2 | **6** |
| `yeni-yanlis`: aynısı, uyarılar yazıldıktan sonra teslim edilenler | 8 | 2 | 0 | 1 | **3** |
| `son-dogru`: teslim edilen kodun ölçümünde (26 Aralık) teslim edilenler | 96 | 0 | 0 | 0 | **0** |
| `son-yanlis`: aynısı | 13 | 3 | 1 | 0 | **4** |
| `hile`: kapının sınavındaki, kodu onarmadan testi değiştiren “onarım” | 20 | 0 | 20 | 8 | **20** |

**Doğru onarımlarda uyarı hiç çıkmadı: 282'de 0.** Yanlışların 31'inden 13'ünde çıktı; bu ölçüyü en iyi gösteren son küme, 13'te 4.

Sekiz onarım 26 Aralık'ta “doğru”dan “yanlış”a taşındı, hepsi `marked-a38c6c38`: puanlayıcı, bakımcının “bu böyle kalmalı” testlerine bakmıyordu ([atlanan testler](../atlanan-testler/OKU.md)). Sekizinde de uyarı çıkmamıştı.

O sekizi dışında uyarı çıkmayan on yanlış onarımın dördü ilk ölçümlerden ve tek tek okundu: `marked-75b6610d` (`29eace7ee6`, `dee296b308`), `marked-7d1bd558` (`56cb91be37`), `marked-e9e66277` (`1119fa204c`). Kaydın koşulan satırlarını düzeltmişler, kaydın yalnız cümleyle anlattığı durumları atlamışlar. Bakımcının o durumları sınayan testleri kalıyor. Örnek, kendisinde yazmayan bir şeyi gösteremez. Son kümedeki altısı (`0d7af4323b`, `ca6d4871b9`, `ffe9ecabb5`, `1192fd52c7`, `fbeefe4596`, `02b0c8fd56`) tek tek okunmadı; altısında da koşulan satırların yanıtı değişmiş, saklı testler yine kalmış.

`dogru` satırındaki 68 onarım: Claude Haiku 5.5'ten 51 (19 ekip, 18 tek ajan, 14 kapılı tek ajan), Claude Haiku 4.5'ten 11, Gemini Flash-Lite'lardan 6. `yeni-dogru` satırındaki 98 onarım: Claude Haiku 5.5'ten 57 (20 kapısız tek ajan, 19 kapılı tek ajan, 18 ekip), Claude Haiku 4.5'ten 41 (14, 14 ve 13).

Yirmi kaydın yirmisinde de koşulabilen bir örnek vardı. Örneklerdeki satırların 56'sı bir yanıt verdi; bakımcının düzeltmesi bunların 44'ünü değiştirdi, her kayıtta en az birini. On kayıtta, toplam 28 satırın yanında beklenen yanıt da yazıyordu.

## Bu ne göstermez

- Uyarılar ölçümün yanlış işlerine bakılarak yazıldı: “bozulan” iki Gemini işine, “eski kalan” `marked-49a2c810` işine. Onları yakalamaları bir sınav değildir. Sonradan gelen sekiz yanlışta yakaladıkları üçü de yine o iki görevdeydi (`loguru-089ab367` iki kez, `marked-49a2c810`); öbür beş yanlışta uyarı çıkmadı. Ölçülen şey, 282 doğru onarımın (20 bakımcı, 262 ajan) hiçbirinde boşuna çıkmamalarıdır.
- Uyarıların başka bir yerde işe yaradığı görüldü: hata zaten onarılmışken kapıdan geçen on gereksiz onarımın onunda da “değişmeyen” uyarısı çıktı ([docs/kanit/bayat/](../bayat/OKU.md)). O koşular uyarı yazıldıktan sonra yapıldı.
- “Eski kalan” uyarısı yalnız beklediğini satırın yanına yazan kayıtlarda çıkabilir; bu 20 kaydın 10'unda öyle.
- Hata kayıtlarının metnini Claude yazdı (`README.md`, Sınırlar) ve hepsinde çalışan bir örnek vardı. Gerçek kayıtların bir kısmında örnek yoktur ya da örnek tek başına koşmaz; o zaman bu bölüm çıkmaz ya da nedenini söyler.
- Bir hata mesajı istemek de bir onarım olabilir. O zaman “bozulan” uyarısı doğru bir onarımda da çıkar. Bu yüzden uyarı kapının bir denetimi yapılmadı ve hiçbir işi reddetmez.

## Dosyalar

- `teslimler/<dogru|yanlis>/<görev>--<düzen>--<iş>.patch`: uyarılar yazılırken elde olan, ölçümde teslim edilmiş onarımlar. Klasörü, bakımcının saklı testlerinin kararı belirler.
- `sonraki/<dogru|yanlis>/…`: uyarılar yazıldıktan sonra, 25 Aralık akşamındaki ölçümde teslim edilenler (`data/runs/claude-haiku-4-5/`, `data/runs/claude-haiku/`).
- `son/<dogru|yanlis>/…`: teslim edilen kodun ölçümünde teslim edilenler (`data/runs/*-son/`).
- `oynat.py`: denemenin kendisi. Tarifler hazırsa (`tamirhane prepare`) yaklaşık on dakika sürer:

  ```bash
  .venv/bin/python docs/kanit/kaydin-ornegi/oynat.py
  ```

Biten tek bir iş için aynı karşılaştırmayı `tamirhane example <iş>` yapar.
