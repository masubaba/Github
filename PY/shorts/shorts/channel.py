"""Çoklu kanal desteği.

Varsayılan kanal (Calmtime) eski düzeni kullanır: content/, logs/, output/, credentials/.
Ek kanallar channels/<ad>/ altında kendi klasörlerini kullanır:

  channels/<ad>/channel.yaml           config.yaml üstüne yazılan ayarlar (config: {...})
  channels/<ad>/content/queue/<konu>/  kuyruk
  channels/<ad>/content/done/          yüklenenler
  channels/<ad>/logs/                  log, durum ve kilit dosyası
  channels/<ad>/output/                üretilen videolar
  channels/<ad>/credentials/           client_secret.json + token.json (kanala özel)
  channels/<ad>/cache/                 müzik geçmişi

Kullanım:  python main.py --channel orbit auto
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from .common import ROOT

CHANNELS = ROOT / "channels"


def available() -> list[str]:
    return sorted(p.name for p in CHANNELS.glob("*") if (p / "channel.yaml").exists()) if CHANNELS.exists() else []


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def apply(name: str, cfg: dict) -> dict:
    """Kanalın klasörlerini ve ayarlarını etkinleştirir, birleştirilmiş config'i döner."""
    base = CHANNELS / name
    f = base / "channel.yaml"
    if not f.exists():
        raise FileNotFoundError(f"Kanal bulunamadı: {f}  (var olanlar: {', '.join(available()) or '-'})")
    ch = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    cfg = _merge(cfg, ch.get("config") or {})
    cfg["_channel"] = name

    from . import auto, common, music, video
    auto.QUEUE = base / "content" / "queue"
    auto.DONE = base / "content" / "done"
    auto.LOGS = base / "logs"
    auto.STATE = auto.LOGS / "auto_state.json"
    auto.LOG_CSV = auto.LOGS / "auto_log.csv"
    common.OUTPUT = video.OUTPUT = base / "output"
    music.HISTORY = base / "cache" / "music_history.json"
    os.environ["YOUTUBE_CLIENT_SECRETS"] = str(base / "credentials" / "client_secret.json")
    os.environ["YOUTUBE_TOKEN_FILE"] = str(base / "credentials" / "token.json")
    for d in (auto.QUEUE, auto.DONE, auto.LOGS, base / "credentials"):
        d.mkdir(parents=True, exist_ok=True)
    for t in cfg.get("auto", {}).get("rotation", []):
        (auto.QUEUE / t).mkdir(parents=True, exist_ok=True)
    return cfg
