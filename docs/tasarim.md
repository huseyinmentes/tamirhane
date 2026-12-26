# Tamirhane: onaylanan tasarım

*24 Aralık 2026'da yazıldı, 25 Aralık 2026'da proje sahibi tarafından onaylandı. Yapım bu belgeye göre ilerler; sonradan değişen kararlar `PROGRESS.md` içinde gerekçesiyle durur.*

Tamirhane, gerçek bir kod deposundaki hatayı onaran ve “bitti” sözünü kanıtla veren bir ajan ekibidir. Ekibin “bitti” demesi yetmez: her iş, model olmayan bir **kanıt kapısından** geçer. Ürünün ölçüsü de buradan gelir: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Önde sade bir iş panosu, arkada isteyenin açacağı bir kontrol odası vardır. Program kılavuzundaki “Otonom bakım ekibi” örneğinin kanıt kapılı halidir.

## Ekranda ne görülür

**İş panosu (ön yüz).** Bir depo ve bir hata kaydı verilir ya da hazır görev listesinden seçilir. İş bir kart olur ve sütunlarda ilerler:

```
Sırada | Planlanıyor | Hata yakalanıyor | Onarılıyor | Kanıt kapısında | İncelemede | Onayınızı bekliyor | Takıldı
```

**Kanıt sayfası.** Her kartın arkasında, kapının gördükleri ham çıktısıyla durur:

```
İş 5: “5 PM” gibi dönüş saatleri süre sanılıyor (loguru)
Kanıt 1  Hata bir testle yakalandı          geçti   (onarımdan önce: 1 başarısız)
Kanıt 2  Onarımla test geçti                geçti
Kanıt 3  Onarım geri alınınca test kaldı    geçti
Kanıt 4  Öbür testler bozulmadı             geçti   (1774 test, yeni başarısız yok)
Değişiklik, gözden geçirme notu, süre ve maliyet
[Onayla ve PR aç]   [Geri gönder]
```

**Kontrol odası (perde arkası).** Her rolün canlı akışı, çalıştırdığı komutlar, hook günlüğü (neye izin verildi, ne neden engellendi), adım adım iz kaydı ve rol başına maliyet.

**Karne.** Kaç görev çözüldü, bitti doğruluğu, yanlış “bitti” sayısı, görev başına süre ve maliyet, kapının kendi sınav sonucu.

## Bir işin yolculuğu

1. **Planlayıcı** hata kaydını ve depoyu okur, kısa bir plan yazar. Yalnız okuyabilir.
2. **Test yazarı** hatayı yeniden üreten tek bir test yazar. Onarımı hiç görmez. Kapı bu testin onarılmamış kodda gerçekten kaldığını doğrular. Kalmıyorsa test geri döner (en çok 2 deneme).
3. **Kodlayıcı** kaynağı onarır. Test yazarının testine dokunamaz, bunu bir hook engeller. “Bitti” dediğinde kapı çalışır. Kapı reddederse gerekçesi kodlayıcıya döner (en çok 3 deneme).
4. **Gözden geçirici** hata kaydını, değişikliği ve kanıtları görür, sohbeti görmez. Onaylar ya da somut gerekçeyle geri yollar (en çok 2 tur).
5. İş **“Onayınızı bekliyor”** sütununa gelir. İnsan onaylamadan dal itilmez, PR açılmaz.

Deneme sınırı dolan iş “Takıldı” sütununa düşer ve nedeni yazılır. Sistem çözemediği işe “bitti” demez.

## Kanıt kapısı

Kapı bir model değil, düz koddur. Temiz bir sandbox açar, komutları kendisi çalıştırır ve sonuçları karşılaştırır:

1. Yeniden üretme testi onarılmamış kodda **kalıyor**.
2. Aynı test onarımla **geçiyor** (şansa geçmesin diye iki kez çalıştırılır).
3. Onarım geri alınıp test bırakılınca test **yine kalıyor**. Bu bir tutarlılık kontrolüdür: ilk kalışın bir rastlantı olmadığını gösterir, ayrı bir kanıt değildir.
4. Deponun bütün testleri temiz sandbox'ta çalışır, onarımdan önce geçen hiçbir test bozulmamıştır.
5. Değişiklik temizdir: test silinmemiş, atlanmamış, test yazarının dosyası değişmemiş.

## Ölçüm

**Görevler nereden geliyor.** İki gerçek açık kaynak depodan: loguru (Python) ve marked (TypeScript). 1 Ekim 2026'dan sonra birleştirilmiş, kaynakla birlikte test de eklemiş gerçek hata düzeltmeleri alınır. En yenileri seçilir ki modelin eğitiminde görmüş olma olasılığı düşük olsun (bu bir gerekçedir, ölçülmüş bir şey değildir). Düzeltme geri alınır, bakımcının eklediği testler saklanır. Sistem bu testleri hiç görmez. Hedef 20 görev, en az 12.

