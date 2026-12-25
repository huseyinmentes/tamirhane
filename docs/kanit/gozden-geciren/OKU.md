# Gözden geçiren haklıydı: kapının ve saklı testlerin görmediği bir bozulma

25 Aralık 2026. Karşılaştırmada model kullanılmadı.

Claude Haiku 5.5 ölçümünde ekibin teslim etmediği tek iş `marked-68d3dc4f` oldu (iş `33bfc6b77e`, `data/runs/claude-haiku/`). Gözden geçiren onarımı iki kez geri çevirdi, iş “Takıldı” diye bitti. Ölçümün kuralına göre bu “yolda kaybolan doğru bir iş”tir: iki onarım da kapının beş denetiminden ve bakımcının saklı testlerinden geçiyor.

Hata, iç içe vurguyla ilgili: `*a**b** c*` gibi satırlarda dıştaki `*` kapanmıyor.

## Ne dedi?

1. İlk onarım için: önceden doğru çalışan bir satırı bozuyor (`*b********a**__a**`).
2. İkinci onarım için: bozulma gitti, ama satırın ilerisinde `_` geçince kaydın anlattığı hata yerinde duruyor (`*a**b** c_d_ e*`).

İkisini de aynı yolla buldu: marked'ın çıktısını CommonMark'ın başvuru uygulamasıyla karşılaştırdı. O paket marked'ın geliştirme bağımlılıkları arasında kurulu duruyor; ondan söz eden bir istem yok.

## Haklı mıydı?

Onun seçtiği satırlar yerine rastgele 100.000 satır üretildi, hepsi kayıttaki örneklerin biçiminde. Her onarımın çıktısı başvuru uygulamasıyla karşılaştırıldı. Onarılmamış kod bunların 4669'unda başvurudan ayrılıyor; çoğu bu hatayla ilgisiz.

| Onarım | Saklı testler | Bakımcının düzelttiği 114 satırdan düzelen | Önceden doğruyken bozulan |
|---|---|---:|---:|
| Bakımcının kendi düzeltmesi | geçiyor | 114 | 0 |
| Ekip, ilk teslim (geri çevrildi) | geçiyor | 59 | 2 |
| Ekip, ikinci teslim (geri çevrildi) | geçiyor | 82 | 0 |

İki sözü de doğru. İlk onarım çalışan satırları bozuyor, ikincisi hatanın bir bölümünü bırakıyor. Bakımcının düzeltmesinde iki kusur da yok; yani gözden geçirenin istediği, bakımcının yaptığından fazlası değildi.

## Aynı görevin teslim edilen onarımları

Öbür koşularda bu görev için yedi onarım teslim edildi ve saklı testleri geçti. Altısı önceden doğru çalışan satırları bozuyor:

| Teslim eden | Model | Bakımcının 114'ünden düzelen | Bozulan |
|---|---|---:|---:|
| Tek ajan | Claude Haiku 5.5 | 114 | 1 |
| Tek ajan, kapılı | Claude Haiku 5.5 | 114 | 5 |
| Tek ajan | Claude Haiku 4.5 | 114 | 5 |
| Tek ajan, kapılı | Claude Haiku 4.5 | 60 | 34 |
| Ekip | Claude Haiku 4.5 | 114 | 5 |
| Tek ajan, kapılı (eski araçlarla) | Claude Haiku 5.5 | 114 | 1 |
| Ekip (eski araçlarla) | Claude Haiku 5.5 | 114 | 0 |

## Bu ne gösterir, ne göstermez

- Ölçümdeki “doğru”, “bakımcının saklı testlerini geçiyor” demektir. O testler de yazılmış örnekler kadarını görür.
- Kapı da öyle: “önceden geçen testler hâlâ geçiyor mu?” diye sorar, testi olmayan bir bozulmayı göremez. Gözden geçiren bunu sorabildi.
- Bu tek bir iş. Ekibin öbür 19 işinde onay verdi, onların böyle bir kusuru olup olmadığına bakılmadı. Zayıf modelde aynı rol, kaydın örneği itiraz ederken yanlış bir onarıma onay da verdi (`docs/kanit/ikinci-bakis/`).
- Bozulan satırlar seyrek: 100.000'de 1 ile 34 arası. Bunlar rastgele üretilmiş satırlardır, insanların yazdıkları değil.

## Dosyalar

- `karsilastir.mjs`: rastgele satırları üretir ve iki uygulamanın çıktısını karşılaştırır. Tohumu sabittir, her koşuda aynı satırlar çıkar.
- `oynat.py`: bütün onarımları sırayla dener, `sonuc.json` dosyasını yazar. Tarif hazırsa (`tamirhane prepare marked`) yarım dakika sürer:

  ```bash
  .venv/bin/python docs/kanit/gozden-geciren/oynat.py
  ```

Gözden geçirenin iki yanıtı da işin kaydında, perde arkasında okunur.
