"""Filmin sesi: müzik ve efektler, hepsi kodla üretilir; hazır kayıt ya da dış kaynak yoktur.

Film 96 vuruş/dakika ile kurulu: bir vuruş 0,625 sn, bir ölçü 2,5 sn. Sahne sınırları ölçü başına düşer.

Kullanım: python araclar/ses.py  ->  assets/ses.m4a (numpy, scipy, pyloudnorm ve ffmpeg gerekir)
"""

import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pyloudnorm
from scipy.io import wavfile
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

SR = 48_000
SURE = 105.0
VURUS = 0.625
OLCU = 4 * VURUS
KOK = Path(__file__).resolve().parent.parent
rng = np.random.default_rng(4323)


def bos():
    return np.zeros((int(SURE * SR) + SR, 2), dtype=np.float32)


def frekans(nota):
    return 440.0 * 2 ** ((nota - 69) / 12)


def koy(iz, ses, an, kazanc=1.0, yon=0.0):
    """Tek kanallı sesi `an` saniyesine, sağ sol dengesiyle ekler (yon: -1 sol, +1 sağ)."""
    bas = int(an * SR)
    son = min(bas + len(ses), len(iz))
    if son <= bas:
        return
    parca = ses[: son - bas] * kazanc
    iz[bas:son, 0] += parca * np.cos((yon + 1) * np.pi / 4)
    iz[bas:son, 1] += parca * np.sin((yon + 1) * np.pi / 4)


def zaman(sure):
    return np.arange(int(sure * SR)) / SR


def sozgec(ses, tur, kesim, derece=2):
    return sosfilt(butter(derece, kesim, tur, fs=SR, output="sos"), ses, axis=0)


# ---- çalgılar ----

def piyano(nota, sure=2.2, kuvvet=1.0):
    """Yumuşak elektrikli piyano: iki sinüs, biri ötekinin tınısını açıp kapatır."""
    t, f = zaman(sure), frekans(nota)
    tini = 2.7 * kuvvet * np.exp(-t * 3.0)
    govde = np.sin(2 * np.pi * f * t + tini * np.sin(2 * np.pi * f * t))
    can = 0.3 * kuvvet * np.exp(-t * 8) * np.sin(2 * np.pi * f * 7.01 * t)
    zarf = np.minimum(t / 0.004, 1) * np.exp(-t * (1.1 + nota / 90)) * np.minimum((sure - t) / 0.08, 1)
    return (govde + can) * zarf * kuvvet


def tahta(nota, kuvvet=1.0):
    """Marimba benzeri kısa vuruş."""
    t, f = zaman(0.7), frekans(nota)
    return kuvvet * np.minimum(t / 0.002, 1) * (
        np.sin(2 * np.pi * f * t) * np.exp(-t * 7.5)
        + 0.45 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 19)
        + 0.2 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 40))


def bas(nota, sure, kuvvet=1.0):
    t, f = zaman(sure), frekans(nota)
    ses = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 5)
    zarf = np.minimum(t / 0.008, 1) * np.exp(-t * 1.3) * np.minimum((sure - t) / 0.05, 1)
    return np.tanh(1.4 * ses * zarf) * 0.7 * kuvvet


def ortu(notalar, sure):
    """Arkadaki ince örtü: hafif akort farkıyla üst üste sesler, yavaş açılır."""
    t = zaman(sure)
    ses = np.zeros((len(t), 2))
    for n in notalar:
        for kayma, taraf in ((-0.05, 0), (0.05, 1), (0.0, 0), (0.0, 1)):
            f = frekans(n + kayma)
            faz = rng.uniform(0, 2 * np.pi)
            for k, g in ((1, 1.0), (2, 0.5), (3, 0.34), (4, 0.22), (6, 0.12)):
                ses[:, taraf] += g * np.sin(2 * np.pi * f * k * t + faz * k)
    zarf = np.minimum(t / 0.7, 1) * np.minimum((sure - t) / 0.7, 1)
    return ses * zarf[:, None] / (len(notalar) * 4)


def davul():
    t = zaman(0.34)
    f = 47 + 95 * np.exp(-t * 32)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11) + 0.25 * rng.normal(size=len(t)) * np.exp(-t * 260)


def celloz(kuvvet=1.0, sonme=55, alt=7000):
    """Çalkalama: kısa, tiz gürültü."""
    t = zaman(0.12)
    return sozgec(rng.normal(size=len(t)), "highpass", alt) * np.exp(-t * sonme) * np.minimum(t / 0.003, 1) * kuvvet


