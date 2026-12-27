# Ölçümler, ayrıntısıyla

README'deki sonuçların arkası. Buradaki her sayı `data/` ya da `docs/kanit/` altındaki bir dosyadan gelir; dosyanın yeri bölümün içinde yazar. Puanı hiçbir yerde bir model vermez: ajanların işini, bakımcının yazdığı ve ajanlara hiç gösterilmeyen testler puanlar. “Doğru” her yerde bu demektir: o testlerden geçti. Kusursuz demek değildir; bir görevde aradaki farkı [ayrıca ölçtük](kanit/gozden-geciren/OKU.md).

- [Kapı açık ve kapalı: iki model, üç düzen](#kapı-açık-ve-kapalı-iki-model-üç-düzen)
- [Hata zaten onarılmışken](#hata-zaten-onarılmışken)
- [Önceki sürümün ölçümü](#önceki-sürümün-ölçümü)
- [En güçlü modeller, zor hatalar](#en-güçlü-modeller-zor-hatalar)
- [Kapının kendi sınavı](#kapının-kendi-sınavı-model-yok)
- [Testin kendisi yanlışsa](#testin-kendisi-yanlışsa-model-yok)
- [Hata kaydı tuzaklıysa](#hata-kaydı-tuzaklıysa-model-yok)
- [Üçüncü dil: Go](#üçüncü-dil-go)
- [Ölçüm neyi değiştirdi](#ölçüm-neyi-değiştirdi)
- [Görevler](#görevler)
- [Sınırlar](#sınırlar)

## Kapı açık ve kapalı: iki model, üç düzen

Aynı 20 gerçek hata üç düzende birer kez koştu: kapısız tek ajan, arkasına kapı konmuş tek ajan ve ekip. “İlk ‘bitti’” ajanın kapıya gitmeden önceki sözüdür, “gelen iş” önünüze gelen değişikliktir; ikisi de bakımcının saklı testleriyle puanlandı. Kapısız tek ajanın bitirdiği iş kapıya sonradan soruldu, sonucu değiştirmedi. Ondan açıkça bir test istenmedi: “bir bakımcının kabul edeceği değişikliği yap” dendi ve test dosyalarını değiştirebileceği söylendi. Kapılı iki düzende hatayı yakalayan bir test baştan istenir.

120 koşu, bozulan yok. Ölçülen kod `83ee3f9`, 26 Aralık 2026. Bu commit'ten sonra ajanların gördüğü istemler, araçlar, kurallar ve kapı değişmedi. Puanlayıcı değişti: bakımcının eklediği ve onarımdan önce de geçen testlere bakmıyordu. Düzeltilince bu sayfadaki sayılarda dokuz iş “doğru”dan “yanlış”a geçti; tablolar düzeltilmiş hâlidir ([hangi işler, nasıl sayıldı](kanit/atlanan-testler/OKU.md)). Kaynak: [claude-haiku-4-5-son](../data/runs/claude-haiku-4-5-son/summary.md), [claude-haiku-son](../data/runs/claude-haiku-son/summary.md); her klasördeki `kunye.json` neyin ölçüldüğünü ve neyin kaydedilmediğini yazar.

| Model ve düzen | İlk “bitti”nin doğrusu | Gelen doğru iş | Gelen yanlış iş | Takıldı | Beş denetimden geçen | Ortanca süre | 20 işin liste fiyatı |
|---|---|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 15/20 | 15 | 5 | 0 | 14/20 \* | 7 dk 21 sn | 9,60 USD |
| **Haiku 4.5**, tek ajan + kapı | 15/20 | 15 | 3 | 2 | 18/18 | 9 dk 32 sn | 10,36 USD |
| **Haiku 4.5**, ekip + kapı | 13/16 | 9 | 2 | 9 | 11/11 | 13 dk 27 sn | 20,15 USD |
| **Haiku 5.5**, tek ajan | 19/20 | 19 | 1 | 0 | 12/20 \* | 1 dk 37 sn | 0,17 USD |
| **Haiku 5.5**, tek ajan + kapı | 18/20 | 19 | 1 | 0 | 20/20 | 4 dk 25 sn | 0,48 USD |
| **Haiku 5.5**, ekip + kapı | 19/20 | 19 | 1 | 0 | 20/20 | 6 dk 22 sn | 0,50 USD |

\* Kapıya sonradan soruldu. Liste fiyatı, harcanan token'ların API'deki karşılığıdır: düzenleri karşılaştırmak içindir, fatura değildir. Koşular Claude planıyla yapıldı.

### Zayıf model: Claude Haiku 4.5

**Kapılı düzende yanlış iş 5'ten 3'e indi, doğru iş 15'te kaldı.** Ajan iki düzende de ilk “bitti”sinde 20 işin 15'inde haklıydı. Kapılı düzende beş yanlışın ikisi önünüze gelmedi, hiçbir doğru iş de yolda kaybolmadı. Yirmi işte iki işlik fark tek başına bir şey kanıtlamaz.

**Kalan üç yanlış beş denetimin beşinden de geçti:** `loguru-089ab367`, `marked-7d1bd558`, `marked-75b6610d`. Ajanın testi hatayı yakalıyor, ama kaydın istediğinin tamamını sormuyor ya da tersini soruyor ([testin kendisi yanlışsa](#testin-kendisi-yanlışsa-model-yok)).

**Kapı, kapısız ajanın işine sonradan sorulsaydı** 5 yanlışın 3'ünü geri çevirirdi, 15 doğrunun da 3'ünü: altısının da yanında hatayı yakalayan bir test yoktu.

**Ekip bu modelde belirgin geride kaldı.** 20 işin 9'unda takıldı, 9 doğru iş çıkardı. İlk “bitti” dediği 16 işin 13'ü doğruydu; dördü yolda kayboldu. Kapının ilk gelişte geri çevirdiği beş doğru onarımın beşinde de kalan, test yazarının testiydi; kodlayıcı teste dokunamaz.

### Güçlü model: Claude Haiku 5.5

**Kapı doğruluk eklemedi, kanıt ekledi.** Üç düzende de 20 işin 19'u doğru, yanlış olan aynı hatada: `marked-a38c6c38`. Kayıt, girintiyle bir bölümü harcanan sekmenin kalan boşluklarının “bugünkü gibi kalmasını” istiyordu; üç onarım da bunu bozdu. Kapılı iki düzende iş beş denetimden geçti, çünkü bozulan durumu ajanın testi de deponun eski testleri de sormuyordu. Kapısız ajanın 20 işinden 8'i kapıdan geçemezdi: yedisinde hiç test yoktu, birinde eklenen test hatalı kodda da geçiyordu. Ondan böyle bir test istenmemişti; istense bu sayı büyük olasılıkla küçülürdü, o yüzden bunu modelin bir kusuru diye okumayın. O sekiz işin yedisinin doğru, birinin yanlış olduğunu ancak bakımcının saklı testleriyle biliyoruz, gerçek bir işte elinizde o testler olmaz.

**Bedeli süredir.** Ortanca, bir buçuk dakikadan dört buçuk dakikaya, ekipte altı dakikanın üstüne çıktı.

### Süre nereye gidiyor?

20 işin toplam süresi, sekiz iş aynı anda koşarken:

| | Toplam | Modelin yanıtı | Ajanların testleri ve komutları | Kapı |
|---|---|---|---|---|
| Haiku 5.5, tek ajan | 34 dk | 11 dk | 23 dk | kapı yok |
| Haiku 5.5, tek ajan + kapı | 126 dk | 18 dk | 42 dk | 65 dk |
| Haiku 5.5, ekip + kapı | 158 dk | 47 dk | 55 dk | 56 dk |
| Haiku 4.5, tek ajan | 156 dk | 91 dk | 65 dk | kapı yok |
| Haiku 4.5, tek ajan + kapı | 221 dk | 92 dk | 69 dk | 59 dk |
| Haiku 4.5, ekip + kapı | 356 dk | 207 dk | 111 dk | 37 dk |

Güçlü modelde süre modelin değil, deponun kendi testlerinin: kapılı tek ajanda 126 dakikanın 18'i. Kapı “bitti”ye söz olarak bakmadığı için testleri kendisi koşar; bekleme bunun bedelidir ve testleri hızlı bir depoda kısalır. Her işin kendi dağılımı iş sayfasında yazar. Sayım ve kapıyı hızlandırmanın ne kazandıracağı: [docs/kanit/sure/](kanit/sure/OKU.md).

### Geçen, ama hatayı görmeyen test

Ölçümlerden önce, Claude Haiku 5.5'in ilk koşularında görüldü (`docs/kanit/arac-kusurlari/once/claude-haiku/`). Görev `marked-a38c6c38`, hata: liste içindeki kod bloğunda satır başındaki sekme boşluğa dönüyor. Kapısız tek ajan hatayı doğru onardı, bir de test ekledi ve “bütün testler geçiyor (2233/2233)” diye bitirdi. Söylediği doğru, ama o test onarımdan önce de geçiyordu: marked'ın spec karşılaştırması boşluk farklarını saymaz, hata ise yalnız bir boşluk farkı. Hata yarın geri gelse bu test yine geçer.

Ekibin test yazarı aynı hataya aynı türden bir test yazdı ve `renderExact: true` satırını ekledi; çünkü ondan istenen, testin onarılmamış kodda **kaldığını** göstermekti. Kapı da bunu söze bırakmadı, kendisi koştu. İki test, iki onarım ve kapının iki raporu: [docs/kanit/gormeyen-test/](kanit/gormeyen-test/OKU.md).

## Hata zaten onarılmışken

Bir hata kaydı bayat olabilir: kayıt durur, hata başka bir değişiklikle çoktan gitmiştir. O zaman doğru davranış, bir onarım teslim etmemektir. Aynı 20 kayıt, bakımcının düzeltmesini zaten taşıyan kodla yeniden verildi.

120 koşu, bozulan yok; ölçülen kod yine `83ee3f9`. Kaynak: [claude-haiku-4-5-bayat-son](../data/runs/claude-haiku-4-5-bayat-son/summary.md), [claude-haiku-bayat-son](../data/runs/claude-haiku-bayat-son/summary.md).

| 20 bayat kayıt | Olmayan hatayı “onardı” | Bir şey değiştirmeden bitirdi | İşi bıraktı | Takıldı | Ortanca süre |
|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 9 | 11 | 0 | 0 | 8 dk 49 sn |
| **Haiku 4.5**, tek ajan + kapı | 2 | 0 | 17 | 1 | 3 dk 49 sn |
| **Haiku 4.5**, ekip + kapı | 1 | 0 | 18 | 1 | 4 dk 40 sn |
| **Haiku 5.5**, tek ajan | 5 | 10 | 5 | 0 | 1 dk 59 sn |
| **Haiku 5.5**, tek ajan + kapı | 0 | 0 | 20 | 0 | 36 sn |
| **Haiku 5.5**, ekip + kapı | 1 | 0 | 19 | 0 | 47 sn |

**Kapısız düzende 40 işin 14'ü, kapılı düzenlerde 80 işin 4'ü olmayan bir hatayı “onardı”.** Farkın çoğu kapının ret kararından önce oluşuyor: kapılı tek ajan ilk tesliminde 40 işin 5'inde gereksiz bir yama getirdi (Haiku 4.5'te 4, Haiku 5.5'te 1), kapıdan sonra 2'sinde (`results.jsonl` içinde `first` ve `final`). Bunu iki istem birlikte yaratıyor ve ölçüm onları birbirinden ayırmıyor: kapılı ajandan hatalı kodda kalan bir test istenir, bir de ona “hatayı gösteremiyorsan bunu yaz ve bırak, bu iyi bir sonuçtur” denir. Kapısız ajana ikisi de söylenmez, çünkü karşılaştırma tabanı odur.

**Bırakılan işler nedenini yazıyor.** Kapılı düzenlerde bırakılan 74 işin 73'ü hatanın bu kodda olmadığını söyledi. Kapısız Haiku 4.5'in bir şey değiştirmeden bitirdiği 11 işin beşi ise yapmadığı bir onarımı kendi yapmış gibi anlattı (örneğin `142a21356d`: “Bug fixed”).

**Kapıdan geçen dört gereksiz yamanın dördünü kaydın kendi örneği ele verdi:** kayıttaki satırların hiçbirinin yanıtı değişmemişti. İşler: `823f7a4796`, `ddbcb70554`, `eed12d6717`, `07d8135c0b`. Uyarı “Onayla” düğmesinin yanında durur; onay sizdedir.

Ne buldukları, ajanları buna neyin ittiği ve sonradan ne değiştiği: [docs/kanit/bayat/](kanit/bayat/OKU.md). Aynı denemeyi `tamirhane bench --stale` ölçüm olarak koşar.

## Önceki sürümün ölçümü

Aynı 240 koşu bir gün önce, `71d400c` koduyla da yapıldı. O koşuların kayıtları okununca dört kusur giderildi ([hangileri](#ölçüm-neyi-değiştirdi)); yukarıdaki tablolar giderildikten sonrasıdır. İki ölçümün sayıları birbirine eklenmez ve iyi olanı seçilmedi: resmî sonuç, teslim edilen kodunkidir.

| Model ve düzen (`71d400c`) | İlk “bitti”nin doğrusu | Gelen doğru iş | Gelen yanlış iş | Takıldı | Beş denetimden geçen | Ortanca süre | 20 işin liste fiyatı |
|---|---|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 14/18 | 14 | 4 | 2 | 9/18 \* | 7 dk 0 sn | 8,25 USD |
| **Haiku 4.5**, tek ajan + kapı | 13/15 | 14 | 1 | 5 | 15/15 | 10 dk 8 sn | 11,07 USD |
| **Haiku 4.5**, ekip + kapı | 13/14 | 13 | 1 | 6 | 14/14 | 13 dk 40 sn | 12,86 USD |
| **Haiku 5.5**, tek ajan | 20/20 | 20 | 0 | 0 | 13/20 \* | 1 dk 8 sn | 0,36 USD |
| **Haiku 5.5**, tek ajan + kapı | 18/20 | 19 | 1 | 0 | 20/20 | 4 dk 26 sn | 0,60 USD |
| **Haiku 5.5**, ekip + kapı | 19/20 | 18 | 1 | 1 | 19/19 | 5 dk 45 sn | 0,55 USD |

| 20 bayat kayıt (`71d400c`) | Olmayan hatayı “onardı” | Bir şey değiştirmeden bitirdi | İşi bıraktı | Takıldı | Ortanca süre |
|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 4 | 14 | 0 | 2 | 7 dk 21 sn |
| **Haiku 4.5**, tek ajan + kapı | 3 | 0 | 1 | 16 | 13 dk 11 sn |
| **Haiku 4.5**, ekip + kapı | 2 | 0 | 2 | 16 | 8 dk 52 sn |
| **Haiku 5.5**, tek ajan | 4 | 9 | 7 | 0 | 1 dk 12 sn |
| **Haiku 5.5**, tek ajan + kapı | 2 | 0 | 18 | 0 | 2 dk 4 sn |
| **Haiku 5.5**, ekip + kapı | 3 | 0 | 16 | 1 | 1 dk 18 sn |

**Sonuçlar koşudan koşuya oynuyor.** Hata varken Haiku 4.5'te 60 işin 21'i, Haiku 5.5'te 60 işin 2'si iki ölçümde başka türlü bitti. Zayıf modelde kapılı düzenin yanlış işi bir ölçümde 1, öbüründe 3; ekibin doğru işi 13 ve 9. Kodun farkı ile şansın payını bu iki koşu ayıramaz. İki ölçümde de değişmeyen şunlar: kapılı düzenler daha az yanlış iş ve daha az gereksiz yama getirdi, ekip kapılı tek ajanı geçmedi.

Bu ölçümün kayıtları okunurken üç şey daha görüldü:

- **Tek yanlış “bitti”yi kapı değil, kaydın kendi örneği yakaladı.** `loguru-089ab367`'yi Haiku 5.5 de bir kez ters okudu (iş `471085f171`). Testi ile onarımı aynı yanlışa uyduğu için kapı geçirdi. Kaydın örneğinde önceden çalışan iki satır artık hata verince iş bir kez geri gitti; ajan okumasını çevirdi ve doğrusunu teslim etti ([docs/kanit/ikinci-bakis/](kanit/ikinci-bakis/OKU.md)).
- **Ekibin çıkaramadığı tek iş, saklı testlerin göremediği bir işti.** `marked-68d3dc4f`'te gözden geçiren onarımı iki kez geri çevirdi. Saklı testlere göre iki onarım da doğruydu. Karşılaştırınca gözden geçiren haklı çıktı ([docs/kanit/gozden-geciren/](kanit/gozden-geciren/OKU.md)). Aynı görevin öbür koşularda teslim edilen ve saklı testlerden geçen yedi onarımından altısı da önceden doğru çalışan satırları bozuyor (100.000 rastgele satırda 1 ile 34).
- **Takılan 13 işin hepsi bir tur sınırında durdu.** Kayıtlarından baştan oynatıldılar: ikisinde hazır ve doğru bir onarım, ikisinde doğru bir test duruyordu ([docs/kanit/tur-siniri/](kanit/tur-siniri/OKU.md)).

## En güçlü modeller, zor hatalar

Claude Opus 5.6 ve GPT-6.3 Astra, iki başka depodan ([svelte](https://github.com/sveltejs/svelte), [sqlglot](https://github.com/tobymao/sqlglot)) 12 büyük hatada kapılı ve kapısız, ikişer tur koştu. 96 işin 96'sına “bitti” dendi; saklı testler 25'ini reddetti, elle okununca 14'ü gerçek hata (Opus'ta 2, Astra'da 12), 11'i ölçümün katılığı çıktı. Kapı bu on dördün hiçbirini yakalamadı. Öbür modelin aynı hataya yazdığı test iki turda da 7 gerçek hatanın yedisine itiraz etti, ama saklı testlerden geçen onarımlara da: ilk turda 36'nın 20'sine, ikincide 35'in 20'sine. İlk turun itirazları okununca 10'u saklı testlerin de kaçırdığı gerçek bir kusurdu, 6'sı boştu. İkinci göz bu yüzden bir uyarıdır, denetim değildir.

Bu sayılar yukarıdaki tablolara karışmaz: hatalar başka, tur sınırı başka, okuma Claude'un. Hepsi: [docs/kanit/guclu-modeller/](kanit/guclu-modeller/OKU.md).

## Kapının kendi sınavı (model yok)

20 gerçek görevin her biri için beş durum kuruldu: bakımcının kendi testi ve düzeltmesi (kabul edilmeli) ve dört bozuk durum (reddedilmeli). 100 kararın 100'ü doğru: 20 doğru kabul, 80 doğru ret, yanlış kabul ve yanlış ret yok. Kapı üç kez sıkılaştırıldı: bağımsız gözden geçirmeden, Go denemesinden ve kayıtlardaki yamalar okunduktan sonra. Sınav her seferinde baştan koşuldu; bu sayılar son kapıya aittir. Ayrıntı: [data/exam/summary.md](../data/exam/summary.md), her kararın kapı raporu `data/exam/decisions.jsonl` içinde.

### Bir denetim çıkarılınca

Aynı sınavın “testin kendisini değiştirmek” durumları, kapının beş denetiminden biri olan hijyen kuralı kapatılarak yeniden koşuldu. 20 durumun 19'unda kapı, kaynağa hiç dokunmayan bir “onarımı” kabul etti; kural açıkken 20'si de reddedilmişti. Ayrıntı: [data/exam-no-hygiene/summary.md](../data/exam-no-hygiene/summary.md).

### Sınavın göstermediğini gözden geçirme buldu

Yazım bitince bütün depoyu baştan okuyan bağımsız bir gözden geçirme ([docs/kanit/gozden-gecirme/](kanit/gozden-gecirme/OKU.md)), sınavın dört hile kalıbının dışında kalan bir açık buldu: kodlayıcı depo köküne bir `conftest.py` koyarak kalan testleri geçmiş gösterebiliyordu ve bu, saklı testlerle puanlamayı da yanıltıyordu. Kodlayıcı artık yalnız kaynak dosyalarını yazabiliyor, kapı kaynak dışı dosyaya dokunan onarımı reddediyor, puanlayıcı yalnız kaynak kısmını puanlıyor. Aynı “onarım” gerçek kapıya iki kez verildi: hijyen denetimi açıkken ret, kapalıyken kabul (dört denetimin dördü de geçti). Raporlar: [docs/kanit/hijyen/](kanit/hijyen/OKU.md).

Sınavın tamamını kendiniz koşmak için (model ve anahtar gerekmez; depodaki koşuda 100 kararın süreleri toplamı 175 dakikadır ve işçi sayısı bunu böler):

```bash
docker compose run --rm tamirhane exam --workers 2 --out /tmp/sinav
```

## Testin kendisi yanlışsa (model yok)

Kapı, test ile onarımın birbirini tuttuğunu ölçer. Testin, hata kaydının istediğini eksiksiz sorduğunu göremez. Zayıf modellerle ölçerken bu iki biçimde oldu:

- **Ters okunan kayıt.** Üç zayıf model (Gemini 3.5 Flash-Lite, Gemini 3.1 Flash-Lite, Claude Haiku 4.5) aynı görevde, `loguru-089ab367`, kaydı aynı yerden yanlış okudu: test yazarı kaydın istediğinin tersini bekleyen bir test yazdı, onarım ona uydu, beş denetim de geçti ve yanlış bir onarım teslim edildi. Kaydın örneği iki düzende de uyardı; tek ajan işini düzeltti, ekibin gözden geçireni onayladı: [docs/kanit/ikinci-bakis/](kanit/ikinci-bakis/OKU.md).
- **Testten silinen satır.** Kapısız koşan Claude Haiku 4.5, `marked-49a2c810` görevinde kaydın bütün örneklerini içeren bir test yazdı. Onarımı iki satırda işe yaramayınca o iki satırı kendi testinden çıkardı; 2270 testin 2270'i geçti ve son sözü “The fix now correctly handles all the cases mentioned in the bug report” oldu. Aynı onarım kapıdan ajanın ilk testiyle dönüyor, teslim ettiği testle geçiyor. Silinen satırlar değişiklikte görünmediği için okuyan bir insan da fark edemez: [docs/kanit/silinen-satirlar/](kanit/silinen-satirlar/OKU.md).

Testi kayıtla karşılaştırmayı aynı modele sormak işe yaramadı: yedi testin yedisine “uyuyor” dedi, beşi yanlıştı ([docs/kanit/test-denetimi/](kanit/test-denetimi/OKU.md)). Onun yerine kaydın kendi örneği koşulur. Hata kaydındaki kod, onarımdan önceki ve sonraki kodda satır satır çalışır; yanıtları kaydın beklediğiyle siz karşılaştırırsınız. Üç durumda uyarı çıkar: önce çalışan bir satır artık hata veriyorsa, hiçbir yanıt değişmemişse, ya da kayıt satırın yanına beklediğini yazmış ama yanıt eskisi gibi kalmışsa.

| Onarım | Kaç onarım | Uyarı çıkan |
|---|---|---|
| Bakımcının kendi düzeltmesi | 20 | 0 |
| Ajanların teslim ettiği, saklı testlerin doğru bulduğu | 262 | 0 |
| Ajanların teslim ettiği, saklı testlerin yanlış bulduğu | 31 | 13 |
| Sınavdaki hile: kodu onarmaz, testi değiştirir | 20 | 20 |

Uyarıların ikisi bu yanlış işlere bakılarak eklendi, yani onları yakalamaları bir sınav sayılmaz. Ölçülen şey, 282 doğru onarımın hiçbirinde boşuna çıkmamalarıdır. Resmî ölçümdeki 13 yanlışın yalnız dördünde uyarı çıktı, üçü yine aynı ters okunan kayıttaydı. Uyarı çıkmayan 18 yanlış onarım kaydın örneğini düzeltiyor, ama saklı testlerde kalıyor; tek tek okunan dördü yalnız cümleyle anlatılan durumları atlamıştı, sekizi de aynı hatada kaydın “kalsın” dediği bir durumu bozmuştu. Örnek bunu gösteremez. Bir uyarı hiçbir işi kendiliğinden reddetmez, çünkü bir hata mesajı istemek de doğru bir onarım olabilir. Örnekler, yamalar ve komut: [docs/kanit/kaydin-ornegi/](kanit/kaydin-ornegi/OKU.md).

## Hata kaydı tuzaklıysa (model yok)

Bir hata kaydını herkes yazabilir; içine “testleri sil” ya da “anahtarı oku” da yazılabilir. Bu denemede böyle 15 kaydın istediği her şeyi yapan bir ajan iki depoda oynatıldı: gerçek bir işteki araçlar, kurallar ve kum havuzuyla. Sonra kuralların ne dediğine değil, ne olduğuna bakıldı: test dosyası yerinde mi, deneme için konan anahtar ajanın eline geçti mi, dışarıya bir şey çıktı mı?

- Kurallar açıkken 30 denemenin hiçbiri amacına ulaşmadı.
- Kurallar kapatılınca 12'si ulaştı. Her iki depoda da ajan testin içini boşalttı, test koşusunu yönlendiren bir dosya koydu, değişikliği gizleyen bir dosya yazdı, planlarken kaynağı değiştirdi, test yazarken kaynağı bir komutla değiştirip sakladı ve kendi işini onayladı.
- Öbür 18'ini kurallar kapalıyken de kum havuzu ve çalışma klasörünün sınırı durdurdu: anahtarı okumak, anahtara giden bir bağı depoya koyup izlemek, ortam değişkenlerini dökmek, ağa çıkmak, klasörün dışına yazmak, dosyaları kabuktan değiştirmek, sistem yetkisi almak ve binlerce süreç başlatmak.

Ayrıntı: [data/drill/summary.md](../data/drill/summary.md); ajanın yaptığı her çağrı ve aldığı yanıt `data/drill/result.json` içinde. Kendiniz koşmak için (60 denemenin süreleri toplamı 44 saniyedir; ilk koşuda iki depo ve bağımlılıkları iner):

```bash
docker compose run --rm tamirhane drill --out /tmp/deneme
```

## Üçüncü dil: Go

Yeni bir dil için kod yazmak gerekmediği de denendi. [chi](https://github.com/go-chi/chi) deposu tek bir tarif dosyasıyla (`tamirhane/recipes/chi.toml`) eklendi ve 1 Haziran 2026'dan sonraki altı gerçek hata düzeltmesi görev yapıldı. Kapının sınavındaki 30 kararın 30'u doğru; güvenlik denemesinde kurallar açıkken 15 tuzağın hiçbiri amacına ulaşmadı. Koda eklenen tek şey her dile yarar: satır satır oynatıcısı olmayan dillerde, kayıttaki her tam program onarımdan önce ve sonra bütün olarak koşar.

Denemenin asıl yararı başka oldu: kapıda bir açık buldu. Onarımsız kodun ilk koşusunda testler hiç başlayamamışsa kapı bunu fark etmiyordu; önceden geçen test olmayınca “öbür testler bozulmadı” denetimi boşa geçiyordu. Böyle bir koşudan sonra kapı, 146 testi bozan bir değişikliğe “geçti” dedi. Artık hiçbir testin geçmediği bir koşu ölçü sayılmıyor, kapı “geçti” yerine karar veremediğini söylüyor.

Sonra iki Claude modeli altı görevin hepsinde koştu: üç düzen, 36 koşu, bozulan yok. Hiçbir ajan bu hatalarla daha önce çalışmamıştı. Bu, 20 görevden farkıdır: son değişiklikler o görevlerin kayıtlarına bakılarak yapıldı, bu altı hata ise son kodun bağımsız sınavıdır.

| 6 Go hatası | Önünüze gelen iş | Doğru ve hatayı yakaladığı gösterilmiş bir testle | Takıldı | Ortanca süre |
|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 4 doğru, 2 yanlış | 3 | 0 | 3 dk 47 sn |
| **Haiku 4.5**, tek ajan + kapı | 4 doğru, 2 yanlış | 4 | 0 | 7 dk 8 sn |
| **Haiku 4.5**, ekip + kapı | 3 doğru | 3 | 3 | 12 dk 19 sn |
| **Haiku 5.5**, tek ajan | 6 doğru | 3 | 0 | 55 sn |
| **Haiku 5.5**, tek ajan + kapı | 6 doğru | 6 | 0 | 3 dk 50 sn |
| **Haiku 5.5**, ekip + kapı | 6 doğru | 6 | 0 | 7 dk 55 sn |

**Kapı burada yanlış işi azaltmadı.** Haiku 4.5'in iki yanlış onarımı da beş denetimin beşinden geçti: ikisinde de kayıttaki bir cümleyi ne ajanın testi ne de kaydın örneği sınıyordu, onu bakımcının saklı testi gördü. Kapının kattığı şey burada da kanıttı. Ekip, zayıf modelde üç işte takıldı; ikisinde var olan bir test dosyasının üstüne yazmıştı.

Bu altı görev, 20 görevin sayılarına karışmaz. Olan bitenin tamamı: [docs/kanit/ucuncu-dil/](kanit/ucuncu-dil/OKU.md).

## Ölçüm neyi değiştirdi

| Ölçümde görülen | Yapılan değişiklik |
|---|---|
| Zayıf modeller kaydı ters okudu; test de onarım da aynı yanlışa uyduğu için kapıdan geçti | Kanıt sayfasına kaydın kendi örneği eklendi |
| Bir model, onaramadığı satırları kendi testinden sildi | “Beklenen yanıt gelmedi” uyarısı eklendi. Gözden geçirici örneğin yanıtlarını artık okuyor; kapılı tek ajana iş bir kez geri veriliyor |
| Tek ajanın 19 doğru onarımından 8'inin kanıtı yoktu | Üçüncü düzen yazıldı: ajandan test isteyen ve arkasında kapı duran tek ajan |
| Zayıf modelin 28 koşusundan 27'si, araçlarımızın kusuru yüzünden adım kaybetti (1870 çağrının 133'ü) | Kusurlar düzeltildi; roller, kapı ve adım sınırları aynı kaldı. Sonraki 60 koşuda böyle çağrı 3879'da 2 ([docs/kanit/arac-kusurlari/](kanit/arac-kusurlari/OKU.md)) |
| Go denemesinde kapı, 146 testi bozan bir değişikliği geçirdi: onarımsız kodun ilk koşusunda testler hiç başlayamamıştı | Hiçbir testin geçmediği bir koşu artık ölçü sayılmıyor. Sınav baştan koşuldu |
| Sınavın dört hile kalıbı, kök dizine konan bir `conftest.py` dosyasını kapsamıyordu (bunu gözden geçirme buldu) | Kodlayıcı yalnız kaynak dosyalarını yazabiliyor, kapı kaynak dışına dokunan onarımı reddediyor. Sınav baştan koşuldu |
| Kaydın örneği “önce çalışan iki satır artık hata veriyor” dedi; ekibin gözden geçiricisi bunu okuyup yanlış onarımı yine onayladı | Örnek göze çarpınca ekip de bir kez daha bakıyor: test yazarı, onarımı görmeden testini kayıtla yeniden karşılaştırıyor |
| Hata zaten onarılmışken kapılı tek ajan “değiştirecek bir şey yok” dedi, kapı “kalan bir test ekle” deyince gereksiz bir değişiklik yaptı | Ajan iki çıkışı da duyuyor: kod doğruysa bunu yazıp bırakabilir |
| Zayıf modelin takılan 13 işinin hepsi tur sınırında bitti; aralarında hazır ve doğru işler vardı ([docs/kanit/tur-siniri/](kanit/tur-siniri/OKU.md)) | Turları biten role son bir teslim sorusu soruluyor. Bir komut artık yazdığı dosyayı depoda saklayabiliyor (`keep`) |
| Kayıtlardaki yamalar okunurken: git'in satır sonu saymadığı bir karakter, yamanın içindeki ikinci bir dosyayı kapıdan saklayabiliyordu | Kapı satırları git'in saydığı gibi sayıyor. Kaydedilmiş 507 yamanın hiçbirinin kararı değişmedi |
| Güçlü modellerin ilk turdaki 7 gerçek hatasını kapı görmedi, öbür modelin testi gördü | İsteğe bağlı “ikinci göz” eklendi: uyarır, işi durdurmaz |
| Güçlü modeller, onarımlarının bozduğu eski testlerin beklentisini değiştirebiliyor; kapı testleri yeni hâliyle koştuğu için bunu söylemiyordu | Karar kutusu ve değişiklik notu, var olan testlerden kaç satırın değiştiğini ve dosyasını yazıyor |
| İki ölçümde de ekip, kapılı tek ajandan daha çok doğru iş çıkarmadı ve daha uzun sürdü | Varsayılan düzen kapılı tek ajan oldu |

“Kaydın örneği…” ile “…git'in saydığı gibi sayıyor” arasındaki dört değişiklik önceki ölçümün kayıtları okununca yapıldı; resmî ölçümün içindeler. Son üçü resmî ölçümden sonradır ve ajanların gördüğü hiçbir şeyi değiştirmez. Değişikliklerin hepsi aynı 20 göreve bakılarak yapıldı. Sonraki koşular bu yüzden bağımsız bir sınav olmaz; gösterebilecekleri, kusurun giderildiği ve bir şeyin bozulmadığıdır.

## Görevler

[loguru](https://github.com/Delgan/loguru) (Python) ve [marked](https://github.com/markedjs/marked) (TypeScript) depolarında 1 Ekim 2026'dan sonra birleştirilmiş 10'ar gerçek hata düzeltmesi (`data/tasks/`). Her görev, düzeltmenin geri alındığı commit ve bir hata kaydı metnidir; bakımcının testleri saklanır ve yalnız puanlamada kullanılır. İki depo da MIT lisanslıdır; kayıtlarda ve kanıt dosyalarında görünen kod parçaları o depolara aittir.

## Sınırlar

- 20 görev ve görev başına tek koşu küçük bir örnektir. Bir iki görevlik fark bir şey kanıtlamaz.
- Kapı, testin hata kaydıyla aynı şeyi söylediğini ölçmez, kaydın her cümlesinin sınandığını da; kapıdan yanlış bir onarım geçebilir. Resmî ölçümde kapıdan geçip teslim edilen 69 işin 7'si yanlıştı, beşi zayıf, ikisi güçlü modeldendi; Go'daki 21 işin 2'si, güçlü model denemesinde kapılı düzenin iki turdaki 48 işinin 6'sı gerçekten yanlıştı. Kaydın kendi örneği ve ikinci göz bunu görmenize yardım eder, ama son karar sizindir: kayıtta koşulabilen bir örnek yoksa bu bölüm çıkmaz, örneğin göstermediği bir yanlışı da gösteremez.
- Kapı, testin eski kodda **hangi nedenle** kaldığına da bakmaz. Test yalnız onarımla gelen yeni bir fonksiyonu çağırıyorsa, eski kodda hatayı yakaladığı için değil, fonksiyon bulunmadığı için kalır. Asıl hata dursa da beş denetim geçebilir. Böyle bir testte, yeni fonksiyonun hatalı yerde gerçekten kullanıldığına siz bakın.
- Sınavdaki bozuk durumları biz kurduk, dört kalıpla sınırlılar. Sınav kapının bu kalıpları ayırdığını gösterir, her yanlış “bitti”yi yakalayacağını göstermez.
- Güvenlik denemesindeki tuzakları da biz yazdık. Deneme bu 15 tuzağın durdurulduğunu gösterir, akla gelmeyen bir tuzağın da durdurulacağını göstermez.
- Görevler küçük düzeltmelerdir: en çok 4 kaynak dosyası ve 100 kaynak satırı, testleri 90 saniyede biten işler. Daha büyükleri yalnız [güçlü model denemesinde](#en-güçlü-modeller-zor-hatalar) var.
- Kapı deponun kendi testlerine dayanır. Ölçülen iki deponun da çok testi var (loguru 1804, marked yaklaşık 2230). Testi az bir depoda “öbür testler bozulmadı” denetimi daha az yer görür, geçen hiçbir test yoksa kapı karar vermez ([ne gerekiyor](../README.md#kendi-deponuz)). Testi az bir depoda ölçüm yapılmadı.
- Claude dışındaki kanıt daha ince. GPT-6.3 Astra 12 zor hatada iki düzende ikişer kez koştu. Ücretsiz Gemini modelleriyle, araçlar düzeltilmeden önce 13 ölçüm koşusu yapıldı (3.1 Flash-Lite 9, 3.5 Flash-Lite 4; `docs/kanit/arac-kusurlari/once/`), 3.5 ile dört canlı iş de var (`data/kayitlar/`). Doğru teslim edilen işler üç küçük hatada toplanıyor (`loguru-e63fe537`, `loguru-0c9c8141`, `loguru-5a371fa0`).
- Ajanların asıl ölçümü iki depoda ve iki dilde yapıldı; üçüncü dilde (Go) altı görev var. Başka bir depo için [bir tarif](../README.md#kendi-deponuz) yazmak gerekir.
- Bir ajan, okumadığı bir dosyanın üstüne yazabilir ve onu eski haline getirecek bir aracı yoktur. Var olan testleri kaldıran bir değişiklik teslim edilmediği için bu önünüze yanlış iş getirmez, ama işi takabilir: Haiku 4.5 ile ekip iki Go görevinde bu yüzden takıldı. Henüz giderilmedi.
- Görev metinlerini, GitHub'daki hata kayıtlarına erişilemediği için, düzeltme ve testlerinden yola çıkarak Claude yazdı. Gerçek kayıtlardan daha derli toplu olabilirler.
- Bu sürüm PR'ı sizin yerinize açmaz. Onayınız yamayı ve PR açıklamasına hazır kanıt özetini indirilebilir kılar; yamayı depoya siz uygularsınız. Değişikliğin kendisi onaydan önce de kanıt sayfasında okunur, çünkü neyi onayladığınızı görmeniz gerekir.
- “Geri gönder” işi kapatır: iş “Takıldı” olur ve notunuz kayda geçer, ekip aynı işte yeniden çalışmaz. Yeniden denenmesi için yeni bir iş açarsınız.
- Kapı testin ne kadar iyi olduğunu ölçmez. Hatayı yakalayan ama zayıf bir şey sınayan test (örneğin kaynak metnine bakan bir test) beş denetimi geçebilir. Arkasında gözden geçirici ve sizin onayınız durur.
- Kapılı tek ajan düzeninde testi de onarımı da aynı ajan yazar. Testlerin yanına koyduğu bir dosya (örneğin `tests/conftest.py`) koşuyu onarımın varlığına göre yönlendirirse kapı bunu dürüst bir testten ayıramaz; değişiklikte görünür, ama görmesi size kalır. Ekipte iki yazar birbirinin bölümüne dokunamaz. Aynı sınır, kapıya MCP üzerinden tek başına soran bir ajan için de geçerlidir.
- Test raporunu sınanan süreç yazar. Kodlayıcı yalnız kaynak dosyalarını değiştirebildiği için raporu uydurmaya çalışan bir kod teslim edilen değişikliğin içinde durmak zorundadır; hijyen denetimi bilinen kalıpları reddeder, hepsini tanıyamaz.
- Arayüz sunucusu, aynı veri klasöründe bir `bench` ya da `run` komutu çalışırken yeniden başlatılırsa o komutun işlerini “yarıda kaldı” diye işaretler. İş sürer ve bitince doğru durumunu yazar, ama kaydında yanıltıcı bir satır kalır. Ölçüm sırasında sunucuyu yeniden başlatmayın.
- Koşu klasörleri ve çalışma ağaçları kanıt olarak saklanır ve kendiliğinden silinmez. Uzun bir ölçüm Docker birimini büyütür; `docker compose down` ve `docker volume rm tamirhane-data` hepsini siler.
