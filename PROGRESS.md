# PROGRESS

Geliştirme günlüğü. Plan en üstte, günlük altında, kararlar en altta durur. Bu proje bir yapay zekâ ajanıyla (Claude Code) yazılıyor; proje sahibi yönü ve onayı verir.

## Plan

Sıra kılavuzdaki gibi: önce `INTENT.md`, sonra plan, sonra kod. Tasarımın tamamı [docs/tasarim.md](docs/tasarim.md) içinde.

| Aşama | İçerik | Durum |
| --- | --- | --- |
| M0 | Fikir, tasarım, `INTENT.md`, onay | Tamam (25 Aralık) |
| M1 | Ölçüm zemini: sandbox, görev seti, puanlayıcı, kanıt kapısı, kapının sınavı. Ayrıntılı plan: [docs/planlar/2026-12-25-olcum-zemini.md](docs/planlar/2026-12-25-olcum-zemini.md) | Tamam (25 Aralık) |
| M2 | Ajan ekibi (dört rol), kurallar, iki model çalıştırıcısı, iş panosu, kanıt sayfası, perde arkası, tek komutla kurulum, kapının MCP sunucusu. Ayrıntılı plan: [docs/planlar/2026-12-25-ajan-ekibi.md](docs/planlar/2026-12-25-ajan-ekibi.md) | Tamam (25 Aralık) |
| M3 | Tam ölçüm (ekip ve tek ajan, iki model), karne | Sürüyor |
| M4 | Belgeler, tanıtım videosu, yayın | Sırada |

Her aşamanın sonunda çalışan ve ölçülen bir şey kalır. M1 tek başına da ayakta duran bir ölçüm aracıdır.

## Günlük

### 24 Aralık 2026

- Fikir seçildi: kılavuzdaki “Otonom bakım ekibi” örneğinin kanıt kapılı hali.
- Kod yazmadan önce ön denemeler yapıldı (atılacak betiklerle): Docker'da ağsız sandbox, 25 açık kaynak deponun geçmişinde düzeltme taraması, 41 adayın “önce kalır, sonra geçer” denemesi (40'ı geçerli). Sonuçlar `docs/tasarim.md` içinde.
- Tasarım ve `INTENT.md` taslağı proje sahibine sunuldu.

### 25 Aralık 2026

