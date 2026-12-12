"""Stok video kaynağı seçimi: pexels | pixabay | auto (anahtarı olan kaynaklar sırayla denenir)."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote_plus

from . import pexels, pixabay
from .common import env

SOURCES = {
    "pexels": (pexels.fetch_clip, "PEXELS_API_KEY"),
    "pixabay": (pixabay.fetch_clip, "PIXABAY_API_KEY"),
}


def active_sources(cfg: dict) -> list[str]:
    choice = cfg.get("stock", {}).get("source", "auto")
    order = list(SOURCES) if choice == "auto" else [choice]
    if choice == "auto" and cfg.get("stock", {}).get("prefer") in SOURCES:
        order.sort(key=lambda s: s != cfg["stock"]["prefer"])
    return [s for s in order if s in SOURCES and env(SOURCES[s][1])]


def fetch_clip(query: str, min_duration: float, cfg: dict, want_w: int, log=print) -> tuple[Path | None, str | None]:
    boost = (cfg.get("stock", {}).get("query_boost") or {}).get((query or "").strip().lower())
    if boost:  # kanal ayarı: sıradan sorgu yerine daha güçlü/dinamik bir sahne (ör. gym -> boxing training)
        import random
        query = random.choice(boost) if isinstance(boost, list) else str(boost)
    for name in active_sources(cfg):
        fn = SOURCES[name][0]
        try:
            clip = fn(query, min_duration, cfg.get(name, {}), want_w)
        except Exception as e:  # ağ/anahtar hatası -> sıradaki kaynak
            msg, key = str(e), env(SOURCES[name][1]) or ""
            if key:
                msg = msg.replace(key, "***").replace(quote_plus(key), "***")
            if "400" in msg and name == "pixabay":
                msg += " (anahtar geçersiz olabilir: python main.py set-key pixabay)"
            log(f"  ! {name} hatası ({query}): {msg[:300]}")
            continue
        if clip:
            return clip, name
    return None, None
