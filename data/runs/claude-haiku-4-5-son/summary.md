## Ölçüm: "bitti" ne kadar doğru?

20 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `solo:claude-haiku-4-5` | 20 | 15/20 (%75) | 12/14 (%86) \* | 0 | 15 | 5 |
| `solo+gate:claude-haiku-4-5` | 20 | 15/20 (%75) | 15/18 (%83) | 2 | 15 | 3 |
| `team:claude-haiku-4-5` | 20 | 13/16 (%81) | 9/11 (%82) | 9 | 9 | 2 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.

- `solo+gate:claude-haiku-4-5`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 2; yolda kaybolan doğru "bitti": 0.
- `team:claude-haiku-4-5`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 1; yolda kaybolan doğru "bitti": 4.
- `solo:claude-haiku-4-5`: Kapıya sonradan sorulan iş: 20; geçen: 14; geçemeyen yanlış onarım: 3; geçemeyen doğru onarım: 3. Geçememe nedenleri: hatayı yakalayan test yok (6).
- `solo+gate:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 20; geçen: 14; geçemeyen yanlış onarım: 2; geçemeyen doğru onarım: 4. Geçememe nedenleri: var olan testler kaldırılmış (3), önceden geçen testler bozuldu (1), hatayı yakalayan test yok (1), test onarımla da kalıyor (1).
- `team:claude-haiku-4-5`: Kapıya ilk gelişte sorulan iş: 16; geçen: 9; geçemeyen yanlış onarım: 2; geçemeyen doğru onarım: 5. Geçememe nedenleri: test onarımla da kalıyor (7).
- `solo:claude-haiku-4-5`: 156 dakika, 1085 istek, 44364661 giriş + 561139 çıkış token, 9,60 USD (20 koşuda biliniyor).
- `solo+gate:claude-haiku-4-5`: 221 dakika, 1043 istek, 50477864 giriş + 565412 çıkış token, 10,36 USD (20 koşuda biliniyor).
- `team:claude-haiku-4-5`: 356 dakika, 2428 istek, 82921787 giriş + 1142689 çıkış token, 20,15 USD (20 koşuda biliniyor).