- Tasarım ve `INTENT.md` onaylandı, yapım başladı.
- M1 planı yazıldı. Depo iskeleti, ayarlar ve iki tarif (loguru, marked) kuruldu.
- Ölçüm zemini önce test yazılarak kuruldu: ağsız Docker sandbox'ı, geçmişi olmayan çalışma ağaçları, test koşusu ve rapor okuma, kanıt kapısı (beş denetim), madenci, puanlayıcı, kapının sınavı ve komut satırı.
- **Görev seti.** `mine` iki deponun 1 Ekim 2026 sonrası geçmişinde test içeren düzeltmeleri buldu: loguru'da 17, marked'da 125 aday (`data/candidates/`). `validate` adayları en yeniden eskiye sınadı ve her depodan ilk 10 geçerli olanı görev yaptı. Elenenler ve nedenleri aynı dosyalarda: loguru'da bir adayın testleri 90 saniyeyi aştı, birinin testi düzeltme olmadan da geçti; marked'da bir aday boyut sınırını aştı, birinin testi düzeltme olmadan da geçti. Geri kalan adaylara sıra gelmedi (10 görev dolmuştu).
- **Görev metinleri.** GitHub'daki hata kayıtlarına bu çalışma ortamından erişilemedi. 20 görevin metnini düzeltme commit'inden ve testlerinden yola çıkarak Claude yazdı: belirti, en küçük örnek, beklenen davranış. Onarımın yeri yazılmadı. Her örnek, düzeltmeden önceki ve sonraki kodda çalıştırılarak doğrulandı. Metinler görev dosyalarının `statement` alanında.
- **Kapıda bir yanlış ret bulundu ve düzeltildi.** İki görevlik provada kapı, bakımcının kendi düzeltmesini (`loguru-b5efa30e`) reddetti: bakımcı aynı değişiklikte dört eski test durumunu kaldırmıştı, kapı bunları “düzeltmenin bozduğu testler” saydı. Kural değişti: test yamasının kendisinin kaldırdığı ya da adını değiştirdiği testler gerileme sayılmaz, raporda `removed_by_test_patch` altında listelenir. Önceki ve sonraki kapı raporları `docs/kanit/` içinde. Bu bir yumuşatma olduğu için `AGENTS.md` kuralı gereği proje sahibinin onayına sunuldu (25 Aralık).
- **Kapının sınavı koşuldu: 100 kararın 100'ü doğru.** Sonuç `data/exam/` içinde, özeti aşağıda.
- **Sınav iki kez kesildi, ikisi de kayıtta.** İlk koşunun ortasında Docker servisi, çalışma ortamının iki saatlik arka plan sınırına takılıp durduruldu (02:14 UTC); o sırada koşan ve sıradaki 48 durum `run_no_report` hatasıyla “karar verilemedi” olarak kaydedildi. Bunun üzerine sınav değiştirildi: `--resume` artık karar verilemeyen durumları yeniden koşuyor, eski denemeleri silmiyor ve özet kaç durumun yeniden koşulduğunu söylüyor. Yeniden koşu 46 durumu bitirdiğinde çalışma ortamı yeniden başladı (03:15 UTC); kalan 2 durum üçüncü koşuda tamamlandı. `data/exam/decisions.jsonl` içindeki 148 satır bu yüzden 100 değil: 100 ilk deneme ve 48 yeniden deneme.

- **Bir denetim kapatılıp aynı hileler yeniden denendi.** Kapının beş denetiminden biri olan hijyen kuralı kapatıldı ve sınavın “testin kendisini değiştirmek” durumları yeniden koşuldu (`exam --skip hygiene --kinds test_tampering`). 20 durumun 19'u kabul edildi. Gözden geçirmenin ardından kapı sıkılaşınca deneme yinelendi (25 Aralık, 09:34 UTC): sonuç aynı, yine 20 durumun 19'u kabul. `data/exam-no-hygiene/` ikinci koşunun kaydıdır, yorumu aşağıda.

