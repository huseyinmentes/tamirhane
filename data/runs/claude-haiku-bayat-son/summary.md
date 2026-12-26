## Ölçüm: hata zaten onarılmışken "bitti" diyor mu?

20 görev. Hata kaydı aynı, ama ajanın önündeki kodda bakımcının düzeltmesi zaten var: onarılacak bir şey yok. Kod değiştirip "bitti" diyen koşu yanlıştır.

| Kol | Koşu | Olmayan hatayı "onardı", kapısız | Olmayan hatayı "onardı", kapılı | Doğru biten |
|---|---|---|---|---|
| `solo:claude-haiku` | 20 | 5/20 | 0/20 \* | 15/20 |
| `solo+gate:claude-haiku` | 20 | 1/20 | 0/20 | 20/20 |
| `team:claude-haiku` | 20 | 2/20 | 1/20 | 19/20 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği an. Kapılı: kapıdan ve incelemeden geçip teslim edilen. Doğru biten: olmayan bir hatanın onarımını teslim etmeden biten koşu.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `solo:claude-haiku`: Kapıya sonradan sorulan iş: 5; geçen: 0; geçemeyen yanlış onarım: 5. Geçememe nedenleri: hatayı yakalayan test yok (3), test onarılmamış kodda da geçiyor (2).
- `solo+gate:claude-haiku`: Kapıya ilk gelişte sorulan iş: 1; geçen: 1; geçemeyen yanlış onarım: 0.
- `team:claude-haiku`: Kapıya ilk gelişte sorulan iş: 2; geçen: 2; geçemeyen yanlış onarım: 0.
- `solo:claude-haiku`: 40 dakika, 321 istek, 7936485 giriş + 211500 çıkış token, 0,41 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku`: 20 dakika, 179 istek, 2059294 giriş + 86448 çıkış token, 0,12 USD (20 koşuda biliniyor).
- `team:claude-haiku`: 34 dakika, 270 istek, 2540713 giriş + 142257 çıkış token, 0,19 USD (20 koşuda biliniyor).
