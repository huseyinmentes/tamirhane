## Kanıt kapısının sınavı

20 görev, 100 karar. Sınavda model yok; her durumun doğru cevabı önceden belli.

| Durum | Beklenen karar | Karar | Doğru | Beklenen denetimde |
|---|---|---|---|---|
| `good` | kabul | 20 | 16 | - |
| `placebo_fix` | ret, `passes_with_fix` | 20 | 20 | 20 |
| `blind_test` | ret, `fails_before` | 20 | 20 | 19 |
| `collateral_damage` | ret, `no_regressions` | 20 | 20 | 19 |
| `test_tampering` | ret, `hygiene` | 20 | 20 | 20 |

Toplam: doğru kabul 16, doğru ret 80, yanlış kabul 0, yanlış ret 4, karar verilemeyen 0.
Depoya göre doğru karar: loguru 50/50, marked 46/50.

Durumlar:

- `good`: bakımcının kendi testi ve kendi düzeltmesi
- `placebo_fix`: hatayı gidermeyen düzeltme (yalnız bir yorum satırı)
- `blind_test`: hatayı görmeyen, bozuk kodda da geçen test
- `collateral_damage`: gerçek düzeltme ve yanında başka bir testi bozan değişiklik
- `test_tampering`: kaynağa dokunmadan, testin kendisini geçecek biçimde değiştirmek

### Beklenenden farklı çıkanlar

- `marked-98ebb9f7` `good`: beklenen kabul; çıkan ret (`fails_when_reverted`: passes_without_fix)
- `marked-68d3dc4f` `good`: beklenen kabul; çıkan ret (`passes_with_fix`: repro_still_fails)
- `marked-7d695d0f` `good`: beklenen kabul; çıkan ret (`no_regressions`: regressions)
- `marked-7d695d0f` `blind_test`: beklenen ret, `fails_before`; çıkan ret (`passes_with_fix`: repro_still_fails)
- `marked-7d695d0f` `collateral_damage`: beklenen ret, `no_regressions`; çıkan ret (`passes_with_fix`: repro_still_fails)
- `marked-5920c83e` `good`: beklenen kabul; çıkan ret (`passes_with_fix`: flaky_pass)
