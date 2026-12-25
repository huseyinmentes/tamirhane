# Son gözden geçirme

`son-gozden-gecirme.md`: yazım bittikten sonra, kodu yazmamış ayrı bir Claude oturumunun bütün depoyu baştan okuyup yazdığı rapor (25 Aralık 2026, 06:52 UTC). Raporun dili İngilizcedir; ajanlar arasındaki çalışma dili odur. İki yerel yol dışında değiştirilmedi: gözden geçiricinin deneme klasörünün yolu çıkarıldı, veri klasörünün yolu `<veri>` yapıldı.

Bulgular: 1 kritik (C1), 7 önemli (I1-I7), 4 küçük (M1-M4). Raporun sonundaki “Declined to judge” bölümü, gözden geçiricinin karara bağlamayıp yazara bıraktığı konulardır.

Bulgulardan ne yapıldığı `PROGRESS.md` günlüğünde ve Kararlar bölümünde, yapılmayanlar `README.md` içindeki Sınırlar bölümünde yazar. Rapordaki dosya ve satır numaraları gözden geçirilen hale aittir; düzeltmelerden sonra kaymıştır.

Önce ertelenen küçük bulgulardan M3 (arayüze gelen isteğin kaynağı) ve M4 (hiçbir testin koşmadığı taban) aynı gün sonradan giderildi; M4'ün küçük olmadığını Go denemesi gösterdi ([ucuncu-dil](../ucuncu-dil/OKU.md)).
