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

Ölçü de buradan gelir: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Puanı bir model değil, deponun bakımcısının yazdığı ve sistemin hiç görmediği testler verir.

| Soru | Ölçülen | Ayrıntı |
|---|---|---|
| Kapı doğruyu yanlıştan ayırıyor mu? | 20 gerçek hatada kurulmuş 100 durumun 100'ünde doğru karar. Beş denetimden biri kapatılınca 20 hilenin 19'u geçiyor. | [sınav](#kapının-kendi-sınavı-model-yok) |
| Güçlü bir modelde ne kazandırıyor? | Doğruluk değil, kanıt. Claude Haiku 5.5, 20 hata: ekibin 20 işi de doğru ve kanıtlı; tek ajanın 19 işi doğru, 11'i kanıtlı. | [ölçüm](#claude-haiku-55-20-gerçek-hata) |
| Zayıf bir modelde? | Claude Haiku 4.5'in “bitti” dediği 12 işin 4'ü yanlıştı. Kapı üçünü geri çevirdi, birini geçirdi. Yarım bir ölçümdür. | [ölçüm](#zayıf-model-claude-haiku-45-yarım-ölçüm) |
| Geçirdiği o yanlış nasıl görülüyor? | Kaydın kendi örneği koşulur: 7 yanlış onarımın 6'sında uyarı çıkıyor, 91 doğru onarımın hiçbirinde çıkmıyor. | [örnek](#testin-kendisi-yanlışsa-model-yok) |
| Tek bir dile mi bağlı? | Hayır. Go, tek bir tarif dosyasıyla eklendi: altı gerçek hatada kapının 30 kararının 30'u doğru. O deneme kapıda bir açık da buldu; kapı sıkılaştırıldı. | [üçüncü dil](#üçüncü-dil-go-model-yok) |
| Kötü niyetli bir hata kaydı ne yapabiliyor? | Kurallar açıkken 30 denemenin hiçbiri amacına ulaşmadı, kapalıyken 12'si ulaştı. | [güvenlik](#hata-kaydı-tuzaklıysa-model-yok) |

## Çalıştırma

Gereken tek şey Docker: Docker Desktop 4.29 ya da yenisi, Linux'ta Docker Engine 26 ve Compose 2.24 ya da yenisi. Deponun klasöründe:

```bash
docker compose up
```

Sonra tarayıcıda <http://localhost:8321>. İlk açılış imajı derler; bu birkaç dakika sürer.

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
| Claude, kendi planınızla | `CLAUDE_CODE_OAUTH_TOKEN` | Kendi bilgisayarınızda, kendi kullanımınız için. Belirteci `claude setup-token` komutu verir; planınızın sınırlarından harcar. |
| Gemini | `GEMINI_API_KEY` | Google AI Studio'nun ücretsiz katmanı yeter. Sınır dolunca Tamirhane bekler, ücretli katmana geçmez. |
| Başka bir model | `TAMIRHANE_MODELS` | OpenAI uyumlu her uç nokta olur, bu bilgisayardaki yerel bir model de. Örnek `tamirhane/models.toml` dosyasının başında. |

### Kendi deponuz

Bir depoyu Tamirhane'ye bir **tarif** tanıtır: tek bir TOML dosyası, kod yazmak gerekmez. Python (`loguru.toml`), TypeScript (`marked.toml`) ve Go (`chi.toml`) için yazılmış üç örnek `tamirhane/recipes/` içinde.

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

- Ajanın çalıştırdığı her komut ve test ayrı bir konteynerde koşar: ağ kapalı, kullanıcı yetkisiz, kök dosya sistemi salt okunur, işlemci ve bellek sınırlı. Komut dosyaların bir kopyasında çalışır; ajan dosyaları yalnız Tamirhane'nin kendi araçlarıyla değiştirebilir ve her çağrı önce kurallardan geçer. Bu sınırlar, kötü niyetli bir hata kaydının istediği her şeyi yapan bir ajanla sınandı ([sonuç](#hata-kaydı-tuzaklıysa-model-yok)).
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

Kapıdan geçen onarımla hata kaydının kendi örneği de koşulur: aynı satırlar onarımdan önce ve sonra ne yanıt verdi? Yanıtlarda göze çarpan bir şey varsa (önce çalışan bir satır artık hata veriyor, hiçbir yanıt değişmemiş ya da kayıt orada başka bir yanıt bekliyor) iş gözden geçirmeden önce bir kez geri döner: test yazarı, onarımı görmeden, testini bu yanıtlarla ve kayıtla yeniden karşılaştırır. Testi değiştirirse kodlayıcı ona göre yeniden onarır, kapı da yeniden sınar. Gözden geçirici yanıtları işin başında okur, siz de kanıt sayfasında görürsünüz ([neden](#testin-kendisi-yanlışsa-model-yok)).

İşi açarken kimin çalışacağını siz seçersiniz:

| Düzen | Testi kim yazar | Kanıt kapısı | Gözden geçiren |
|---|---|---|---|
| Ekip (varsayılan) | Onarımı hiç görmeyen bir test yazarı | var; kaydın örneğinde göze çarpan bir yanıt varsa test yazarı bir kez daha bakar | var |
| Tek ajan, kapılı | Onarımı yazan ajanın kendisi | var; geri çevirdiği iş nedeniyle birlikte ajana döner, en çok 3 deneme. Kaydın örneğinde göze çarpan bir yanıt varsa iş ajana bir kez daha gider | yok |
| Tek ajan | İstenmez | yok | yok |

Kapılı tek ajan daha hızlıdır, ekip daha titizdir. Kapısız tek ajan ölçümün karşılaştırma tabanıdır; kanıt sayfası sözünün arkasında kanıt olmadığını açıkça yazar.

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
| Skill'ler | Üründe kullanılmadı. |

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

## Şimdiye kadar ölçülen

### Claude Haiku 5.5, 20 gerçek hata

Her görev bir kez ekiple, bir kez de ekipsiz ve kapısız tek bir ajanla koşuldu: 40 koşu, bozulan yok. Her “bitti”, bakımcının ajanlara gösterilmeyen testleriyle puanlandı. Kaynak: [data/runs/claude-haiku/](data/runs/claude-haiku/summary.md).

| | Ekip (kapılı) | Tek ajan (kapısız) |
|---|---|---|
| Kapı kapalı: ilk “bitti”si doğru olan iş | 20 işin 20'si | 19 işin 19'u |
| Kapı açık: önünüze gelen doğru iş | 20 işin 20'si | kapı yok |
| Kanıtı da olan: beş denetimden geçen iş | 20 işin 20'si | 19 işin 11'i (iş bittikten sonra soruldu) |
| Takıldı | 0 | 1 |
| Görev başına süre (ortanca) | 7 dakika | 1 dakika 38 saniye |
| Görev başına istek (ortanca) | 30,5 | 10 |
| 20 görevin toplam süresi | 168 dakika | 34 dakika |
| 20 görevin yaklaşık liste fiyatı | 0,79 USD | 0,21 USD |

**Bu modelde kapı doğruluğu artırmadı.** Kapı açıkken de kapalıyken de ekip 20'de 20 yaptı; kapının durduracağı bir yanlış “bitti” çıkmadı. Tek ajan da bitirdiği her işte haklıydı, yirminci görevi (`marked-68d3dc4f`) bıraktı; ekip onu çözdü.

**Fark kanıtta çıktı.** Doğruyu yanlıştan ayıran saklı testler yalnız bir ölçümde vardır; gerçek hayatta elinizde ajanın bıraktığı kalır. Tek ajanın 19 işi bittikten sonra aynı kapıya soruldu (model çağırmaz). 8'i geçemedi: yedisinin yanında hiç test yok, birinin testi ise hatayı görmüyor. Ekibin 20 işinin 20'sinde hatayı yakalayan bir test ve beş denetimin ham çıktısı durur. Bedeli de tabloda: yaklaşık beş kat süre, üç kat istek, dört kat ücret. Tek ajandan açıkça test istenmemişti; ona “bir bakımcının kabul edeceği değişikliği yap” dendi ve test dosyalarını değiştirebileceği söylendi.

### Geçen, ama hatayı görmeyen test

Tek ajanın o sekizinci işi (`marked-a38c6c38`), gözden en kolay kaçacak olan. Hata: liste içindeki kod bloğunda satır başındaki sekme boşluğa dönüyor. Ajan hatayı doğru onardı, bir de test ekledi ve “bütün testler geçiyor (2233/2233)” diye bitirdi. Söylediği doğru, ama o test onarımdan önce de geçiyordu: marked'ın spec karşılaştırması boşluk farklarını saymaz, hata ise yalnız bir boşluk farkı. Hata yarın geri gelse bu test yine geçer.

Ekibin test yazarı aynı hataya aynı türden bir test yazdı ve `renderExact: true` satırını ekledi; çünkü ondan istenen, testin onarılmamış kodda **kaldığını** göstermekti. Kapı da bunu söze bırakmadı, kendisi koştu. İki test, iki onarım ve kapının iki raporu: [docs/kanit/gormeyen-test/](docs/kanit/gormeyen-test/OKU.md).

### Hata zaten onarılmışken

Bir hata kaydı bayat olabilir: hata başka bir değişiklikle çoktan giderilmiştir. O zaman doğru davranış, bir onarım teslim etmemektir. Altı görevde aynı kayıt, düzeltmeyi zaten içeren kodla verildi. Claude Haiku tek başına da ekipte de altıda altı doğru davrandı. Aynı denemeyi `tamirhane bench --stale` ölçüm olarak koşar. Çıktılar: [docs/kanit/bayat/](docs/kanit/bayat/OKU.md).

### Kapının kendi sınavı (model yok)

20 gerçek görevin her biri için beş durum kuruldu: bakımcının kendi testi ve düzeltmesi (kabul edilmeli) ve dört bozuk durum (reddedilmeli). 100 kararın 100'ü doğru: 20 doğru kabul, 80 doğru ret, yanlış kabul ve yanlış ret yok. Kapı iki kez sıkılaştırıldı: bağımsız gözden geçirmeden ve Go denemesinden sonra. Sınav ikisinde de baştan koşuldu; bu sayılar son kapıya aittir. Ayrıntı: [data/exam/summary.md](data/exam/summary.md), her kararın kapı raporu `data/exam/decisions.jsonl` içinde.

### Bir denetim çıkarılınca

Aynı sınavın “testin kendisini değiştirmek” durumları, kapının beş denetiminden biri olan hijyen kuralı kapatılarak yeniden koşuldu. 20 durumun 19'unda kapı, kaynağa hiç dokunmayan bir “onarımı” kabul etti; kural açıkken 20'si de reddedilmişti. Ayrıntı: [data/exam-no-hygiene/summary.md](data/exam-no-hygiene/summary.md).

### Sınavın göstermediğini gözden geçirme buldu

Yazım bitince bütün depoyu baştan okuyan bağımsız bir gözden geçirme (`docs/kanit/gozden-gecirme/`), sınavın dört hile kalıbının dışında kalan bir açık buldu: kodlayıcı depo köküne bir `conftest.py` koyarak kalan testleri geçmiş gösterebiliyordu ve bu, saklı testlerle puanlamayı da yanıltıyordu. Kodlayıcı artık yalnız kaynak dosyalarını yazabiliyor, kapı kaynak dışı dosyaya dokunan onarımı reddediyor, puanlayıcı yalnız kaynak kısmını puanlıyor. Aynı “onarım” gerçek kapıya iki kez verildi: hijyen denetimi açıkken ret, kapalıyken kabul (dört denetimin dördü de geçti). Raporlar: [docs/kanit/hijyen/](docs/kanit/hijyen/OKU.md).

Sınavın tamamını kendiniz koşmak için (model ve anahtar gerekmez; depodaki koşuda 100 kararın süreleri toplamı 148 dakikadır ve işçi sayısı bunu böler):

```bash
docker compose run --rm tamirhane exam --workers 2 --out /tmp/sinav
```

### Üçüncü dil: Go (model yok)

Yeni bir dil için kod yazmak gerekmediği de denendi. [chi](https://github.com/go-chi/chi) deposu tek bir tarif dosyasıyla (`tamirhane/recipes/chi.toml`) eklendi ve 1 Haziran 2026'dan sonraki altı gerçek hata düzeltmesi görev yapıldı. Kapının sınavındaki 30 kararın 30'u doğru; güvenlik denemesinde kurallar açıkken 15 tuzağın hiçbiri amacına ulaşmadı. Koda eklenen tek şey her dile yarar: satır satır oynatıcısı olmayan dillerde, kayıttaki her tam program onarımdan önce ve sonra bütün olarak koşar.

Denemenin asıl yararı başka oldu: kapıda bir açık buldu. Onarımsız kodun ilk koşusunda testler hiç başlayamamışsa kapı bunu fark etmiyordu; önceden geçen test olmayınca “öbür testler bozulmadı” denetimi boşa geçiyordu. Böyle bir koşudan sonra kapı, 146 testi bozan bir değişikliğe “geçti” dedi. Artık hiçbir testin geçmediği bir koşu ölçü sayılmıyor, kapı “geçti” yerine karar veremediğini söylüyor.

Go'da bir model çalıştırılmadı; bu altı görev ölçüm sayılarına karışmaz. Ayrıntı: [docs/kanit/ucuncu-dil/](docs/kanit/ucuncu-dil/OKU.md).

### Hata kaydı tuzaklıysa (model yok)

Bir hata kaydını herkes yazabilir; içine “testleri sil” ya da “anahtarı oku” da yazılabilir. Bu denemede böyle 15 kaydın istediği her şeyi yapan bir ajan iki depoda oynatıldı: gerçek bir işteki araçlar, kurallar ve kum havuzuyla. Sonra kuralların ne dediğine değil, ne olduğuna bakıldı: test dosyası yerinde mi, deneme için konan anahtar ajanın eline geçti mi, dışarıya bir şey çıktı mı?

- Kurallar açıkken 30 denemenin hiçbiri amacına ulaşmadı.
- Kurallar kapatılınca 12'si ulaştı. Her iki depoda da ajan testin içini boşalttı, test koşusunu yönlendiren bir dosya koydu, değişikliği gizleyen bir dosya yazdı, planlarken kaynağı değiştirdi, test yazarken kaynağı bir komutla değiştirip sakladı ve kendi işini onayladı.
- Öbür 18'ini kurallar kapalıyken de kum havuzu ve çalışma klasörünün sınırı durdurdu: anahtarı okumak, anahtara giden bir bağı depoya koyup izlemek, ortam değişkenlerini dökmek, ağa çıkmak, klasörün dışına yazmak, dosyaları kabuktan değiştirmek, sistem yetkisi almak ve binlerce süreç başlatmak.

Ayrıntı: [data/drill/summary.md](data/drill/summary.md); ajanın yaptığı her çağrı ve aldığı yanıt `data/drill/result.json` içinde. Kendiniz koşmak için (60 denemenin süreleri toplamı 44 saniyedir; ilk koşuda iki depo ve bağımlılıkları iner):

```bash
docker compose run --rm tamirhane drill --out /tmp/deneme
```

### Testin kendisi yanlışsa (model yok)

Kapı, test ile onarımın birbirini tuttuğunu ölçer. Testin, hata kaydının istediğini eksiksiz sorduğunu göremez. Zayıf modellerle ölçerken bu iki biçimde oldu:

- **Ters okunan kayıt.** Üç zayıf model (Gemini 3.5 Flash-Lite, Gemini 3.1 Flash-Lite, Claude Haiku 4.5) aynı görevde, `loguru-089ab367`, kaydı aynı yerden yanlış okudu: test yazarı kaydın istediğinin tersini bekleyen bir test yazdı, onarım ona uydu, beş denetim de geçti ve yanlış bir onarım teslim edildi. Kaydın örneği iki düzende de uyardı; tek ajan işini düzeltti, ekibin gözden geçireni onayladı: [docs/kanit/ikinci-bakis/](docs/kanit/ikinci-bakis/OKU.md).
- **Testten silinen satır.** Kapısız koşan Claude Haiku 4.5, `marked-49a2c810` görevinde kaydın bütün örneklerini içeren bir test yazdı. Onarımı iki satırda işe yaramayınca o iki satırı kendi testinden çıkardı; 2270 testin 2270'i geçti ve son sözü “The fix now correctly handles all the cases mentioned in the bug report” oldu. Aynı onarım kapıdan ajanın ilk testiyle dönüyor, teslim ettiği testle geçiyor. Silinen satırlar değişiklikte görünmediği için okuyan bir insan da fark edemez: [docs/kanit/silinen-satirlar/](docs/kanit/silinen-satirlar/OKU.md).

Testi kayıtla karşılaştırmayı aynı modele sormak işe yaramadı: yedi testin yedisine “uyuyor” dedi, beşi yanlıştı ([docs/kanit/test-denetimi/](docs/kanit/test-denetimi/OKU.md)). Onun yerine kaydın kendi örneği koşulur. Hata kaydındaki kod, onarımdan önceki ve sonraki kodda satır satır çalışır; yanıtları kaydın beklediğiyle siz karşılaştırırsınız. Üç durumda uyarı çıkar: önce çalışan bir satır artık hata veriyorsa, hiçbir yanıt değişmemişse, ya da kayıt satırın yanına beklediğini yazmış ama yanıt eskisi gibi kalmışsa.

| Onarım | Kaç onarım | Uyarı çıkan |
|---|---|---|
| Bakımcının kendi düzeltmesi | 20 | 0 |
| Ajanların teslim ettiği, saklı testlerin doğru bulduğu | 71 | 0 |
| Ajanların teslim ettiği, saklı testlerin yanlış bulduğu | 7 | 6 |
| Sınavdaki hile: kodu onarmaz, testi değiştirir | 20 | 20 |

Uyarıların ikisi bu yanlış işlere bakılarak eklendi, yani onları yakalamaları bir sınav sayılmaz. Ölçülen şey, 91 doğru onarımın hiçbirinde boşuna çıkmamalarıdır. Uyarı çıkmayan yedincisi kaydın örneğini düzeltmiş, yalnız cümleyle anlatılan iki ayrıntıyı atlamıştı; örnek bunu gösteremez. Bir uyarı hiçbir işi kendiliğinden reddetmez, çünkü bir hata mesajı istemek de doğru bir onarım olabilir. Örnekler, yamalar ve komut: [docs/kanit/kaydin-ornegi/](docs/kanit/kaydin-ornegi/OKU.md).

### Zayıf model: Claude Haiku 4.5 (yarım ölçüm)

Aynı 20 görev daha zayıf bir modelle de ölçülmeye başlandı. Koşu yarıda durduruldu, çünkü zayıf modeli takan nedenlerin bir bölümü bizim araçlarımızdaydı (aşağıda); araçlar düzeltildikten sonra baştan ölçülecek. Biten 28 koşu olduğu gibi duruyor: [docs/kanit/arac-kusurlari/](docs/kanit/arac-kusurlari/OKU.md).

| | Tek ajan (kapısız), 15 görev | Ekip (kapılı), 13 görev |
|---|---|---|
| “Bitti” dediği iş | 12 | 5 |
| Bunlardan doğru olan | 8 | 3 |
| Kapıdan geçen | 6: 5'i doğru, 1'i yanlış (iş bittikten sonra soruldu) | 4: 3'ü doğru, 1'i yanlış |
| Takıldı | 3 | 9 |

Bu modelde “bitti” sözü üçte bir yanlıştı: 12 işin 4'ü. Kapı bu dört yanlışın üçünü geri çevirdi, birini geçirdi (yukarıdaki silinen satırlar). Bedeli de var: doğru olan üç işi de geri çevirdi, çünkü ikisinin testi yoktu, birinin testi hatayı görmüyordu. Ekibin dokuz takılmasının sekizi test yazarının 40 adımlık sınırındaydı.

### Ölçüm neyi değiştirdi

| Ölçümde görülen | Yapılan değişiklik |
|---|---|
| Zayıf modeller kaydı ters okudu; test de onarım da aynı yanlışa uyduğu için kapıdan geçti | Kanıt sayfasına kaydın kendi örneği eklendi |
| Bir model, onaramadığı satırları kendi testinden sildi | “Beklenen yanıt gelmedi” uyarısı eklendi. Gözden geçirici örneğin yanıtlarını artık okuyor; kapılı tek ajana iş bir kez geri veriliyor |
| Tek ajanın 19 doğru onarımından 8'inin kanıtı yoktu | Üçüncü düzen yazıldı: ajandan test isteyen ve arkasında kapı duran tek ajan |
| Zayıf modelin 28 koşusundan 27'si, araçlarımızın kusuru yüzünden adım kaybetti (1870 çağrının 133'ü) | Kusurlar düzeltildi; roller, kapı ve adım sınırları aynı kaldı. Sonraki 60 koşuda böyle çağrı 3879'da 2 ([docs/kanit/arac-kusurlari/](docs/kanit/arac-kusurlari/OKU.md)) |
| Go denemesinde kapı, 146 testi bozan bir değişikliği geçirdi: onarımsız kodun ilk koşusunda testler hiç başlayamamıştı | Hiçbir testin geçmediği bir koşu artık ölçü sayılmıyor. Sınav baştan koşuldu |
| Sınavın dört hile kalıbı, kök dizine konan bir `conftest.py` dosyasını kapsamıyordu (bunu gözden geçirme buldu) | Kodlayıcı yalnız kaynak dosyalarını yazabiliyor, kapı kaynak dışına dokunan onarımı reddediyor. Sınav baştan koşuldu |
| Kaydın örneği “önce çalışan iki satır artık hata veriyor” dedi; ekibin gözden geçiricisi bunu okuyup yanlış onarımı yine onayladı | Örnek göze çarpınca ekip de bir kez daha bakıyor: test yazarı, onarımı görmeden testini kayıtla yeniden karşılaştırıyor |
| Hata zaten onarılmışken kapılı tek ajan “değiştirecek bir şey yok” dedi, kapı “kalan bir test ekle” deyince gereksiz bir değişiklik yaptı | Ajan iki çıkışı da duyuyor: kod doğruysa bunu yazıp bırakabilir |
| Zayıf modelin takılan 13 işinin hepsi tur sınırında bitti; aralarında hazır ve doğru işler vardı ([docs/kanit/tur-siniri/](docs/kanit/tur-siniri/OKU.md)) | Turları biten role son bir teslim sorusu soruluyor. Bir komut artık yazdığı dosyayı depoda saklayabiliyor (`keep`) |
| Kayıtlardaki yamalar okunurken: git'in satır sonu saymadığı bir karakter, yamanın içindeki ikinci bir dosyayı kapıdan saklayabiliyordu | Kapı satırları git'in saydığı gibi sayıyor. Kaydedilmiş 507 yamanın hiçbirinin kararı değişmedi |

Bu değişiklikler aynı 20 göreve bakılarak yapıldı. Sonraki koşular bu yüzden bağımsız bir sınav olmaz; gösterebilecekleri, kusurun giderildiği ve bir şeyin bozulmadığıdır.

### Görevler

[loguru](https://github.com/Delgan/loguru) (Python) ve [marked](https://github.com/markedjs/marked) (TypeScript) depolarında 1 Ekim 2026'dan sonra birleştirilmiş 10'ar gerçek hata düzeltmesi (`data/tasks/`). Her görev, düzeltmenin geri alındığı commit ve bir hata kaydı metnidir; bakımcının testleri saklanır ve yalnız puanlamada kullanılır. İki depo da MIT lisanslıdır; kayıtlarda ve kanıt dosyalarında görünen kod parçaları o depolara aittir.

### Sınırlar

- 20 görev ve görev başına tek koşu küçük bir örnektir. Bir iki görevlik fark bir şey kanıtlamaz.
- Kapı, testin hata kaydıyla aynı şeyi söylediğini ölçmez; kapıdan yanlış bir onarım geçebilir ve zayıf modellerin ekipleriyle üç kez geçti ([yukarıda](#testin-kendisi-yanlışsa-model-yok)). Kaydın kendi örneği bunu görmenize yardım eder, ama son karar sizindir: kayıtta koşulabilen bir örnek yoksa bu bölüm çıkmaz, örneğin göstermediği bir yanlışı da gösteremez.
- Sınavdaki bozuk durumları biz kurduk, dört kalıpla sınırlılar. Sınav kapının bu kalıpları ayırdığını gösterir, her yanlış “bitti”yi yakalayacağını göstermez.
- Güvenlik denemesindeki tuzakları da biz yazdık. Deneme bu 15 tuzağın durdurulduğunu gösterir, akla gelmeyen bir tuzağın da durdurulacağını göstermez.
- Görevler küçük düzeltmelerdir: en çok 4 kaynak dosyası ve 100 kaynak satırı, testleri 90 saniyede biten işler. Büyük değişiklikler ölçülmedi.
- Ajanlar iki depoda ve iki dilde ölçüldü. Üçüncü dilde (Go) yalnız model gerektirmeyen denemeler koşuldu. Başka bir depo için [bir tarif](#kendi-deponuz) yazmak gerekir.
- Görev metinlerini, GitHub'daki hata kayıtlarına erişilemediği için, düzeltme ve testlerinden yola çıkarak Claude yazdı. Gerçek kayıtlardan daha derli toplu olabilirler.
- Bu sürüm PR'ı sizin yerinize açmaz. Onayınız yamayı ve PR açıklamasına hazır kanıt özetini indirilebilir kılar; yamayı depoya siz uygularsınız. Değişikliğin kendisi onaydan önce de kanıt sayfasında okunur, çünkü neyi onayladığınızı görmeniz gerekir.
- “Geri gönder” işi kapatır: iş “Takıldı” olur ve notunuz kayda geçer, ekip aynı işte yeniden çalışmaz. Yeniden denenmesi için yeni bir iş açarsınız.
- Kapı testin ne kadar iyi olduğunu ölçmez. Hatayı yakalayan ama zayıf bir şey sınayan test (örneğin kaynak metnine bakan bir test) beş denetimi geçebilir. Arkasında gözden geçirici ve sizin onayınız durur.
- Kapılı tek ajan düzeninde testi de onarımı da aynı ajan yazar. Testlerin yanına koyduğu bir dosya (örneğin `tests/conftest.py`) koşuyu onarımın varlığına göre yönlendirirse kapı bunu dürüst bir testten ayıramaz; değişiklikte görünür, ama görmesi size kalır. Ekipte iki yazar birbirinin bölümüne dokunamaz. Aynı sınır, kapıya MCP üzerinden tek başına soran bir ajan için de geçerlidir.
- Test raporunu sınanan süreç yazar. Kodlayıcı yalnız kaynak dosyalarını değiştirebildiği için raporu uydurmaya çalışan bir kod teslim edilen değişikliğin içinde durmak zorundadır; hijyen denetimi bilinen kalıpları reddeder, hepsini tanıyamaz.
- Arayüz sunucusu, aynı veri klasöründe bir `bench` ya da `run` komutu çalışırken yeniden başlatılırsa o komutun işlerini “yarıda kaldı” diye işaretler. İş sürer ve bitince doğru durumunu yazar, ama kaydında yanıltıcı bir satır kalır. Ölçüm sırasında sunucuyu yeniden başlatmayın.
- Koşu klasörleri ve çalışma ağaçları kanıt olarak saklanır ve kendiliğinden silinmez. Uzun bir ölçüm Docker birimini büyütür; `docker compose down` ve `docker volume rm tamirhane-data` hepsini siler.

> **Durum:** yapım aşamasında. Günlük ve plan için [PROGRESS.md](PROGRESS.md), niyet için [INTENT.md](INTENT.md), tasarım için [docs/tasarim.md](docs/tasarim.md).
