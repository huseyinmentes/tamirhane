"""Araçlarımızın yüzünden boşa giden çağrılar: bir ölçümün kayıtlarından sayar.

Kullanım:  python3 say.py AD=kayitlar.zip [AD=kayitlar.zip ...] [--json sonuc.json] [--goster KUSUR]

Yalnız Python'un kendi kitaplığını ister, model ve Docker gerekmez. Kayıtlarda her araç çağrısının hemen ardından
yanıtı gelir; bir çağrı en çok bir kusura yazılır. Kuralların anlamı OKU.md içinde.
"""

import json
import re
import sys
import zipfile
from collections import Counter, defaultdict

CLAUDE = "/tmp/tamirhane-claude-"  # Claude Code'un açıldığı klasör; ajanın komutları kum havuzunda koşar, orada bu klasör yoktur
KUSURLAR = {
    "klasor": "Çağrı, kum havuzunda olmayan bir klasöre gitti",
    "yol": "Dosya aracı, doğru bir `/work/...` yolunu geri çevirdi",
    "tmp": "Önceki komutun `/tmp`'ye yazdığı dosya yoktu",
    "derleme": "Önceki komutun derlediği dosya (`lib/`) yoktu",
    "test_adi": "`run_tests`, `dosya.py::test` yazımını geri çevirdi",
}
# Bir komutun bulamadığı dosyanın ya da klasörün adı; sh, coreutils, Python ve Node iletilerinden.
YOK = re.compile(r"Cannot find module '([^']+)'|can't open file '([^']+)'|No such file or directory: '([^']+)'"
                 r"|(?:can't cd to|cannot open|cannot access|can't read) '?([^'\s:]+)|: ([^\s:']+): No such file or directory")
ROL = {"planner": "planlayıcı", "test_author": "test yazarı", "coder": "kodlayıcı", "reviewer": "gözden geçirici", "solo": "tek ajan"}
SIL = re.compile(r"(?:^|[;&|\n]|\s)rm\s+(?:-\w+\s+)*([^;&|\n]+)")


def kusur(cagri: dict, yanit: dict, onceki: str) -> str | None:
    """Çağrı, ajanın değil aracın yüzünden mi boşa gitti? `onceki`: aynı rolün bundan önceki komutları."""
    args = json.dumps(cagri["args"], ensure_ascii=False)
    if cagri["tool"] == "run_tests":
        return "test_adi" if "::" in args and not yanit["ok"] else None
    if cagri["tool"] != "run_command":
        return None if yanit["ok"] else "klasor" if CLAUDE in args else "yol" if '"/work' in args else None
    eksik = ["".join(gruplar) for gruplar in YOK.findall(yanit["text"])]
    if any(CLAUDE in ad for ad in eksik):
        return "klasor"
    if any(ad.startswith("/tmp/") and ad in onceki for ad in eksik):
        return "tmp"
    return "derleme" if any(re.match(r"(?:/work/|\./)?lib/", ad) for ad in eksik) else None


def silinmek_istenen(olaylar: list[dict]) -> set[str]:
    """Ajanın bu işte kendi eklediği ve sonra bir komutla silmeye çalıştığı dosyalar."""
    yazilan, silinen = set(), set()
    for olay in olaylar:
        if olay["kind"] != "tool_call":
            continue
        args = olay["data"]["args"]
        if olay["data"]["tool"] == "write_file":
            yazilan.add(str(args.get("path", "")).removeprefix("/work/"))
        elif olay["data"]["tool"] == "run_command":
            for adlar in SIL.findall(str(args.get("command", ""))):
                for ad in adlar.split():
                    ad = ad.strip("'\"").removeprefix("/work/")
                    silinen |= {dosya for dosya in yazilan if dosya == ad or dosya.endswith("/" + ad)}
    return silinen