def anahtar(f=1240, sonme=17, sure=0.5):
    """Anahtarın demire değmesi: birbirinin katı olmayan sesler."""
    t = zaman(sure)
    ses = sum(g * np.sin(2 * np.pi * f * oran * t + i) * np.exp(-t * sonme * hiz)
              for i, (oran, g, hiz) in enumerate(((1, 1, 1), (1.52, 0.7, 1.3), (2.76, 0.55, 1.8), (4.18, 0.3, 2.6), (5.4, 0.22, 3.4))))
    return ses / 2.8 + 0.3 * rng.normal(size=len(t)) * np.exp(-t * 420)


def oda(ses, sure=1.6, kesim=5200):
    """Atölyenin yankısı."""
    n = int(sure * SR)
    t = np.arange(n) / SR
    darbe = rng.normal(size=(n, 2)) * np.exp(-t * 4.6 / sure)[:, None]
    darbe = sozgec(darbe, "lowpass", kesim, 1)
    darbe /= np.sqrt((darbe ** 2).sum(axis=0))
    return np.stack([fftconvolve(ses[:, k], darbe[:, k])[: len(ses)] for k in (0, 1)], axis=1).astype(np.float32)


KALDI, GECTI = 39.0, 53.97                # çekimde levhaların renk değiştirdiği anlar

# ---- müzik ----

# (bas notası, piyano akoru, tel ezgisi: sekiz sekizlik, 0 = sus)
FA = (41, (57, 60, 64, 67), (72, 0, 76, 0, 79, 76, 0, 72))
LA = (45, (55, 60, 64, 69), (72, 0, 76, 0, 81, 76, 0, 72))
RE = (38, (53, 57, 60, 65), (69, 0, 74, 0, 77, 74, 0, 72))
SI = (46, (53, 58, 62, 65), (70, 0, 74, 0, 77, 74, 0, 70))
DO = (36, (52, 55, 60, 67), (72, 0, 76, 0, 79, 76, 0, 74))
DONGU = (FA, DO, RE, SI)
SAF = (("fikir", 0, 3), ("ad", 3, 5), ("is", 5, 15), ("ret", 15, 18), ("test", 18, 21), ("gecti", 21, 30), ("olcum", 30, 33), ("neden", 33, 37), ("son", 37, 42))


def tel(nota, sure=0.9, kuvvet=1.0):
    """Çekilen tel: gürültüyle dolu bir gecikme hattı, her turda biraz yumuşar."""
    n = int(SR / frekans(nota)); hat = sozgec(rng.uniform(-1, 1, n), "lowpass", 5200, 1); ses = np.empty(int(sure * SR))
    for i in range(0, len(ses), n):
        p = ses[i:i + n]; p[:] = hat[: len(p)]; hat = 0.994 * (0.5 * hat + 0.5 * np.roll(hat, 1))
    return kuvvet * ses * np.minimum((sure - zaman(sure)) / 0.1, 1)


def muzik():
    kuru, islak, vurmali = bos(), bos(), bos()
    tekme = []

    def yatak(notalar, an, sure, k):
        parca = ortu(notalar, sure); i = int(an * SR); son = min(len(islak), i + len(parca))
        islak[i:son] += (parca[: son - i] * k).astype(np.float32)

    for ad, ilk, bitis in SAF:
        for o in range(ilk, bitis):
            a = o * OLCU
            kok, akor, ezgi = DONGU[(o - 5) % 4] if o >= 5 else (RE, SI, DO, FA, DO)[o]
            if ad == "ret":                              # kapı geri çevirir: müzik çekilir, tek bas ve bir saat kalır
                yatak((50, 57, 62, 65), a, OLCU + 0.8, 0.42)
                koy(kuru, bas(38, 1.1, 0.9), a, 0.42)
                for v in range(4):
                    koy(vurmali, celloz(0.7, 60), a + v * VURUS, 0.16, 0.2)
                if o == ilk + 1:
                    for i, n in enumerate((62, 65, 69)):
                        koy(islak, piyano(n, 2.2, 0.6), a + i * VURUS, 0.24, -0.2 + i * 0.2)
                continue
            if ad == "son" and o == bitis - 1:           # son akor bir ölçü önce vurdu, burada söner
                continue
            if ad == "son" and o == bitis - 2:
                for i, n in enumerate((41, 53, 60, 64, 67, 72, 76)):
                    koy(islak, piyano(n, 4.8, 0.9), a + i * 0.03, 0.3, (n - 60) / 26)
                yatak((53, 57, 60, 67), a, 4.9, 0.4)
                koy(kuru, bas(41, 3.6, 1.0), a, 0.42)
                for i, n in enumerate((72, 76, 79, 84)):
                    koy(islak, tel(n, 1.4, 0.8), a + VURUS * (1 + i / 2), 0.2, -0.3 + i * 0.2)
                continue
            dolu = {"fikir": 0.0, "ad": 0.55, "is": 0.8, "test": 0.7, "gecti": 1.0, "olcum": 0.8, "neden": 1.0, "son": 0.85}[ad]
            yatak(akor, a, OLCU + 0.7, 0.3)
            for v, sure, k in ((0, 1.6, 1.0), (2.5, 0.7, 0.6)):
                for i, n in enumerate(akor):
                    koy(islak, piyano(n, sure, 0.75 * k), a + v * VURUS + i * 0.012, 0.22, -0.4 + i * 0.26)
            if not dolu:
                continue
            for v, sure, k in ((0, 0.9, 1.0), (1.5, 0.3, 0.6), (2.5, 0.8, 0.85)):
                koy(kuru, bas(kok, sure, k), a + v * VURUS, 0.4)
            for s, n in enumerate(ezgi):
                if n and not (ad == "ad" and s % 4):
                    koy(islak, tel(n, 0.8, 1.0 if s % 4 == 0 else 0.75), a + s * VURUS / 2, 0.24 * dolu, 0.35 if s % 4 else -0.35)
            if ad != "ad":
                for v in (0, 2) if ad != "test" else (0,):
                    koy(vurmali, davul(), a + v * VURUS, 0.5 * dolu); tekme.append(a + v * VURUS)
                for s in range(8):
                    koy(vurmali, celloz(1.0 if s % 2 else 0.5, 48), a + s * VURUS / 2, 0.2 * dolu, 0.3)
                if ad != "test":
                    for v in (1, 3):
                        koy(vurmali, celloz(1.0, 34, 1800), a + v * VURUS, 0.24 * dolu, -0.1)

    # Davul vurunca örtü ve piyano hafifçe geri çekilir.
    nefes = np.ones(len(islak), dtype=np.float32)
    cukur = 1 - 0.25 * np.exp(-zaman(0.3) * 13)
    for a in tekme:
        i = int(a * SR); son = min(len(nefes), i + len(cukur))
        nefes[i:son] = np.minimum(nefes[i:son], cukur[: son - i])
    islak *= nefes[:, None]
    return kuru + islak + 0.34 * oda(islak, 1.9) + vurmali + 0.08 * oda(vurmali, 0.9)


