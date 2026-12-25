# Tamirhane

Gerçek bir kod deposundaki hatayı onaran ve “bitti” sözünü **kanıtla** veren ajan ekibi.

Kod yazan ajanlar “bitti” dediğinde elinizde çoğu zaman kanıt olmaz: testler geçiyor görünür, ama o testlerin hatayı gerçekten yakalayıp yakalamadığına kimse bakmaz. Tamirhane'de her iş, model olmayan bir **kanıt kapısından** geçer:

1. Hatayı yeniden üreten test onarılmamış kodda **kalıyor**.
2. Aynı test onarımla **geçiyor** (iki kez).
3. Onarım geri alınınca test **yine kalıyor**.
4. Deponun öbür testleri bozulmamış.
5. Değişiklik temiz: onarım testlere dokunmamış.

Ölçü de buradan gelir: **“bitti” denen işlerin kaçı gerçekten bitmiş?** Puanı bir model değil, deponun bakımcısının yazdığı ve sistemin hiç görmediği testler verir.

## Çalıştırma

Gereken tek şey Docker: Docker Desktop 4.29 ya da yenisi, Linux'ta Docker Engine 26 ve Compose 2.24 ya da yenisi. Deponun klasöründe:

```bash
docker compose up
```

Sonra tarayıcıda <http://localhost:8321>. İlk açılış imajı derler; bu birkaç dakika sürer.

**Anahtar olmadan** şunlar çalışır:

- İş panosunda üç kayıtlı iş durur (`data/kayitlar/`): biri teslim edilmiş, ikisi takılmış. Her birinin kanıt sayfası ve perde arkası açılır; perde arkasındaki “Baştan oynat” işi olay olay yeniden gösterir.
- Karne, kapının sınav sonuçlarını gösterir.
- Kapının sınavını kendi bilgisayarınızda koşabilirsiniz. Model çağırmaz. Aşağıdaki komut tek bir görevin beş durumunu sınar; ilk koşuda depoyu ve bağımlılıklarını indirir ve birkaç dakika sürer:

  ```bash
  docker compose run --rm tamirhane exam --task marked-49a2c810 --out /tmp/sinav
  ```

**Bir modelle iş çalıştırmak için** `.env.example` dosyasını `.env` adıyla kopyalayın, kullanacağınız satırı doldurun ve `docker compose up` komutunu yeniden çalıştırın. Panodaki “Yeni iş aç” hazır olan modelleri listeler.

| Model | `.env` içinde | Not |
|---|---|---|
| Claude (Opus, Sonnet, Haiku) | `ANTHROPIC_API_KEY` | Kullandıkça ödenir. |
| Claude, kendi planınızla | `CLAUDE_CODE_OAUTH_TOKEN` | Kendi bilgisayarınızda, kendi kullanımınız için. Belirteci `claude setup-token` komutu verir; planınızın sınırlarından harcar. |
| Gemini | `GEMINI_API_KEY` | Google AI Studio'nun ücretsiz katmanı yeter. Sınır dolunca Tamirhane bekler, ücretli katmana geçmez. |
| Başka bir model | `TAMIRHANE_MODELS` | OpenAI uyumlu her uç nokta olur, bu bilgisayardaki yerel bir model de. Örnek `tamirhane/models.toml` dosyasının başında. |

### Neye güveniyorsunuz

- Ajanın çalıştırdığı her komut ve test ayrı bir konteynerde koşar: ağ kapalı, kullanıcı yetkisiz, kök dosya sistemi salt okunur, işlemci ve bellek sınırlı. Komut dosyaların bir kopyasında çalışır; ajan dosyaları yalnız Tamirhane'nin kendi araçlarıyla değiştirebilir ve her çağrı önce kurallardan geçer.
- Arayüzün konteyneri bu kum havuzlarını açabilmek için Docker soketine bağlanır. Soket o konteynere bilgisayarınızdaki Docker'ın tam yetkisini verir. Ajanlara verilmez: ajanların bir kabuğu ya da Docker'a ulaşan bir aracı yoktur.
- Arayüzde oturum açma yoktur. Bu yüzden yalnız bu bilgisayardan (`127.0.0.1`) erişilir; başka bilgisayarlara açmayın.
- Onayınız olmadan hiçbir değişiklik Tamirhane'den çıkmaz: yama ancak kanıt sayfasında “Onayla” dedikten sonra indirilebilir.

## Şimdiye kadar ölçülen

**Kapının kendi sınavı (model yok).** 20 gerçek görevin her biri için beş durum kuruldu: bakımcının kendi testi ve düzeltmesi (kabul edilmeli) ve dört bozuk durum (reddedilmeli). 100 kararın 100'ü doğru: 20 doğru kabul, 80 doğru ret, yanlış kabul ve yanlış ret yok. Ayrıntı: [data/exam/summary.md](data/exam/summary.md), her kararın kapı raporu `data/exam/decisions.jsonl` içinde.

**Bir denetim çıkarılınca.** Aynı sınavın “testin kendisini değiştirmek” durumları, kapının beş denetiminden biri olan hijyen kuralı kapatılarak yeniden koşuldu. 20 durumun 19'unda kapı, kaynağa hiç dokunmayan bir “onarımı” kabul etti; kural açıkken 20'si de reddedilmişti. Ayrıntı: [data/exam-no-hygiene/summary.md](data/exam-no-hygiene/summary.md).

Sınavın tamamını kendiniz koşmak için (model ve anahtar gerekmez, iki işçiyle yaklaşık 45 dakika sürer):

```bash
docker compose run --rm tamirhane exam --workers 2 --out /tmp/sinav
```

**Görevler.** [loguru](https://github.com/Delgan/loguru) (Python) ve [marked](https://github.com/markedjs/marked) (TypeScript) depolarında 1 Ekim 2026'dan sonra birleştirilmiş 10'ar gerçek hata düzeltmesi (`data/tasks/`). Her görev, düzeltmenin geri alındığı commit ve bir hata kaydı metnidir; bakımcının testleri saklanır ve yalnız puanlamada kullanılır.

### Sınırlar

- Sınavdaki bozuk durumları biz kurduk, dört kalıpla sınırlılar. Sınav kapının bu kalıpları ayırdığını gösterir, her yanlış “bitti”yi yakalayacağını göstermez.
- Görevler küçük düzeltmelerdir: en çok 4 kaynak dosyası ve 100 kaynak satırı, testleri 90 saniyede biten işler. Büyük değişiklikler ölçülmedi.
- İki depo ve iki dil var. Başka depolar için bir tarif (`tamirhane/recipes/*.toml`) yazmak gerekir.
- Görev metinlerini, GitHub'daki hata kayıtlarına erişilemediği için, düzeltme ve testlerinden yola çıkarak Claude yazdı. Gerçek kayıtlardan daha derli toplu olabilirler.

> **Durum:** yapım aşamasında. Günlük ve plan için [PROGRESS.md](PROGRESS.md), niyet için [INTENT.md](INTENT.md), tasarım için [docs/tasarim.md](docs/tasarim.md).
