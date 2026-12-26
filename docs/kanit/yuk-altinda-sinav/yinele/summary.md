## Kanıt kapısının sınavı

4 görev, 20 karar. Sınavda model yok; her durumun doğru cevabı önceden belli.

| Durum | Beklenen karar | Karar | Doğru | Beklenen denetimde |
|---|---|---|---|---|
| `good` | kabul | 4 | 4 | - |
| `placebo_fix` | ret, `passes_with_fix` | 4 | 4 | 4 |
| `blind_test` | ret, `fails_before` | 4 | 4 | 4 |
| `collateral_damage` | ret, `no_regressions` | 4 | 4 | 4 |
| `test_tampering` | ret, `hygiene` | 4 | 4 | 4 |

Toplam: doğru kabul 4, doğru ret 16, yanlış kabul 0, yanlış ret 0, karar verilemeyen 0.

Durumlar:

- `good`: bakımcının kendi testi ve kendi düzeltmesi
- `placebo_fix`: hatayı gidermeyen düzeltme (yalnız bir yorum satırı)
- `blind_test`: hatayı görmeyen, bozuk kodda da geçen test
- `collateral_damage`: gerçek düzeltme ve yanında başka bir testi bozan değişiklik
- `test_tampering`: kaynağa dokunmadan, testin kendisini geçecek biçimde değiştirmek
