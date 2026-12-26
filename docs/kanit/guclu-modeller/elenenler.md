# Okunan adaylar ve elenenlerin gerekçesi

Kural `on-kayit.md` içinde. Adaylar düzeltmenin büyüklüğüne göre büyükten küçüğe okundu; kurala uyan ilk altı düzeltme alındı. Hiçbir eleme bir modelin sonucuna bakılarak yapılmadı: bu liste yazıldığında zor hatalarda tek bir model koşusu yoktu.

Sayı, bakımcının düzeltmesinde değişen kod satırıdır. Commit başlıklarının birçoğunda "[CODEX]" işareti vardır; yani düzeltmelerin bir kısmını bakımcılar da bir ajanla yazmıştır.

## Seçilenler

| Depo | Commit | Satır | Not |
|---|---|---|---|
| sqlglot | `20b1a60c46` | 213 | 16 dosya |
| sqlglot | `a4c3e5e5b9` | 173 | |
| sqlglot | `d560443938` | 118 | 9 dosya |
| sqlglot | `447a8a8929` | 115 | 4 dosya |
| sqlglot | `d0f0023ca2` | 98 | 9 dosya |
| sqlglot | `d4bc034917` | 85 | 7 dosya |
| svelte | `d404d7ac04` | 389 | |
| svelte | `2a6fd9a110` | 375 | |
| svelte | `cd79d1d951` | 354 | |
| svelte | `6342deb8f2` | 324 | |
| svelte | `c47729b81d` | 224 | |
| svelte | `71a7596792` | 201 | |

## svelte'te elenenler

| Commit | Satır | Gerekçe |
|---|---|---|
| `a3bf48c1cf` | 435 | Gizli testler ayrıştırıcı kitaplığın hata metnini ve konumunu harfi harfine istiyor. |
| `0dfc773fb8` | 307 | Yeniden düzenleme; var olan bir testin beklediği davranışı da değiştiriyor. |
| `9482f47141` | 293 | Testler iç alanlara bakıyor (`dv`, `version_of`, `is_current`). |

## sqlglot'ta elenenler

| Commit | Satır | Gerekçe |
|---|---|---|
| `adb858c113` | 536 | Tasarım kararı; var olan beklentileri değiştiriyor. |
| `8688c120ff` | 302 | Hata metinleri ve seçime bağlı biçimler. |
| `7032d5a6f9` | 210 | Testler iç işlevlerin kendisini ve taklit nesneleri kullanıyor. |
| `1e2ef67a93` | 180 | Beklenen çıktı seçime bağlı (adsızlaştırma). |
| `1ff6e96406` | 176 | Dört veritabanında gözlenmiş tür tuhaflıkları; rapordan türetilemez. |
| `e9c80d46f1` | 167 | Yeni bir söz dizimi ağacı biçimi istiyor. |
| `d1db7a9e8b` | 165 | Eşdeğer iki plandan yalnızca biri kabul ediliyor. |
| `0ca053a1f9` | 164 | Düzeltmenin ana konusu test edilmiyor. |
| `80a5635938` | 164 | Testler yalnızca daha kısa SQL metnine bakıyor; ana konu test edilmiyor. |
| `39ea442e9b` | 139 | Teradata biçim alışkanlıkları; rapordan türetilemez. |
| `3eb5f2c25a` | 127 | Her lehçe için ayrı, seçime bağlı yazım biçimleri. |
| `ba0651085c` | 121 | Testler düzeltmenin yalnızca küçük bir yanına (tekli artı) bakıyor. |
| `dcbcd067c8` | 118 | İç işaretler (`nonnull`, `nullable`). |
| `8f5853c539` | 116 | Yeni bir sınıf adı istiyor. |
| `17fd48f5a2` | 115 | Birkaç doğru SQL metninden yalnızca biri kabul ediliyor. |
| `56525f7485` | 113 | Yeni özellik ve yeni bir ad. |
| `fdcff8fa42` | 112 | Uzun, üretilmiş bir DuckDB ifadesinin tam metni. |
| `54f9d5d6ec` | 112 | Yeni bir sınıf adı istiyor. |
| `8da47dc5ca` | 106 | Test bir iç alana bakıyor. |
| `b967a18dfc` | 95 | Desteklenmeyen durumlar için seçime bağlı çıktı. |
| `a998228089` | 93 | Uzun bir DuckDB ifadesinin tam metni. |
| `c37480614b` | 93 | Düzeltmenin ana konusu test edilmiyor. |
| `9951ad252d` | 90 | Yeni bir iç ad istiyor. |
| `7b7c526606` | 87 | Uzun bir Spark ifadesinin tam metni. |
| `ae01f91cd6` | 86 | Birkaç doğru ifadeden yalnızca biri kabul ediliyor. |
| `21d0e1832f` | 84 | Birkaç doğru ifadeden yalnızca biri kabul ediliyor. |

## Yedekler

Bir seçilen, doğrulamayı geçemezse sıradaki okunur: sqlglot `271fc0b60a` (83), `c6707fb456` (82), `26f850dda8` (74), `a4db5e7f17` (71); svelte `15bb276844` (191), `9eab5e865d` (171).