# ---- efektler ----

def gum(f=70, sonme=13, gurultu=0.5):
    t = zaman(0.5)
    return np.sin(2 * np.pi * np.cumsum(f + 60 * np.exp(-t * 40)) / SR) * np.exp(-t * sonme) + gurultu * sozgec(rng.normal(size=len(t)), "lowpass", 1800) * np.exp(-t * 38)


def damga():
    t = zaman(0.45)
    return 1.1 * gum(78, 15, 0.9)[: len(t)] + 0.5 * sozgec(rng.normal(size=len(t)), "bandpass", (500, 3200)) * np.exp(-t * 60)


def esinti(sure=0.8, tepe=0.55, alt=300, ust=2600):
    """Kamera ray boyunca kayar."""
    t = zaman(sure)
    zarf = np.exp(-((t - sure * tepe) / (sure * 0.2)) ** 2)
    g = rng.normal(size=len(t))
    kisik, acik = sozgec(g, "bandpass", (alt, alt * 3)), sozgec(g, "bandpass", (alt * 2.5, ust * 1.6))
    return (kisik * 0.7 + acik * zarf) * zarf


def tik(f=2600, sonme=170):
    t = zaman(0.05)
    return (np.sin(2 * np.pi * f * t) * 0.6 + rng.normal(size=len(t)) * 0.4) * np.exp(-t * sonme)


def zil(nota, kuvvet=1.0):
    t, f = zaman(0.9), frekans(nota)
    return kuvvet * np.minimum(t / 0.003, 1) * (np.sin(2 * np.pi * f * t) * np.exp(-t * 6) + 0.3 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-t * 10))


def hata():
    t = zaman(0.34)
    kare = np.sign(np.sin(2 * np.pi * 116.5 * t)) + np.sign(np.sin(2 * np.pi * 123.5 * t))
    return sozgec(kare, "lowpass", 900) * 0.4 * np.minimum(t / 0.004, 1) * np.minimum((0.34 - t) / 0.05, 1)


def kagit(sure=0.5):
    t = zaman(sure)
    return sozgec(rng.normal(size=len(t)), "bandpass", (1800, 8000)) * np.sin(np.pi * np.minimum(t / sure, 1)) ** 2 * (0.7 + 0.3 * np.sin(2 * np.pi * 23 * t))


def demir(f=420, sonme=9):
    return 0.9 * anahtar(f, sonme, 0.9)


def circir(sayi, sure, bas_an, f=1900):
    """Vida ya da sayaç dişlisi: sıklığı değişen tıklar. (an, ses) çiftleri verir."""
    return [(bas_an + sure * (i / sayi) ** 0.8, tik(f + 40 * (i % 3), 260)) for i in range(sayi)]


