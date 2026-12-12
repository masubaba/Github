"""Pixabay video API ile stok video arama ve indirme (ücretsiz anahtar: pixabay.com/api/docs)."""
from __future__ import annotations

import hashlib
import random
from pathlib import Path

import re

import requests

from .common import CACHE, env, http, remember_clip, used_clips

API = "https://pixabay.com/api/videos/"


def _pick_file(video: dict, want_w: int) -> dict | None:
    files = [f for f in video.get("videos", {}).values() if f.get("url") and f.get("width")]
    if not files:
        return None
    # Pixabay'de çoğu video yatay; kırpınca 9:16'da yeterli netlik için yüksekliği hedefe yakın olanı seç
    want_h = want_w * 16 // 9
    def score(f):
        h = f["height"]
        return (h < want_h * 0.5, abs(h - want_h))  # çok düşük çözünürlüğü sona at
    return min(files, key=score)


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
        params={"key": key, "q": query[:100], "per_page": max(3, int(cfg.get("per_page", 20))),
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
    portrait = [h for h in hits if any(f.get("height", 0) > f.get("width", 1) for f in h.get("videos", {}).values())]
    pool = [h for h in (portrait or hits) if h.get("duration", 0) >= min_duration] or portrait or hits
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
