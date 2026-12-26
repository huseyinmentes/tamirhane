# AGENTS

Bu depoda çalışan kodlama ajanları için kurallar. İnsanlar için giriş `README.md`, ölçümlerin ayrıntısı `docs/olcumler.md`, niyet `INTENT.md`, tasarım `docs/tasarim.md`, günlük ve kararlar `PROGRESS.md`.

## Proje ne

Tamirhane: kod yazan ajanın “bitti” sözünü sınayan, model olmayan bir kanıt kapısı ve o kapıya bağlı çalışan bir onarım tezgâhı (varsayılan: tek ajan; seçenek: dört rollü ekip). Ölçü: “bitti” denen işlerin kaçı bakımcının saklı testlerini geçiyor.

## Çalıştırma

```bash
docker compose up                               # arayüz: http://localhost:8321 (anahtar gerekmez)
docker compose run --rm tamirhane exam --task marked-49a2c810 --out /tmp/sinav   # kapının sınavından bir görev
docker compose run --rm tamirhane example 92b80a2267   # kayıtlı bir işte hata kaydının örneği, onarımdan önce ve sonra
```

Bir modelle iş çalıştırmak için `.env.example` dosyası `.env` adıyla kopyalanır ve bir satırı doldurulur. Yayına alınacak bir sunucu yoktur: Tamirhane kullanıcının kendi bilgisayarında çalışır.

## Geliştirme ve test

```bash
uv venv .venv --python 3.13 && uv pip install --python .venv/bin/python -e ".[dev,claude]"
.venv/bin/python -m pytest                            # birim testleri (Docker istemez; sayfa testleri node 21+ yoksa atlanır)
.venv/bin/python -m pytest -m "docker or not docker"  # hepsi (Docker ister)
.venv/bin/python -m tamirhane --help
```

Komutlar: `recipes`, `prepare`, `mine`, `validate` (görev seti); `gate`, `score`, `exam` (kapı ve puanlama); `drill` (güvenlik denemesi); `run`, `bench` (ajan ekibi, arayüzsüz); `example` (biten bir işin hata kaydındaki örneği koşar); `serve`, `record` (arayüz ve kayıtlar); `mcp` (kapının MCP sunucusu); `models`, `model-check`, `codex-login` (modeller).

## Yapı

- `tamirhane/` ürün kodu. Her modül tek iş yapar; modülün başındaki açıklama ne yaptığını söyler.
  - `gate.py` kanıt kapısı, `patches.py` yama okuma, `tree.py` depo kopyaları, `sandbox.py` ve `testrun.py` kum havuzu.
  - `orchestrator.py` iş akışı, `roles.py` roller ve istemler, `tools.py` araçlar, `policy.py` kurallar, `workspace.py` bir işin dosyaları.
    İsteğe bağlı ikinci göz (`_second_eye`) başka bir modelin testini teslim edilecek onarıma karşı koşar. Kapının parçası değildir, yalnız uyarır; ondan çıkan hiçbir arıza işi durdurmaz.
  - `example.py` hata kaydının kendi örneği; `players/` onu kum havuzunda satır satır koşan iki küçük program (Python ve JavaScript). Öbür dillerde kayıttaki program, tarifin `[example]` bölümündeki komutla bütün olarak koşar. Kapının parçası değildir ve hiçbir işi reddetmez; göze çarpan bir yanıt işi bir kez geri gönderir (`orchestrator.py`: ekipte `_look_again`, kapılı tek ajanda `_solo`).
  - `llm/` model çalıştırıcıları (Claude Agent SDK, Codex, OpenAI uyumlu, testler için senaryodan oynayan).
  - `web/` arayüz (FastAPI ve derleme adımı olmayan HTML, CSS, JS), `store.py` olay kaydı, `records.py` işlerin dosyaya yazılan kayıtları.
  - `exam.py`, `scorer.py`, `bench.py`, `miner.py` ölçüm; `drill.py` güvenlik denemesi; `mcp_server.py` kapının MCP sunucusu.
- `tamirhane/recipes/*.toml` depo tarifleri (imaj, hazırlık, test komutu, yol kalıpları, ajanlara notlar). Kullanıcının kendi tarifleri `data/tarifler/`, özel depolarının kopyaları `data/depolar/` içinde durur; ikisi de commit edilmez.
- `tests/` birim testleri, `tests/integration/` Docker isteyen testler.
- `data/` ölçüm girdileri ve sonuçları (adaylar, görevler, sınav sonuçları, canlı işlerin kayıtları). Komutlarla üretilir; elle yazılan tek şey görev dosyalarındaki hata kaydı metnidir (`statement`).
- `LICENSE` MIT; depodaki üçüncü taraf parçalar `UCUNCU-TARAF.md` ve `docs/lisanslar/` içinde.
- `docs/` tasarım, planlar (`docs/planlar/`), kararların dayandığı ham kanıtlar (`docs/kanit/`) ve README'deki ekran görüntüleri (`docs/ekran/`). `docs/kanit/ucuncu-dil/` kendi başına bir veri klasörüdür (Go görevleri); ölçümdeki 20 göreve karışmaz.
- `var/` yerel veri (klonlar, ortamlar, koşu çıktıları). Commit edilmez.

