"""Orbit 'drawn' görünümü: yapay zeka olmadan, sade düz renkli çizim mekanlar.

Her mekan, story.py'nin kullandığı 1.12x büyük arka plan boyutunda (kamera yaklaşması payı) bir
numpy dizisi döndürür. Zemin çizgisi ekranda %80 yüksekliğe denk gelir (karakterlerin ayak hizası).
Renkler koyu ve sinematik: lacivert duvarlar, sıcak lamba ışıkları, ay ve şehir ışıkları.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .versus import W, H

SCALE = 1.12
WB, HB = int(W * SCALE), int(H * SCALE)
OY = (HB - H) // 2  # ekran üst kenarının arka plandaki yeri
OX = (WB - W) // 2


def sy(f):  # ekran oranı -> arka plan pikseli
    return OY + f * H


def sx(f):
    return OX + f * W


def _grad(top, bot):
    g = np.linspace(0, 1, HB, dtype=np.float32)[:, None, None]
    a = np.array(top, np.float32) + (np.array(bot, np.float32) - np.array(top, np.float32)) * g
    return Image.fromarray(np.repeat(a, WB, axis=1).astype(np.uint8))


def _glow(img, x, y, r, col, k=0.55):
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).ellipse([x - r, y - r, x + r, y + r], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(r * 0.45))
    a = np.asarray(img, np.float32)
    a += np.asarray(m, np.float32)[..., None] / 255.0 * np.array(col, np.float32) * k
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _floor(d, y, col, line=(70, 76, 104)):
    d.rectangle([0, y, WB, HB], fill=col)
    d.line([0, y, WB, y], fill=line, width=4)


def _window(img, d, x0, y0, x1, y1, night=True, rain=False, city=True, moon=True):
    d.rectangle([x0 - 14, y0 - 14, x1 + 14, y1 + 14], fill=(22, 24, 36))
    d.rectangle([x0, y0, x1, y1], fill=(14, 20, 40) if night else (120, 150, 190))
    if moon:
        d.ellipse([x1 - 120, y0 + 50, x1 - 50, y0 + 120], fill=(236, 232, 210))
    if city:
        rnd = random.Random(int(x0))
        x = x0
        while x < x1:
            bw, bh = rnd.randint(40, 90), rnd.randint(80, int((y1 - y0) * 0.6))
            d.rectangle([x, y1 - bh, x + bw, y1], fill=(24, 28, 46))
            for wy in range(int(y1 - bh + 14), int(y1 - 10), 26):
                for wx in range(int(x + 8), int(x + bw - 8), 18):
                    if rnd.random() < 0.35:
                        d.rectangle([wx, wy, wx + 7, wy + 10], fill=(255, 206, 120))
            x += bw + rnd.randint(4, 14)
    if rain:
        rnd = random.Random(3)
        for _ in range(60):
            rx, ry = rnd.uniform(x0, x1), rnd.uniform(y0, y1 - 30)
            d.line([rx, ry, rx - 6, ry + 28], fill=(90, 110, 150), width=2)
    mid = (x0 + x1) / 2
    d.line([mid, y0, mid, y1], fill=(22, 24, 36), width=12)
    d.line([x0, (y0 + y1) / 2, x1, (y0 + y1) / 2], fill=(22, 24, 36), width=12)
    return img


def _shelf(d, x0, y0, w, rows=3):
    rnd = random.Random(int(x0 + y0))
    cols = [(150, 70, 70), (70, 110, 160), (200, 160, 80), (90, 140, 100), (130, 90, 150), (180, 180, 190)]
    for r in range(rows):
        yy = y0 + r * 130
        d.rectangle([x0, yy + 110, x0 + w, yy + 122], fill=(60, 46, 40))
        x = x0 + 8
        while x < x0 + w - 20:
            bw = rnd.randint(16, 30)
            bh = rnd.randint(70, 104)
            d.rectangle([x, yy + 110 - bh, x + bw, yy + 110], fill=tuple(int(c * 0.6) for c in rnd.choice(cols)))
            x += bw + 3


def room(night=True, rain=False):
    img = _grad((30, 33, 52), (18, 20, 32))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    _floor(d, fy, (26, 24, 30))
    for i in range(0, WB, 120):  # tahta zemin çizgileri
        d.line([i, fy, i - 200, HB], fill=(34, 31, 38), width=3)
    img = _window(img, d, sx(0.50), sy(0.22), sx(0.92), sy(0.55), night=night, rain=rain)
    d = ImageDraw.Draw(img)
    _shelf(d, sx(0.04), sy(0.24), 300)
    # duvar lambası ışığı
    img = _glow(img, sx(0.30), sy(0.58), 360, (255, 180, 90), 0.35)
    img = _glow(img, sx(0.78), sy(0.30), 260, (120, 140, 220), 0.25)
    return img


def classroom(night=True):
    img = _grad((34, 40, 52), (20, 24, 32))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    _floor(d, fy, (30, 30, 34))
    # kara tahta
    d.rectangle([sx(0.06) - 16, sy(0.20) - 16, sx(0.62) + 16, sy(0.46) + 16], fill=(70, 56, 40))
    d.rectangle([sx(0.06), sy(0.20), sx(0.62), sy(0.46)], fill=(28, 52, 44))
    for i, (a, b, y) in enumerate(((0.10, 0.40, 0.25), (0.10, 0.52, 0.30), (0.10, 0.34, 0.35), (0.38, 0.56, 0.40))):
        d.line([sx(a), sy(y), sx(b), sy(y)], fill=(140, 170, 150), width=5)
    img = _window(img, d, sx(0.70), sy(0.18), sx(0.96), sy(0.52), night=night, city=False)
    d = ImageDraw.Draw(img)
    img = _glow(img, sx(0.84), sy(0.32), 300, (140, 160, 230), 0.25)
    return img


def hall():
    img = _grad((40, 44, 56), (22, 24, 30))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    _floor(d, fy, (34, 34, 40))
    for k in range(6):  # tavan ışıkları
        x = sx(0.08 + k * 0.17)
        d.rectangle([x - 50, sy(0.24), x + 50, sy(0.255)], fill=(240, 240, 230))
        img = _glow(img, x, sy(0.25), 140, (220, 220, 200), 0.35)
        d = ImageDraw.Draw(img)
    for r in range(3):  # arka sıralar
        y = sy(0.70 - r * 0.05)
        for k in range(7):
            x = sx(0.05 + k * 0.15) + r * 30
            d.rectangle([x, y, x + 90, y + 10], fill=(70, 60, 54))
            d.line([x + 10, y + 10, x + 10, y + 50], fill=(50, 46, 44), width=4)
    return img


def stage(gold=True):
    img = _grad((14, 12, 18), (6, 6, 10))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    d.rectangle([0, fy, WB, HB], fill=(30, 22, 20))
    d.line([0, fy, WB, fy], fill=(90, 70, 50), width=5)
    for x in (sx(0.0), sx(0.88)):  # perdeler
        for k in range(6):
            d.rectangle([x + k * 30, 0, x + k * 30 + 24, fy], fill=(90 - k * 6, 16, 24))
    # spot ışığı konisi
    cone = Image.new("L", img.size, 0)
    ImageDraw.Draw(cone).polygon([(sx(0.42), 0), (sx(0.58), 0), (sx(0.85), fy + 40), (sx(0.15), fy + 40)], fill=140)
    cone = cone.filter(ImageFilter.GaussianBlur(40))
    a = np.asarray(img, np.float32)
    col = np.array((255, 214, 140) if gold else (220, 226, 255), np.float32)
    a += np.asarray(cone, np.float32)[..., None] / 255.0 * col * 0.45
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    img = _glow(img, sx(0.5), fy, 380, tuple(col), 0.4)
    # seyirci kafaları
    d = ImageDraw.Draw(img)
    rnd = random.Random(5)
    for k in range(40):
        x, y = rnd.uniform(0, WB), sy(0.93) + rnd.uniform(0, 80)
        d.ellipse([x - 26, y - 26, x + 26, y + 26], fill=(10, 10, 14))
    return img


def street(rain=False):
    img = _grad((20, 22, 38), (12, 12, 20))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    rnd = random.Random(11)
    x = 0
    while x < WB:  # bina siluetleri
        bw, bh = rnd.randint(120, 240), rnd.randint(500, 1100)
        d.rectangle([x, fy - bh, x + bw, fy], fill=(26, 28, 44))
        for wy in range(int(fy - bh + 30), int(fy - 40), 46):
            for wx in range(int(x + 16), int(x + bw - 20), 34):
                if rnd.random() < 0.3:
                    d.rectangle([wx, wy, wx + 14, wy + 20], fill=(255, 200, 120))
        x += bw + rnd.randint(10, 30)
    _floor(d, fy, (22, 22, 28))
    for xx in (sx(0.2), sx(0.75)):  # sokak lambaları
        d.line([xx, fy, xx, sy(0.38)], fill=(50, 52, 64), width=10)
        d.line([xx, sy(0.38), xx + 60, sy(0.38)], fill=(50, 52, 64), width=10)
        img = _glow(img, xx + 60, sy(0.39), 300, (255, 190, 110), 0.5)
        d = ImageDraw.Draw(img)
    if rain:
        rnd = random.Random(4)
        for _ in range(200):
            rx, ry = rnd.uniform(0, WB), rnd.uniform(0, fy)
            d.line([rx, ry, rx - 8, ry + 36], fill=(70, 80, 110), width=2)
    return img


def desert(glow=False):
    img = _grad((40, 14, 22), (14, 8, 12)) if not glow else _grad((30, 18, 30), (60, 34, 24))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    rnd = random.Random(2)
    for _ in range(140):  # yıldızlar
        x, y, r = rnd.uniform(0, WB), rnd.uniform(sy(0.2), fy - 300), rnd.choice((1, 1, 2, 3))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(230, 220, 220))
    d.ellipse([sx(0.68), sy(0.26), sx(0.80), sy(0.26) + sx(0.12) - sx(0)], fill=(236, 220, 200))
    pts = [(0, fy)]
    for k in range(9):  # uzak dağlar
        pts.append((WB * k / 8, fy - 160 - 140 * abs(math.sin(k * 1.7))))
    pts.append((WB, fy))
    d.polygon(pts, fill=(30, 14, 20))
    _floor(d, fy, (24, 14, 16), line=(80, 40, 40))
    if glow:
        img = _glow(img, sx(0.82), fy, 420, (255, 190, 90), 0.6)
    return img


def stadium(full=False):
    img = _grad((10, 14, 30), (6, 8, 14))
    d = ImageDraw.Draw(img)
    fy = sy(0.80)
    d.rectangle([0, sy(0.42), WB, fy], fill=(24, 30, 52))  # tribün
    rnd = random.Random(8)
    for r in range(10):
        y = sy(0.44) + r * 40
        d.line([0, y, WB, y], fill=(32, 40, 66), width=3)
        if full:
            for _ in range(60):
                x = rnd.uniform(0, WB)
                d.ellipse([x - 9, y - 22, x + 9, y - 4], fill=tuple(rnd.choice([(200, 60, 70), (230, 230, 240), (60, 90, 200), (240, 190, 70)])))
    for x in (sx(0.1), sx(0.9)):  # projektörler
        d.rectangle([x - 70, sy(0.24), x + 70, sy(0.29)], fill=(240, 240, 255))
        img = _glow(img, x, sy(0.265), 300, (220, 230, 255), 0.6)
        d = ImageDraw.Draw(img)
    d.rectangle([0, fy, WB, HB], fill=(120, 46, 40))  # koşu pisti
    for k in range(4):
        y = fy + 40 + k * 60
        d.line([0, y, WB, y], fill=(220, 210, 210), width=4)
    return img


def studio():
    img = _grad((26, 26, 32), (10, 10, 14))
    return _glow(img, sx(0.5), sy(0.3), 600, (200, 200, 220), 0.25)


def pick(text: str):
    t = (text or "").lower()
    if any(k in t for k in ("classroom", "chalkboard")):
        return classroom()
    if any(k in t for k in ("exam hall", "hall", "office")):
        return hall()
    if any(k in t for k in ("bedroom", "room", "desk", "home")):
        return room(rain="rain" in t)
    if any(k in t for k in ("stage", "theatre", "theater", "graduation", "spotlight", "podium")):
        return stage()
    if "stadium" in t or "track" in t:
        return stadium(full=any(k in t for k in ("crowd", "packed", "full")))
    if any(k in t for k in ("desert", "plain", "mountain", "finish line")):
        return desert(glow=any(k in t for k in ("glow", "golden", "finish")))
    if any(k in t for k in ("street", "city", "road")):
        return street(rain="rain" in t)
    return studio()


def array(text: str, dark: float = 1.0) -> np.ndarray:
    return np.asarray(pick(text), np.float32) * dark
