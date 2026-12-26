# Filmde görünen her şey nereden geliyor

Film 105 saniye, 1920x1080, 30 kare/sn. Yapay zekâ (Claude) yazdı; [HyperFrames](https://github.com/heygen-com/hyperframes) ile kodlandı. Seslendirme yok, altyazılar görüntünün üstünde ve [tamirhane.srt](tamirhane.srt) dosyasında. Müzik ve efektler [kaynak/araclar/ses.py](kaynak/araclar/ses.py) ile üretildi, hazır kayıt kullanılmadı.

## Arayüz çekimleri (12,5 ile 82,5 saniye arası)

Ekranlar çizim değil, Tamirhane'nin kendi arayüzüdür. Gösterilen iş ölçümden gerçek bir koşudur: `27f19441dd` (görev `marked-7d695d0f`, Claude Haiku 4.5, tek ajan, kapılı; `data/runs/claude-haiku-4-5-son/`). İş film için yeniden koşulmadı: kayıttaki 237 olay, kendi zaman damgalarıyla sırayla sunucuya verildi, sayfa canlı bir işte olduğu gibi kendisi yenilendi.

Çekim için yapılanlar:

- Bekleme süreleri kısaltıldı: 9 dakika 41 saniyelik iş yaklaşık 50 saniyede geçiyor. Ekrandaki “Gerçek işin kaydı, hızlandırılmış” notu ve soldaki saatler bunu gösterir.
- Kanıt sayfasındaki “Ölçümün sonucu” bölümü gizlendi. O bölüm yalnız ölçüm koşularında vardır, kendi işinizde görmezsiniz. Bu işin saklı testlerdeki sonucu: doğru.
- “Yeni iş aç” formunda bütün modeller hazır gösterildi; çekim makinesinde anahtar yoktu.
- Fare imleci çizilmiştir. “Onayla” düğmesine işin bir kopyasında basıldı.
- Kırmızı ve yeşil çerçeveler (61. ve 63. saniyeler) sonradan eklendi; altlarındaki metin sayfanın kendisidir.

## Rakamlar

| Saniye | Söz | Kaynak |
|---|---|---|
| 0–7 | Adresin son parantezi bağlantıya girmiyor | Görevin hata kaydı ve kaydın kendi örneği: onarımdan önceki yanıt `…to:now)</a>)</p>` |
| 4 | “7 dakika 28 saniye sonra”, “Perfect! I've successfully fixed the GFM autolink bug.” | Aynı işin kaydı, 171. olay (448,5. saniye) |
| 27 | Yedi buçuk dakikalık çalışma | İlk olayla kapıya ilk geliş arası: 448,5 saniye |
| 34 | 2.160 testin hepsi geçmiş | Aynı kayıt, 162. olay: `2160 tests, 2160 passed, 0 failed` |
| 39 | Hatayı yakalayan bir test yok | Aynı kayıt, 177. olay: `hygiene`, `empty_test_patch` |
| 54 | Beş denetim geçti | Aynı kayıt, 232. olay |
| 75 | 100 durumun 100'ünde doğru karar | `data/exam/` |
| 79 | Kapısız 40 işte 14, kapılı 80 işte 4 | `data/runs/claude-haiku-4-5-bayat-son/` (9, 2, 1) ve `data/runs/claude-haiku-bayat-son/` (5, 0, 1) |
| 84 | Kapısız 8 işte hatayı yakalayan test yok, kapılıda hepsinde var | `data/runs/claude-haiku-son/`; README, “Bir bakışta ölçülenler” |
| 86 | İkinci modelin testi 7 yanlışın yedisine de itiraz etti; canlı işte denenmedi | `docs/kanit/guclu-modeller/OKU.md`, “Başka bir modelin testi ne yakalıyor?” |
| 99 | Kapı her yanlışı yakalamaz | `docs/kanit/guclu-modeller/OKU.md`: yedi gerçek yanlışın hiçbirini yakalamadı |

## Filmin söylemediği

Bu işte ajanın ilk onarımı da saklı testlerden geçiyormuş: kapı yanlış bir onarımı değil, kanıtı olmayan bir “bitti”yi geri çevirdi. Film bu yüzden “yanlıştı” demez, “hatayı yakalayan bir test yok” der.

## Yeniden üretmek

`kaynak/` filmin metin dosyalarını taşır: sahneler (`compositions/`), kurgu (`index.html`) ve müzik (`araclar/ses.py`). Tek başına derlenmez; arayüz çekimlerinin klipleri, yazı tipleri ve GSAP kitaplığı yer kaplamasın diye konmadı. Yazı tipleri arayüzünkilerle aynıdır (`tamirhane/web/`).
