# Puanlayıcının atladığı testler

26 Aralık 2026. Model kullanılmadı.

Ölçümlerdeki “doğru”, bir modelin değil bakımcının testlerinin sözüdür: ajanın onarımı, ona hiç gösterilmeyen testlerle puanlanır. Puanlayıcı iki listeye bakıyordu:

- onarımla **geçmeye başlaması gereken** testler,
- önceden de var olan ve **bozulmaması gereken** testler.

Bakımcılar bir üçüncüsünü de yazar: düzeltmeyle birlikte gelen, ama düzeltmeden önce de geçen testler. “Şunu onarırken bu böyle kalsın” derler. Önceden geçtikleri için ilk listede, önceden dosyada olmadıkları için ikinci listede yoktular. Bir onarım onları bozduğunda puan yine “doğru” çıkıyordu.

## Nasıl görüldü?

Proje sahibinin kendi satranç oyunundaki denemede ([README](../../../README.md#kendi-projemde-deneme-bir-satranç-oyunu)). Tamirhane ajanının üç onarımından birine puanlayıcı “doğru” dedi. Saklı test dosyası elle bir daha koşulunca bir testin kaldığı görüldü; o test tam bu türdendi.

## Ne kadarını etkiledi?

`say.py`, ölçülen 26 görevin (20 görev ve altı Go hatası) her birinde böyle testleri buldu, “doğru” sayılmış her farklı onarımı onlara karşı koştu. 26 görevin 12'sinde böyle test var. Kalan bir test iki kez kalırsa sayıldı; bakımcının kendi onarımı ve onarılmamış kod hepsinden geçti (90 farklı onarım, `sonuc.json`).

**İki görevde “doğru” sayılmış onarımlar bir testi bozuyordu.** İkisinde de istenen, hata kaydında açıkça yazılıydı:

| Görev | Kayıttaki cümle | Onarımlar ne yaptı | Yanlışa geçen iş |
|---|---|---|---|
| `marked-a38c6c38` | Girintiyle bir bölümü harcanan sekmenin kalan sütunları boşluk olarak kalır | Kalan boşluğu da sildi | 7: resmî ölçümde Haiku 5.5'in üç düzeni, önceki ölçümde kapılı tek ajan ve ekip, ilk koşularda tek ajan ve ekip |
| `chi-29164f02` | Yanında başka bir şey olmayan bir `Route`, listede tek satır verir | Listeye fazladan bir satır ekledi | 2: Haiku 4.5, kapısız ve kapılı tek ajan |

Kaydı depoda olmayan eski bir koşudan saklanan bir onarım daha (`bd720226c5`) aynı `marked` hatasında kaldı; o yalnız [kaydın kendi örneği](../kaydin-ornegi/OKU.md) sayımında yer alır.

Güçlü modellerin ([docs/kanit/guclu-modeller/](../guclu-modeller/OKU.md)) 12 görevinin hiçbirinde böyle bir test yok; o sonuçlar değişmedi. Kapının sınavı, bayat kayıtlar ve güvenlik denemesi bu puanlayıcıyı kullanmaz.

## Ne değişti?

- Puanlayıcı artık düzeltmeyle gelen bütün testlere bakıyor (`tamirhane/scorer.py`, testi `tests/test_scorer.py`). Kapı değişmedi: saklı testleri o zaten görmez.
- Dokuz işin puanı kayıtlarda düzeltildi ve özetler yeniden yazıldı (`duzelt.py`). Satırda eski puan `rescored` altında duruyor.
- README, [docs/olcumler.md](../../olcumler.md) ve ilgili kanıt sayfaları düzeltilmiş sayıları verir.

**Sonuç nasıl değişti?** Haiku 5.5 resmî ölçümde her düzende 20'de 20 değil, 20'de 19. Kapılı iki düzende o yanlış iş kapıdan da geçti. Düzenler arasındaki fark değişmedi, çünkü hepsi aynı hatada aynı yanlışı yaptı.

## Bu ne göstermez

- Saklı testler yine yazılmış örnekler kadarını görür. Hiçbir testin sormadığı bir bozulma burada da “doğru” sayılır ([örneği](../gozden-geciren/OKU.md)).
- Oyunun deposu gizli olduğu için o denemenin kaydı burada yok; bu sayfadaki sayılar ona dayanmaz.

## Dosyalar

- `say.py`: sayımın kendisi. Docker ister, model istemez; dört çekirdekte yaklaşık yirmi dakika sürer.
- `sonuc.json`: her görevin atlanan testleri (`skipped`), her onarımın bozdukları (`patches`) ve hangi işin hangi onarımı getirdiği (`uses`).
- `duzelt.py`: `sonuc.json`'daki kararları ölçüm kayıtlarına yazar. İkinci kez koşarsa bir şey değiştirmez.
