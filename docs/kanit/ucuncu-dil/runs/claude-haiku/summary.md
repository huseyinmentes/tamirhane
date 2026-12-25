## Ölçüm: "bitti" ne kadar doğru?

6 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `team:claude-haiku` | 6 | 6/6 (%100) | 6/6 (%100) | 0 | 6 | 0 |
| `solo+gate:claude-haiku` | 6 | 6/6 (%100) | 6/6 (%100) | 0 | 6 | 0 |
| `solo:claude-haiku` | 6 | 6/6 (%100) | 3/3 (%100) \* | 0 | 6 | 0 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `team:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 0.
- `solo+gate:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 0.
- `team:claude-haiku`: Kapıya ilk gelişte sorulan iş: 6; geçen: 6; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 0.
- `solo+gate:claude-haiku`: Kapıya ilk gelişte sorulan iş: 6; geçen: 6; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 0.
- `solo:claude-haiku`: Kapıya sonradan sorulan iş: 6; geçen: 3; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 3. Geçememe nedenleri: hatayı yakalayan test yok (3).
- `team:claude-haiku`: 47 dakika, 148 istek, 1699122 giriş + 98582 çıkış token, 0,14 USD (6 koşuda biliniyor).
- `solo+gate:claude-haiku`: 24 dakika, 59 istek, 814792 giriş + 32633 çıkış token, 0,04 USD (6 koşuda biliniyor).
- `solo:claude-haiku`: 6 dakika, 35 istek, 396009 giriş + 23513 çıkış token, 0,03 USD (6 koşuda biliniyor).
