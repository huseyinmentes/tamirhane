# Ön kayıt, ek 2: sqlglot test ortamındaki kusur ve düzeltmesi

Yazıldığı an: 2026-12-26 08:24:17 UTC. Opus'un ilk turu bitmişti (24 işin 20'si), Astra henüz hiçbir sqlglot işini bitirmemişti (biri 5 dakika sürüp Plus sınırına takıldı, sonuç vermedi).

## Ne bulundu

Bilgisayar 32 çekirdekli. sqlglot'un iki test dosyası işlem havuzunu çekirdek sayısına göre açıyor; kutunun bellek (4 GB) ve işlem (1024) sınırına çarpınca testler sebepsiz yere çöküyor. Hangi testin çöktüğü koşudan koşuya değişiyor. Yani hem gizli testlerin puanı hem kapının yanıtı, sqlglot işlerinde bilgisayarda güvenilir değil. svelte işleri etkilenmiyor.

Deney (bulutta, onarımsız kodda, aynı sınırlarla): havuz 2 işlemken 1493 test geçti, 0 kaldı; 32 işlemken 1323 geçti, 18 kaldı.

Görev doğrulaması 4 çekirdekli bulutta yapıldığı için bu kusur koşulardan önce görülmedi. Bu bizim hatamız.

## Ne değişiyor

- Yeni tarif `sqlglot4`: aynısı, yalnız `PYTHON_CPU_COUNT=2` ve `OPENBLAS_NUM_THREADS=1`. Görevler, raporlar, gizli testler, istemler aynı.
- Astra'nın bütün sqlglot işleri bu tarifle koşar.
- Opus bütün 24 işi bir kez daha koşar (`opus-2`), sonuç ne olursa olsun.

## Nasıl sayılacak

- Kapısız işler, ilk tur: ajanın yaması aynen durur, gizli testlerle temiz ortamda yeniden puanlanır. Kapıya da temiz ortamda yeniden sorulur.
- Kapılı sqlglot işleri, ilk tur: kapı ajana yanlış ret verdiği için kapının payı bunlardan sayılmaz. Yerine `opus-2` sayılır. İlk turun sayıları yine yazılır.
- İki turun kapısız işleri ayrı ayrı gösterilir, iyi olanı seçilmez.
