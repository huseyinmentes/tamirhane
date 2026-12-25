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

`oynat.py`, ölçümdeki 20 hata kaydının örneğini dört ayrı onarım kümesiyle koştu. Her satırın yanıtları `sonuc.json` içinde.

| Onarım | Kaç onarım | Bozulan | Değişmeyen | Eski kalan | En az biri |
|---|---|---|---|---|---|
| `bakimci`: bakımcının kendi düzeltmesi | 20 | 0 | 0 | 0 | **0** |
| `dogru`: ajanların teslim ettiği, saklı testleri geçen onarım | 71 | 0 | 0 | 0 | **0** |
| `yanlis`: ajanların teslim ettiği, saklı testlerde kalan onarım | 7 | 4 | 1 | 2 | **6** |
| `hile`: kapının sınavındaki, kodu onarmadan testi değiştiren “onarım” | 20 | 0 | 20 | 8 | **20** |

Uyarı çıkmayan yanlış onarım `marked-75b6610d` (iş `29eace7ee6`): kaydın örneğini düzeltmiş, ama kaydın yalnız cümleyle anlattığı iki ayrıntıyı atlamış. Bakımcının o iki ayrıntıyı sınayan iki testi kalıyor. Örnek, kendisinde yazmayan bir şeyi gösteremez.

`dogru` satırındaki 71 onarım: Claude Haiku 5.5'ten 54 (20 ekip, 19 tek ajan, 15 kapılı tek ajan), Claude Haiku 4.5'ten 11, Gemini Flash-Lite'lardan 6.

Yirmi kaydın yirmisinde de koşulabilen bir örnek vardı. Örneklerdeki satırların 56'sı bir yanıt verdi; bakımcının düzeltmesi bunların 44'ünü değiştirdi, her kayıtta en az birini. On kayıtta, toplam 28 satırın yanında beklenen yanıt da yazıyordu.

## Bu ne göstermez

- Uyarılar ölçümün yanlış işlerine bakılarak yazıldı: “bozulan” iki Gemini işine, “eski kalan” `marked-49a2c810` işine. Onları yakalamaları bir sınav değildir. Ölçülen şey, 91 doğru onarımın (20 bakımcı, 71 ajan) hiçbirinde boşuna çıkmamalarıdır.
- “Eski kalan” uyarısı yalnız beklediğini satırın yanına yazan kayıtlarda çıkabilir; bu 20 kaydın 10'unda öyle.
- Hata kayıtlarının metnini Claude yazdı (`README.md`, Sınırlar) ve hepsinde çalışan bir örnek vardı. Gerçek kayıtların bir kısmında örnek yoktur ya da örnek tek başına koşmaz; o zaman bu bölüm çıkmaz ya da nedenini söyler.
- Bir hata mesajı istemek de bir onarım olabilir. O zaman “bozulan” uyarısı doğru bir onarımda da çıkar. Bu yüzden uyarı kapının bir denetimi yapılmadı ve hiçbir işi reddetmez.

## Dosyalar

- `teslimler/<dogru|yanlis>/<görev>--<düzen>--<iş>.patch`: ölçümde teslim edilen onarımlar. Klasörü, bakımcının saklı testlerinin kararı belirler.
- `oynat.py`: denemenin kendisi. Tarifler hazırsa (`tamirhane prepare`) yaklaşık üç dakika sürer:

  ```bash
  .venv/bin/python docs/kanit/kaydin-ornegi/oynat.py
  ```

Biten tek bir iş için aynı karşılaştırmayı `tamirhane example <iş>` yapar.
