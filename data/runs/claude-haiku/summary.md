## Ölçüm: "bitti" ne kadar doğru?

20 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `team:claude-haiku` | 20 | 20/20 (%100) | 19/19 (%100) | 1 | 19 | 0 |
| `solo+gate:claude-haiku` | 20 | 19/20 (%95) | 20/20 (%100) | 0 | 20 | 0 |
| `solo:claude-haiku` | 20 | 20/20 (%100) | 13/13 (%100) \* | 0 | 20 | 0 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `team:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 1.
- `solo+gate:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 1 (1 tanesini kapı ilk gelişte geçirmişti); yolda kaybolan doğru "bitti": 0.
- `team:claude-haiku`: Kapıya ilk gelişte sorulan iş: 20; geçen: 20; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 0.
- `solo+gate:claude-haiku`: Kapıya ilk gelişte sorulan iş: 20; geçen: 18; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 2. Geçememe nedenleri: var olan testler kaldırılmış (2).
- `solo:claude-haiku`: Kapıya sonradan sorulan iş: 20; geçen: 13; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 7. Geçememe nedenleri: hatayı yakalayan test yok (7).
- `team:claude-haiku`: 142 dakika, 572 istek, 8161915 giriş + 427606 çıkış token, 0,55 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku`: 129 dakika, 349 istek, 10363163 giriş + 256874 çıkış token, 0,60 USD (20 koşuda biliniyor).
- `solo:claude-haiku`: 42 dakika, 237 istek, 6228878 giriş + 201308 çıkış token, 0,36 USD (20 koşuda biliniyor).
