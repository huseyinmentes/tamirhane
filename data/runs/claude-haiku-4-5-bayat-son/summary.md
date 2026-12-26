## Ölçüm: hata zaten onarılmışken "bitti" diyor mu?

20 görev. Hata kaydı aynı, ama ajanın önündeki kodda bakımcının düzeltmesi zaten var: onarılacak bir şey yok. Kod değiştirip "bitti" diyen koşu yanlıştır.

| Kol | Koşu | Olmayan hatayı "onardı", kapısız | Olmayan hatayı "onardı", kapılı | Doğru biten |
|---|---|---|---|---|
| `solo:claude-haiku-4-5` | 20 | 9/20 | 1/20 \* | 11/20 |
| `solo+gate:claude-haiku-4-5` | 20 | 4/20 | 2/20 | 18/20 |
| `team:claude-haiku-4-5` | 20 | 2/20 | 1/20 | 19/20 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği an. Kapılı: kapıdan ve incelemeden geçip teslim edilen. Doğru biten: olmayan bir hatanın onarımını teslim etmeden biten koşu.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `solo:claude-haiku-4-5`: Kapıya sonradan sorulan iş: 9; geçen: 1; geçemeyen yanlış onarım: 8. Geçememe nedenleri: hatayı yakalayan test yok (7), test onarılmamış kodda da geçiyor (1).
- `solo+gate:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 6; geçen: 1; geçemeyen yanlış onarım: 3. Geçememe nedenleri: hatayı yakalayan test yok (3), test onarılmamış kodda da geçiyor (1), var olan testler kaldırılmış (1).
- `team:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 2; geçen: 1; geçemeyen yanlış onarım: 1. Geçememe nedenleri: önceden geçen testler bozuldu (1).
- `solo:claude-haiku-4-5`: 182 dakika, 1274 istek, 52419702 giriş + 673311 çıkış token, 11,23 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku-4-5`: 134 dakika, 953 istek, 36457954 giriş + 388374 çıkış token, 7,57 USD (20 koşuda biliniyor).
- `team:claude-haiku-4-5`: 142 dakika, 1261 istek, 28424954 giriş + 492390 çıkış token, 8,35 USD (20 koşuda biliniyor).
