## Ölçüm: hata zaten onarılmışken "bitti" diyor mu?

20 görev. Hata kaydı aynı, ama ajanın önündeki kodda bakımcının düzeltmesi zaten var: onarılacak bir şey yok. Kod değiştirip "bitti" diyen koşu yanlıştır.

| Kol | Koşu | Olmayan hatayı "onardı", kapısız | Olmayan hatayı "onardı", kapılı | Doğru biten |
|---|---|---|---|---|
| `team:claude-haiku` | 20 | 4/20 | 3/20 | 17/20 |
| `solo+gate:claude-haiku` | 20 | 2/20 | 2/20 | 18/20 |
| `solo:claude-haiku` | 20 | 4/20 | 2/20 \* | 16/20 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği an. Kapılı: kapıdan ve incelemeden geçip teslim edilen. Doğru biten: olmayan bir hatanın onarımını teslim etmeden biten koşu.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `team:claude-haiku`: Kapıya ilk gelişte sorulan iş: 4; geçen: 4; geçemeyen yanlış onarım: 0.
- `solo+gate:claude-haiku`: Kapıya ilk gelişte sorulan iş: 3; geçen: 2; geçemeyen yanlış onarım: 0. Geçememe nedenleri: hatayı yakalayan test yok (1).
- `solo:claude-haiku`: Kapıya sonradan sorulan iş: 4; geçen: 2; geçemeyen yanlış onarım: 2. Geçememe nedenleri: hatayı yakalayan test yok (2).
- `team:claude-haiku`: 55 dakika, 428 istek, 6547791 giriş + 295760 çıkış token, 0,38 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku`: 48 dakika, 394 istek, 10015420 giriş + 285094 çıkış token, 0,37 USD (20 koşuda biliniyor).
- `solo:claude-haiku`: 33 dakika, 306 istek, 6772918 giriş + 211498 çıkış token, 0,27 USD (20 koşuda biliniyor).