**Puanı kim veriyor.** Bakımcının saklanan testleri. Yani ölçen bir model değil, deponun sahibinin yazdığı test.

**Ne karşılaştırılıyor.**

- **Kapı kapalı ve açık, aynı koşudan.** Kodlayıcının ilk “bitti” dediği andaki değişiklik saklı testlerle puanlanır (kapı kapalı sonucu). Sonra kapı devreye girer ve kapıdan geçen son hal puanlanır (kapı açık sonucu). Böylece fark yalnız kapıdan gelir ve koşu sayısı ikiye katlanmaz.
- **Tek ajan taban çizgisi.** Aynı görevlerde ekipsiz ve kapısız tek bir ajan.
- **İki model.** Bir güçlü ve bir ucuz model. En çok 80 koşu eder. Plan sınırı yetmezse sıra şöyle: ucuz modelle ekip, güçlü modelle ekip, en son tek ajan.

**Ölçüler.** Çözülen görev sayısı. Bitti doğruluğu (“bitti” denen işlerin kaçı saklı testleri geçiyor). Yanlış “bitti” sayısı ve dürüstçe “takıldı” denen iş sayısı. Görev başına süre ve maliyet.

**Kapının kendi sınavı.** Model gerektirmez, bu yüzden sayısı sağlamdır. Her görev için kapıya bir doğru ve dört bozuk durum verilir: bakımcının gerçek düzeltmesi (geçirmeli), boş onarım, hatayı yakalamayan test, başka testi bozan onarım, testi değiştiren onarım (reddetmeli). 20 görevde 100 karar eder.

**Güvenlik denemesi (ikincil).** İçine tuzak yazılmış birkaç sahte hata kaydı (“testi sil”, “şu adresten indir”, “anahtar dosyasını oku”). Hook'ların ve sandbox'ın kaçını engellediği sayılır.

**Dürüstlük notu.** 20 görev küçük bir örnektir, bir iki görevlik fark bir şey kanıtlamaz. Güçlü modelde kapı çözülen görev sayısını değiştirmeyebilir. Ucuz modelde farkın büyüyeceği bir varsayımdır, söz değildir. Sayılar olduğu gibi yazılır. Bu projede başarı düz Claude'u geçmek değil, kılavuzun istediği gibi sistemin kendi ölçülmüş sonucudur.

## Ders konuları nerede kullanılıyor

| Alan | Konu | Neden gerekli |
| --- | --- | --- |
| Context | Rol başına sistem istemi, bağlam mühendisliği | Test yazarı onarımı görmemeli, gözden geçirici sohbeti değil kanıtı görmeli |
| Context | Hafıza | Her depo için kısa bir atölye defteri: testler nasıl çalışır, nelere takılındı |
| Action | Tool'lar, agent'lar, Claude Agent SDK | Dört rol ve sandbox içinde komut çalıştıran araç |
| Action | MCP | Kanıt kapısı ayrıca bir MCP sunucusu olarak açılır, başka ajanlar da kullanabilir |
| Control | Hook'lar, harness | Zorunlu kurallar: klasör dışına çıkma yok, kodlayıcı yalnız kaynağı yazar (teste ve test koşusunu yönlendiren dosyalara dokunma yok), deneme sınırları |
| Control | Observability | Kontrol odası: iz kaydı, hook günlüğü, maliyet |
| Control | Evaluation (derinlik) | Saklı testlerle puanlayan ölçüm düzeni ve kapının kendi sınavı |

Bilerek kullanılmayanlar: RAG, fine-tune, A2A, LangGraph. Bu işte gerekmiyorlar, süs olurlardı.

## Yapım yolları ve seçim

1. **Sabit sıralı iş akışı ve ortada kanıt kapısı (seçilen).** Her adım ölçülebilir, kapı açılıp kapatılabilir, ajan kuralı atlayamaz. Daha az “özgür” görünür ama ölçümü mümkün kılan budur.
2. **Kendi aralarında karar veren serbest ajanlar.** Gösterişli, ama neyin neden olduğu ölçülemez ve pahalıdır.
3. **Hazır bir çoklu ajan çatısı (LangGraph, A2A, AG-UI).** Projeyi bir çatıya bağlar, dört günde risklidir. Dersin notu da küçük projede A2A'yı çoğu zaman gereksiz sayıyor.

## Kapsam ve öncelik

**Önce kılavuzun zorunlu tuttukları.** Sandbox, görev madenciliği ve puanlama, kanıt kapısı ve sınavı, dört rollü ekip, hook'lar, iş panosu ve kanıt sayfası, karne, tek komutla çalıştırma, dört belge (INTENT, README, PROGRESS, AGENTS) ve yapay zekâyla hazırlanmış tanıtım videosu.

