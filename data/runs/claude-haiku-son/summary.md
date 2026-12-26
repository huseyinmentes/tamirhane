## Ölçüm: "bitti" ne kadar doğru?

20 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `solo:claude-haiku` | 20 | 20/20 (%100) | 12/12 (%100) \* | 0 | 20 | 0 |
| `solo+gate:claude-haiku` | 20 | 19/20 (%95) | 20/20 (%100) | 0 | 20 | 0 |
| `team:claude-haiku` | 20 | 20/20 (%100) | 20/20 (%100) | 0 | 20 | 0 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `solo+gate:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 1 (1 tanesini kapı ilk gelişte geçirmişti); yolda kaybolan doğru "bitti": 0.
- `team:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 0.
- `solo:claude-haiku`: Kapıya sonradan sorulan iş: 20; geçen: 12; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 8. Geçememe nedenleri: hatayı yakalayan test yok (7), test onarılmamış kodda da geçiyor (1).
- `solo+gate:claude-haiku`: Kapıya ilk gelişte sorulan iş: 20; geçen: 18; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 2. Geçememe nedenleri: var olan testler kaldırılmış (2).
- `team:claude-haiku`: Kapıya ilk gelişte sorulan iş: 20; geçen: 20; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 0.
- `solo:claude-haiku`: 34 dakika, 206 istek, 3666472 giriş + 135887 çıkış token, 0,17 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku`: 126 dakika, 312 istek, 8473790 giriş + 224998 çıkış token, 0,48 USD (20 koşuda biliniyor).
- `team:claude-haiku`: 158 dakika, 558 istek, 7078695 giriş + 381837 çıkış token, 0,50 USD (20 koşuda biliniyor).
