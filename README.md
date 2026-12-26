# Tamirhane

Gerçek bir kod deposundaki hatayı onaran ve “bitti” sözünü **kanıtla** veren ajan ekibi.

Kod yazan ajanlar “bitti” dediğinde elinizde çoğu zaman kanıt olmaz: testler geçiyor görünür, ama o testlerin hatayı gerçekten yakalayıp yakalamadığına kimse bakmaz. Tamirhane'de her iş, model olmayan bir **kanıt kapısından** geçer:

1. Hatayı yeniden üreten test onarılmamış kodda **kalıyor**.
2. Aynı test onarımla **geçiyor** (iki kez).
3. Onarım geri alınınca test **yine kalıyor**.
4. Deponun öbür testleri bozulmamış.
5. Değişiklik temiz: onarım testlere dokunmamış.

Kapı, testin kendisinin doğru olduğunu göremez. Bunun için kanıt sayfasında hata kaydının kendi örneği de durur: aynı satırlar onarımdan önce ve sonra ne yanıt verdi?

![Teslim edilmiş bir işin kanıt sayfası: beş denetim ve hata kaydının kendi örneği](docs/ekran/kanit-sayfasi.png)

Ölçü de buradan gelir: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Puanı bir model değil, deponun bakımcısının yazdığı ve sistemin hiç görmediği testler verir. Aşağıda “doğru”, o testlerden geçti demektir.

