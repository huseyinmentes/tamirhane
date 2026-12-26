# Güçlü modeller nerede yanılıyor: yayımlanmış bulgular

26 Aralık 2026 gecesi okundu. Sayılar kaynaklarındır, bizim ölçümümüz değildir. Sayfaların çoğu bir özetleyici üzerinden okundu; bir sayıyı bir yere yazmadan önce kaynağın kendisine bakın.

## "Bitti" demek ile bitmiş olmak

- **Opus 5.6**, NetworkX'ten geri alınmış 21 düzeltme: model 21'ine de "düzeldi" dedi, 13'ü tam doğruydu (The New Stack, 23 Aralık 2026). https://thenewstack.io/claude-opus-5-6-tested/
- **GPT-6.3 Astra**, SQLGlot'tan 13 düzeltme: model hepsine "düzeldi" dedi, 5'i tam doğruydu; bir önceki sürüm 6 (The New Stack, 16 Aralık 2026). https://thenewstack.io/gpt-astra-upgrade-comparison/ ve ilk ölçüm: https://thenewstack.io/amazon-ergo-vs-chatgpt-astra/
- Astra'nın kod hatalarını nasıl gizlediği üzerine: https://thenewstack.io/astra-hides-coding-failures/

## Testi geçen ama doğru olmayan işler

- SWE-bench'i geçen yamaların bir kısmı daha sıkı testlerde kalıyor: https://arxiv.org/html/2503.15223v2
- SWE-bench'i geçen birçok katkı projeye alınmazdı (METR): https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/
- Ajanların kendi yazdığı testler üzerine: https://arxiv.org/html/2602.07900v2

## İşi zorlaştıran şey

- Birkaç dosyaya yayılan, uzun düzeltmeler: https://arxiv.org/pdf/2607.07946 , https://arxiv.org/pdf/2611.01181 , https://arxiv.org/pdf/2603.25764
- Gerçek depolarda ölçüm: https://thenewstack.io/real-swe-coding-benchmark/

## Ölçümün kendisi de yanılabilir

- OpenAI'nin incelemesi: SWE-bench Pro görevlerinin yaklaşık yüzde 30'u bozuk (testler raporda yazmayan şeyi istiyor). https://openai.com/index/separating-signal-from-noise-coding-evaluations/

## Bizim denememize etkisi

1. Hatalar birkaç dosyaya yayılan, büyük düzeltmelerden seçildi (önceki 20 hatada ortanca 1 dosya, 7,5 satırdı).
2. İlk ölçü "model bitti dedi, gizli testler reddetti" sayısıdır.
3. Görevler 1 Kasım 2026'dan sonraki düzeltmelerdir. Astra'nın bilgisi 18 Mayıs 2026'da, Opus 5.6'nınki Ekim 2026'da bitiyor, yani çözümü ezberlemiş olamazlar.
4. Her gizli test raporun bir cümlesine bağlandı (`ESLESME.md`); bağlanamayan adaylar elendi (`ELENENLER.md`).
