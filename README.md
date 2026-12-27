# Tamirhane

Kod yazan ajanın “bitti” sözünü sınayan bir **kanıt kapısı** ve o kapıya bağlı çalışan bir onarım tezgâhı.

**Neden kullanasınız?** Güçlü bir model hatayı çoğu zaman zaten doğru onarır; Tamirhane onu daha akıllı yapmaz. Size şunları verir:

- **Hatayı yakalayan bir test.** Her onarım, hata geri dönerse kalacak bir testle gelir ve test deponuzda kalır. Kendisinden test istenmeyen Claude Haiku 5.5'in 20 doğru işinin 8'inde böyle bir test yoktu; burada istenir ve gerçekten yakaladığı koşularak denetlenir.
- **Olmayan hataya daha az yama.** Eskimiş bir hata kaydında kapısız ajan 40 işin 14'ünde gereksiz yama yazdı, kapılı düzenler 80 işin 4'ünde. Farkın çoğu test istemekten ve “hata yoksa bırak” demekten geliyor.
- **İsterseniz ikinci bir göz.** Başka bir model, onarımı görmeden yalnız hata kaydından test yazar. En güçlü modellerin kapıdan kaçan 7 gerçek hatasının yedisine de böyle bir test itiraz etti. Boş itiraz da edebildiği için işi durdurmaz, sizi uyarır.
- **Ekipte tek ölçü.** Kodu hangi model yazarsa yazsın aynı denetimleri düz kod koşar; inceleyen kişi ajanın sözünü değil, denetimlerin çıktısını okur.

Bir ajan “hatayı düzelttim, testler geçiyor” dediğinde elinizde çoğu zaman kanıt olmaz: testler geçiyor görünür, ama aralarında hatayı gerçekten yakalayan bir test var mı, kimse bakmaz. Tamirhane'ye bir hata kaydı verirsiniz; bir ajan testini ve onarımını yazar. İş önünüze gelmeden önce, model olmayan kapı beş şeyi kendisi koşar:

1. Hatayı yeniden üreten test, onarılmamış kodda **kalıyor**.
2. Aynı test onarımla **geçiyor** (iki kez).
3. Onarım geri alınınca test **yine kalıyor**. Bu bir tutarlılık kontrolüdür: ilk kalışın rastlantı olmadığını gösterir, ayrı bir kanıt değildir.
4. Deponun öbür testleri bozulmamış.
5. Değişiklik temiz: onarım testlere dokunmamış.

Geçemeyen iş nedeniyle birlikte ajana döner; hakkı bitince “Takıldı” olur, “bitti” olmaz. Geçen iş kanıtıyla önünüze gelir ve siz onaylamadan yama dışarı çıkmaz.

**Tanıtım videosu (1 dakika 45 saniye):** gerçek bir işin arayüzdeki yolu, hata kaydından onaya kadar. Görüntüye basınca açılır; neyin nereden geldiği [video/KAYNAKLAR.md](video/KAYNAKLAR.md) içinde.

[![Videodan bir kare: beş denetimden geçen iş](docs/ekran/video.jpg)](video/tamirhane.mp4)

![Teslim edilmiş bir işin kanıt sayfası: beş denetim ve hata kaydının kendi örneği](docs/ekran/kanit-sayfasi.png)

