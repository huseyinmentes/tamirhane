## Ölçüm: "bitti" ne kadar doğru?

20 görev. Her "bitti" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.

| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış "bitti" |
|---|---|---|---|---|---|---|
| `team:claude-haiku` | 20 | 20/20 (%100) | 20/20 (%100) | 0 | 20 | 0 |
| `solo:claude-haiku` | 20 | 19/19 (%100) | — | 1 | 19 | 0 |

Kapısız: kodlayıcının (ya da tek ajanın) ilk "bitti" dediği andaki değişiklik. Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.

- `team:claude-haiku`: Kapının durdurduğu yanlış "bitti": 0; kapının kaybettirdiği doğru "bitti": 0.
- `team:claude-haiku`: 168 dakika, 705 istek, 11772234 giriş + 495132 çıkış token, 0.79 USD (20 koşuda biliniyor).
- `solo:claude-haiku`: 34 dakika, 247 istek, 4849614 giriş + 179160 çıkış token, 0.21 USD (20 koşuda biliniyor).
