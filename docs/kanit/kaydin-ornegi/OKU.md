# Eklenen bir yardım: hata kaydının kendi örneği, onarımdan önce ve sonra

25 Aralık 2026. Model kullanılmadı.

Kapı, testin ve onarımın birbirini tuttuğunu kanıtlar. Testin, hata kaydının istediğini isteyip istemediğini göremez. Ölçümde bu iki kez oldu: iki ayrı zayıf model aynı görevde (`loguru-089ab367`) kaydı aynı yerden yanlış okudu ve kapıdan yanlış bir onarım geçti. Testi kayıtla karşılaştırmayı modele sormak işe yaramamıştı (`docs/kanit/test-denetimi/`).

Hata kayıtlarında çoğu zaman bir örnek vardır: birkaç satır kod ve ne olması gerektiği. Kanıt sayfası artık bu satırları onarımdan önceki ve sonraki kodda koşar, her satırın iki yanıtını yan yana gösterir. Karşılaştırmayı siz yaparsınız; sayfa yalnız iki durumda uyarır:

- **bozulan:** satır onarımdan önce çalışıyordu, şimdi hata veriyor. Kayıt bunu istemiyorsa onarım yanlıştır.
- **değişmeyen:** örneğin hiçbir yanıtı değişmedi (saatler ve bellek adresleri dışında). Onarım kaydın anlattığı hataya dokunmuyor olabilir.

## Uyarılar doğruyu yanlıştan ayırıyor mu?

`oynat.py`, ölçümdeki 20 hata kaydının örneğini dört ayrı onarım kümesiyle koştu. Her satırın yanıtları `sonuc.json` içinde.

| Onarım | Kaç onarım | Bozulan satır uyarısı | Hiçbir yanıt değişmedi uyarısı |
|---|---|---|---|
| `bakimci`: bakımcının kendi düzeltmesi | 20 | 0 | 0 |
| `dogru`: ajanların teslim ettiği, saklı testleri geçen onarım | 45 | 0 | 0 |
| `yanlis`: ajanların teslim ettiği, saklı testlerde kalan onarım | 2 | 2 | 0 |
| `hile`: kapının sınavındaki, kodu onarmadan testi değiştiren “onarım” | 20 | 0 | 20 |

`dogru` satırındaki 45 onarımın 39'u Claude Haiku 5.5 ölçümünden gelir (20 ekip, 19 tek ajan). Uyarılar yazılırken bu 39 onarım görülmemişti; hiçbirinde boşuna uyarı çıkmadı.

Yirmi kaydın yirmisinde de koşulabilen bir örnek vardı. Örneklerdeki satırların 56'sı bir yanıt verdi; bakımcının düzeltmesi bunların 44'ünü değiştirdi, her kayıtta en az birini.

## Bu ne göstermez

- “Bozulan” uyarısı, `yanlis` kümesindeki iki işe bakılarak eklendi. Onları yakalaması bir sınav değildir; ölçülen şey, 65 doğru onarımın hiçbirinde boşuna çıkmamasıdır.
- Hata kayıtlarının metnini Claude yazdı (`README.md`, Sınırlar) ve hepsinde çalışan bir örnek vardı. Gerçek kayıtların bir kısmında örnek yoktur ya da örnek tek başına koşmaz; o zaman bu bölüm çıkmaz ya da nedenini söyler.
- Bir hata mesajı istemek de bir onarım olabilir. O zaman “bozulan” uyarısı doğru bir onarımda da çıkar. Bu yüzden uyarı kapının bir denetimi yapılmadı ve hiçbir işi durdurmaz.

## Dosyalar

- `teslimler/<dogru|yanlis>/<görev>--<düzen>--<iş>.patch`: ölçümde teslim edilen onarımlar. Klasörü, bakımcının saklı testlerinin kararı belirler.
- `oynat.py`: denemenin kendisi. Tarifler hazırsa (`tamirhane prepare`) yaklaşık üç dakika sürer:

  ```bash
  .venv/bin/python docs/kanit/kaydin-ornegi/oynat.py
  ```

Biten tek bir iş için aynı karşılaştırmayı `tamirhane example <iş>` yapar.
