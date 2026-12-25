# INTENT

> Bu metin proje sahibinin notlarındaki koşullardan çıkarıldı ve 25 Aralık 2026'da onun onayıyla sabitlendi. Sonradan tek bir yeri, yine onun kararıyla değişti (26 Aralık 2026): 4. ölçütteki riskli adım “PR açmak” idi, “yamanın dışarı çıkması” oldu. Değerlendirme bu dosyaya göre yapılır.

**Neden.** Kod yazan ajanlar “bitti” dediğinde elimde bunun kanıtı olmuyor. Sıradan bir yapay zekâ kullanıcısı bunu fark etmiyor: testler geçiyor görünüyor, ama o testlerin hatayı gerçekten yakalayıp yakalamadığına kimse bakmıyor. Bir yazılımcı olarak ajanı gerçek bir depoda güvenle çalıştırmak ve “bitti” sözünün arkasında kanıt görmek istiyorum.

**Kimin için.** Ajanla kod yazan yazılımcılar ve ekipler için, önce de kendim için. Hangi modeli kullandıkları fark etmemeli.

**Başarı ne demek.**

1. Gerçek açık kaynak depolardan alınmış en az 12 gerçek hata üzerinde sistem kaçını çözdüğünü kendi karnesinde gösterir.
2. “Hazır” denen her işin bir kanıt sayfası vardır: hata bir testle yakalandı, onarımla test geçti, onarım geri alınınca test yine kaldı, öbür testler bozulmadı.
3. Bitti doğruluğu ölçülür, kapı kapalıyken ve açıkken yan yana raporlanır. Fark çıkmazsa o da yazılır.
4. Ajan sandbox dışına çıkamaz ve ağa erişemez. Riskli adım (yamanın dışarı çıkması) benim onayımı bekler.
5. Başka biri tek komutla çalıştırır. Claude dışında en az bir modelle de çalıştığı gösterilir.
6. Depoda şirket verisi, parola ya da anahtar yoktur.
