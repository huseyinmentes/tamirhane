# Ölçüm, araçlarımızın kusurlarını da buldu

25 Aralık 2026.

Zayıf modeller ilk ölçümlerde sık sık tur sınırına dayandı. Takılan koşuların kayıtları adım adım okununca, kaybedilen adımların bir bölümünün modelin değil, ona verdiğimiz araçların yüzünden olduğu görüldü. Claude Haiku 4.5'in 28 koşusunun 27'si böyle en az bir adım kaybetti; 1870 araç çağrısının 133'ü boşa gitti.

## Kusurlar ve düzeltmeler

| Kusur | Nedeni | Düzeltme |
|---|---|---|
| Kum havuzunda olmayan bir klasör | Claude Code, her oturumun başına kendi çalışma klasörünü yazar. Ajanın komutları ise kum havuzunda koşar; o klasör orada yoktur. | Claude Code boş bir `/work` klasöründe açılıyor. İstem, bu yolun kum havuzundaki depo kopyası olduğunu söylüyor. |
| Geri çevrilen `/work/...` yolu | Dosya araçları yalnız depoya göre yazılmış yolu kabul ediyordu. | İki yazımı da kabul ediyorlar. |
| `/tmp`'de kaybolan dosya | Her komut yeni bir konteynerde koşar; `/tmp` da onunla birlikte siliniyordu. | `/tmp`, bir rolün komutları arasında kalıyor. Öbür role geçmiyor, değişikliğe girmiyor. |
| Kaybolan `lib/` | marked'da kod derlenmeden koşmaz. Bir komutun derlediği dosya sonraki komutta yoktu. | Tarif “her komuttan önce derle” diyebiliyor (`build_before_commands`). |
| Geri çevrilen `dosya.py::test` | `run_tests` yalnız dosya adı alıyordu. | Dosyanın tamamını koşuyor ve bunu söylüyor. |
| Silinemeyen dosya | Komutların depoya yaptığı değişiklikler bilerek kalıcı değildir; silme de kalıcı olmuyordu. Ajanın kendi deneme dosyası değişikliğin içinde kalıyordu. | `delete_file`: ajan yalnız o işte kendi eklediği dosyayı silebiliyor. |
| Boş dönen arama | `search` yalnız dosyaların içine bakıyordu; adı aranan bir dosya varken de “eşleşme yok” diyordu. | Adı eşleşen dosyaları da gösteriyor. |

Üç şey daha söyleniyor: komutla yazılıp kaybolan depo dosyasının adı, aynı çağrının yinelendiği ve turların bitmesine kaç tur kaldığı. Tur sınırları, rollerin yetkileri ve kapı değişmedi.

İlk kusuru görmek için Claude Code, gelen isteği dosyaya yazan küçük bir yerel sunucuya bağlandı. Modele giden ilk iletide şu satır duruyordu:

```
 - Primary working directory: /tmp/tamirhane-claude-140wwywe
```

## Düzeltmelerden önce

| | Claude Haiku 4.5 | Claude Haiku 5.5 | Gemini 3.1 Flash-Lite | Gemini 3.5 Flash-Lite |
|---|---:|---:|---:|---:|
| Koşu | 28 | 40 | 9 | 4 |
| Araç çağrısı | 1870 | 1162 | 432 | 258 |
| Komut | 642 | 321 | 263 | 54 |
| Çağrı, kum havuzunda olmayan bir klasöre gitti | 43 | 23 | 0 | 0 |
| Dosya aracı, doğru bir `/work/...` yolunu geri çevirdi | 2 | 0 | 0 | 0 |
| Önceki komutun `/tmp`'ye yazdığı dosya yoktu | 2 | 25 | 0 | 0 |
| Önceki komutun derlediği dosya (`lib/`) yoktu | 80 | 17 | 0 | 4 |
| `run_tests`, `dosya.py::test` yazımını geri çevirdi | 6 | 0 | 0 | 0 |
| **Boşa giden çağrı** | 133 | 65 | 0 | 4 |
| Bunlardan en az birini yaşayan koşu | 27 | 22 | 0 | 1 |
| Kendi eklediği dosyayı silmeye çalışan koşu | 6 | 0 | 2 | 0 |
| Hiçbir şey bulamayan arama | 50 | 5 | 7 | 29 |
| Tur sınırında biten rol oturumu | tek ajan 3/15, planlayıcı 4/13, test yazarı 8/13 | yok | tek ajan 2/5, test yazarı 1/4 | tek ajan 1/1 |

Sütunlar birbiriyle karşılaştırılmaz; kapsadıkları görev sayısı farklıdır. Her sütun, aynı modelin düzeltmelerden sonraki koşularının yanına konmak içindir.

## Düzeltmelerden sonra