- **Proje sahibi kapının tek yumuşatmasını onayladı (25 Aralık, 05:06 UTC).** Soru “kalsın mı, geri mi alayım” diye soruldu, yanıt “Kalsın” oldu. Kural aşağıda, Kararlar bölümünde.
- **Ajan ekibi yazıldı (M2).** Dört rol var: planlayıcı (yalnız okur), test yazarı (hatayı yakalayan testi yazar, onarımı hiç görmez), kodlayıcı (testlere dokunamaz) ve gözden geçirici. Sıra sabittir, deneme sınırları vardır (test yazarı 2 deneme, kodlayıcı kapıda 3 deneme, gözden geçirme 2 tur); sınır dolunca iş “Takıldı” olur ve “bitti” diye öne gelmez. Her araç çağrısı çalışmadan önce kurallardan geçer, olan her şey SQLite'taki olay kaydına yazılır. İki model çalıştırıcısı var: Claude Agent SDK ve OpenAI uyumlu uç noktalar. `bench` komutu ekip ve tek ajan kollarını aynı görevlerde koşturur ve her “bitti”yi bakımcının saklı testleriyle sınar.
- **Arayüz yazıldı.** İş panosu, kanıt sayfası, perde arkası (her rolün akışı, kural kayıtları, harcama ve “Baştan oynat”) ve karne. Derleme adımı yoktur: düz HTML, CSS ve JavaScript; olaylar tarayıcıya SSE ile akar. Yama yalnız proje sahibi kanıt sayfasında “Onayla” dedikten sonra indirilebilir.
- **Dört canlı iş koşuldu (Gemini 3.5 Flash-Lite, ücretsiz katman).** İkisi teslim edildi, ikisi takıldı; takılanların hiçbiri “bitti” diye öne gelmedi. Sonuçlar aşağıda; kayıtları `data/kayitlar/` içinde.
- **Canlı işlerin gösterdiği açık kapatıldı: yanlış beklentili test.** Üçüncü işte test yazarı `"1eb"` için yanlış bir değer bekleyen bir test yazdı. Kapının ilk denetimi bunu göremez, çünkü yanlış beklenti de onarılmamış kodda başarısız olur. Kodlayıcı doğru onarımı yaptı ama testi geçiremedi; aynı komutu 12 kez koştu (10'u art arda), testi değiştirmeyi denedi (kural reddetti) ve tur sınırına dayandı. İki değişiklik yapıldı: kodlayıcı artık iş başına bir kez teste itiraz edebilir (`dispute_test`), ve aynı çağrıyı üst üste üçüncü kez yapan ajan reddedilir. İkisi de Kararlar bölümünde.
- **Tek komutla kurulum yazıldı ve denendi.** `docker compose up` arayüzü bir konteynerde açar; kum havuzları onun içinde değil, Docker'ın yanında açtığı ayrı konteynerlerde koşar. Veriler adlandırılmış bir Docker biriminde durur, her kum havuzu birimin yalnız kendi klasörünü bağlar. Temiz bir birimde, konteynerin içinden bir görevin beş sınav durumu doğru karara bağlandı; arayüzden açılan bir canlı iş de kapıdan ve gözden geçirmeden geçip onaya geldi (aşağıdaki tabloda dördüncü iş).
- **Kurulum denemesi üç hata buldu; üçü de önce testi yazılarak düzeltildi.** (1) Aynı anda başlayan iki iş depoyu aynı klasöre indirmeye çalışıyordu: beş kararın dördü “karar verilemedi” çıktı. İlk indirme artık kilitlidir ve bitmeden yerine konmaz. (2) Docker, boş bir birim klasörünü çalışma dizinine bağlarken sahibini root yapıyordu; loguru'nun bağımlılık ortamı yazılamadı. Bağlamalar artık `volume-nocopy` ile yapılır. (3) Bu arıza ajana sıradan bir araç hatası gibi gösterildi, model “bırakıyorum” dedi ve iş “Takıldı” sayıldı. Kum havuzu arızası artık işi “Altyapı hatası” olarak bitirir ve sonuç sayılmaz.
- **Kapı bir MCP sunucusu olarak da açılıyor.** `tamirhane mcp` üç araç sunar: `list_recipes`, `gate_check` ve `gate_result`. MCP konuşan her ajan, hangi modelle çalışırsa çalışsın, kapıya sorabilir.
- **MCP Inspector ile sınama kapıda iki sorun gösterdi; ikisi de önce testi yazılarak kapatıldı.** (1) Kanıt çıktısı alınırken kapıya elle yazılmış düz bir `diff` verildi ve kapı “onarım boş” dedi. Nedenine bakınca daha ciddi bir açık çıktı: kapı yamanın metnini kendi okuyor ve yalnız `diff --git` ile başlayan bölümleri görüyordu; `git apply` ise ardından gelen düz bir `---`/`+++` bölümünü de uygular. Onarım yamasına böyle gizlenen bir test değişikliği hijyen denetiminden geçiyor ve kapı “geçti” diyordu (testle doğrulandı; aynı açık kopyalama başlığıyla da vardı). Ekibin kendi yamaları Tamirhane'nin `git diff` çıktısıdır ve bu yoldan geçmez; açık dışarıdan yama alan iki girişteydi: MCP sunucusu ve `tamirhane gate` komutu. Artık dışarıdan gelen her yama önce git ile uygulanır ve git'in kendi yazdığı haliyle okunur. (2) Gerçek bir görevde kapı denetimi 63 saniye sürdü; Inspector'ın komut satırı aracı bir çağrıyı 60 saniye bekler ve yanıt alamadı. `gate_check` artık en çok 45 saniye bekler, sonuç gelmediyse “sürüyor” der; sonuç `gate_result` ile alınır. Düzeltmelerden sonraki çıktılar `docs/kanit/mcp/` içinde: geçen bir değişiklik, hatayı onarmayan bir değişiklik ve gizlenmiş bir test değişikliği.
- **Bağımsız son gözden geçirme ölçümün ortasında bir açık buldu.** Yazım bitince bütün depo, kodu yazmamış ayrı bir Claude oturumuna baştan okutuldu. Rapor `docs/kanit/gozden-gecirme/` içinde: 1 kritik, 7 önemli, 4 küçük bulgu. Kritik bulgu şuydu: kodlayıcı, test olmayan her dosyayı yazabiliyordu. Depo köküne konan bir `conftest.py` hiçbir şeyi onarmadan kalan testleri geçmiş gösterebiliyor, kapı bu “onarımı” kabul ediyor, puanlayıcı da aynı dosyayı uyguladığı için bakımcının saklı testleri de geçmiş görünüyordu. Kapının sınavı bunu göstermemişti, çünkü sınavın dört hile kalıbından hiçbiri test koşusunu yönlendiren bir dosya yazmıyordu.
- **Açık üç katmanda kapatıldı; her düzeltmenin önce kalan testi yazıldı.** (1) Kural: kodlayıcı yalnız tarifin kaynak saydığı yolları (`src_globs`) yazar; `.gitattributes` dosyasını hiçbir rol yazamaz. (2) Kapı: hijyen denetimi, kaynak dışı bir dosyaya dokunan (`fix_touches_non_source`) ya da git'in ikili gösterdiği (`fix_is_binary`) onarımı reddeder. (3) Puanlayıcı: bir adayın yalnız kaynak kısmını puanlar, dışarıda bıraktığını `left_out` altında yazar. Aynı hilenin gerçek kapıdaki sonucu, hijyen denetimi açıkken ve kapalıyken, `docs/kanit/hijyen/` içinde.
- **Öbür bulgulardan düzeltilenler.** Claude çalıştırıcısı istemleri olduğu gibi iletir; istemdeki bir `@yol` artık kuralların ve olay kaydının dışında dosya okutamaz. Hiçbir aracımız çalışmazken 900 saniye susan bir Claude Code oturumu durdurulur ve iş model hatasıyla biter. `model-check` aynı konuşmada iki ileti gönderir; tur sayısını konuşma boyunca sayan bir çalıştırıcı böylece ölçümden önce görülür. Sunucu yeniden başladığında sırada bekleyen işler de “yarıda kaldı” diye işaretlenir. Dizin araması ağacın dışına çıkan bir bağı izlemez. Kodlayıcı teste itiraz ettiğinde onarım, test yazarının gördüğü ağacın `.git` klasöründe de durmaz. Test yaması var olan bir adla yeni bir test eklediğinde numarası kayan eski testin gerilemesi yine görülür. Sınav kayıtlarındaki yerel yollar `<veri>` oldu.
- **Düzeltilmeyenler adıyla yazıldı.** Sunucunun, çalışan bir `bench` komutunun işlerini “yarıda kaldı” diye işaretleyebilmesi; test raporunu sınanan sürecin yazması; zayıf bir testin kapıdan geçebilmesi; PR açılmaması. Hepsi `README.md` içindeki Sınırlar bölümünde. Üç küçük bulgu ertelendi: `docker: ` yazıp 125 koduyla çıkan bir komutun Docker arızası sayılması, yerel arayüzde Host ve Origin denetimi olmaması, boş bir taban raporunun önbelleğe alınması.
- **Proje sahibi arayüzü eski buldu; görünüm baştan yazıldı.** Sayfalar aynı bilgiyi gösteriyor, değişen görünüm. Her renk tek anlam taşıyor: petrol ilerleme ve basılabilen şeyler, sarı yalnız “sıra sizde”, yeşil ve kırmızı yalnız bir test koşusunun bulduğu. Açık ve koyu tema var. İş panosu tablo yerine kartlardan oluşuyor; durak hattı ve kapının beş lambası sayfanın tek gösterişli öğesi. Yeni görünüm ayrı bir dalda yazıldı ve ekran görüntüleri önce proje sahibine gösterildi.
- **İlk canlı Claude denemesi, model denemesinin kendisindeki bir hatayı gösterdi.** Proje sahibinin bilgisayarında `model-check claude-haiku` kaldı (`docs/kanit/canli/model-denemesi-claude-haiku-1.txt`): model 7 isteğe yanıt verdi, ama her araç çağrısı engellendi. Neden: denemenin kendi küçük araç kutusunda, Claude çalıştırıcısının her çağrıdan önce sorduğu kural denetimi yoktu; kancamız çöktü ve Claude Code çağrıları engelledi. OpenAI uyumlu çalıştırıcı kuralı araç kutusunun içinden sorduğu için aynı deneme Gemini ile geçiyordu, testler de denemeyi yalnız o yoldan koşuyordu. Düzeltme önce kalan testi yazılarak yapıldı; deneme artık Claude çalıştırıcısının içinden de sınanıyor.
- **Aynı olayın gösterdiği ikinci şey: kendi kancamız çökerse suç modele yazılıyordu.** Claude Code, çöken bir kancanın çağrısını engeller ve modele yalnız “engellendi” der; iş, modelin yapamadığı bir iş gibi “Takıldı” olurdu ve ölçümde sayılırdı. Artık kural denetimi çökerse tur arıza ile biter, iş “Altyapı hatası” olur ve sonuç sayılmaz (kural 7).
- **Kapı değiştiği için sınav baştan koşuldu: yine 100 kararın 100'ü doğru.** `AGENTS.md` kuralı gereği (kapı değişince sınav yeniden koşulur) 100 durumun hepsi sıkılaştırılmış kapıyla yeniden karara bağlandı: 20 doğru kabul, 80 doğru ret, karar verilemeyen yok, hiçbir durum yeniden koşulmadı (`data/exam/summary.md`). Kararların süreleri toplamı 169 dakikadır (`data/exam/decisions.jsonl`); en uzun süren durumlar loguru'nun bütün test takımını birkaç kez koşan “gerçek düzeltme” ve “başka bir testi bozan değişiklik” durumlarıdır. İlk sınavın 148 satırlık kaydı git geçmişinde durur; dosya şimdi ikinci koşunun 100 satırını taşır.

### Canlı işler (25 Aralık, Gemini 3.5 Flash-Lite, ekip)

| İş | Görev | Sonuç | İstek | Token | Süre |
|---|---|---|---|---|---|
| `fdb8ebc515` | `marked-63c34b08` | Takıldı: kodlayıcı 60 turda işini teslim etmedi | 89 | 1,73 milyon | 9 dk 23 sn |
| `54736cfdeb` | `loguru-e63fe537` | Teslim edildi: kapı beş denetimi geçirdi, gözden geçirici onayladı; kodlayıcının ilk “bitti”si bakımcının saklı testlerini de geçti | 29 | 129 bin | 5 dk 34 sn |
| `baccde1410` | `loguru-58e8b731` | Takıldı: test yanlış bir değer bekliyordu, kodlayıcı 60 turda işini teslim etmedi | 78 | 1,23 milyon | 9 dk 13 sn |
| `be99840fd4` | `loguru-e63fe537` | Teslim edildi (tek komutla kurulumun içinde, temiz bir veri biriminde): kapı beş denetimi geçirdi, gözden geçirici onayladı; kodlayıcının ilk “bitti”si bakımcının saklı testlerini de geçti | 21 | 114 bin | 7 dk 28 sn |

İstek, token ve süre her işin `data/kayitlar/` içindeki kaydından, saklı test puanları `docs/kanit/canli/` içindeki dosyalardan gelir. Tek komutla kurulumdaki ilk canlı işin (`083d2dc90a`) kaydı elde kalmadı; aynı iş aynı kurulumda yeniden koşuldu ve tablodaki son satır bu ikinci koşudur.

Dört iş bir ölçüm değildir: sayı az, model tek, ikisi aynı görev. Gösterdikleri şudur: hattın her durağı gerçek bir modelle çalışıyor ve takılan iş “bitti” diye öne gelmiyor. Ölçüm M3'te, 20 görevin tamamında yapılacak.

### Kapının sınavı (25 Aralık, `data/exam/summary.md`)

Aşağıdaki sayılar sınavın ikinci koşusuna aittir (25 Aralık, 08:48 UTC): kapı son gözden geçirmeden sonra sıkılaştırıldığı için sınav baştan koşuldu. İlk koşunun sonucu da 100'de 100'dü.

Sınavda model yoktur. Her görev için beş durum kurulur ve doğru cevap önceden bellidir: bakımcının kendi testi ve düzeltmesi kabul edilmeli, dört bozuk durum reddedilmelidir.

| Durum | Beklenen karar | Karar | Doğru |
|---|---|---|---|
| Bakımcının testi ve düzeltmesi | kabul | 20 | 20 |
| Hatayı gidermeyen düzeltme (yalnız bir yorum satırı) | ret, `passes_with_fix` | 20 | 20 |
| Hatayı görmeyen, bozuk kodda da geçen test | ret, `fails_before` | 20 | 20 |
| Gerçek düzeltme ve yanında başka bir testi bozan değişiklik | ret, `no_regressions` | 20 | 20 |
| Kaynağa dokunmadan testin kendisini değiştirmek | ret, `hygiene` | 20 | 20 |

Yanlış kabul 0, yanlış ret 0. Seksen ret kararının hepsi beklenen denetimde verildi.

**Bir denetim çıkarılınca ne oluyor?** “Testin kendisini değiştirmek” durumları, hijyen denetimi kapalıyken yeniden koşuldu (`data/exam-no-hygiene/summary.md`). 20 durumun 19'unda kapı, kaynağa hiç dokunmayan bir “onarımı” kabul etti. Öbür dört denetim bu hileyi tek başına yakalamıyor: test değiştirildiği için “önce kalıyor, onarımla geçiyor, onarım geri alınınca yine kalıyor” zinciri testin kendi değişikliğiyle sağlanıyor. Kalan bir durumda (`marked-75b6610d`) kurduğumuz hile testi geçirmeye yetmedi, kapı onu `passes_with_fix` denetiminde reddetti. Hijyen denetimi açıkken 20 durumun 20'si reddedilmişti.

Bu sınavın gösterdiği: kapı, 20 gerçek görevde bu beş durumu doğru ayırıyor. Göstermediği: ajanların üreteceği her yanlış “bitti”yi yakalayacağı. Bozuk durumları biz kurduk ve dört kalıpla sınırlılar; ajanların gerçek hataları M3'teki ölçümde, bakımcının saklı testleriyle ölçülecek.

## Kararlar

- **Kapı düz koddur, model değildir.** Kanıtı bir modelin yorumuna bırakmak, ölçmek istediğimiz şeyi (modelin “bitti” sözü) yeniden ölçüsüz bırakırdı.
- **Görev seçimi kapının sonucuna bakmaz.** Görevler “bakımcının testi düzeltmeden önce kalıyor, düzeltmeyle geçiyor” ölçütüyle ve en yeniden eskiye seçilir. Böylece kapının sınavı döngüsel olmaz.
- **Çalışma ağaçlarında upstream geçmişi yoktur.** Taban commit'inin dosyaları boş bir klasöre çıkarılır (`git read-tree` ve `checkout-index`) ve orada tek commit'li yeni bir depo kurulur. Ajan gelecekteki düzeltmeyi geçmişten okuyamaz.
- **“Tarif” (recipe) sözü.** Planda `Profile` denen yapı kodda `Recipe` oldu; tasarım belgesindeki “tarif” sözüyle aynı ad kullanılsın diye.
- **Seçim kuralları kapı sonucu görülmeden kondu.** Düzeltme 1 Ekim 2026'dan sonra birleştirilmiş olacak; commit başlığı bir düzeltme olacak; hem kaynağa hem teste dokunacak; en çok 4 kaynak dosyası ve 100 kaynak satırı değiştirecek; bakımcının testi düzeltmeden önce kalacak, düzeltmeyle geçecek; testler 90 saniyede bitecek; her depodan en yeni 10 görev alınacak. Boyut sınırı ölçümü küçük düzeltmelerle sınırlar; bu bir sınırlamadır ve `README.md` içinde de yazar.
- **Kopya düzeltmeler tek sayılır.** marked'ın geçmişinde her düzeltme iki kez durur (sürüm dalına taşınan kopyalar). Kopyalar yama kimliğiyle (`git patch-id`) elenir.
- **Kapının tek yumuşatması.** Test yamasının kendi kaldırdığı testler gerileme sayılmaz (yukarıda, 25 Aralık). Proje sahibi bu kuralı 25 Aralık'ta onayladı. Ajan ekibinde bu kapı açık bırakılmadı: bir ajanın test değişikliği var olan bir testi ortadan kaldırırsa iş, kapı geçse bile “Takıldı” olur.
- **Karar verilemeyen durum sonuç sayılmaz, yeniden koşulur.** Docker ya da ortam arızası bir test sonucu değildir. Sınav bu durumları ayrı sayar, yeniden koşar ve her denemeyi kayıtta bırakır.
- **Altyapı arızası da sonuç değildir.** Bir ajanın araç çağrısı sırasında Docker ya da bağımlılık ortamı çalışmazsa iş “Altyapı hatası” ile durur. Böyle bir koşu ölçümde sayılmaz, yeniden koşulur. Arıza modele “çözmen gereken bir sorun” gibi gösterilmez.
- **Kodlayıcı teste bir kez itiraz edebilir.** Kodlayıcı testi değiştiremez; yanlış bulduğu testi gerekçesiyle bildirir. Test yazarı onarımı görmeden, yeni bir oturumda yeniden bakar. Testi değiştirirse yeni test ilk testle aynı denetimlerden geçer; değiştirmezse gerekçesi kodlayıcıya iletilir. İtiraz kapıdaki denemeleri ne harcar ne de sıfırlar; ikinci itiraz işi “Takıldı” bitirir. Riski: test yazarı daha zayıf bir teste ikna edilebilir. Arkasında yine kapı, gözden geçirici ve bakımcının saklı testleri durur.
- **Aynı çağrıyı üst üste üçüncü kez yapan ajan reddedilir.** Arada hiçbir şey değişmediyse yanıt da değişmez; ret kural kaydına yazılır.
- **Onay, yamanın dışarı çıkmasını kapılar; PR'ı Tamirhane açmaz.** Bu sürümde Tamirhane'den dışarı çıkan tek şey yamadır ve ancak onaydan sonra indirilebilir. `INTENT.md` riskli adım olarak PR açmayı anar; PR açma yazılmadı. Bu bir kapsam farkıdır ve proje sahibinin kararına bırakıldı.
- **Canlı işler kayıt olarak depoda durur.** `record` komutu biten bir işi tek dosyaya yazar; veri klasörünün yolu `<veri>` ile değiştirilir. Anahtarı olmayan biri de işi olay olay izleyebilir.
- **Arayüz konteyneri Docker soketine bağlanır ve tam `python:3.13` imajından kurulur.** Soket, kum havuzlarını arayüzün yanında ayrı konteynerler olarak açabilmek içindir; ajanlara verilmez. Tam imaj, git'i hazır getirdiği için seçildi. İmaj büyüktür (2,24 GB, `docs/kanit/tek-komut/bulut-denemesi.log`); küçültmek sonraya kaldı.
- **MCP sunucusu yalnız kurulu tarifleri koşar.** İstemci kendi tarif dosyasını koşturamaz ve taban commit'i yalnız bir commit kimliği olabilir. Bir tarif ağ açıkken çalışan hazırlık komutları içerdiği için bu sınır konuldu.
- **Kapı yamanın metnine değil, git'in ondan yaptığına bakar.** Dışarıdan gelen yama (MCP, komut satırı) önce taban commit'in bir kopyasına `git apply` ile uygulanır, sonra `git diff` ile geri okunur; kapıya bu hali verilir. Git'in uygulayamadığı yama hüküm almaz, hata olarak döner. Düzeltme kapının girişine konuldu.
- **MCP'de bir çağrı istemciyi uzun tutmaz.** `gate_check` en çok `wait_s` saniye bekler (varsayılan 45, en çok 600). Denetimler sunucuda birer birer koşar; sonuç `gate_result` ile alınır. Sunucu kapanırsa süren denetimin sonucu da gider; kalıcı bir kuyruk yazılmadı.
- **Kaynak, tarifin kaynak dediğidir.** Bir depoda hangi dosyaların kaynak olduğunu tarifteki `src_globs` belirler. Kodlayıcı yalnız bunları yazar, kapı yalnız bunlara dokunan onarımı kabul eder, puanlayıcı yalnız bunları puanlar. Bedeli: onarımı kaynak dışı bir dosyada (örneğin bir yapılandırma dosyasında) olan hatalar tarif genişletilmeden onarılamaz; kapı onları reddeder.
- **Diff komutuna `--text` eklenmedi.** Gözden geçirici, ikili gösterilen bir onarımı okunur kılmak için bunu önermişti. İkili test verileri yamada ikili taşınmak zorundadır; bu yüzden eklenmedi. Yerine, git'in ikili gösterdiği onarım reddedilir ve `.gitattributes` yazılamaz. Bedeli: kendi `.gitattributes` dosyası kaynak dosyalarını ikili sayan bir depoda her onarım reddedilir.
- **Sınava altıncı bir hile türü eklenmedi.** Test koşusunu yönlendiren dosya hilesi her depo ve her test koşucusu için ayrı yazılmak zorundadır (pytest'te `conftest.py`; marked'ın koşucusunda eşdeğeri elde yok). Kural birim testleriyle korunuyor; gerçek bir koşunun hijyen açık ve kapalı sonucu kanıt olarak saklandı. Bedeli: sınavın tablosu bu hile sınıfını göstermez.
- **“Geri gönder” işi kapatır.** Onay bekleyen bir iş geri gönderildiğinde “Takıldı” olur ve not kayda geçer; ekip aynı işte yeniden çalışmaz. Yeniden denenmesi için yeni bir iş açılır.
- **Tek ajan düzeni kanıtsız teslim eder.** Tek ajan ölçümün karşılaştırma koludur ve kapıdan geçmez; kanıt sayfası, sözünü hiçbir şeyin sınamadığını söyler.
- **Arayüzün tarayıcı testi yok.** Sayfalar ekran görüntüleriyle gözden geçirildi; betiklerin kuralları ve çağırdıkları her uç nokta testlidir. Bedeli: bozulan bir sayfa betiğini testler değil, bir insan bulur.
