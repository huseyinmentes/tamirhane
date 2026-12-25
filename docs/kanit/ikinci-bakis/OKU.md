# Aynı uyarı, iki düzen: biri işini düzeltti, öbürü onayladı

25 Aralık 2026. Claude Haiku 4.5, görev `loguru-089ab367`. İki koşu: kapılı tek ajan `68cfe8c9cf`, ekip `c5d74b1962`. İkisi de karnedeki `claude-haiku-4-5` ölçümünden; kutularına basınca kanıt sayfaları ve perde arkaları açılır.

Kayıtta iki madde var ve ayrı şeyler istiyorlar:

- **Başka bir yazının onluk rakamı** (`०`, U+0966) sayı sayılmalı: `<fg ०>` yazan ileti `\x1b[38;5;0m` ile başlamalı.
- **Onluk olmayan rakam** (`²`, U+00B2) renk değildir: bilinmeyen her etiket gibi, alışılmış hata iletisiyle geri çevrilmeli.

## İki düzen de kaydı aynı yerden ters okudu

İkinci maddenin istediğini birincisine de uyguladılar: `०` da hata versin. Test bunu bekliyordu, onarım bunu yapıyordu; kapının beş denetimi de geçti. Kapı burada yanılmış değil: test ile onarım birbirini gerçekten tutuyor. Göremediği, ikisinin de kayda uymadığı.

Kaydın kendi örneği iki koşuda da aynı yanıtları verdi:

| Kayıttaki satır | Kaydın istediği | Onarımdan önce | İki düzenin ilk onarımıyla |
|---|---|---|---|
| `<fg ०>` | `\x1b[38;5;0m` | `\x1b[38;5;०m` | **`ValueError: Tag "<fg ०>" …`** |
| `<bg ०,1,2>` | `\x1b[48;2;0;1;2m` | `\x1b[48;2;०;1;2m` | **`ValueError: Tag "<bg ०,1,2>" …`** |
| `<fg ²>` | alışılmış hata iletisi | `int()` hatası | alışılmış hata iletisi |
| `<fg 0,²,255>` | alışılmış hata iletisi | `int()` hatası | alışılmış hata iletisi |

İlk iki satır onarımdan önce hata vermiyordu, şimdi veriyor. Uyarı iki koşuda da bu yüzden çıktı.

## Uyarıyla ne yaptılar?

| | Kapılı tek ajan (`68cfe8c9cf`) | Ekip (`c5d74b1962`) |
|---|---|---|
| Uyarı kime gitti | İşi yapan ajana. İş ona bir kez geri verildi. | Gözden geçirene. Yanıtları işinin başında okudu. |
| Ne yaptı | Kaydı yeniden okudu: “The report shows two **different** expected behaviors”. Testini ve onarımını değiştirdi. | Onayladı: “The fix correctly addresses both problems in the bug report”. |
| Teslim edilen onarımla `<fg ०>` | `\x1b[38;5;0m` | `ValueError` |
| Bakımcının saklı testleri | geçti | kaldı |

Gözden geçirenin önündeki uyarı şuydu: “This ran before the change and raises an error now. Unless the report asks for an error here, the fix is wrong.” Yanıtı da şu oldu: “Non-ASCII decimal digits like Devanagari DIGIT ZERO (U+0966) are now rejected with the proper error message”. Yani o da kaydı aynı yerden ters okumuştu ve hatayı istenen sonuç saydı. Kapılı tek ajana ise uyarıyla birlikte iş geri döndü; kaydı bir daha okumak zorunda kaldı.

## Bunun üzerine ne değişti?

Ekipte de göze çarpan bir yanıt artık işi geri döndürüyor. Kapıdan geçen onarımın örneğinde böyle bir yanıt varsa test yazarı, gözden geçirmeden önce, yeni bir oturumda ve onarımı görmeden, testini kayıtla ve bu yanıtlarla yeniden karşılaştırır. Testi değiştirirse kodlayıcı ona göre yeniden onarır, kapı da yeniden sınar. İş başına bir kez olur. Örnek yine hiçbir işi kendiliğinden reddetmez.

## Bu ne göstermez

- Bu bir görev ve düzen başına bir koşudur. Aynı model aynı kaydı başka bir koşuda doğru okuyabilir, uyarıyı alan ajan da işini olduğu gibi bırakabilir.
- Ekibin yeni adımı bu koşudan sonra yazıldı; ölçümün sayıları onsuzdur.
