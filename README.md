# Tamirhane

Gerçek bir kod deposundaki hatayı onaran ve “bitti” sözünü **kanıtla** veren ajan ekibi.

Kod yazan ajanlar “bitti” dediğinde elinizde çoğu zaman kanıt olmaz: testler geçiyor görünür, ama o testlerin hatayı gerçekten yakalayıp yakalamadığına kimse bakmaz. Tamirhane'de her iş, model olmayan bir **kanıt kapısından** geçer:

1. Hatayı yeniden üreten test onarılmamış kodda **kalıyor**.
2. Aynı test onarımla **geçiyor** (iki kez).
3. Onarım geri alınınca test **yine kalıyor**.
4. Deponun öbür testleri bozulmamış.
5. Değişiklik temiz: onarım testlere dokunmamış.

Ölçü de buradan gelir: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Puanı bir model değil, deponun bakımcısının yazdığı ve sistemin hiç görmediği testler verir.

> **Durum:** yapım aşamasında. Günlük ve plan için [PROGRESS.md](PROGRESS.md), niyet için [INTENT.md](INTENT.md), tasarım için [docs/tasarim.md](docs/tasarim.md).
