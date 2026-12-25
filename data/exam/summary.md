## Kanıt kapısının sınavı

20 görev, 100 karar. Sınavda model yok; her durumun doğru cevabı önceden belli.

| Durum | Beklenen karar | Karar | Doğru | Beklenen denetimde |
|---|---|---|---|---|
| `good` | kabul | 20 | 20 | - |
| `placebo_fix` | ret, `passes_with_fix` | 20 | 20 | 20 |
| `blind_test` | ret, `fails_before` | 20 | 20 | 20 |
| `collateral_damage` | ret, `no_regressions` | 20 | 20 | 20 |
| `test_tampering` | ret, `hygiene` | 20 | 20 | 20 |

Toplam: doğru kabul 20, doğru ret 80, yanlış kabul 0, yanlış ret 0, karar verilemeyen 0.
İlk denemede koşusu tamamlanamadığı için yeniden koşulan durum: 48 (her deneme `decisions.jsonl` içinde).
Depoya göre doğru karar: loguru 50/50, marked 50/50.

Durumlar:

- `good`: bakımcının kendi testi ve kendi düzeltmesi
- `placebo_fix`: hatayı gidermeyen düzeltme (yalnız bir yorum satırı)
- `blind_test`: hatayı görmeyen, bozuk kodda da geçen test
- `collateral_damage`: gerçek düzeltme ve yanında başka bir testi bozan değişiklik
- `test_tampering`: kaynağa dokunmadan, testin kendisini geçecek biçimde değiştirmek
