# Ölçülen işlerin süresi nereye gitti?

25 Aralık 2026 ölçümünün 240 koşusu, kayıtlarından sayıldı. `say.py` hiçbir şey koşmaz ve modele sormaz; iki olay arasındaki süreyi sonraki olayın anlattığı şeye yazar. İş sayfasındaki “Süre nereye gitti” tablosu aynı sayımı tek bir iş için yapar.

    python docs/kanit/sure/say.py

| Ölçüm | Düzen | İş | Toplam | Modelin yanıtı | Ajanların testleri ve komutları | Kapı | Kapının kısa koşuları yan yana olsaydı |
|---|---|---|---|---|---|---|---|
| `claude-haiku` | tek ajan | 20 | 42 dk | 16 dk (%38) | 26 dk (%61) | kapı yok | kapı yok |
| `claude-haiku` | tek ajan, kapılı | 20 | 129 dk | 21 dk (%17) | 46 dk (%36) | 61 dk (%47) | %14 kısa |
| `claude-haiku` | ekip | 20 | 142 dk | 45 dk (%32) | 46 dk (%32) | 50 dk (%36) | %11 kısa |
| `claude-haiku-4-5` | tek ajan | 20 | 148 dk | 80 dk (%54) | 67 dk (%46) | kapı yok | kapı yok |
| `claude-haiku-4-5` | tek ajan, kapılı | 20 | 223 dk | 96 dk (%43) | 77 dk (%34) | 49 dk (%22) | %5 kısa |
| `claude-haiku-4-5` | ekip | 20 | 279 dk | 145 dk (%52) | 97 dk (%35) | 36 dk (%13) | %3 kısa |
| `claude-haiku-4-5-bayat` | tek ajan | 20 | 147 dk | 86 dk (%58) | 61 dk (%42) | kapı yok | kapı yok |
| `claude-haiku-4-5-bayat` | tek ajan, kapılı | 20 | 290 dk | 139 dk (%48) | 123 dk (%42) | 27 dk (%9) | %2 kısa |
| `claude-haiku-4-5-bayat` | ekip | 20 | 231 dk | 152 dk (%66) | 61 dk (%27) | 17 dk (%8) | %1 kısa |
| `claude-haiku-bayat` | tek ajan | 20 | 33 dk | 18 dk (%53) | 16 dk (%47) | kapı yok | kapı yok |
| `claude-haiku-bayat` | tek ajan, kapılı | 20 | 48 dk | 23 dk (%49) | 22 dk (%45) | 3 dk (%6) | %1 kısa |
| `claude-haiku-bayat` | ekip | 20 | 55 dk | 27 dk (%49) | 19 dk (%34) | 9 dk (%16) | %7 kısa |

Ölçüm sekiz işi aynı anda koştu, tek başına koşan bir iş daha kısa sürebilir. Çalışma kopyası ile kaydın kendi örneği satırların hiçbirinde bir dakikayı bulmuyor, tabloya yazılmadılar.

## Ne anlatıyor?

- **Güçlü modelde süre modelin değil, testlerin.** Kapılı tek ajanda 129 dakikanın 21'i modelin yanıtını beklemekle geçti; gerisi deponun kendi testleri. `loguru`'nun bütün testleri iki dakikaya yakın sürüyor (ortanca 115 saniye) ve kapılı her işte en az iki kez koşuyor: önce ajan, sonra kapı. Testleri hızlı bir depoda iş de o ölçüde kısalır.
- **Zayıf modelde sürenin yarısı modelin.** Daha çok adımda çalışıyor ve daha çok test koşuyor.
- **Kapının kısa koşularını yan yana almak az kazandırırdı.** Kapı dört kısa koşuyu ve bir tam koşuyu art arda yapar. Kısa olanlar aynı anda yapılsa işler %1 ile %14 arasında kısalırdı. Karşılığında aynı anda dört sandbox açılır ve süreye duyarlı testler yük altında kararsızlaşabilir. Bu sürümde art arda kalıyorlar.
