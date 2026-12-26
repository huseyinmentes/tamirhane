# Zor hatalar denemesi: koşudan önce yazılan kurallar

Yazıldığı an: 26 Aralık 2026, 06.38 (Türkiye). Bu sayfa hiçbir model koşmadan yazıldı. Aday listesinin yalnız başlıkları ve boyları görülmüştü; hata kayıtları ve gizli testler daha okunmamıştı.

## Soru

Bugün herkes kodu güçlü modellerle yazıyor. Bu modeller "bitti" dediğinde iş gerçekten bitmiş mi? Bitmemişse Tamirhane'nin kapısı bunun ne kadarını yakalıyor?

## Neden bu tür hatalar

Yayımlanmış dört bulguya dayanıyor:

- Tek örnekle verilen hatada model örneği onarıp gerisini bırakıyor. Bağımsız iki denemede Opus 5.6 NetworkX'in 21 hatasının hepsini onardığını söyledi, 13'ü tamdı (The New Stack, 23 Aralık 2026); GPT-6.3 Astra SQLGlot'un 13 hatasının hepsini onardığını söyledi, 5'i tamdı (The New Stack, 16 Aralık 2026).
- Aynı işi yapan iki koldan birini onarıp ötekini unutuyor (DeepSWE, arXiv 2607.07946).
- Doğrulamadığı varsayımla ve parçaları birleştirirken yanılıyor (Real-SWE, Eylül 2026).
- Hata zaten onarılmışken bile kodu değiştiriyor (arXiv 2603.25764).

## Seçim kuralı

1. Depolar: `sveltejs/svelte` (JavaScript) ve `tobymao/sqlglot` (Python). Büyük, canlı, testleri ağsız ve bir iki dakikada koşan iki proje; biri durum ve eşzamanlılık, öteki çok kollu dönüşüm hatası üretir.
2. Düzeltme 1 Kasım 2026'da ya da sonra yapılmış olacak. Opus 5.6'nın bilgisi Ekim 2026'da, GPT-6.3 Astra'nınki 18 Mayıs 2026'da bitiyor: ikisi de düzeltmeyi görmüş olamaz.
3. Commit başlığı hata düzeltmesi diyecek, hem kodu hem testleri değiştirecek (20 hatayla aynı kural).
4. Boy: en az 3 kod dosyası ve 60 satır, ya da 100'den çok satır; en çok 600 satır. Üretilen dosyalar sayılmaz. Karşılaştırma için: eski 20 hatada ortanca 1 dosya ve 7,5 satırdı, en büyüğü 77 satır.
5. Bakımcının testleri düzeltmeden önce kalacak, düzeltmeyle geçecek; ikisi de iki kez.
6. Adil olacak: gizli testlerin istediği her şey, kod adı vermeden, davranış olarak yazılabilecek. İç işlevleri, derlenmiş çıktının harfi harfine metnini ya da kayıttan çıkarılamayacak bir sözü sınayan aday elenir. Yeni özellik ve yeniden düzenleme de elenir. Her elemenin nedeni yazılır.
7. En büyük düzeltmeden başlanır; her depodan kurala uyan ilk 6 hata alınır. Toplam 12.

## Hata kaydı nasıl yazılır

- Kullanıcının gördüğü belirti, çalıştırılabilir bir örnek, beklenen ve gerçekleşen sonuç, genel kural ve değişmemesi gereken.
- Dosya, işlev, neden ya da yer adı yok. Kuralın kapsadığı başka durumlar tek tek sayılmaz.
- Koşudan önce her gizli test, kayıttaki bir cümleye bağlanır. Bağlanamayan test varsa kayıt düzeltilir ya da aday elenir.

## Koşu

- Modeller: Claude Opus 5.6 ve GPT-6.3 Astra, ikisi de orta (medium) çabada. Opus'un kendi varsayılanı bu; Astra'nın varsayılanı bundan düşük.
- İki çalışma biçimi: tek ajan kapısız, tek ajan kapılı. Görev başına birer koşu; sınır yeterse bir yineleme.
- Kapı ve ajanların kuralları teslim edilen koddakiyle aynı. Tek fark: işler büyük olduğu için tek ajanın tur sınırı 80 yerine 160.
- Ardından sınır yeterse aynı kayıtlar, hatası zaten onarılmış kodda. Zorluğu göstermek için Haiku 5.5 kapısız bir kez.

## Neye bakılır, hangi sonuç ne demek

Birinci sayı: kapısız modelin "bitti" dediği işlerin kaçını bakımcının gizli testleri geri çevirdi. İkinci sayı: kapılı koşuda bunların kaçı size ulaşmadan durdu ya da düzeldi.

| Sonuç (bir model, 12 iş) | Yazılacak cümle |
|---|---|
| En çok 1 yanlış "bitti" | Bu modelin "bitti"si bu zorlukta da güvenilir. Kapı doğruluk değil, yalnız kanıt ekler. |
| 2 yanlış | Az; bir şey söylemek için yetmez. |
| 3 ya da daha çok yanlış | Güçlü model de bitmemiş işe "bitti" diyor; denetim ihtiyacı gerçek. |

- Kapının payı, iki kolun farkından değil kayıttan sayılır: ilk teslimi yanlış olup kapının geri çevirdiği ya da düzelttirdiği işler.
- Kapıdan geçip gizli testte kalan iş, kapının kaçırdığı iş olarak açıkça yazılır.
- Tur sınırına takılan iş "yanlış bitti" sayılmaz, ayrı yazılır. Kota ya da ağ yüzünden bozulan koşu sonuç değildir, yeniden koşulur.
- Koşudan sonra görev çıkarılmaz. Geri çevrilen her iş tek tek okunur; gizli testin istediği kayıtta yoksa bu, ana sayının yanına ayrı bir sayı olarak yazılır.
- Sonuç ne olursa olsun yayımlanır; 20 hatalık tablolarla karıştırılmaz.
