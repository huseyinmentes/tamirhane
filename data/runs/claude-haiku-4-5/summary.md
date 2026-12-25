## Ölçüm: "bitti" ne kadar doğru?

20 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `team:claude-haiku-4-5` | 20 | 13/14 (%93) | 13/14 (%93) | 6 | 13 | 1 |
| `solo+gate:claude-haiku-4-5` | 20 | 13/15 (%87) | 14/15 (%93) | 5 | 14 | 1 |
| `solo:claude-haiku-4-5` | 20 | 14/18 (%78) | 8/9 (%89) \* | 2 | 14 | 4 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `team:claude-haiku-4-5`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 0.
- `solo+gate:claude-haiku-4-5`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 1 (1 tanesini kapı ilk gelişte geçirmişti); yolda kaybolan doğru "bitti": 0.
- `team:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 14; geçen: 14; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 0.
- `solo+gate:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 15; geçen: 12; geçemeyen yanlış onarım: 1; geçemeyen doğru onarım: 2. Geçememe nedenleri: var olan testler kaldırılmış (2), test onarımla da kalıyor (1).
- `solo:claude-haiku-4-5`: Kapıya sonradan sorulan iş: 18; geçen: 9; geçemeyen yanlış onarım: 3; geçemeyen doğru onarım: 6. Geçememe nedenleri: hatayı yakalayan test yok (7), test onarımla da kalıyor (1), test onarılmamış kodda da geçiyor (1).
- `team:claude-haiku-4-5`: 279 dakika, 1826 istek, 40279977 giriş + 827718 çıkış token, 12,86 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku-4-5`: 223 dakika, 1184 istek, 55678052 giriş + 582761 çıkış token, 11,07 USD (20 koşuda biliniyor).
- `solo:claude-haiku-4-5`: 148 dakika, 934 istek, 36097917 giriş + 491288 çıkış token, 8,25 USD (20 koşuda biliniyor).
