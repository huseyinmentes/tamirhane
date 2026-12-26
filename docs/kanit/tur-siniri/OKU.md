# Takılan 13 işin ağacında ne duruyordu?

25 Aralık 2026. Claude Haiku 4.5, karnedeki `claude-haiku-4-5` ölçümü: 60 koşunun 13'ü “Takıldı” diye bitti. On üçü de bir rolün tur sınırında durdu; kapının geri çevirdiği için takılan iş yok.

Sınır yüzünden biten bir iş ne kadar uzaktaydı? Modeli yeniden koşturmadan bakıldı: `oynat.py`, her işin kaydındaki dosya değişikliklerini temiz bir ağaçta yeniden yapar ve kalan hâle üç soru sorar.

- Kapı ne der?
- Bakımcının saklı testleri, değişikliğin kaynak bölümünü geçirir mi? (Onarım doğru mu?)
- Ajanın kendi testi, bakımcının onarımıyla geçer mi? (Test kayda uyuyor mu?)

| İş | Görev | Düzen | Sınıra dayanan | Onarımı | Kendi testi |
|---|---|---|---|---|---|
| `1166e75f59` | `marked-63c34b08` | ekip | test yazarı (40) | henüz yok | **doğru** |
| `e14ef253c2` | `loguru-cfa245dc` | ekip | test yazarı (40) | henüz yok | yanlış çıktı bekliyor |
| `fda2343799` | `loguru-a3cdbeb0` | ekip | test yazarı (40) | henüz yok | yanlış çıktı bekliyor |
| `d9537480bb` | `marked-a38c6c38` | ekip | kodlayıcı (60) | doğru değil \* | yanlış çıktı bekliyor |
| `7d56f42a2d` | `loguru-a3cdbeb0` | tek ajan | tek ajan (80) | **doğru** | yanlış çıktı bekliyor |
| `ab0f63906b` | `loguru-a3cdbeb0` | tek ajan, kapılı | tek ajan (80) | **doğru** | yanlış çıktı bekliyor |
| `e38ff4b783` | `marked-49a2c810` | tek ajan, kapılı | tek ajan (80) | doğru değil | **doğru** |
| `8a7dded9f6` | `marked-7d1bd558` | tek ajan, kapılı | tek ajan (80) | doğru değil | yanlış; var olan bir testin girdisini de değiştirmiş |
| `fb58fb8fd8` | `loguru-cfa245dc` | tek ajan, kapılı | tek ajan (80) | doğru değil | beklenen çıktı dosyası eksik |
| `807dba4efe` | `marked-a38c6c38` | tek ajan | tek ajan (80) | doğru değil | yok |
| `d0130a132a` | `marked-a38c6c38` | tek ajan, kapılı | tek ajan (80) | doğru değil | yok |
| `ea3ddedc17` | `marked-7d1bd558` | ekip | test yazarı (40) | oynatılamadı | oynatılamadı |
| `84dfa5e3fe` | `marked-7d695d0f` | ekip | test yazarı (40) | oynatılamadı | oynatılamadı |

\* 26 Aralık'ta düzeltildi: puanlayıcı o güne kadar bazı saklı testlere bakmıyordu ([atlanan testler](../atlanan-testler/OKU.md)).

Son iki kayıtta 4.000 karakterden uzun bir dosya yazımı kısaltılmış durur; kısaltılmış bir yazım yeniden yapılamaz.

## İki neden

**Ajan, bir dosyanın içeriğini programa yazdıramıyordu.** loguru'nun ve marked'ın bazı testleri beklenen çıktıyı ayrı bir dosyada tutar. O dosyayı elle yazan ajan onu yanlış yazdı: yukarıda “yanlış çıktı bekliyor” diye duran beş testin beşi de bakımcının doğru onarımıyla kalıyor. Programa yazdıran ajan ise dosyayı kaybetti, çünkü komutlar deponun bir kopyasında koşar ve kopya komutla birlikte atılır; `fb58fb8fd8`'in beklenen çıktı dosyası bu yüzden yok. 60 koşunun 8'inde 28 komut bir test dosyası yazıp kaybetti; bu 8 işin 4'ü takıldı.

**Hazır iş teslim edilmeden turlar bitebiliyordu.** `1166e75f59`'da test hazırdı, doğruydu ve kapının ilk denetiminden geçiyordu. Ajan son turunu onu teslim etmek yerine bir kez daha denemek için kullandı ve iş “işini teslim etmedi” diye kapandı. Kalan tur sayısı ona söyleniyordu.

## Bunun üzerine ne değişti?

- `run_command` artık saklanacak dosyaların adını alıyor (`keep`). Komut başarıyla biterse o dosyalar depoya yazılır; `write_file` ile aynı kurallardan geçerler. Rolün yazamadığı bir yol istenirse komut hiç koşmaz. Güvenlik denemesine bu yol için iki tuzak eklendi (`data/drill/`).
- Turları biten role aynı oturumda bir kez daha soruluyor: yalnız teslim araçları açıktır. Biten iş teslim edilir, bitmeyenin nedeni yazılır. Sayfadaki “Takıldı” bu yüzden artık yalnız sınırı değil, ajanın son sözünü de söyler.
- Tur sınırları değişmedi.

## Yeniden koşmak için

```bash
python docs/kanit/tur-siniri/oynat.py
```

Docker ve hazırlanmış depolar ister, model istemez; yaklaşık 10 dakika sürer. Yanıtların tamamı `sonuc.json` içindedir.

## Bu ne göstermez

Değişiklikler bu işler okunduktan sonra yapıldı ve bu ölçümün kodunda yoktur. İşe yarayıp yaramadıklarını ancak onlarla koşan yeni bir ölçüm söyler. Doğru onarımı olan iki iş de o hâliyle kapıdan geçmezdi: testleri yanlıştı.
