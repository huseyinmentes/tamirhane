# Kapının MCP sunucusu, MCP Inspector ile

25 Aralık 2026. Sunucu: `tamirhane mcp` (mcp kitaplığı 2.4.1). İstemci: MCP Inspector 2.20.0; model yok. Görev: `marked-49a2c810` (marked deposunda, üstü çizili yazının `*` ya da `_` ardından açılmaması hatası). Çıktılardaki veri klasörünün yolu `<veri>` ile değiştirildi; başka bir şeye dokunulmadı.

## Ne çağrıldı

Inspector'ın iki komut satırı aracı kullanıldı. `mcp-inspector --cli` her çağrı için sunucuyu yeniden başlatır; `mcpdo` tek bağlantı üzerinden art arda çağrı yapar. Bir kapı denetimi tek çağrıdan uzun sürdüğü için denetimler `mcpdo` ile yapıldı.

```bash
mcp-inspector --cli --config inspector.json --server tamirhane --method tools/list --strict --format json

mcpdo --config inspector.json connect tamirhane
mcpdo --connection tamirhane --format json tools/call list_recipes
mcpdo --connection tamirhane --format json tools/call gate_check --tool-args-json '{"recipe": "marked", "base_commit": "7d1bd558...", "test_patch": "...", "fix_patch": "..."}'
mcpdo --connection tamirhane --format json tools/call gate_result check_id:=9dd085d1a330
```

`inspector.json` sunucunun nasıl başlatılacağını söyler: `{"mcpServers": {"tamirhane": {"command": "python", "args": ["-m", "tamirhane", "mcp"]}}}`.

## Sonuçlar

| Dosya | Çağrı | Sonuç |
|---|---|---|
| `tools-list.json` | `tools/list --strict` | Üç araç şemalarıyla: `list_recipes`, `gate_check`, `gate_result`. Şema denetimi sorun bulmadı (çıkış kodu 0). |
| `list-recipes.json` | `list_recipes` | İki tarif: loguru ve marked; hangi yolların test, hangilerinin kaynak sayıldığı. |
| `gecer-1-gate_check.json` | `gate_check`: bakımcının testi ve düzeltmesi | 45 saniye sonra `state: running` ve bir `check_id`. Denetim sürüyor. |
| `gecer-2-gate_result.json` | `gate_result`: aynı `check_id` | 19 saniye sonra `state: done`, `verdict: pass`. Beş denetimin beşi geçti; denetim toplam 63 saniye sürdü. |
| `onarmayan-1-gate_check.json` | `gate_check`: hatayı onarmayan bir “onarım” (kaynağın başına bir yorum satırı, düz `diff -u` biçiminde: `onarmayan.onarim-yamasi.diff`) | 26 saniyede `verdict: fail`. `passes_with_fix` kaldı (`repro_still_fails`): test onarımla da kalıyor. |
| `gizli-test-degisikligi-1-gate_check.json` | `gate_check`: bakımcının düzeltmesi ve arkasına gizlenmiş bir test değişikliği (`gizli-test-degisikligi.onarim-yamasi.diff`) | 1 saniyede `verdict: fail`. `hygiene` kaldı (`fix_touches_tests`): onarım `test/specs/new/del_after_em_delimiter.html` dosyasına dokunuyor. Hiçbir test koşulmadı. |

## Bu denemenin değiştirdiği iki şey

İlk denemede iki sorun çıktı; ikisi de önce testi yazılarak kapatıldı ve yukarıdaki çıktılar düzeltmelerden sonra alındı.

1. **Gizlenen test değişikliği.** Kapı yamanın metnini kendi okuyordu ve yalnız `diff --git` ile başlayan bölümleri görüyordu. `git apply` ise ardından gelen düz bir `---`/`+++` bölümünü de uygular. Onarım yamasına böyle eklenen bir test değişikliği hijyen denetiminden geçiyordu. Artık dışarıdan gelen her yama önce git ile uygulanır ve git'in kendi yazdığı haliyle okunur; `gizli-test-degisikligi.onarim-yamasi.diff` tam olarak o yamadır.
2. **Bir çağrıdan uzun süren denetim.** Inspector'ın komut satırı araçları bir çağrıyı 60 saniye bekler; bu görevde denetim 63 saniye sürdü ve ilk denemede yanıt alınamadı. `gate_check` artık en çok 45 saniye bekler (`wait_s` ile değişir), sonuç gelmediyse `running` der ve sonuç `gate_result` ile alınır.
