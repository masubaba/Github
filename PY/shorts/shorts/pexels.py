"""Pexels API ile dikey stok video arama ve indirme (ücretsiz anahtar gerekir)."""
from __future__ import annotations

import hashlib
import random
from pathlib import Path

import requests

from .common import CACHE, env, http, remember_clip, used_clips

API = "https://api.pexels.com/videos/search"


def _pick_file(video: dict, want_w: int) -> dict | None:
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
    if not files:
        return None
    eff = lambda f: int(min(f["width"], f["height"] * 9 / 16))  # 9:16 kırpınca kalan genişlik
    good = [f for f in files if eff(f) >= want_w * 0.95]
    return min(good, key=lambda f: f["width"] * f["height"]) if good else max(files, key=eff)


def fetch_clip(query: str, min_duration: float, cfg: dict, want_w: int = 1080) -> Path | None:
    """Sorguya uygun bir klip indirir; anahtar yoksa ya da sonuç yoksa None döner."""
    key = env("PEXELS_API_KEY")
    if not key:
        return None
    r = http().get(
        API,
        headers={"Authorization": key},
        params={"query": query, "orientation": cfg.get("orientation", "portrait"),
                "size": cfg.get("size", "medium"), "per_page": cfg.get("per_page", 8)},
        timeout=30,
    )
    r.raise_for_status()
    videos = r.json().get("videos", [])
    if not videos:
        return None
    long_enough = [v for v in videos if v.get("duration", 0) >= min_duration]
    pool = long_enough or videos
    used = used_clips()
    pool = [v for v in pool if f"pexels:{v.get('id')}" not in used] or pool
    video = random.choice(pool)
    remember_clip(f"pexels:{video.get('id')}")
    f = _pick_file(video, want_w)
    if not f:
        return None

    CACHE.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha1(f["link"].encode()).hexdigest()[:16] + ".mp4"
    dest = CACHE / name
    if not dest.exists():
        with http().get(f["link"], stream=True, timeout=120) as dl:
            dl.raise_for_status()
            tmp = dest.with_suffix(".part")
            with open(tmp, "wb") as fh:
                for chunk in dl.iter_content(1 << 16):
                    fh.write(chunk)
            tmp.replace(dest)
    return dest