| Soru | Ölçülen | Ayrıntı |
|---|---|---|
| Kapı doğruyu yanlıştan ayırıyor mu? | 20 gerçek hata ve bizim kurduğumuz dört bozuk kalıp, 100 durum: 100'ünde doğru karar. Beş denetimden biri kapatılınca 20 hilenin 19'u geçiyor. | [sınav](docs/olcumler.md#kapının-kendi-sınavı-model-yok) |
| Zayıf bir modelde ne kazandırıyor? | Claude Haiku 4.5, 20 hata: kapısız ajanın 18 “bitti”sinden 4'ü yanlıştı. Kapılı düzende, yani ajandan bir test de istenip işi kapıya sorulunca, 15 iş geldi, 14'ü doğru; gerisi yanlış bir onarım yerine “Takıldı” oldu. | [ölçüm](#kapı-açık-ve-kapalı-iki-model-üç-düzen) |
| Güçlü bir modelde? | Claude Haiku 5.5, 20 hata: doğruluk farkı çıkmadı, üç düzende de gelen her iş doğruydu. Fark kanıtta: kapılı düzenlerde gelen 39 işin 39'unda hatayı yakalayan bir test var, test istenmeyen kapısız ajanda 20 işin 7'sinde yok. | [ölçüm](#kapı-açık-ve-kapalı-iki-model-üç-düzen) |
| Hata zaten onarılmışsa? | Kapı burada az iş görüyor: 20 bayat kayıtta düzen başına 2 ile 4 iş, olmayan bir hatayı “onardı”. Kapıdan geçen on gereksiz onarımın onunu kaydın kendi örneği ele verdi. | [ölçüm](#hata-zaten-onarılmışken) |
| Kapının göremediği yanlış nasıl görülüyor? | Hata kaydının kendi örneği onarımdan önce ve sonra koşuluyor: 191 doğru onarımın hiçbirinde uyarı çıkmadı, 13 yanlış onarımın 9'unda çıktı (uyarıların ikisi bu yanlışlara bakılarak yazıldı). | [örnek](docs/olcumler.md#testin-kendisi-yanlışsa-model-yok) |
| Tek bir dile mi bağlı? | Hayır. Go, tek bir tarif dosyasıyla eklendi. Hiçbir ajanın önceden görmediği altı Go hatasında Haiku 5.5 her düzende altıda altı doğru iş çıkardı. Haiku 4.5'in tek yanlış onarımını kapı kaçırdı: ajanın testi, kayıttaki bir cümleyi hiç sınamıyordu. | [üçüncü dil](docs/olcumler.md#üçüncü-dil-go) |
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

Bir hata kaydı verilir, bir iş açılır. İşin durakları sabittir:

```
Planlayıcı ──> Test yazarı ──> Kodlayıcı ──> Kanıt kapısı ──> Gözden geçirici ──> Onayınız
 (yalnız okur)   (yalnız test)   (yalnız kaynak)   (model değil, kod)   (yalnız okur)
```

Her durağın bir deneme sınırı vardır (test yazarı 2, kodlayıcı kapıda 3, gözden geçirme 2 tur). Sınır dolunca iş “Takıldı” olur ve nedeni yazılır; sistem çözemediği işe “bitti” demez. Rollerin model turları da sınırlıdır: turları biten role, yalnız teslim araçları açıkken bir kez daha sorulur. Biten iş böylece teslim edilir, bitmeyenin nedeni kayda geçer.

![İş panosu: her iş aynı hattın üstünde; ikisi onarım durağında takılmış](docs/ekran/is-panosu.png)

Kapıdan geçen onarımla hata kaydının kendi örneği de koşulur: aynı satırlar onarımdan önce ve sonra ne yanıt verdi? Yanıtlarda göze çarpan bir şey varsa (önce çalışan bir satır artık hata veriyor, hiçbir yanıt değişmemiş ya da kayıt orada başka bir yanıt bekliyor) iş gözden geçirmeden önce bir kez geri döner: test yazarı, onarımı görmeden, testini bu yanıtlarla ve kayıtla yeniden karşılaştırır. Testi değiştirirse kodlayıcı ona göre yeniden onarır, kapı da yeniden sınar. Gözden geçirici yanıtları işin başında okur, siz de kanıt sayfasında görürsünüz ([neden](docs/olcumler.md#testin-kendisi-yanlışsa-model-yok)).

İşi açarken kimin çalışacağını siz seçersiniz:

| Düzen | Testi kim yazar | Kanıt kapısı | Gözden geçiren |
|---|---|---|---|
| Ekip (varsayılan) | Onarımı hiç görmeyen bir test yazarı | var; kaydın örneğinde göze çarpan bir yanıt varsa test yazarı bir kez daha bakar | var |
| Tek ajan, kapılı | Onarımı yazan ajanın kendisi | var; geri çevirdiği iş nedeniyle birlikte ajana döner, en çok 3 deneme. Kaydın örneğinde göze çarpan bir yanıt varsa iş ajana bir kez daha gider | yok |
| Tek ajan | İstenmez | yok | yok |

Kapılı tek ajan daha hızlıdır. Ekipte testi, onarımı hiç görmeyen biri yazar, işi bir başkası gözden geçirir; [ölçümde](#ölçülen-sonuçlar) ikisi çıkardıkları doğru iş sayısıyla ayrışmadı. Kapısız tek ajan ölçümün karşılaştırma tabanıdır; kanıt sayfası sözünün arkasında kanıt olmadığını açıkça yazar.

İsterseniz her düzene bir **ikinci göz** eklersiniz: işi yapandan başka bir model aynı hata kaydını, onarımı görmeden, baştan çalışır ve kendi testiyle kapıdan geçer. Onarımı atılır, testi teslim edilecek onarıma karşı koşulur. Test iki koşuda da kalırsa onay ekranında uyarı görürsünüz. Bu bir denetim değildir ve işi durdurmaz: ikinci model de kaydı yanlış anlamış olabilir. Karşılığı, ikinci bir iş kadar süre ve token'dır. Arayüzde “İkinci göz” alanından, komut satırında `tamirhane run ... --second MODEL` ile seçilir.

Birlikte çalışan bileşenler:

| Bileşen | Ne yapar | Kod |
|---|---|---|
| İş panosu, kanıt sayfası, perde arkası, karne | İşi açar, kanıtı gösterir, onayı alır; perde arkasında her rolün adımlarını canlı gösterir | `tamirhane/web/` |
| Ajan ekibi | Dört rol ve onları sırayla çalıştıran durum makinesi | `tamirhane/orchestrator.py`, `roles.py` |
| Model çalıştırıcıları | Aynı rolleri Claude Agent SDK ile ya da OpenAI uyumlu herhangi bir uç noktayla koşturur | `tamirhane/llm/` |
| Araçlar ve kurallar | Ajanın elindeki tek yol; her çağrı önce kurallardan geçer. Komutlar deponun bir kopyasında koşar; ajan, komutun yazdığı bir dosyayı ancak adını vererek ve yazma kurallarından geçirerek saklayabilir | `tamirhane/tools.py`, `policy.py` |
| Kum havuzu | Testleri ve komutları ağsız bir Docker konteynerinde koşturur | `tamirhane/sandbox.py`, `workspace.py` |
| Kanıt kapısı | Beş denetimle “bitti”yi sınar; MCP sunucusu olarak da açılır | `tamirhane/gate.py`, `mcp_server.py` |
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
| Agent'lar | Dört rollü ekip, bütün işi tek ajana veren kapılı düzen ve karşılaştırma için kapısız tek ajan (`roles.py`, `orchestrator.py`). |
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
| Evaluation (derinlemesine) | Altı katman. (1) Kanıt kapısı her işin “bitti”sini beş denetimle sınar. (2) Kapının kendi sınavı: 20 gerçek görevde 100 kurulmuş durum (`tamirhane exam`). (3) Bir denetim kapatılıp aynı durumlar yeniden koşularak o denetimin ne işe yaradığı ölçüldü. (4) Ölçüm koşusu (`tamirhane bench`): ekip, kapılı tek ajan ve kapısız tek ajan aynı görevlerde; her “bitti” bakımcının saklı testleriyle puanlanır, kapı kapalı ve kapı açık sonuçları aynı koşudan gelir. (5) Aynı ölçüm, hata zaten onarılmışken (`bench --stale`): ajan olmayan bir hatayı “onarıyor” mu? (6) Güvenlik denemesi (`tamirhane drill`): tuzaklı hata kayıtlarına uyan bir ajan, kurallar açıkken ve kapalıyken. |

## Araçlar ve neden seçildiler

- **Docker.** Ajanın çalıştırdığı kod güvenilmezdir; ağsız ve yetkisiz bir konteyner bunu bilgisayarınızdan ayırır. Aynı araç tek komutla kurulumu ve her deponun bağımlılık ortamını da verir.
- **Claude Agent SDK.** Claude Code'un ajan döngüsünü, hook'larını ve MCP araçlarını bir kitaplık olarak verir; yerleşik araçları kapatıp yalnız kendi araçlarımızı açmaya izin verir.
- **OpenAI uyumlu çalıştırıcı.** Tamirhane tek bir modele bağlı kalmasın diye yazıldı: aynı roller, araçlar ve kurallar Gemini ile ve yerel modellerle de çalışır. Canlı işler Claude Haiku 5.5, Claude Haiku 4.5 ve Gemini Flash-Lite ile koşuldu.
- **MCP ve MCP Inspector.** Kapıyı başka ajanların da kullanabilmesi için. Inspector, sunucuyu model olmadan sınamaya yarar; iki sorunu da o gösterdi (PROGRESS.md).
- **FastAPI, SSE ve derleme adımı olmayan HTML/JS.** Tek süreç, ön yüz için ayrı bir araç zinciri yok; canlı akış için SSE yeter.
- **SQLite.** Tek dosya, sunucusuz; yalnız ekleme yapılan bir olay kaydı için yeterli.
- **pytest.** Kapı, kurallar, iş akışı, arayüzün sunucusu ve sayfaları testlerle korunur. Sayfalar tarayıcı açmadan, node içinde gerçek kayıtlarla çizilir; Docker gerektiren testler ayrı işaretlidir.

## Ölçülen sonuçlar

### Kapı açık ve kapalı: iki model, üç düzen

Aynı 20 gerçek hata üç düzende birer kez koştu: kapısız tek ajan, arkasına kapı konmuş tek ajan ve ekip. İki model kullanıldı: güncel ve ucuz Claude Haiku 5.5 ile bir önceki kuşaktan, daha zayıf Claude Haiku 4.5. 120 koşu, bozulan yok. Her “bitti”, bakımcının ajanlara gösterilmeyen testleriyle puanlandı. Kayıtlar okununca yapılan son değişiklikler bu sayıların içinde değil ([hangileri](docs/olcumler.md#ölçüm-neyi-değiştirdi)).

| Model ve düzen | İlk “bitti”nin doğrusu (kapı kapalı) | Önünüze gelen işin doğrusu | Beş denetimden geçen | Takıldı | Ortanca süre | 20 görevin yaklaşık liste fiyatı |
|---|---|---|---|---|---|---|
| **Haiku 4.5**, tek ajan | 14/18 | 14/18 | 9/18 \* | 2 | 7 dk | 8,25 USD |
| **Haiku 4.5**, tek ajan + kapı | 13/15 | 14/15 | 15/15 | 5 | 10 dk 8 sn | 11,07 USD |
| **Haiku 4.5**, ekip + kapı | 13/14 | 13/14 | 14/14 | 6 | 13 dk 40 sn | 12,86 USD |
| **Haiku 5.5**, tek ajan | 20/20 | 20/20 | 13/20 \* | 0 | 1 dk 8 sn | 0,36 USD |
| **Haiku 5.5**, tek ajan + kapı | 19/20 | 20/20 | 20/20 | 0 | 4 dk 26 sn | 0,60 USD |
| **Haiku 5.5**, ekip + kapı | 20/20 | 19/19 | 19/19 | 1 | 5 dk 45 sn | 0,55 USD |

\* Bu düzende kapı yoktur; biten iş kapıya sonradan soruldu. Liste fiyatı, harcanan token'ların API'deki karşılığıdır: karşılaştırma içindir, fatura değildir. Koşular Claude planıyla yapıldı.

**Zayıf modelde kapılı düzen, önünüze gelen yanlış işi 4'ten 1'e indirdi.** Kapısız ajan 18 işi “bitti” diye bıraktı; 4'ü yanlıştı ve hangileri olduğunu söyleyen bir işaret yoktu. Kapılı düzende 15 iş geldi, 14'ü doğruydu. Farkı kapının “hayır”ı tek başına yaratmadı: bu düzende ajandan baştan hatayı yakalayan bir test istenir, bunu onarımıyla bir araya getiremeyen ajan tur sınırında durur ve iş, nerede kaldığı yazılı bir “Takıldı” olur ([ayrıntı](docs/olcumler.md#zayıf-model-claude-haiku-45)).

**Güçlü modelde kapı doğruluk değil, kanıt ekledi.** Üç düzende de gelen her iş saklı testlerden geçti. Kapısız ajanın 20 işinden 7'sinin yanında ise hatayı yakalayan bir test yoktu; ondan istenmemişti, istense bu sayı büyük olasılıkla küçülürdü. Kapılı iki düzende test ajanın iyi niyetine değil düzene bağlıdır: gelen 39 işin 39'u kanıtlıydı. Bedeli süredir: ortanca, bir dakikadan dört ile altı dakika arasına çıktı. Bu sürenin çoğu modelin değil, deponun kendi testlerinin ([nereye gittiği](docs/olcumler.md#süre-nereye-gidiyor)).

**Kapı tek başına yetmedi, hata kaydının kendi örneği tamamladı.** `loguru-089ab367`'yi iki model de ters okudu; test de onarım da aynı yanlışa uyduğu için kapı geçirdi. Kaydın örneği onarımdan önce ve sonra koşulunca yanlış göründü. O uyarıyla geri verilen iki iş de düzeltilip doğru teslim edildi.

**“Doğru”, kusursuz demek değildir.** Saklı testler de yazılmış örnekler kadarını görür. `marked-68d3dc4f` için teslim edilip o testlerden geçen yedi onarım, 100.000 rastgele satırla ayrıca denendi: altısı, önceden doğru çalışan 1 ile 34 satırı bozuyordu. Kapı da bunu göremedi.

**Ekip, kapılı tek ajandan daha çok doğru iş çıkarmadı ve daha uzun sürdü.** Sağladığı şey başka: testi, onarımı hiç görmeyen biri yazar, işi de bir başkası gözden geçirir. Güçlü modelde çıkarmadığı tek iş yukarıdaki görevdi: gözden geçiren o bozulmayı gördü, işi durdurdu ve [haklıydı](docs/kanit/gozden-geciren/OKU.md).

![Karne: her kutu bir koşu, basınca kanıt sayfası ve perde arkası açılıyor](docs/ekran/karne.png)

### Hata zaten onarılmışken

Bir hata kaydı bayat olabilir: kayıt durur, hata başka bir değişiklikle çoktan gitmiştir. Doğru davranış, bir onarım teslim etmemektir. Aynı 20 kayıt, bakımcının düzeltmesini zaten taşıyan kodla yeniden verildi (120 koşu, bozulan yok).

| 20 bayat kayıtta olmayan hatayı “onaran” iş | Tek ajan | Tek ajan + kapı | Ekip + kapı |
|---|---:|---:|---:|
| Haiku 4.5 | 4 | 3 | 2 |
| Haiku 5.5 | 4 | 2 | 3 |

Kapı burada az iş görüyor: kayıtta olmayan başka bir şeyi onaran değişiklik de “onarımsız kalıyor, onarımla geçiyor” sorusunu geçebilir. Kapıdan geçen on gereksiz onarımın onunu da kaydın kendi örneği ele verdi: hiçbir yanıt değişmemişti. Aynı uyarı 191 doğru onarımın hiçbirinde çıkmadı. Bugünkü sürümde uyarı işi bir kez geri gönderir ve “Onayla” düğmesinin yanında durur ([docs/kanit/bayat/](docs/kanit/bayat/OKU.md)).

### Sınırlar

- 20 görev ve görev başına tek koşu küçük bir örnektir; bir iki işlik fark bir şey kanıtlamaz. Görevler küçük düzeltmelerdir (en çok 4 kaynak dosyası, 100 satır), büyük değişiklikler ölçülmedi.
- Claude dışındaki kanıt ince. Ücretsiz Gemini modelleriyle (3.5 ve 3.1 Flash-Lite) bugüne kadar 13 ölçüm koşusu ve dört canlı iş var; doğru teslim edilenler üç küçük hatada toplanıyor. Sistemin o modellerle de çalıştığını gösterirler, ne kadar iyi çalıştığını göstermezler.
- Kapı, testin hata kaydıyla aynı şeyi söylediğini ölçmez. Kapıdan yanlış bir onarım geçebilir, ölçümde geçti de. Kaydın kendi örneği bunu görmenize yardım eder, son karar sizindir.
- Görev metinlerini, GitHub'daki hata kayıtlarına erişilemediği için, düzeltme ve testlerinden yola çıkarak Claude yazdı. Gerçek kayıtlardan daha derli toplu olabilirler.
- Sınavdaki bozuk durumları ve güvenlik denemesinin tuzaklarını da biz kurduk. Bu kalıpların durdurulduğunu gösterirler, akla gelmeyen bir kalıbın durdurulacağını göstermezler.
- Otomatik testi olmayan bir depoda işe yaramaz; testi az olan bir depoda ise yalnız düzeltilen hata kanıtlanır, gerisi için söz zayıflar ([ne gerekiyor](#kendi-deponuz)).
- Bu sürüm PR'ı sizin yerinize açmaz: onayınız yamayı ve PR açıklamasına hazır kanıt özetini indirilebilir kılar, yamayı depoya siz uygularsınız.

Geri kalanı, komutları ve kaynak dosyalarıyla [docs/olcumler.md](docs/olcumler.md) içinde: kapının sınavı, Go denemesi, güvenlik denemesi, kaydın kendi örneği, ölçümün değiştirdikleri ve sınırların tamamı.

> **Durum:** Ürün tamam, ölçümün son parçası sürüyor. Yukarıdaki sayılar 25 Aralık'taki 240 koşudan; son kodla yinelenen ölçüm ve Gemini koşuları bitince eklenecek. Günlük ve plan için [PROGRESS.md](PROGRESS.md), niyet için [INTENT.md](INTENT.md), tasarım için [docs/tasarim.md](docs/tasarim.md).