def say(arsiv: str, goster: str | None = None) -> dict:
    toplam, duran, oturum, isler = Counter(), Counter(), Counter(), Counter()
    with zipfile.ZipFile(arsiv) as kayitlar:
        for ad in sorted(kayitlar.namelist()):
            kayit = json.loads(kayitlar.read(ad))
            isler["kosu"] += 1
            isler["silemeyen"] += bool(silinmek_istenen(kayit["events"]))
            cagri, vurulan, komutlar = None, False, defaultdict(str)
            for olay in kayit["events"]:
                veri = olay["data"]
                if olay["kind"] == "tool_call":
                    cagri = veri
                elif olay["kind"] == "tool_result" and cagri:
                    toplam["cagri"] += 1
                    toplam["komut"] += cagri["tool"] == "run_command"
                    toplam["arama"] += cagri["tool"] == "search"
                    toplam["bos_arama"] += cagri["tool"] == "search" and veri["text"].startswith("no matches")
                    tur = kusur(cagri, veri, komutlar[olay["role"]])
                    if cagri["tool"] == "run_command":
                        komutlar[olay["role"]] += str(cagri["args"].get("command", "")) + "\n"
                    if tur:
                        toplam[tur] += 1
                        vurulan = True
                        if tur == goster:
                            print(ad, json.dumps(cagri["args"], ensure_ascii=False)[:160], "=>", veri["text"][:160].replace("\n", " / "))
                    cagri = None
                elif olay["kind"] == "result":
                    oturum[olay["role"]] += 1
                    duran[olay["role"]] += veri.get("stop") == "max_turns"
            isler["kusurlu"] += vurulan
    return {"kosu": isler["kosu"], "cagri": toplam["cagri"], "komut": toplam["komut"], **{ad: toplam[ad] for ad in KUSURLAR},
            "bosa": sum(toplam[ad] for ad in KUSURLAR), "kusurlu_kosu": isler["kusurlu"], "silemeyen_kosu": isler["silemeyen"],
            "arama": toplam["arama"], "bos_arama": toplam["bos_arama"],
            "oturum": dict(oturum), "tur_sinirinda_biten": {rol: n for rol, n in duran.items() if n}}


def tablo(sonuclar: dict[str, dict]) -> str:
    satirlar = [("Koşu", "kosu"), ("Araç çağrısı", "cagri"), ("Komut", "komut"), *((metin, ad) for ad, metin in KUSURLAR.items()),
                ("**Boşa giden çağrı**", "bosa"), ("Bunlardan en az birini yaşayan koşu", "kusurlu_kosu"),
                ("Kendi eklediği dosyayı silmeye çalışan koşu", "silemeyen_kosu"), ("Hiçbir şey bulamayan arama", "bos_arama")]
    metin = ["| | " + " | ".join(sonuclar) + " |", "|---|" + "---:|" * len(sonuclar)]
    metin += [f"| {ad} | " + " | ".join(str(sonuc[anahtar]) for sonuc in sonuclar.values()) + " |" for ad, anahtar in satirlar]
    duranlar = [", ".join(f"{ROL[rol]} {n}/{sonuc['oturum'][rol]}" for rol, n in sonuc["tur_sinirinda_biten"].items()) or "yok" for sonuc in sonuclar.values()]
    return "\n".join([*metin, "| Tur sınırında biten rol oturumu | " + " | ".join(duranlar) + " |"])


if __name__ == "__main__":
    secenek, adlar = {}, []
    args = iter(sys.argv[1:])
    for arg in args:
        if arg in ("--json", "--goster"):
            secenek[arg] = next(args)
        else:
            adlar.append(arg.split("=", 1))
    if not adlar or any(len(ad) != 2 for ad in adlar):
        sys.exit(__doc__)
    sonuclar = {ad: say(yol, secenek.get("--goster")) for ad, yol in adlar}
    print(tablo(sonuclar))
    if "--json" in secenek:
        with open(secenek["--json"], "w", encoding="utf-8") as dosya:
            json.dump(sonuclar, dosya, ensure_ascii=False, indent=1)
            dosya.write("\n")
