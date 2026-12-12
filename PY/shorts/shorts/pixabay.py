"""Pixabay video API ile stok video arama ve indirme (ücretsiz anahtar: pixabay.com/api/docs)."""
from __future__ import annotations

import hashlib
import random
from pathlib import Path

import re

import requests

from .common import CACHE, env, http, remember_clip, used_clips

API = "https://pixabay.com/api/videos/"


def _eff(f: dict) -> int:
    """9:16 kırpıldıktan sonra kalan gerçek genişlik (1080'e ne kadar yakınsa o kadar net)."""
    return int(min(f.get("width", 0), f.get("height", 0) * 9 / 16))


def _pick_file(video: dict, want_w: int) -> dict | None:
    files = [f for f in video.get("videos", {}).values() if f.get("url") and f.get("width")]
    if not files:
        return None
    # Kırpılınca hedef genişliği (1080) karşılayan en küçük dosya; yoksa en netini al
    good = [f for f in files if _eff(f) >= want_w * 0.95]
    return min(good, key=lambda f: f["width"] * f["height"]) if good else max(files, key=_eff)


def _best_eff(hit: dict) -> int:
    return max((_eff(f) for f in hit.get("videos", {}).values() if f.get("url")), default=0)


def fetch_clip(query: str, min_duration: float, cfg: dict, want_w: int = 1080) -> Path | None:
    """Sorguya uygun bir klip indirir; anahtar yoksa ya da sonuç yoksa None döner."""
    key = env("PIXABAY_API_KEY")
    if not key:
        return None
    no_people = bool(re.search(r"(no|without) (people|person|humans?)", query, re.I))
    if no_people:  # Pixabay "no people" kelimelerini aramaya katar; ifadeyi çıkarıp etiketlerden süzüyoruz
        query = re.sub(r"(no|without) (people|person|humans?)", " ", query, flags=re.I).strip()
    r = http().get(
        API,
        params={"key": key, "q": query[:100], "per_page": max(3, int(cfg.get("per_page", 40))),
                "safesearch": "true", "video_type": cfg.get("video_type", "film")},
        timeout=30,
    )
    r.raise_for_status()
    hits = r.json().get("hits", [])
    if no_people:
        bad = {"people", "person", "man", "men", "woman", "women", "girl", "boy", "child", "children",
               "human", "kid", "kids", "couple", "family", "tourist", "hiker", "walking", "silhouette"}
        hits = [h for h in hits if not bad & {t.strip().lower() for t in h.get("tags", "").split(",")}]
    if not hits:
        return None
    # Alaka: etiketleri sorgu kelimeleriyle en çok örtüşen klipler (netlik sıralaması alakasız klip seçmesin)
    stop = {"the", "and", "with", "from", "into", "at", "of", "on", "in", "a", "an", "to", "for"}
    words = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2 and w not in stop]
    def _score(h):
        tags = h.get("tags", "").lower()
        return sum(1 for w in words if w in tags or w.rstrip("s") in tags)
    top = hits[:20]
    best = max((_score(h) for h in top), default=0)
    if best > 0:
        need = best if len(words) <= 2 else max(1, best - 1)
        hits = [h for h in top if _score(h) >= need]
    else:
        hits = hits[:8]
    # Netlik: kırpınca ~1080 genişlik veren klipler önce (4K yatay ya da dikey); bulanık upscale olmasın
    for floor in (want_w * 0.95, want_w * 0.66, 0):
        sharp = [h for h in hits if _best_eff(h) >= floor]
        if sharp:
            break
    # Süre: sahneden kısa klip döngüye girer; önce yeterince uzun olanlar, yoksa en uzunlar
    long_ = [h for h in sharp if h.get("duration", 0) >= min_duration + 0.5]
    pool = long_ or sorted(sharp, key=lambda h: -h.get("duration", 0))[:3]
    used = used_clips()
    pool = [h for h in pool if f"pixabay:{h.get('id')}" not in used] or pool  # daha önce kullanılanları atla
    hit = random.choice(pool)
    remember_clip(f"pixabay:{hit.get('id')}")
    f = _pick_file(hit, want_w)
    if not f:
        return None

    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / ("pxb_" + hashlib.sha1(f["url"].encode()).hexdigest()[:16] + ".mp4")
    if not dest.exists():
        with http().get(f["url"], stream=True, timeout=120) as dl:
            dl.raise_for_status()
            tmp = dest.with_suffix(".part")
            with open(tmp, "wb") as fh:
                for chunk in dl.iter_content(1 << 16):
                    fh.write(chunk)
            tmp.replace(dest)
    return dest