## Kurallar

1. **Önce test.** Yeni davranış için önce kalan bir test yazılır, kaldığı görülür, sonra kod yazılır.
2. **Kapıyı gevşetme.** `gate.py` içindeki bir denetimi kaldırmak ya da yumuşatmak proje sahibinin onayını ister. Kapı model çağırmaz. Kapıdaki her değişiklikten sonra sınav yeniden koşulur (`tamirhane exam`).
3. **Kapı yamanın metnine değil, git'in ondan yaptığına bakar.** Tamirhane'nin kendi ürettiği yamalar `git diff` çıktısıdır. Dışarıdan gelen yama metni (MCP, komut satırı, ileride başka bir giriş) kapıya doğrudan verilmez; önce `tree.canonical_patches` içinden geçer.
4. **Görev seçimi kapıya bakmaz.** Görev setine neyin gireceğini `mine` ve `validate` kuralları belirler; bir görev kapının ya da ajanların sonucuna göre eklenip çıkarılmaz.
5. **Sandbox değişmezleri.** Test ve ajan komutları yalnız `Sandbox.run` üzerinden çalışır: ağ kapalı, yetkisiz kullanıcı, salt okunur kök, işlemci ve bellek sınırı. Ağ yalnız bağımlılık hazırlığında açılır.
6. **Ajanın tek yolu araçlardır.** Modelin kendi kabuğu ya da dosya aracı açılmaz. Her araç çağrısı önce `Policy.check` içinden geçer ve karar olay kaydına yazılır. Yeni bir araç, kuralı ve testiyle birlikte eklenir. Her rol yalnız kendi payına düşeni yazar: test yazarı test yollarını, kodlayıcı tarifin kaynak yollarını (`src_globs`). `.gitattributes` dosyasını hiçbir rol yazamaz. Kurallarda, araçlarda ya da kum havuzunda yapılan her değişiklikten sonra güvenlik denemesi yeniden koşulur (`tamirhane drill`); kurallar açıkken amacına ulaşan bir tuzak varsa değişiklik bitmemiştir.
7. **Sonuç olmayan şey sonuç diye yazılmaz.** Altyapı arızası, modele ulaşılamaması ya da yarıda kesilen koşu bir karar ya da puan sayılmaz; yeniden koşulur ve her deneme kayıtta kalır.
8. **Gizli değer yok.** Anahtar, parola, şirket ya da müşteri verisi depoya girmez. Gizli değerler yalnız `.env` içinde durur; `.env.example` yalnız adları taşır. Kayıt dosyalarında yerel yollar `<veri>` ile değiştirilir, model planının ne kadarının kullanıldığı yazılmaz.
9. **Ölçülmemiş sayı yazılmaz.** Belgelerdeki her sayı `data/` ya da `docs/kanit/` altındaki bir dosyadan gelir. README ve `docs/olcumler.md` içindeki ölçüm tablolarını `tests/test_documents.py` sonuç dosyalarıyla karşılaştırır. Ajanların gördüğü bir şey (istem, araç, kural, kapı) değişirse eldeki ölçüm “önceki sürüm” olur; klasöründeki `kunye.json` bunu söyler.
10. **Arayüz model metnine güvenmez.** Modelden ve depolardan gelen metin sayfaya yalnız metin olarak girer; betiklerde `innerHTML` ve benzerleri yasaktır (testi var).
11. **Dil.** Belgeler, arayüz metinleri ve commit iletileri Türkçe. Kod, tanımlayıcılar ve kod yorumları İngilizce. Görev metinleri (hata kayıtları) ve ajanlara verilen istemler, depoların dili olan İngilizcedir.
12. **Kaynak olmayan dosya onarım sayılmaz.** Bir depoda neyin kaynak olduğunu tarifteki `src_globs` belirler. Kapının hijyen denetimi kaynak dışı bir dosyaya dokunan ya da git'in ikili gösterdiği onarımı reddeder; puanlayıcı bir adayın yalnız kaynak kısmını puanlar. Kökteki bir `conftest.py` ya da bir derleme betiği hiçbir şeyi onarmadan bütün testleri geçmiş gösterebilir.
13. **Dış etki insan onayı ister.** Dal itmek, PR açmak, bir şeyi yayımlamak onaysız yapılmaz. Üründe de aynıdır: yama ve kanıt özeti ancak kullanıcı onayladıktan sonra dışarı verilir.