def efekt():
    iz = bos()
    ekle = lambda ses, an, k=1.0, yon=0.0: koy(iz, np.asarray(ses), an, k, yon)

    ekle(kagit(0.9), 0.625, 0.07)
    ekle(gum(90, 18, 0.5), 1.86, 0.4, 0.4)                 # halka dışarıda kalan paranteze oturur
    ekle(gum(110, 24, 0.7), 5.0, 0.55, 0.4)                # "bitti" etiketi
    for an in (7.5, 12.5, 82.5):                           # beş levha kapanır, açılır
        ekle(esinti(0.8, 0.5, 300, 2200), an - 0.45, 0.2)
        for i in range(5):
            ekle(tik(900 + 60 * i, 120), an - 0.12 + i * 0.045, 0.14, -0.5 + i * 0.25)
    for an in (22.5, 37.5, 45.0, 52.5, 75.0):        # ekran kayar
        ekle(esinti(0.7, 0.5, 350, 2200), an - 0.38, 0.13)
    for an in (13.7, 15.5, 18.25, 21.15, 70.6):            # fare tıkları (çekim listesindeki anlar)
        ekle(tik(1300, 90), an, 0.34, 0.3)
    for i in range(30):                                    # perde arkasında satırlar akıyor
        ekle(tik(2300 + 130 * (i % 4), 190), 23.6 + i * 0.36, 0.06, -0.3)
    for i in range(14):
        ekle(tik(2300 + 130 * (i % 4), 190), 45.4 + i * 0.42, 0.06, -0.3)
    ekle(gum(82, 14, 0.8), KALDI, 0.75, -0.3)               # kapı: Kaldı
    for i, n in enumerate((72, 76, 79, 84, 88)):            # kapı: beş kez Geçti
        ekle(zil(n), GECTI + i * 0.09, 0.2, -0.4 + i * 0.2)
    ekle(gum(90, 18, 0.5), 62.08, 0.35, 0.0)
    ekle(zil(79), 64.08, 0.2, 0.3)
    ekle(zil(76), 70.85, 0.2, 0.3)
    ekle(zil(84), 71.0, 0.16, 0.3)
    for i in range(17):                                    # docker compose up
        ekle(tik(2300 + 90 * (i % 4)), 93.02 + i * 0.05, 0.12, -0.3)
    for i in range(4):
        ekle(tik(1100 + 80 * i, 110), 95.32 + i * 0.3125, 0.16, -0.4 + i * 0.27)
    ekle(esinti(0.7, 0.5, 350, 2200), 92.4, 0.13)
    for i, n in enumerate((72, 76, 79)):                   # üç neden
        ekle(zil(n), 84.0 + i * 1.875, 0.16, -0.3 + i * 0.3)
    return iz + 0.16 * oda(iz, 1.1, 6000)


MUZIK_KAZANCI, EFEKT_KAZANCI = 0.62, 0.95
HEDEF_LUFS, TAVAN = -16.0, 10 ** (-3.8 / 20)     # aac kodlaması tepeleri 2 dB kadar büyütür


def tavana_indir(ses, tavan):
    """Tavanı aşan tepeleri, 4 ms önceden başlayarak yumuşakça bastırır. Tepe, örneklerin arasında da aranır."""
    pencere = int(0.008 * SR)
    sik = np.abs(resample_poly(ses, 4, 1, axis=0)).max(axis=1)[: 4 * len(ses)].reshape(-1, 4).max(axis=1)
    gerekli = np.minimum(1, tavan / np.maximum(sik, 1e-9))
    return ses * uniform_filter1d(minimum_filter1d(gerekli, 2 * pencere + 1), pencere)[:, None]


def karistir():
    ses = MUZIK_KAZANCI * muzik() + EFEKT_KAZANCI * efekt()
    ses = sozgec(ses[: int(SURE * SR)], "highpass", 28).astype(np.float64)
    son = int(1.2 * SR)
    ses[-son:] *= (np.linspace(1, 0, son) ** 1.4)[:, None]
    olcer = pyloudnorm.Meter(SR)
    for _ in range(3):                       # tavan sesi biraz kısar; hedefe birkaç turda oturur
        ses = tavana_indir(ses * 10 ** ((HEDEF_LUFS - olcer.integrated_loudness(ses)) / 20), TAVAN)
    print(f"{olcer.integrated_loudness(ses):.1f} LUFS, tepe {20 * np.log10(np.abs(ses).max()):.1f} dBFS")
    return ses


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as gecici:
        ham = Path(gecici) / "ses.wav"
        wavfile.write(ham, SR, (karistir() * 32767).astype(np.int16))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ham, "-c:a", "aac", "-b:a", "224k", KOK / "assets" / "ses.m4a"], check=True)
    print("assets/ses.m4a yazıldı")
