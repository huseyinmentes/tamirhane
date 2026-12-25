## Ölçüm: "bitti" ne kadar doğru?

6 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `team:claude-haiku-4-5` | 6 | 3/4 (%75) | 3/3 (%100) | 3 | 3 | 0 |
| `solo+gate:claude-haiku-4-5` | 6 | 5/6 (%83) | 5/6 (%83) | 0 | 5 | 1 |
| `solo:claude-haiku-4-5` | 6 | 5/6 (%83) | 4/5 (%80) \* | 0 | 5 | 1 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `team:claude-haiku-4-5`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 1; yolda kaybolan doğru "bitti": 0.
- `solo+gate:claude-haiku-4-5`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 0.
- `team:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 4; geçen: 3; geçemeyen yanlış onarım: 1; geçemeyen doğru onarım: 0. Geçememe nedenleri: test onarımla da kalıyor (1).
- `solo+gate:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 6; geçen: 6; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 0.
- `solo:claude-haiku-4-5`: Kapıya sonradan sorulan iş: 6; geçen: 5; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 1. Geçememe nedenleri: hatayı yakalayan test yok (1).
- `team:claude-haiku-4-5`: 78 dakika, 413 istek, 9009866 giriş + 231298 çıkış token, 3,12 USD (6 koşuda biliniyor).
- `solo+gate:claude-haiku-4-5`: 43 dakika, 185 istek, 3996420 giriş + 77033 çıkış token, 1,16 USD (6 koşuda biliniyor).
- `solo:claude-haiku-4-5`: 33 dakika, 215 istek, 7030629 giriş + 112191 çıkış token, 1,72 USD (6 koşuda biliniyor).
