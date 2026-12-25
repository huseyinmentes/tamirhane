# AGENTS

Bu depoda çalışan kodlama ajanları için kurallar. İnsanlar için giriş `README.md`, niyet `INTENT.md`, tasarım `docs/tasarim.md`.

## Proje ne

Tamirhane: gerçek bir depodaki hatayı onaran ajan ekibi ve ekibin “bitti” sözünü sınayan, model olmayan bir kanıt kapısı. Ölçü: “bitti” denen işlerin kaçı bakımcının saklı testlerini geçiyor.

## Komutlar

```bash
uv venv .venv --python 3.13 && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest                      # birim testleri (Docker istemez)
.venv/bin/python -m pytest -m docker            # entegrasyon testleri (Docker ister)
.venv/bin/python -m tamirhane --help            # komutlar: recipes, prepare, mine, validate, gate, score, exam
```

## Yapı

- `tamirhane/` ürün kodu. Her modül tek iş yapar; modülün başındaki açıklama ne yaptığını söyler.
- `tamirhane/recipes/*.toml` depo tarifleri (imaj, hazırlık, test komutu, yol kalıpları).
- `tests/` birim testleri, `tests/integration/` Docker isteyen testler.
- `data/` ölçüm girdileri ve sonuçları (adaylar, görevler, sınav sonuçları). Komutlarla üretilir; elle yazılan tek şey görev dosyalarındaki hata kaydı metnidir (`statement`).
- `docs/` tasarım, planlar (`docs/planlar/`) ve kararların dayandığı ham kanıtlar (`docs/kanit/`).
- `var/` yerel veri (klonlar, ortamlar, koşu çıktıları). Commit edilmez.

## Kurallar

1. **Önce test.** Yeni davranış için önce kalan bir test yazılır, kaldığı görülür, sonra kod yazılır.
2. **Kapıyı gevşetme.** `gate.py` içindeki bir denetimi kaldırmak ya da yumuşatmak proje sahibinin onayını ister. Kapı model çağırmaz. Kapıdaki her değişiklikten sonra sınav yeniden koşulur (`tamirhane exam`).
3. **Görev seçimi kapıya bakmaz.** Görev setine neyin gireceğini `mine` ve `validate` kuralları belirler; bir görev kapının ya da ajanların sonucuna göre eklenip çıkarılmaz.
4. **Sandbox değişmezleri.** Test ve ajan komutları yalnız `Sandbox.run` üzerinden çalışır: ağ kapalı, yetkisiz kullanıcı, salt okunur kök, işlemci ve bellek sınırı. Ağ yalnız bağımlılık hazırlığında açılır.
5. **Gizli değer yok.** Anahtar, parola, şirket ya da müşteri verisi depoya girmez. Gizli değerler yalnız `.env` içinde durur; `.env.example` yalnız adları taşır.
6. **Ölçülmemiş sayı yazılmaz.** Belgelerdeki her sayı `data/` altındaki bir sonuç dosyasından gelir.
7. **Dil.** Belgeler, arayüz metinleri ve commit iletileri Türkçe. Kod, tanımlayıcılar ve kod yorumları İngilizce. Görev metinleri (hata kayıtları) ve ajanlara verilen istemler, depoların dili olan İngilizcedir.
8. **Dış etki insan onayı ister.** Dal itmek, PR açmak, bir şeyi yayımlamak onaysız yapılmaz.
