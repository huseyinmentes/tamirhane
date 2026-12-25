## Ölçüm: "bitti" ne kadar doğru?

20 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `team:claude-haiku` | 20 | 20/20 (%100) | 20/20 (%100) | 0 | 20 | 0 |
| `solo:claude-haiku` | 20 | 19/19 (%100) | 11/11 (%100) \* | 1 | 19 | 0 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.

- `team:claude-haiku`: Size gelmeden durdurulan ya da düzelen yanlış "bitti": 0; yolda kaybolan doğru "bitti": 0.
- `solo:claude-haiku`: Kapıya sonradan sorulan iş: 19; geçen: 11; geçemeyen yanlış onarım: 0; geçemeyen doğru onarım: 8. Geçememe nedenleri: hatayı yakalayan test yok (7), test onarılmamış kodda da geçiyor (1).
- `team:claude-haiku`: 168 dakika, 705 istek, 11772234 giriş + 495132 çıkış token, 0,79 USD (20 koşuda biliniyor).
- `solo:claude-haiku`: 34 dakika, 247 istek, 4849614 giriş + 179160 çıkış token, 0,21 USD (20 koşuda biliniyor).