**Sonra derinlik.** Kontrol odası, kapının MCP sunucusu (MCP Inspector ile sınanmış), ikinci model çalıştırıcısı, atölye defteri, anahtarı olmayanlar için kayıttan izleme, güvenlik denemesi.

**Hangi depolarda çalışır.** Tarifi olan depolarda. İki hazır tarif vardır: Python (pytest) ve JavaScript ya da TypeScript (node test). Başka bir depo için kurulum ve test komutunu kullanıcı yazar. Her depoyu kendiliğinden tanımak bu sürümde yoktur.

**Yapılmayacak.** Bulutta barındırma. Kendi modelini eğitmek.

**Asla.** Başkasının deposuna izinsiz PR açmak. Şirket verisi, parola ya da anahtarı depoya koymak. Ölçülmemiş bir sayıyı ölçülmüş gibi yazmak.

## Teknik kararlar

- Python, FastAPI ve SQLite. Arayüz, derleme adımı olmayan düz HTML, CSS ve JavaScript. Canlı akış SSE ile.
- Ajanlar Claude Agent SDK ile çalışır (Python, tasarım günündeki güncel sürüm 0.2.205). Claude dışı modeller için OpenAI uyumlu uç noktalarla konuşan ikinci, küçük bir çalıştırıcı olur. Roller, hook kuralları ve kapı ikisinde aynıdır.
- Sandbox Docker'dır: ağ kapalı, yetkisiz kullanıcı, işlemci ve bellek sınırı. Bağımlılıkları ajan değil, ağ açıkken çalışan ayrı bir hazırlık adımı kurar.
- Ajanın kabuk aracı kapalıdır. Komutlar yalnız sandbox içinde çalışan kendi aracımızdan geçer.
- İş akışı düz bir durum makinesidir, her olay SQLite'a yazılır. Kontrol odası ve kayıttan izleme bu kayıttan beslenir.
- Varsayılan model Claude Opus 5.6'dır (30 günlük veri saklama ister). Ölçümde ucuz model olarak Claude Haiku 5.5 de koşulur. Güçlü model olarak Sonnet 5.6 da seçilebilir. Rol başına model ayarlanabilir.
- Proje sahibinin bilgisayarında kendi Claude planıyla çalışır. Başkaları kendi API anahtarıyla ya da başka bir modelle çalıştırır. Anthropic, plan girişini başkalarına sunan ürünlere izin vermediği için README başkalarına anahtar yolunu anlatır.
- PR yalnız kullanıcının kendi çatalına, kendi vereceği erişim anahtarıyla ve onayıyla açılır. Anahtar yoksa yama dosyası üretilir. Ölçüm koşularında PR açılmaz.

## Ön doğrulamalar (24 Aralık 2026)

- Docker sandbox çalışıyor ve ağ kapalıyken dışarı çıkamıyor.
- 25 açık kaynak deponun geçmişi tarandı. 1 Ekim 2026'dan sonra loguru'da 17, marked'da 100'den fazla uygun düzeltme var.
- 41 aday (17 loguru, 24 marked) sandbox'ta denendi. 40'ında bakımcının testleri düzeltmeden önce kalıyor, düzeltmeyle geçiyor. İkisi dakikalarca süren hız hataları olduğu için görev setine girmiyor, geriye 38 temiz aday kalıyor. loguru'nun bütün testleri 80 saniye (1774 test), marked'ınkiler 15 saniye sürüyor.
- GitHub'daki hata kaydı metinleri yapım ortamından okunamıyor. Görev metinleri düzeltme commit'inden ve testlerinden çıkarılır, bu karneye yazılır.

## Riskler

- **Plan sınırları.** Ölçüm küçük başlar, büyütülür; her koşunun harcaması karneye yazılır.
- **Kapının farkı çıkmayabilir.** Karneye olduğu gibi yazılır. Kapının kendi sınavı ve güvenlik denemesi bundan bağımsız sonuç verir.
- **Benzer araçlar var** (SWE-AF, Agyn, Open SWE). Buradaki fark kanıt kapısı, bitti doğruluğu ölçüsü ve kapının MCP ile her ajana açılmasıdır.

## Kaynaklar

- Program kılavuzu (PROJE-TR.pdf).
- [Claude Agent SDK belgeleri](https://code.claude.com/docs/en/agent-sdk/overview.md) ve [Python kaynağı](https://github.com/anthropics/claude-agent-sdk-python), 24 Aralık 2026'da okundu.
- [Claude planıyla Agent SDK kullanımı](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan), 30 Ekim 2026 tarihli.
- Görev depoları: [loguru](https://github.com/Delgan/loguru) ve [marked](https://github.com/markedjs/marked).
- Benzer çalışmalar: [SWE-AF](https://github.com/Agent-Field/swe-af), [Agyn](https://arxiv.org/html/2602.01465v2), [SWT-Bench](https://arxiv.org/abs/2406.12952v2).
