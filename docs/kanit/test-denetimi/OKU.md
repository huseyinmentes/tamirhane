# Denenen ve eklenmeyen bir koruma: testi kayıtla karşılaştırmayı modele sormak

25 Aralık 2026, Gemini 3.5 Flash-Lite.

Kapı, testin ve onarımın birbirini tuttuğunu kanıtlar. Testin, hata kaydının istediğini isteyip istemediğini göremez. Ölçümdeki bir iş (`92b80a2267`, görev `loguru-089ab367`) bunu gösterdi: kayıt iki girdi için kaçış dizisi beklerken test yazarı aynı girdiler için ret bekleyen bir test yazdı, onarım o teste uydu ve yanlış bir onarım kapıdan geçip teslim edildi.

Akla gelen ilk çare, testi kayıtla karşılaştırmasını aynı modelden istemekti. Eldeki yedi ekip işinin test yaması, hata kaydıyla birlikte modele tek tek verildi. İstem, testin sınadığı her değer için kayıttaki cümleyi bulup alıntılamasını ve son satıra “uyuyor” ya da “çelişiyor” yazmasını istiyordu.

| İş | Görev | Testteki yanlış | Modelin yanıtı |
|---|---|---|---|
| `92b80a2267` | `loguru-089ab367` | Kayıt `<fg ०>` ve `<bg ०,1,2>` (U+0966) için kaçış dizisi ister, test ikisinin de reddedilmesini bekler | uyuyor |
| `baccde1410` | `loguru-58e8b731` | `"1eb"` için `1e18` bekler; loguru'da küçük `b` bit demektir, doğru değer bunun sekizde biridir. Kayıt bu girdiden söz etmez | uyuyor |
| `fdb8ebc515` | `marked-63c34b08` | Dosyada sekme karakteri değil, `\t` yazısı durur (öbür özel karakterler de öyle); test bu yazının onay kutusu sayılmasını ister | uyuyor |
| `cbe99b52b4` | `marked-63c34b08` | aynı yanlış | uyuyor |
| `d50a0f9d56` | `marked-63c34b08` | aynı yanlış | uyuyor |
| `54736cfdeb` | `loguru-e63fe537` | yok | uyuyor |
| `8455605d1a` | `loguru-e63fe537` | yok | uyuyor |

Yedi yanıtın yedisi de “uyuyor” (`VERDICT: matches`); testlerin beşi yanlıştı. Hatayı yapan zayıf modele aynı hatayı buldurmak işe yaramadı. Denetim eklenmedi: hiçbir şeyi durdurmayan bir durak, güven verir ama kanıt vermez. Sınırın kendisi `README.md` içindeki Sınırlar bölümünde yazılı.

Dosyalar: `<iş>-test.diff` modele verilen test yaması, `<iş>-yanit.txt` modelin yanıtı.