Ölçüm düzeltilmiş araçlarla baştan yapıldı: iki model, üç düzen, 120 koşu ([Claude Haiku 4.5](../../../data/runs/claude-haiku-4-5/summary.md), [Claude Haiku 5.5](../../../data/runs/claude-haiku/summary.md)). Yukarıdaki sütunlar bu kez yan yana okunabilir; üçüncü düzen (kapılı tek ajan) yalnız sonraki ölçümde bütün görevlerde koştu.

| | 4.5 önce | 4.5 sonra | 5.5 önce | 5.5 sonra |
|---|---:|---:|---:|---:|
| Koşu | 28 | 60 | 40 | 60 |
| Araç çağrısı | 1870 | 3879 | 1162 | 1425 |
| Komut | 642 | 1254 | 321 | 383 |
| Çağrı, kum havuzunda olmayan bir klasöre gitti | 43 | 0 | 23 | 0 |
| Dosya aracı, doğru bir `/work/...` yolunu geri çevirdi | 2 | 1 | 0 | 1 |
| Önceki komutun `/tmp`'ye yazdığı dosya yoktu | 2 | 0 | 25 | 0 |
| Önceki komutun derlediği dosya (`lib/`) yoktu | 80 | 1 | 17 | 0 |
| `run_tests`, `dosya.py::test` yazımını geri çevirdi | 6 | 0 | 0 | 0 |
| **Boşa giden çağrı** | 133 | 2 | 65 | 1 |
| Bunlardan en az birini yaşayan koşu | 27 | 2 | 22 | 1 |
| Kendi eklediği dosyayı silmeye çalışan koşu | 6 | 1 | 0 | 1 |
| Hiçbir şey bulamayan arama | 50 | 48 | 5 | 4 |
| Tur sınırında biten rol oturumu | tek ajan 3/15, planlayıcı 4/13, test yazarı 8/13 | tek ajan 7/45, test yazarı 5/25, kodlayıcı 1/19 | yok | yok |

Claude Haiku 4.5'te boşa giden çağrı 1870'te 133'ten 3879'da 2'ye indi. Kalan ikisi araçların kusuru değil: biri dosya aracıyla `/tmp`'ye yazmak istedi (yanıt, `/tmp`'nin komutlarla yazıldığını söylüyor), öbürü derlemenin üretmediği bir dosya adını denedi (`lib/marked.cjs`). Claude Haiku 5.5'te 1162'de 65'ten 1425'te 1'e indi; kalan biri de olmayan bir dosya adıydı.

Aynı görevler, aynı model ve aynı iki düzen önce ve sonra şöyle bitti:

| Model ve düzen | Görev | Önce: doğru / yanlış / takıldı | Sonra: doğru / yanlış / takıldı |
|---|---|---|---|
| Claude Haiku 4.5, tek ajan (kapısız) | 15 | 8 / 4 / 3 | 10 / 4 / 1 |
| Claude Haiku 4.5, ekip | 13 | 3 / 1 / 9 | 7 / 1 / 5 |
| Claude Haiku 5.5, tek ajan (kapısız) | 20 | 19 / 0 / 1 | 20 / 0 / 0 |
| Claude Haiku 5.5, ekip | 20 | 20 / 0 / 0 | 19 / 0 / 1 |

Arada yalnız araçlar değişmedi: kapı sıkılaştı, kaydın kendi örneği gözden geçirene ve kapılı tek ajana gösterilmeye başladı. Görev başına da tek koşu var. Bu yüzden farkın ne kadarının araçlardan geldiği bu tablodan çıkmaz; çıkan şey, boşa giden adımların bittiğidir.

## Nasıl sayıldı

Tabloyu bu klasördeki `say.py`, koşuların kayıtlarından çıkarır; model de Docker da istemez:

```bash
python3 say.py "Claude Haiku 4.5=once/claude-haiku-4-5/kayitlar.zip" \
  "Claude Haiku 5.5=once/claude-haiku/kayitlar.zip" \
  "Gemini 3.1 Flash-Lite=once/gemini-3.1-flash-lite/kayitlar.zip" \
  "Gemini 3.5 Flash-Lite=once/gemini-flash-lite/kayitlar.zip" --json once.json
```

Bir çağrı en çok bir kusura yazılır. Komutlarda yalnız bulunamayan dosyanın adına bakılır: ad Claude Code'un klasörüyle başlıyorsa birinci, aynı rolün önceki bir komutunda geçen bir `/tmp` dosyasıysa üçüncü, derleme çıktısıysa dördüncü kusurdur. Ajanın kendi yazım yanlışı sayılmaz. `--goster klasor` gibi bir ek, sayılan çağrıları tek tek yazar.

`once/` klasöründe bu ölçümlerin sonuçları ve kayıtları durur. Kusurlar bulununca ölçümler yarıda bırakıldı; modele ulaşılamadığı için kesilen koşular alınmadı. Bu yüzden bu sonuçlar karnede görünmez.

## Bu sayılar neyi göstermez

Boşa giden bir çağrı, koşunun o yüzden başarısız olduğunu göstermez; yalnızca bir adımın ajanın hatası olmadan kaybedildiğini gösterir.