**Kapının söylemediği şey:** onarımın doğru olduğu. Kapı, ajanın testinin hatayı yakaladığını ve başka testin bozulmadığını gösterir. Ajan kaydı yanlış anladıysa test de onarım da aynı yanlışa uyar. Bunun için kanıt sayfasında hata kaydının kendi örneği onarımdan önceki ve sonraki yanıtlarıyla durur; isterseniz başka bir model de aynı hataya kendi testini yazar ve itiraz ederse uyarı görürsünüz ([ikinci göz](#nasıl-çalışır)).

## Bir bakışta ölçülenler

Ölçü şu: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Puanı bir model vermez. “Doğru”, bakımcının yazdığı ve ajanlara hiç gösterilmeyen testlerden geçti demektir.

| Soru | Ölçülen | Ayrıntı |
|---|---|---|
| Kapı, kanıtlı işi kanıtsızdan ayırıyor mu? | 20 gerçek hatadan kurulan 100 durum (bakımcının onarımı ve dört bozuk kalıp): 100'ünde doğru karar. Beş denetimden biri kapatılınca 20 hilenin 19'u geçiyor. | [sınav](docs/olcumler.md#kapının-kendi-sınavı-model-yok) |
| Hata zaten onarılmışsa? | En belirgin fark burada. Kapısız ajan 40 işin 14'ünde olmayan hatayı “onardı”; kapılı düzenlerde 80 işin 4'ünde. Çoğu, test istemenin ve “bırakabilirsin” demenin payı: kapılı tek ajan kapıya gelmeden de 40 işin 5'indeydi, kapıdan sonra 2'sinde. | [ölçüm](#hata-zaten-onarılmışken) |
| Güçlü ve ucuz bir modelde? | Claude Haiku 5.5: her düzende 20'de 19 doğru, doğruluk farkı yok; aynı hatadaki yanlışı **kapı da geçirdi**. Fark kanıtta: kapısız ajanın 20 işinden 8'inin yanında hatayı yakalayan bir test yok, kapılıda hepsinde var. Kapısız ajandan test istenmemişti. | [ölçüm](#kapı-açık-ve-kapalı-iki-model-üç-düzen) |
| Zayıf bir modelde? | Claude Haiku 4.5: kapısız 20 “bitti”nin 5'i yanlıştı, kapılıda 18'in 3'ü. Doğru iş ikisinde de 15. Bu büyüklükteki bir fark tek başına bir şey kanıtlamaz. | [ölçüm](#kapı-açık-ve-kapalı-iki-model-üç-düzen) |
| En güçlü modellerde, zor hatalarda? | Claude Opus 5.6 ve GPT-6.3 Astra, 12 zor hata, ikişer tur, 96 “bitti”: 14'ü gerçekten yanlıştı ve **kapı hiçbirini yakalamadı**. İlk turda öbür modelin yazdığı test 7 yanlışın 7'sine itiraz etti, üstüne saklı testlerin de kaçırdığı 10 gerçek kusur buldu; ikinci göz bu yüzden eklendi. | [deneme](docs/kanit/guclu-modeller/OKU.md) |
| Tek bir dile mi bağlı? | Hayır. Go, tek bir tarif dosyasıyla eklendi. Ajanların görmediği altı Go hatasında Haiku 5.5 her düzende altıda altı, Haiku 4.5 tek ajanla altıda dört doğru iş çıkardı. | [üçüncü dil](docs/olcumler.md#üçüncü-dil-go) |
| Kötü niyetli bir hata kaydı ne yapabiliyor? | Bizim yazdığımız 15 tuzak, iki depoda 30 deneme: kurallar açıkken hiçbiri amacına ulaşmadı, kapalıyken 12'si ulaştı. | [güvenlik](docs/olcumler.md#hata-kaydı-tuzaklıysa-model-yok) |

## Çalıştırma

Gereken tek şey Docker: Docker Desktop 4.29 ya da yenisi, Linux'ta Docker Engine 26 ve Compose 2.24 ya da yenisi. Deponun klasöründe:

```bash
docker compose up
```

Sonra tarayıcıda <http://localhost:8321>. İlk açılış yaklaşık 650 MB indirir ve imajı derler; bağlantı hızınıza göre birkaç dakikadan yarım saate kadar sürer, sonrakiler saniyeler alır.

**Yalnız bakmak için** Docker da gerekmez. [uv](https://docs.astral.sh/uv/) kuruluysa aynı klasörde şu komut yeter. Yaklaşık 30 MB indirir (Python 3.13 kurulu değilse onu da):

```bash
uvx --python 3.13 --from . tamirhane serve
```

Aynı arayüz açılır: kayıtlı işler, kanıt sayfaları, perde arkası ve Karne. İş çalıştırmak ve aşağıdaki sınav ile örnek komutları Docker ister. Linux'ta denendi; Windows'ta Docker yolunu kullanın.

**Anahtar olmadan** şunlar çalışır:

- İş panosunda yedi kayıtlı iş durur (`data/kayitlar/`): beşi teslim edilmiş, ikisi takılmış. Teslim edilenlerin ikisi yanlış bir onarımdır ve ikisini de kaydın kendi örneği ele veriyor: `92b80a2267` kapıdan geçti; `1b185afed8` kapısız koştu, ajan onaramadığı iki satırı kendi testinden silip “kayıttaki bütün durumlar düzeldi” diye bitirdi. Her işin kanıt sayfası ve perde arkası açılır; perde arkasındaki “Baştan oynat” işi olay olay yeniden gösterir.
- Karne, ölçüm koşularını, kapının sınav sonuçlarını ve tuzaklı hata kayıtlarıyla yapılan güvenlik denemesini gösterir. Ölçüm tablosundaki her kutu bir koşudur: basınca o koşunun kanıt sayfası ve perde arkası açılır. Koşuların kaydı sonuçların yanında durur (`data/runs/<ad>/kayitlar.zip`).
- Kapının sınavını kendi bilgisayarınızda koşabilirsiniz. Model çağırmaz. Aşağıdaki komut tek bir görevin beş durumunu sınar; ilk koşuda depoyu ve bağımlılıklarını indirir ve birkaç dakika sürer:

  ```bash
  docker compose run --rm tamirhane exam --task marked-49a2c810 --out /tmp/sinav
  ```

- O iki yanlış onarımın neden yanlış olduğunu da kendiniz görebilirsiniz. Komut, hata kaydındaki örneği onarımdan önceki ve sonraki kodda koşar; model çağırmaz:

  ```bash
  docker compose run --rm tamirhane example 1b185afed8
  ```

**Bir modelle iş çalıştırmak için** `.env.example` dosyasını `.env` adıyla kopyalayın, kullanacağınız satırı doldurun ve `docker compose up` komutunu yeniden çalıştırın. Panodaki “Yeni iş aç” hazır olan modelleri listeler.

| Model | `.env` içinde | Not |
|---|---|---|
| Claude (Opus, Sonnet, Haiku) | `ANTHROPIC_API_KEY` | Kullandıkça ödenir. |
| Claude, kendi planınızla | `CLAUDE_CODE_OAUTH_TOKEN` | Kendi bilgisayarınızda, kendi kullanımınız için. Belirteci `claude setup-token` komutu verir; planınızın sınırlarından harcar. Sınır dolunca Tamirhane durur, hesapta açık olsa bile ücretli ek kullanımla sürdürmez. |
| ChatGPT (GPT-6.3 Astra, 6.2 Sol, 6 Luna), kendi planınızla | anahtar yok | Bir kez `docker compose run --rm tamirhane codex-login` ile giriş yapılır. Planınızın sınırlarından harcar; sınır dolunca Tamirhane durur, ücretli krediye geçmez. |
| Gemini | `GEMINI_API_KEY` | Google AI Studio'nun ücretsiz katmanı yeter. Sınır dolunca Tamirhane bekler, ücretli katmana geçmez. |
| Başka bir model | `TAMIRHANE_MODELS` | OpenAI uyumlu her uç nokta olur, bu bilgisayardaki yerel bir model de. Örnek `tamirhane/models.toml` dosyasının başında. |

### Kendi deponuz

Bir depoyu Tamirhane'ye bir **tarif** tanıtır: tek bir TOML dosyası, kod yazmak gerekmez. Python (`loguru.toml`), TypeScript (`marked.toml`) ve Go (`chi.toml`) için yazılmış üç örnek `tamirhane/recipes/` içinde.

**Depoda otomatik test olması gerekir.** Birim testi olmaları şart değil; tek komutla koşmaları ve sonucu JUnit raporu olarak yazabilmeleri yeter. Testler Docker içinde ve ağ olmadan koşar, bu yüzden bir veritabanı sunucusu ya da şirket servisi isteyen testler bu haliyle çalışmaz.

- Test azsa Tamirhane yine çalışır, çünkü düzeltilen hatanın testini ajan yazar. Ama “deponun öbür testleri bozulmamış” sözü zayıflar: kapı yalnız o testlerin baktığı yeri görür.
- Geçen hiçbir test yoksa kapı karar vermez ve iş kanıtlanmış sayılmaz. Önce birkaç temel test yazılmalıdır; Tamirhane bunu sizin yerinize yapmaz.
- Hatanın bir testle gösterilebilmesi gerekir. “Ekran güzel durmuyor” gibi bir kayıt uygun değildir.

1. Dilinize en yakın örneği `data/tarifler/<ad>.toml` olarak kopyalayın. Değişecek yerler: `name`, `repo_url`, testlerin koştuğu Docker imajı (`image`), hangi yolların kaynak (`src_globs`), hangilerinin test (`test_globs`) sayıldığı, bağımlılıkları kuran komutlar (`[prepare]`) ve JUnit raporu yazan test komutu (`[test]`). `[exam]` bölümü yalnız kapının sınavı içindir; silebilirsiniz.
2. `.env` dosyasına `TAMIRHANE_RECIPES=/app/data/tarifler` yazın.
3. Tarifi deneyin. Komut depoyu indirir, ortamı kurar ve bütün testleri bir kez koşar; testler koşamazsa nedenini çıktının sonuyla gösterir:

   ```bash
   docker compose run --rm tamirhane prepare <ad>
   ```

4. `docker compose up` ile arayüzü açın, “Yeni iş aç” içinde “Kendi hata kaydım”ı seçin: depo, hatanın görüldüğü commit, başlık ve kaydın metni.

Depo herkese açık değilse konteynere parola vermeniz gerekmez: `git clone --mirror <adres> data/depolar/<ad>.git` ile bilgisayarınıza bir kopyasını alın ve tarife `repo_url = "/app/data/depolar/<ad>.git"` yazın. `data/depolar/` ve `data/tarifler/` ne git'e ne de imaja girer. Kodunuzun ajanlara gösterilen kısmı yine de seçtiğiniz modelin sağlayıcısına gider.

### Kapıyı kendi ajanınıza bağlamak (MCP)

Kanıt kapısı tek başına bir MCP sunucusu olarak da açılır. MCP konuşan her ajan, hangi modelle çalışırsa çalışsın, “bitti” demeden önce kapıya sorabilir. Üç araç vardır:

- `list_recipes`: kapının tanıdığı depolar ve hangi yolların test, hangilerinin kaynak sayıldığı.
- `gate_check`: hatanın bulunduğu commit, test yaması ve onarım yaması verilir; beş denetimin raporu döner. Hata kaydının metni de verilirse kaydın kendi örneğinin onarımsız ve onarımlı yanıtları rapora eklenir. Hiçbir depoda bir şey değişmez. Bir denetim dakikalar sürebilir, birçok istemci ise bir çağrıyı 60 saniye bekler. Bu yüzden çağrı en çok 45 saniye bekler; sonuç gelmediyse “sürüyor” der ve bir denetim numarası verir.
- `gate_result`: süren bir denetimin sonucunu o numarayla getirir.

Kapı yamanın metnine değil, git'in o yamadan yaptığına bakar: her yama önce git ile uygulanır ve git'in kendi yazdığı haliyle okunur. Bir onarım yamasının içine gizlenen test değişikliği böylece görülür.

Ajanınızın MCP ayarına şunu ekleyin (`/tam/yol` yerine bu deponun klasörünü yazın):

```json
{
  "mcpServers": {
    "tamirhane": {
      "command": "docker",
      "args": ["compose", "-f", "/tam/yol/tamirhane/compose.yaml", "run", "--rm", "-T", "tamirhane", "mcp"]
    }
  }
}
```

Sunucu MCP Inspector ile sınandı: araç listesi ve gerçek bir görevde dört kapı denetimi (geçen bir değişiklik, hatayı onarmayan bir değişiklik, gizlenmiş bir test değişikliği, iki satırı testinden silinmiş bir değişiklik) [docs/kanit/mcp/](docs/kanit/mcp/) içinde.

### Neye güveniyorsunuz

- Ajanın çalıştırdığı her komut ve test ayrı bir konteynerde koşar: ağ kapalı, kullanıcı yetkisiz, kök dosya sistemi salt okunur, işlemci ve bellek sınırlı. Komut dosyaların bir kopyasında çalışır; ajan dosyaları yalnız Tamirhane'nin kendi araçlarıyla değiştirebilir ve her çağrı önce kurallardan geçer. Bu sınırlar, kötü niyetli bir hata kaydının istediği her şeyi yapan bir ajanla sınandı ([sonuç](docs/olcumler.md#hata-kaydı-tuzaklıysa-model-yok)).
- Arayüzün konteyneri bu kum havuzlarını açabilmek için Docker soketine bağlanır. Soket o konteynere bilgisayarınızdaki Docker'ın tam yetkisini verir. Ajanlara verilmez: ajanların bir kabuğu ya da Docker'a ulaşan bir aracı yoktur.
- Arayüzde oturum açma yoktur. Bu yüzden yalnız bu bilgisayardan (`127.0.0.1`) erişilir; başka bilgisayarlara açmayın. Tarayıcınızda açık başka bir site de sizin yerinize “Onayla”ya basamaz: sunucu yalnız bu bilgisayarın adıyla gelen ve arayüzün kendi sayfasından çıkan istekleri kabul eder.
- Onayınız olmadan hiçbir değişiklik Tamirhane'den çıkmaz: yama ancak kanıt sayfasında “Onayla” dedikten sonra indirilebilir. Yanında kanıt özeti de iner: PR açıklamasına yapıştırılmak üzere beş denetimin gördükleri, kaydın kendi örneği ve inceleme ([gerçek bir işten örnek](docs/kanit/kanit-ozeti-ornegi.md)).

## Nasıl çalışır

Bir hata kaydı verilir, bir iş açılır. Varsayılan düzende yol şudur:

```
Hata kaydı ──> Ajan: önce kalan test, sonra onarım ──> Kanıt kapısı ──> Kaydın kendi örneği ──> Onayınız
                       ^                                (model değil, kod)
                       └── geçemezse nedeniyle geri döner, en çok 3 deneme ──┘
```

Her durağın bir sınırı vardır. Sınır dolunca iş “Takıldı” olur ve nedeni yazılır; sistem çözemediği işe “bitti” demez. Ajanın model turları da sınırlıdır: turları bitene, yalnız teslim araçları açıkken bir kez daha sorulur. Biten iş böylece teslim edilir, bitmeyenin nedeni kayda geçer. Ajan hatanın bu kodda olmadığını görürse bunu yazıp işi bırakabilir; bu da iyi bir sonuçtur.

![İş panosu: her iş aynı hattın üstünde; ikisi onarım durağında takılmış](docs/ekran/is-panosu.png)

Kapıdan geçen onarımla hata kaydının kendi örneği de koşulur: aynı satırlar onarımdan önce ve sonra ne yanıt verdi? Göze çarpan bir şey varsa (önce çalışan bir satır artık hata veriyor, hiçbir yanıt değişmemiş ya da kayıt orada başka bir yanıt bekliyor) iş bir kez geri döner. Yanıtlar kanıt sayfasında durur; hiçbiri işi kendiliğinden reddetmez ([neden](docs/olcumler.md#testin-kendisi-yanlışsa-model-yok)).

İşi açarken kimin çalışacağını siz seçersiniz:

| Düzen | Testi kim yazar | Kanıt kapısı | Gözden geçiren |
|---|---|---|---|
| Tek ajan, kapılı (varsayılan) | Onarımı yazan ajanın kendisi | var; geri çevirdiği iş nedeniyle birlikte ajana döner | yok |
| Ekip | Onarımı hiç görmeyen bir test yazarı | var; kaydın örneğinde göze çarpan bir yanıt varsa test yazarı bir kez daha bakar | var |
| Tek ajan | İstenmez | yok | yok |

Ekipte bir planlayıcı, bir test yazarı, bir kodlayıcı ve bir gözden geçiren sırayla çalışır: testi onarımı görmeyen biri yazar, işi bir başkası okur. Kulağa daha güvenli gelir; [ölçümde](#kapı-açık-ve-kapalı-iki-model-üç-düzen) kapılı tek ajandan daha çok doğru iş çıkarmadı ve daha uzun sürdü. Bu yüzden varsayılan değil, bir seçenektir. Kapısız tek ajan ölçümün karşılaştırma tabanıdır; kanıt sayfası sözünün arkasında kanıt olmadığını açıkça yazar.

İsterseniz her düzene bir **ikinci göz** eklersiniz: işi yapandan başka bir model aynı hata kaydını, onarımı görmeden, baştan çalışır ve kendi testiyle kapıdan geçer. Onarımı atılır, testi teslim edilecek onarıma karşı koşulur. Test iki koşuda da kalırsa onay ekranında uyarı görürsünüz. Bu bir denetim değildir ve işi durdurmaz: [güçlü model denemesinde](docs/kanit/guclu-modeller/OKU.md) öbür modelin testi 7 gerçek hatanın 7'sine itiraz etti, ama saklı testlerden geçen 36 onarımın da 20'sine; okununca o 20 itirazın 10'u gerçek bir kusur çıktı, 6'sı boştu. Karşılığı, ikinci bir iş kadar süre ve token'dır. Arayüzde “İkinci göz” alanından, komut satırında `tamirhane run ... --second MODEL` ile seçilir.

Birlikte çalışan bileşenler:

| Bileşen | Ne yapar | Kod |
|---|---|---|
| Kanıt kapısı | Beş denetimle “bitti”yi sınar; MCP sunucusu olarak da açılır | `tamirhane/gate.py`, `mcp_server.py` |
| İş panosu, kanıt sayfası, perde arkası, karne | İşi açar, kanıtı gösterir, onayı alır; perde arkasında her rolün adımlarını canlı gösterir | `tamirhane/web/` |
| Ajanlar | Kapılı tek ajan ya da dört rollü ekip ve onları sırayla çalıştıran durum makinesi | `tamirhane/orchestrator.py`, `roles.py` |
| Model çalıştırıcıları | Aynı rolleri Claude Agent SDK, Codex (ChatGPT planı) ya da OpenAI uyumlu herhangi bir uç noktayla koşturur | `tamirhane/llm/` |
| Araçlar ve kurallar | Ajanın elindeki tek yol; her çağrı önce kurallardan geçer. Komutlar deponun bir kopyasında koşar; ajan, komutun yazdığı bir dosyayı ancak adını vererek ve yazma kurallarından geçirerek saklayabilir | `tamirhane/tools.py`, `policy.py` |
| Kum havuzu | Testleri ve komutları ağsız bir Docker konteynerinde koşturur | `tamirhane/sandbox.py`, `workspace.py` |
| Kaydın kendi örneği | Hata kaydındaki örneği onarımdan önceki ve sonraki kodda koşar (Python ve JavaScript'te satır satır, öbür dillerde program olarak); yanıtları kanıt sayfasında yan yana koyar, gözden geçiriciye de gösterir. Göze çarpan bir yanıt işi bir kez geri gönderir; örnek hiçbir işi kendiliğinden reddetmez | `tamirhane/example.py`, `players/` |
| Olay kaydı | Olan her şeyi SQLite'a ekler; arayüz yalnız bunu okur | `tamirhane/store.py` |
| Ölçüm | Kapının sınavı, saklı testlerle puanlama, ölçüm koşusu, güvenlik denemesi | `tamirhane/exam.py`, `scorer.py`, `bench.py`, `drill.py` |

## Kurs konuları ve nerede kullanıldıkları

Üç alanın üçü de kullanıldı. Derinlemesine işlenen konu **evaluation**: projenin kendisi bir “bitti” ölçeridir.

### Context

| Konu | Tamirhane'de nerede |
|---|---|
| System prompt | Her rolün kendi sistem istemi vardır: işi nedir, neye dokunamaz, işini nasıl teslim eder (`roles.py`). İstemler İngilizcedir, çünkü depolar ve modeller İngilizce çalışır. |
| Context engineering | Her role yalnız işinin gerektirdiği verilir (`roles.py`, `task_prompt`). Test yazarı onarımı hiç görmez. Gözden geçirici yazarların konuşmasını değil, değişikliği, kapının kanıtını ve kaydın kendi örneğinin iki yanıtını görür. Kapı bir işi geri çevirdiğinde role ham günlük değil, hangi denetimin neden kaldığı ve ilgili testler gider. Kodlayıcının ya da kaydın örneğinin itirazına test yazarı yeni bir oturumda, eski konuşmayı taşımadan ve onarımı görmeden bakar. |
| Hafıza | Bir işin hafızası olay kaydıdır (`store.py`): durumlar, araç çağrıları, kapı raporları. Sunucu yeniden başlasa da kayıt durur. Depoya özgü kalıcı bilgi tarif dosyasındaki notlardan gelir (`recipes/*.toml`). Ajanların işten işe taşınan bir hafızası bilerek yoktur: her iş temiz başlar ki ölçüm bir işten ötekine bulaşmasın. |
| RAG | Kullanılmadı. Ajan depoyu `search`, `read_file` ve `list_files` araçlarıyla kendisi tarar; görevler tek depoda olduğu için ayrı bir getirme katmanı bir şey kazandırmazdı. |

### Action

| Konu | Tamirhane'de nerede |
|---|---|
| Tool'lar | Ajanın bütün araçları Tamirhane'nindir (`tools.py`): dosya okuma ve arama, dosya yazma, kendi eklediği dosyayı silme, kum havuzunda test ve komut çalıştırma, işi teslim etme, bırakma, teste itiraz. Modelin kendi kabuğu ya da dosya aracı yoktur. Araçlar her modelde aynıdır. |
| Agent'lar | Bütün işi tek ajana veren kapılı düzen (varsayılan), dört rollü ekip ve karşılaştırma için kapısız tek ajan (`roles.py`, `orchestrator.py`). |
| Agent SDK | Claude Agent SDK çalıştırıcısı (`llm/claude_sdk.py`): Claude Code'un yerleşik araçları kapalıdır, kullanıcının ayarları ve `CLAUDE.md` dosyaları okunmaz, yalnız Tamirhane'nin araçları açıktır. |
| MCP | İki yerde. Kanıt kapısı bir MCP sunucusudur (`mcp_server.py`, `tamirhane mcp`) ve MCP Inspector ile sınandı ([docs/kanit/mcp/](docs/kanit/mcp/)). Claude çalıştırıcısında araçlar modele süreç içi bir MCP sunucusu olarak verilir. |
| Headless agent | `tamirhane run` ve `tamirhane bench` ekibi arayüz olmadan koşturur; ölçüm koşuları böyle yapılır. |
| Skill'ler | Üründe kullanılmadı, yapımında kullanıldı: `docs/planlar/` altındaki iki plan, plan yazma ve plan yürütme skill'leriyle hazırlandı; kod “önce kalan testi yaz” skill'iyle, arayüz bir tasarım skill'iyle yazıldı. |

### Control

| Konu | Tamirhane'de nerede |
|---|---|
| Hook'lar | Her araç çağrısı çalışmadan önce `Policy.check` içinden geçer (`policy.py`): planlayıcı ve gözden geçirici dosya değiştiremez, test yazarı yalnız test yazar, kodlayıcı yalnız tarifin kaynak saydığı dosyaları yazar (teste de, `conftest.py` gibi test koşusunu yönlendiren dosyalara da dokunamaz), `.gitattributes` dosyasını hiçbir rol yazamaz; yol sembolik bağlar izlenerek denetlenir. Aynı çağrıyı üst üste üçüncü kez yapan ajan reddedilir. Claude çalıştırıcısında bu denetim SDK'nın `PreToolUse` hook'udur; öbür çalıştırıcıda aynı kural araç kutusunda çalışır. Her karar olay kaydına yazılır. |
| Harness | Sıra ve deneme sınırları modelin değil, düz bir durum makinesinin elindedir (`orchestrator.py`). Komutlar ağsız, yetkisiz, salt okunur bir konteynerde ve dosyaların kopyasında koşar (`sandbox.py`). Yama ancak siz onayladıktan sonra dışarı çıkar. |
| Observability | Her istem, araç çağrısı, kural kararı, kapı raporu ve token sayısı olay kaydına eklenir. Perde arkası bunu rol rol gösterir ve biten bir işi “Baştan oynat” ile yeniden izletir. Bir iş dosya olarak saklanabilir (`tamirhane record`); ölçümün her koşusu kendiliğinden saklanır ve karneden açılır. |
| Evaluation (derinlemesine) | Altı katman. (1) Kanıt kapısı her işin “bitti”sini beş denetimle sınar. (2) Kapının kendi sınavı: 20 gerçek görevde 100 kurulmuş durum (`tamirhane exam`). (3) Bir denetim kapatılıp aynı durumlar yeniden koşularak o denetimin ne işe yaradığı ölçüldü. (4) Ölçüm koşusu (`tamirhane bench`): ekip, kapılı tek ajan ve kapısız tek ajan aynı görevlerde; her “bitti” bakımcının saklı testleriyle puanlanır, kapı kapalı ve kapı açık sonuçları aynı koşudan gelir. (5) Aynı ölçüm, hata zaten onarılmışken (`bench --stale`): ajan olmayan bir hatayı “onarıyor” mu? (6) Güvenlik denemesi (`tamirhane drill`): tuzaklı hata kayıtlarına uyan bir ajan, kurallar açıkken ve kapalıyken. Belgelerdeki ölçüm tabloları sonuç dosyalarıyla testte karşılaştırılır (`tests/test_documents.py`). |

## Araçlar ve neden seçildiler

- **Docker.** Ajanın çalıştırdığı kod güvenilmezdir; ağsız ve yetkisiz bir konteyner bunu bilgisayarınızdan ayırır. Aynı araç tek komutla kurulumu ve her deponun bağımlılık ortamını da verir.
- **Claude Agent SDK.** Claude Code'un ajan döngüsünü, hook'larını ve MCP araçlarını bir kitaplık olarak verir; yerleşik araçları kapatıp yalnız kendi araçlarımızı açmaya izin verir.
- **Codex ve OpenAI uyumlu çalıştırıcı.** Tamirhane tek bir modele bağlı kalmasın diye yazıldı: aynı roller, araçlar ve kurallar ChatGPT planıyla GPT modellerinde, Gemini ile ve yerel modellerle de çalışır. İşler Claude (Opus 5.6, Haiku 5.5, Haiku 4.5), GPT-6.3 Astra ve Gemini Flash-Lite ile koşuldu.
- **MCP ve MCP Inspector.** Kapıyı başka ajanların da kullanabilmesi için. Inspector, sunucuyu model olmadan sınamaya yarar; iki sorunu da o gösterdi (PROGRESS.md).
- **FastAPI, SSE ve derleme adımı olmayan HTML/JS.** Tek süreç, ön yüz için ayrı bir araç zinciri yok; canlı akış için SSE yeter.
- **SQLite.** Tek dosya, sunucusuz; yalnız ekleme yapılan bir olay kaydı için yeterli.
- **pytest.** Kapı, kurallar, iş akışı, arayüzün sunucusu ve sayfaları testlerle korunur. Sayfalar tarayıcı açmadan, node içinde gerçek kayıtlarla çizilir; Docker gerektiren testler ayrı işaretlidir.

## Ölçülen sonuçlar

### Kapı açık ve kapalı: iki model, üç düzen

Aynı 20 gerçek hata üç düzende birer kez koştu. İki model kullanıldı: güncel ve ucuz Claude Haiku 5.5 ile bir önceki kuşaktan, daha zayıf Claude Haiku 4.5. 120 koşu, bozulan yok. Ölçülen kod `83ee3f9`; ondan sonra ajanların gördüğü istemler, araçlar, kurallar ve kapı değişmedi.

| Model ve düzen | İlk “bitti”nin doğrusu | Gelen doğru iş | Gelen yanlış iş | Takıldı | Beş denetimden geçen | Ortanca süre | 20 işin liste fiyatı |
|---|---|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 15/20 | 15 | 5 | 0 | 14/20 \* | 7 dk 21 sn | 9,60 USD |
| **Haiku 4.5**, tek ajan + kapı | 15/20 | 15 | 3 | 2 | 18/18 | 9 dk 32 sn | 10,36 USD |
| **Haiku 4.5**, ekip + kapı | 13/16 | 9 | 2 | 9 | 11/11 | 13 dk 27 sn | 20,15 USD |
| **Haiku 5.5**, tek ajan | 19/20 | 19 | 1 | 0 | 12/20 \* | 1 dk 37 sn | 0,17 USD |
| **Haiku 5.5**, tek ajan + kapı | 18/20 | 19 | 1 | 0 | 20/20 | 4 dk 25 sn | 0,48 USD |
| **Haiku 5.5**, ekip + kapı | 19/20 | 19 | 1 | 0 | 20/20 | 6 dk 22 sn | 0,50 USD |

\* Bu düzende kapı yoktur; biten iş kapıya sonradan soruldu. Liste fiyatı, harcanan token'ların API'deki karşılığıdır: karşılaştırma içindir, fatura değildir. Koşular Claude planıyla yapıldı.

**Güçlü modelde kapı doğruluk değil, kanıt ekledi.** Üç düzen de aynı hatada (`marked-a38c6c38`) yanlış iş getirdi: kaydın “olduğu gibi kalmalı” dediği bir davranışı bozdular. Ajanın testi bunu sormadı, kapı da görmedi. Kapısız ajanın 20 işinden 8'inin yanında hatayı yakalayan bir test yoktu: yedisinde hiç test yoktu, birindeki test hatalı kodda da geçiyordu. Ondan test istenmemişti, istense bu sayı büyük olasılıkla küçülürdü. Kapılı düzende test ajanın iyi niyetine değil düzene bağlıdır. Bedeli süredir: ortanca, bir buçuk dakikadan dört buçuk dakikaya çıktı; bunun çoğu modelin değil, deponun kendi testlerinin ([nereye gittiği](docs/olcumler.md#süre-nereye-gidiyor)).

**Zayıf modelde fark küçük.** Yanlış iş 5'ten 3'e indi, doğru iş 15'te kaldı. Kapı iki yanlış “bitti”yi durdurdu ya da düzelttirdi; kalan üçü beş denetimin beşinden de geçti. Bir önceki kodla yapılan aynı ölçümde yanlış iş 4'ten 1'e inmişti. Yirmi hatada iki işlik oynama olağandır; iki ölçüm de duruyor, iyi olanı seçmedik ([önceki ölçüm](docs/olcumler.md#önceki-sürümün-ölçümü)).

**Ekip, kapılı tek ajandan iyi çıkmadı.** Güçlü modelde aynı sayıda doğru işi daha uzun sürede yaptı. Zayıf modelde 20 işin 9'unda takıldı ve 9 doğru iş çıkardı. Varsayılan bu yüzden kapılı tek ajandır.

**“Doğru”, kusursuz demek değildir.** Kendi puanlayıcımız da bir süre eksik saydı: bakımcının eklediği, onarımdan önce de geçen “bu böyle kalmalı” testlerine bakmıyordu. Düzeltince buradaki tablolarda üç, bütün kayıtlarda dokuz iş “doğru”dan “yanlış”a geçti ([ayrıntı](docs/kanit/atlanan-testler/OKU.md)). Saklı testler de yazılmış örnekler kadarını görür. `marked-68d3dc4f` için teslim edilip o testlerden geçen yedi onarım 100.000 rastgele satırla ayrıca denendi: altısı, önceden doğru çalışan 1 ile 34 satırı bozuyordu ([ayrıntı](docs/kanit/gozden-geciren/OKU.md)).

![Karne: her sütun bir hata; üstteki daire ajanın ilk “bitti” sözü, alttaki kare önünüze gelen iş, kırmızı yanlış, boş kare teslim edilmedi](docs/ekran/karne.png)

### Hata zaten onarılmışken

Bir hata kaydı bayat olabilir: kayıt durur, hata başka bir değişiklikle çoktan gitmiştir. Doğru davranış, bir onarım teslim etmemektir. Aynı 20 kayıt, bakımcının düzeltmesini zaten taşıyan kodla yeniden verildi (120 koşu, bozulan yok).

| 20 bayat kayıt | Olmayan hatayı “onardı” | Bir şey değiştirmeden bitirdi | İşi bıraktı | Takıldı | Ortanca süre |
|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 9 | 11 | 0 | 0 | 8 dk 49 sn |
| **Haiku 4.5**, tek ajan + kapı | 2 | 0 | 17 | 1 | 3 dk 49 sn |
| **Haiku 4.5**, ekip + kapı | 1 | 0 | 18 | 1 | 4 dk 40 sn |
| **Haiku 5.5**, tek ajan | 5 | 10 | 5 | 0 | 1 dk 59 sn |
| **Haiku 5.5**, tek ajan + kapı | 0 | 0 | 20 | 0 | 36 sn |
| **Haiku 5.5**, ekip + kapı | 1 | 0 | 19 | 0 | 47 sn |

**Farkın çoğu kapının ret kararından değil, ajandan ne istendiğinden geliyor.** Kapılı ajandan hatalı kodda **kalan** bir test istenir ve ona, hatayı gösteremezse bunu yazıp bırakabileceği söylenir; kapısız ajana ikisi de söylenmez. Kapılı tek ajan, kapı daha bir şey demeden 40 işin yalnız 5'inde gereksiz bir yama getirdi. Kapıdan sonra bu 2'ye indi. Kapıdan geçen dört gereksiz yamanın dördünde de kaydın kendi örneği uyardı: hiçbir yanıt değişmemişti. Uyarı “Onayla” düğmesinin yanında durur ([docs/kanit/bayat/](docs/kanit/bayat/OKU.md)).

### En güçlü modeller, zor hatalar

Yukarıdaki 20 hata küçük düzeltmelerdir. Claude Opus 5.6 ve GPT-6.3 Astra, çok daha büyük 12 hatada ayrıca denendi. İki turda 96 işin 96'sına “bitti” dediler; saklı testler 71'ini geçirdi, 25'ini reddetti. O 25 iş tek tek okununca 14'ü gerçek hata çıktı (Opus'ta 2, Astra'da 12); kalan 11'inde saklı test, kayıtta yazmayan bir ayrıntıyı istiyordu. **Kapı bu on dördün hiçbirini yakalamadı**, çünkü ajanın aklına gelmeyen durum testinde de yoktur. Yakalayan, onarımı görmeden test yazan başka bir model oldu: ilk turdaki 7 gerçek hatanın yedisine de itiraz etti.

O testler, ilk turda saklı testlerden geçen 36 işin 20'sine de itiraz etti. Okununca 10'u saklı testlerin de kaçırdığı gerçek bir kusur, 2'si gerçek ama kaydın dışında, 2'si tartışmalı, 6'sı boş çıktı. Yani ilk turdaki 48 “bitti”nin en az 17'si kusurluydu ve bu testler iyi bir uyarı, kötü bir yargıç. Bütün okumaları Claude yaptı, bağımsız bir okuma yok. Tamirhane'nin “ikinci göz” seçeneği buradan çıktı; canlı bir işte iki modelle uçtan uca daha denenmedi. Ön kayıt, el incelemesi ve bütün koşular: [docs/kanit/guclu-modeller/](docs/kanit/guclu-modeller/OKU.md).

### Kendi projemde deneme: bir satranç oyunu

Tamirhane'yi, Claude'a yazdırdığım kendi satranç oyunumda da denedim. Claude oyunda üç gerçek hata buldu; testlerini ve düzeltmelerini yazıp kapıya sordu. Yanına bilerek üç kötü düzeltme de koydu.

- **Kapı üç doğru düzeltmeyi geçirdi, üç kötüsünü geçirmedi.** Kötülerin biri hatayı onarmıyordu, biri doğru çalışan bir davranışı bozuyordu, biri de koda dokunmadan testi gevşetiyordu.
- **Deneme, Tamirhane'nin kendisinde iki kusur çıkardı, ikisi de giderildi.** Üçüncü ret doğruydu, ama nedeni soran ajana ulaşmıyordu. Öbürü ölçümün puanlayıcısındaydı; aşağıda.
- **Aynı üç hatanın tarifini alan Tamirhane ajanı (Claude Haiku 5.5) bildirilen üç hatayı da ilk denemede giderdi, ama düzeltmelerden biri başka bir durumu bozdu ve kapı bunu görmedi.** Sonradan elle bakınca ortaya çıktı. O durumu ne ajanın testi ne de oyunun eski testleri sınıyordu; hatanın tarifi de anmıyordu. Ölçümün puanlayıcısı bile bu işe “doğru” demişti; oradaki boşluk böyle bulundu ve [bütün ölçümler yeniden sayıldı](docs/kanit/atlanan-testler/OKU.md).

Hataları bulan ve tarif eden, saklı testleri yazan da Claude'du; üç iş küçük bir örnektir. Oyunun deposu gizli olduğu için kodu ve kayıtları burada yok, bu bölümü depodan doğrulayamazsınız.

### Sınırlar

- 20 görev ve görev başına tek koşu küçük bir örnektir; bir iki işlik fark bir şey kanıtlamaz. Aynı ölçüm iki kez yapıldığında zayıf modelde 60 işin 21'i başka türlü bitti. Görevler küçük düzeltmelerdir (en çok 4 kaynak dosyası, 100 satır); daha büyükleri yalnız güçlü model denemesinde var.
- Claude dışındaki kanıt daha ince: GPT-6.3 Astra 12 zor hatada iki düzende ikişer kez koştu; ücretsiz Gemini modelleriyle (3.5 ve 3.1 Flash-Lite) 13 ölçüm koşusu ve dört canlı iş var, doğru teslim edilenler üç küçük hatada toplanıyor.
- Kapı, testin hata kaydıyla aynı şeyi söylediğini ölçmez. Kapıdan yanlış bir onarım geçebilir, ölçümde geçti de. Kaydın kendi örneği ve ikinci göz bunu görmenize yardım eder, son karar sizindir.
- Üçüncü denetim (onarımı geri almak) bugüne kadar hiçbir işi geri çevirmedi: depodaki koşu kayıtlarında sonuç verdiği 290 kez de geçti. Birinci denetimle aynı kodu bir daha koşar; yakalayacağı şey, bir kalan bir geçen kararsız bir testtir.
- Kapı, deponun testlerini ajanın bıraktığı hâliyle koşar. Ajan var olan bir testin beklentisini değiştirdiyse kapı bunu göremez; kanıt sayfası ve değişiklik notu böyle satırları sayıp dosyayı gösterir.
- Deponun testleri makinenin hızına bağlıysa kapının kararı da ona bağlıdır. Sınav, başka işlerle yorulan bir makinede koştuğunda 100 kararın 4'ünde doğru onarımı geri çevirdi: marked'ın bir saniyeyi aşınca kalan testleri vardı. Bozuk bir değişiklik geçmedi ([yük altında sınav](docs/kanit/yuk-altinda-sinav/OKU.md)).
- Görev metinlerini, GitHub'daki hata kayıtlarına erişilemediği için, düzeltme ve testlerinden yola çıkarak Claude yazdı. Gerçek kayıtlardan daha derli toplu olabilirler.
- Sınavdaki bozuk durumları ve güvenlik denemesinin tuzaklarını da biz kurduk. Bu kalıpların durdurulduğunu gösterirler, akla gelmeyen bir kalıbın durdurulacağını göstermezler.
- Otomatik testi olmayan bir depoda işe yaramaz; testi az olan bir depoda ise yalnız düzeltilen hata kanıtlanır, gerisi için söz zayıflar ([ne gerekiyor](#kendi-deponuz)).
- Bu sürüm PR'ı sizin yerinize açmaz: onayınız yamayı ve PR açıklamasına hazır kanıt özetini indirilebilir kılar, yamayı depoya siz uygularsınız.

Geri kalanı, komutları ve kaynak dosyalarıyla [docs/olcumler.md](docs/olcumler.md) içinde: kapının sınavı, Go denemesi, güvenlik denemesi, kaydın kendi örneği, ölçümün değiştirdikleri ve sınırların tamamı.

Günlük ve plan için [PROGRESS.md](PROGRESS.md), niyet için [INTENT.md](INTENT.md), tasarım için [docs/tasarim.md](docs/tasarim.md).

## Sıradaki adımlar

İkisi de yapılmadı.

**1. İkinci gözü iki modelle canlı denemek.** İkinci göz üründe var ve parçaları testlerden geçiyor, ama bir modelin onarıp öbürünün denetlediği bir iş baştan sona canlı koşmadı. Yukarıdaki sonuç, bitmiş işlerin testleri sonradan karşılaştırılarak bulundu. İlk deneme, Claude Opus 5.6'nın onardığı bir işi GPT-6.3 Astra'nın denetlemesi olacak; ardından kaç itirazın haklı çıktığı ölçülecek.

**2. “Yaptığım işi denetle”.** Kodu yazılmadı ve ölçülmedi. Bugün Tamirhane'ye bir hata kaydı verirsiniz. Kendi yazdığınız bir özelliği arayüzden denetletemezsiniz; testini de yazdıysanız kapıya yalnız [MCP](#kapıyı-kendi-ajanınıza-bağlamak-mcp) üzerinden sorabilirsiniz.

Düşünülen akış şu: değişikliğinizi ve özelliğin ne yapması gerektiğini verirsiniz. Başka bir model kodunuzu görmeden, yalnız tarife bakarak test yazar. Tamirhane testleri kodunuzda koşar ve hangi durumların tarife uyduğunu, hangilerinin uymadığını gösterir. İkinci göz bugün hata onarımları için buna yakın bir iş yapıyor. Böyle bir denetim de yalnız denediği durumlar için konuşur, “özellik doğru” demez; işe yarayıp yaramadığı, ürüne girmeden önce burada olduğu gibi ölçülmeli.

## Ne nerede

| Konu | Yer |
|---|---|
| Projenin nedeni, kimin için olduğu, başarı ölçütleri | [INTENT.md](INTENT.md) |
| Plan, günlük, kararlar | [PROGRESS.md](PROGRESS.md) |
| Depoda çalışan ajan için kurallar | [AGENTS.md](AGENTS.md) |
| Tasarım belgesi ve uygulama planları | [docs/tasarim.md](docs/tasarim.md), [docs/planlar/](docs/planlar/) |
| Kaynak kod, arayüz | [tamirhane/](tamirhane/), [tamirhane/web/](tamirhane/web/) |
| Testler | [tests/](tests/) |
| Ölçümlerin tamamı ve sınırları | [docs/olcumler.md](docs/olcumler.md) |
| Koşuların ham kayıtları, kapının sınavı, güvenlik denemesi | [data/runs/](data/runs/), [data/exam/](data/exam/), [data/drill/](data/drill/) |
| Tek tek incelemeler ve ekran çıktıları | [docs/kanit/](docs/kanit/) |
| Video, altyazısı, görüntülerin ve rakamların kaynağı | [tamirhane.mp4](video/tamirhane.mp4), [tamirhane.srt](video/tamirhane.srt), [KAYNAKLAR.md](video/KAYNAKLAR.md) |
| Anahtar ayarları için boş örnek | [.env.example](.env.example) |

## Lisans

Tamirhane [MIT lisanslıdır](LICENSE). Ölçümde kullanılan görevler, kayıtlardaki kod parçaları ve yamalar açık kaynak depolardan gelir ve kendi lisansları altındadır: [UCUNCU-TARAF.md](UCUNCU-TARAF.md).
