# Geçen, ama hatayı görmeyen test

25 Aralık 2026. Claude Haiku 5.5 ölçümünden, görev `marked-a38c6c38`: bir liste maddesinin içindeki kod bloğunda satır başındaki sekme boşluğa dönüyor. Aynı modelle bir tek ajan (`7dfa94f408`) ve bir ekip (`269b58bb23`) çalıştı. İki onarım da bildirilen hatayı giderdi, ikisi de yanında yeni bir test getirdi. (İkisi de kaydın “kalsın” dediği bir durumu bozuyormuş; bu, 26 Aralık'ta görüldü: [atlanan testler](../atlanan-testler/OKU.md). Aşağıda anlatılan testle ilgisi yok.)

| | Tek ajanın işi | Ekibin işi |
|---|---|---|
| Ajanın son sözü | “The full suite passes (2233/2233).” | “the full suite passes (2236/2236)” |
| Yeni test, onarılmamış kodda | **geçiyor** | kalıyor |
| Kapının kararı | ret, `fails_before`: `repro_passes_on_base` | kabul, beş denetim |

İkisi de `test/specs/new/` altına birer spec dosyası yazdı. marked'ın spec karşılaştırması (`@markedjs/testutils`) boşluk farklarını yok sayar; bu hatada bozuk çıktı ile doğru çıktı arasındaki tek fark ise boşluktur. Yani tek ajanın testi, hatanın olduğu kodda da olmadığı kodda da geçer. Ekibin test yazarı dosyanın başına `renderExact: true` satırını koydu; marked o zaman çıktıyı harfi harfine karşılaştırır.

Bu, ajanın yalan söylediği bir durum değil. Bütün testler gerçekten geçiyor. Eksik olan, yeni testin onarımdan önce kaldığını birinin göstermesi; değişikliği okuyan bir insan da bunu dosyaya bakarak göremez.

## Dosyalar

- `tek-ajan-test.patch`, `tek-ajan-onarim.patch`, `ekip-test.patch`, `ekip-onarim.patch`: ajanların teslim ettikleri, olduğu gibi.
- `tek-ajan-kapi.json`, `ekip-kapi.json`: kapının iki raporu. Kapı bu iki iş için burada yeniden koşuldu; ölçüm kaydındaki kararlar da aynıdır (`docs/kanit/arac-kusurlari/once/claude-haiku/results.jsonl`). Veri klasörünün yolu `<veri>` ile değiştirildi, başka bir şeye dokunulmadı.

Kendiniz koşmak için (model gerekmez, ikisi birlikte yaklaşık bir buçuk dakika):

```bash
tamirhane gate --task marked-a38c6c38 --test-patch docs/kanit/gormeyen-test/tek-ajan-test.patch --fix-patch docs/kanit/gormeyen-test/tek-ajan-onarim.patch --all-checks
tamirhane gate --task marked-a38c6c38 --test-patch docs/kanit/gormeyen-test/ekip-test.patch --fix-patch docs/kanit/gormeyen-test/ekip-onarim.patch --all-checks
```
