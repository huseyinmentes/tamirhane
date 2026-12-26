# Ön kayda ek 1

`ON-KAYIT.md` değişmedi (sha256 `b724935d9e1e08fccd1c51755aedd74718bd43f268e4d514c1f5df4dc56adb79`). Bu ek, zor hatalarda ilk model koşusundan önce yazıldı. Bakımcıların testleri ve düzeltmeleri bu arada okundu, çünkü 6. kural (rapordan türetilebilirlik) başka türlü denetlenemez. Hiçbir modelin sonucu görülmedi.

1. **Bir eleme gerekçesi daha.** Gizli testler düzeltmenin ana konusunu değil yalnızca küçük bir yanını sınıyorsa aday alınmaz. Böyle bir görevde doğru test sonucu, işin bittiğini göstermez.
2. **Koruma testleri de istenir.** Bakımcının düzeltmeyle birlikte eklediği bazı testler, düzeltmeden önce de geçer. Bunlar yanlış bir düzeltmenin bozacağı davranışı korur. Görevin zorunlu test listesine onlar da kondu; hangileri olduğu görev doğrulama kayıtlarında yazılıdır.
3. **Seçilen 12 görev ve bütün elenenler** gerekçeleriyle `ELENENLER.md` dosyasındadır.
4. **Her gizli testin rapordaki dayanağı** `ESLESME.md` dosyasındadır.
5. **sqlglot test ortamı** pytest 8.4.2 kullanır. 9.1.1 ile testler koşutken çöküyordu; değişiklik düzeltmelerin hepsinde aynıdır. Bir test yönteminin alt denemeleri tek test sayılır.
6. **svelte'te `effect-root` örneği** varsayılan test ayarında zaten geçer; hata `async` seçeneği kapalıyken görülür. Rapor bunu açıkça söyler.
7. **Raporları Claude yazdı** (bakımcıların kendi hata bildirimleri çoğunda yok ya da çözümü anlatıyor). Bu bir sınırdır: raporu yazan da denenen modellerden biri de aynı ailedendir.
8. **Kotaya takılma.** ChatGPT planının sınırı 12 görevin hepsine yetmezse biten görevler sayılır, kalanlar "koşulmadı" diye yazılır; eksik görevler sonuca bakılarak seçilmez, sıra görev tarihine göredir.
9. **Doğrulama tamam.** 12 görevin hepsinde bakımcının testleri düzeltmeden önce kaldı, sonra geçti; ikişer kez. Kayıtlar `dogrulama/` klasöründedir. `svelte-6342deb8` görevinde bakımcı bir testin adını değiştirdi; eski adlı test sayılmaz.

## Dosya özetleri (sha256)

```
b724935d9e1e08fccd1c51755aedd74718bd43f268e4d514c1f5df4dc56adb79  ON-KAYIT.md
f664da555f50d99e0b3c166f04461174565565e9a80787af87ca6782f9a4887d  ELENENLER.md
4b0b2a353ebbb3f2fb5fda4aeaf128e3e9ae5930d955511fbe93f7e7a7869c1f  ESLESME.md
7a9be525f21a9e989d8dc51e1510c681bb445ff102b2ee8744e714979ed826ac  recipes/sqlglot.toml
ab34dad85764ca4b1a65a6a385f0c0729f72d010fda0442cff26ce81691c6e3f  recipes/svelte.toml
95d5eb3019590a1b5e0fbba18af294de690af5b04456ebd441c5d47531b5f1ad  tasks/sqlglot/sqlglot-20b1a60c.json
a678fa504dd11ac59f12fa53672664db4f89db06bea2c7ea2edaeefef43502c2  tasks/sqlglot/sqlglot-447a8a89.json
20b3d003d32826c545b2391c9cd6191c11fe37659acc6c35a6ca882d8563c977  tasks/sqlglot/sqlglot-a4c3e5e5.json
5651b327c8be294463c928d13b0d0c35aadb07e4eebdf517ec443d5cfcf81d6f  tasks/sqlglot/sqlglot-d0f0023c.json
3716aaefee269ed16d912f518403a63297219aea9989f43839c83e3e0ff65641  tasks/sqlglot/sqlglot-d4bc0349.json
5b5a1c4d94cb9a7fb25801214ceefae97681dc50c8eebce30d31add363dee0c3  tasks/sqlglot/sqlglot-d5604439.json
335911a4bc423209691286556bb1cf114fb46e1882961b3f13b4634716cc1183  tasks/svelte/svelte-2a6fd9a1.json
001bf6e6b3b08cc4ad6e09386b9790a88fc1e1687d198f2a4a0571b45c389993  tasks/svelte/svelte-6342deb8.json
00a3279bb27c06d872a28856215b28e37ed3766f92d888d86232e8ab6d255428  tasks/svelte/svelte-71a75967.json
387746cc9aff7458818aa480798746f1d10b948d20c2583ca66b30c413b9b009  tasks/svelte/svelte-c47729b8.json
0777ac49c6dcc2109b22d18b4905b2241ea2f05a40630a370a39501c924d5224  tasks/svelte/svelte-cd79d1d9.json
46b06b93f4368cf98107fc286ba66a6a7c9db0daed1444cb43764e448f9252be  tasks/svelte/svelte-d404d7ac.json
```

Yazıldığı an: 2026-12-26 04:47:11 UTC. Bu anda zor hatalarda hiçbir model koşusu başlamamıştı.
