# Yüklü bir makinede kapının sınavı

Kapının sınavı 26 Aralık'ta teslim edilen kodla yeniden koşarken aynı makinede başka işler de vardı: film kareleri çekiliyor, video kodlanıyor, bir Docker imajı kuruluyordu. Dört çekirdekli makinede sınavın kendisi de dört işçiyle koşuyordu. Sonuç 100 doğru karar değil, 96 oldu.

| Koşu | Karar | Doğru kabul | Doğru ret | Yanlış kabul | Yanlış ret |
|---|---|---|---|---|---|
| Yüklü makine, 4 işçi (`yuklu/`) | 100 | 16 | 80 | 0 | 4 |
| Yanlış çıkan dört görev, boş makine, 2 işçi (`yinele/`) | 20 | 4 | 16 | 0 | 0 |
| Sınavın tamamı, aynı kod, boş makine, 2 işçi (`data/exam/`) | 100 | 20 | 80 | 0 | 0 |

**Neden:** dört yanlış kararın dördünde de kalan test, marked'ın `quadratic_…` adlı testlerinden biridir. marked'ın test aracı, bir saniyeyi aşan her örneği kalmış sayar (`@markedjs/testutils`, `run-tests.js`). Yük altında bu görevlerin bir kararı ortanca 71 saniye sürdü, boş makinede 30 saniye. Onarım doğruydu, makine yavaştı.

**Ne anlama geliyor:** kapı, deponun testleri ne derse ona bakar. Testler makinenin hızına bağlıysa kapının kararı da ona bağlıdır. Bu koşuda yanılma tek yöndeydi: doğru bir onarım geri çevrildi, bozuk bir değişiklik geçmedi. Yine de geri çevrilen ajan, olmayan bir hatanın peşine düşer. Süre sınırlı testleri olan bir depoda makineyi aynı anda başka işlerle yormayın.

Kapıda bunun için bir şey değiştirilmedi. Kalan testi geçene kadar yinelemek, kapıyı gevşetmek olurdu.

İki klasörde de `decisions.jsonl` her kararın kapı raporunu, `summary.md` toplamları taşır.
