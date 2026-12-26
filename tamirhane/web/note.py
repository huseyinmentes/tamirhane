"""The evidence of an approved job as Markdown, to travel with its patch into a pull request.

It is made from the same view as the evidence page. What the gate saw is stated as fact; the models' own words are
quoted, and an "@name" in them calls nobody: in a pull request it would send that person a notification.
"""

from __future__ import annotations

import re

from tamirhane.example import in_words, warning

CHECKS = {"hygiene": "Değişiklik temiz", "fails_before": "Test hatayı yakalıyor", "passes_with_fix": "Onarımla geçiyor",
          "fails_when_reverted": "Onarım geri alınınca yine kalıyor", "no_regressions": "Öbür testler bozulmadı"}  # as on the page
STATUS = {"pass": "geçti", "fail": "kaldı", "error": "sonuç çıkmadı", "none": "koşulmadı"}

_CODE = re.compile(r"(`{3,}.*?`{3,}|`[^`\n]*`)", re.S)


def _quoted(words: str) -> str:
    parts = _CODE.split(words.strip())
    parts[::2] = [re.sub(r"(?<!\w)@(?=\w)", "@<!-- -->", part) for part in parts[::2]]  # code is left as it is: nobody is called from there
    return "\n".join(f"> {line}".rstrip() for line in "".join(parts).splitlines())


def _fenced(text: str) -> str:
    fence = "`" * max(3, 1 + max(map(len, re.findall("`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


def _seen(check: dict) -> str:
    """One line of what the gate saw, when there is something to count."""
    details = check["details"]
    if check["id"] == "hygiene" and "fix_files" in details:
        return f"onarım {len(details['fix_files'])}, test {len(details.get('test_files', []))} dosyaya dokunuyor"
    if check["id"] == "fails_before" and details.get("repro_tests"):
        return f"yeni testlerden {len(details['repro_tests'])} tanesi onarımsız kodda kaldı"
    if check["id"] == "passes_with_fix" and details.get("runs"):
        return f"{len(details['runs'])} koşu"
    if check["id"] == "no_regressions" and "passed_before" in details:
        return f"önceden geçen {details['passed_before']} test yeniden koşuldu"
    return ""


def _second_eye(look: dict) -> list[str]:
    about = f"Başka bir model (`{look['model']}`) hatayı bu onarımı görmeden kendi testiyle yakalamayı denedi"
    if look["verdict"] == "none":
        return [about + "; yanıt çıkmadı."]
    if look["verdict"] == "agrees":
        return [f"{about}. Yazdığı {len(look['tests'])} test bu onarımla da geçti."]
    failed = f"{len(look['tests'])} testten {len(look['failing'])} tanesi" if len(look["tests"]) > 1 else "test"
    return [f"{about}. Yazdığı {failed} bu onarımla kaldı:", _fenced("\n".join(look["failing"])),
            "**Dikkat:** Bu itiraz bir uyarıdır; ikinci modelin testi de kaydı yanlış anlamış olabilir. Değişikliğin sahibi buna rağmen onayladı."]


def evidence_note(page: dict) -> str:
    """`page` is what `views.evidence` says about the job."""
    job, last = page["job"], page["attempts"][-1] if page["attempts"] else None
    parts = [f"## {job['title']}"]
    if last and last["summary"]:
        parts.append(_quoted(last["summary"]))
    parts.append("### Kanıt")
    if last:
        rows = [f"| {CHECKS[check['id']]} | {STATUS[check['status']]} |{' ' + seen if (seen := _seen(check)) else ''} |" for check in last["checks"]]
        parts.append("Beş denetimi bir model değil, testleri kendisi koşan düz bir program yaptı.")
        parts.append("\n".join(["| Denetim | Sonuç | Görülen |", "|---|---|---|", *rows]))
        if job["mode"] == "solo+gate":
            parts.append("Testi de onarımı da aynı ajan yazdı; gözden geçiren olmadı.")
        if last["repro_tests"]:
            parts += ["Hatayı yakalayan testler:", _fenced("\n".join(last["repro_tests"]))]
        if changed := (page["test"] or {}).get("rewritten"):
            parts.append(f"**Dikkat:** Test değişikliği var olan testlerden {sum(changed.values())} satırı değiştiriyor ya da siliyor "
                         f"({', '.join(f'`{path}`' for path in changed)}). Kapı testleri yeni hâliyle koşar; eski bir beklenti değiştiyse bunu göremez.")
    else:
        parts.append("Bu değişikliğin arkasında kanıt yok: tek bir ajan yaptı, kapıdan geçmedi.")
    if page["example"] and page["example"]["steps"]:
        parts += ["### Kaydın kendi örneği", "Hata kaydındaki örnek, onarımdan önceki ve sonraki kodda koştu:", _fenced(in_words(page["example"]["steps"]))]
        if look := warning(page["example"]):
            parts.append(f"**Dikkat:** {look}")
    if page["second"]:
        parts += ["### İkinci göz", *_second_eye(page["second"])]
    if page["reviews"]:
        parts += ["### İnceleme", _quoted(page["reviews"][-1]["reasons"] or "")]
    parts.append(f"Tamirhane işi `{job['id']}`, model `{job['model']}`, taban commit `{page['base_commit']}`.")
    return "\n\n".join(parts) + "\n"
