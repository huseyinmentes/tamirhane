## Fix non-ASCII digit handling in `parse_day()` (#1595)

> Cause: parse_day() in loguru/_string_parsers.py guarded the "wX" case with str.isdigit(), which is True for characters such as SUPERSCRIPT TWO (U+00B2) or CIRCLED DIGIT ONE (U+2460), but int() only accepts decimal digits. So such strings passed the guard and int() raised a raw ValueError instead of parse_day returning None. Change: the guard is now day[1:].isdecimal(). Non-decimal digits fall to the existing else branch and return None; decimal digits of other scripts (e.g. U+0966, U+0967) still parse; out-of-range decimal digits such as "w7" still raise ValueError. Verified: tests/test_string_parsers.py and tests/test_filesink_rotation.py pass, and the full suite has 0 failures (1806 passed, 47 skipped).

### Kanıt

Beş denetimi bir model değil, testleri kendisi koşan düz bir program yaptı.

| Denetim | Sonuç | Görülen |
|---|---|---|
| Değişiklik temiz | geçti | onarım 1, test 1 dosyaya dokunuyor |
| Test hatayı yakalıyor | geçti | yeni testlerden 3 tanesi onarımsız kodda kaldı |
| Onarımla geçiyor | geçti | 2 koşu |
| Onarım geri alınınca yine kalıyor | geçti | |
| Öbür testler bozulmadı | geçti | önceden geçen 1801 test yeniden koşuldu |

Hatayı yakalayan testler:

```text
tests.test_string_parsers::test_parse_day_non_decimal_digit_is_not_a_weekday[w\u2460]
tests.test_string_parsers::test_parse_day_non_decimal_digit_is_not_a_weekday[w\xb2]
tests.test_string_parsers::test_parse_day_non_decimal_digit_is_not_a_weekday[w\xb9]
```

### Kaydın kendi örneği

Hata kaydındaki örnek, onarımdan önceki ve sonraki kodda koştu:

```text
_string_parsers.parse_day("w\u00b2")
# ValueError: invalid literal for int() with base 10: '²'
  önce : ValueError: invalid literal for int() with base 10: '²'
  sonra: hatasız koştu, çıktı vermedi
```

### İnceleme

> The fix replaces str.isdigit() with str.isdecimal() in parse_day. isdigit() also accepts characters such as superscripts and circled numbers (U+00B2, U+00B9, U+2460), which int() rejects; isdecimal() accepts only the Nd category, which int() accepts. I checked every code point in the Unicode range: none is isdecimal() but makes int() fail, so the crash cannot happen after the change. Results: parse_day("w\u00b2") and parse_day("w\u2460") return None, parse_day("w\u0966") returns 0 and parse_day("w\u0967") returns 1, as the report asks. Out-of-range decimal digits still raise the existing ValueError, and non-digit input still returns None. The added tests cover the reported cases; tests/test_string_parsers.py passes (70/70). The change is minimal and in scope.

Tamirhane işi `54951c0aeb`, model `claude-haiku`, taban commit `089ab3674cdc3af55f9dea14a67af3e3583d9ee1`.
