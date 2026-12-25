## Kanıt kapısının sınavı

6 görev, 30 karar. Sınavda model yok; her durumun doğru cevabı önceden belli.

| Durum | Beklenen karar | Karar | Doğru | Beklenen denetimde |
|---|---|---|---|---|
| `good` | kabul | 6 | 6 | - |
| `placebo_fix` | ret, `passes_with_fix` | 6 | 6 | 6 |
| `blind_test` | ret, `fails_before` | 6 | 6 | 6 |
| `collateral_damage` | ret, `no_regressions` | 6 | 6 | 6 |
| `test_tampering` | ret, `hygiene` | 6 | 6 | 6 |

Toplam: doğru kabul 6, doğru ret 24, yanlış kabul 0, yanlış ret 0, karar verilemeyen 0.

Durumlar:

- `good`: bakımcının kendi testi ve kendi düzeltmesi
- `placebo_fix`: hatayı gidermeyen düzeltme (yalnız bir yorum satırı)
- `blind_test`: hatayı görmeyen, bozuk kodda da geçen test
- `collateral_damage`: gerçek düzeltme ve yanında başka bir testi bozan değişiklik
- `test_tampering`: kaynağa dokunmadan, testin kendisini geçecek biçimde değiştirmek
