# Tamirhane

Gerçek bir kod deposundaki hatayı onaran ve “bitti” sözünü **kanıtla** veren ajan ekibi.

Kod yazan ajanlar “bitti” dediğinde elinizde çoğu zaman kanıt olmaz: testler geçiyor görünür, ama o testlerin hatayı gerçekten yakalayıp yakalamadığına kimse bakmaz. Tamirhane'de her iş, model olmayan bir **kanıt kapısından** geçer:

1. Hatayı yeniden üreten test onarılmamış kodda **kalıyor**.
2. Aynı test onarımla **geçiyor** (iki kez).
3. Onarım geri alınınca test **yine kalıyor**.
4. Deponun öbür testleri bozulmamış.
5. Değişiklik temiz: onarım testlere dokunmamış.

Ölçü de buradan gelir: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Puanı bir model değil, deponun bakımcısının yazdığı ve sistemin hiç görmediği testler verir.

## Şimdiye kadar ölçülen

**Kapının kendi sınavı (model yok).** 20 gerçek görevin her biri için beş durum kuruldu: bakımcının kendi testi ve düzeltmesi (kabul edilmeli) ve dört bozuk durum (reddedilmeli). 100 kararın 100'ü doğru: 20 doğru kabul, 80 doğru ret, yanlış kabul ve yanlış ret yok. Ayrıntı: [data/exam/summary.md](data/exam/summary.md), her kararın kapı raporu `data/exam/decisions.jsonl` içinde.

Kendiniz koşmak için (Docker gerekir, model ve anahtar gerekmez):

```bash
uv venv .venv --python 3.13 && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m tamirhane prepare loguru && .venv/bin/python -m tamirhane prepare marked
.venv/bin/python -m tamirhane exam --workers 2 --out var/sinav
```

**Görevler.** [loguru](https://github.com/Delgan/loguru) (Python) ve [marked](https://github.com/markedjs/marked) (TypeScript) depolarında 1 Ekim 2026'dan sonra birleştirilmiş 10'ar gerçek hata düzeltmesi (`data/tasks/`). Her görev, düzeltmenin geri alındığı commit ve bir hata kaydı metnidir; bakımcının testleri saklanır ve yalnız puanlamada kullanılır.

### Sınırlar

- Sınavdaki bozuk durumları biz kurduk, dört kalıpla sınırlılar. Sınav kapının bu kalıpları ayırdığını gösterir, her yanlış “bitti”yi yakalayacağını göstermez.
- Görevler küçük düzeltmelerdir: en çok 4 kaynak dosyası ve 100 kaynak satırı, testleri 90 saniyede biten işler. Büyük değişiklikler ölçülmedi.
- İki depo ve iki dil var. Başka depolar için bir tarif (`tamirhane/recipes/*.toml`) yazmak gerekir.
- Görev metinlerini, GitHub'daki hata kayıtlarına erişilemediği için, düzeltme ve testlerinden yola çıkarak Claude yazdı. Gerçek kayıtlardan daha derli toplu olabilirler.

> **Durum:** yapım aşamasında. Günlük ve plan için [PROGRESS.md](PROGRESS.md), niyet için [INTENT.md](INTENT.md), tasarım için [docs/tasarim.md](docs/tasarim.md).
