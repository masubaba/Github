"""Ortak yardımcılar: yapılandırma, yollar, ffmpeg çağrıları."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
CACHE = ROOT / "cache"

load_dotenv(ROOT / ".env")

try:  # HTTPS için Windows sertifika deposunu kullan (antivirüs/proxy SSL incelemesinde gerekli)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass


def load_config(path: str | Path | None = None) -> dict:
    with open(path or ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_script(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not data.get("scenes") and data.get("mode") not in ("versus", "story", "pick"):
        raise ValueError(f"{path}: 'scenes' listesi boş")
    data["_path"] = str(Path(path).resolve())  # müzik konusu klasörden çıkarılır
    return data


CLIP_HISTORY = CACHE / "clip_history.json"


def used_clips() -> set[str]:
    try:
        return set(json.loads(CLIP_HISTORY.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def remember_clip(key: str, keep: int = 400) -> None:
    try:
        hist = json.loads(CLIP_HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        hist = []
    hist = [h for h in hist if h != key] + [key]
    CLIP_HISTORY.parent.mkdir(parents=True, exist_ok=True)
    CLIP_HISTORY.write_text(json.dumps(hist[-keep:]), encoding="utf-8")


def resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def env(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name, default)
    if val and val.startswith("buraya_"):
        return None  # yer tutucu: ayarlanmamış say
    return val


def need_binary(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise RuntimeError(f"'{name}' PATH'te bulunamadı. ffmpeg kurulu mu?")
    return exe


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Komut başarısız ({proc.returncode}): {' '.join(map(str, cmd))}\n{proc.stderr[-2000:]}")


def ffmpeg(*args: str) -> None:
    run([need_binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", *map(str, args)])


def duration(path: str | Path) -> float:
    out = subprocess.run(
        [need_binary("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def ff_path(p: str | Path) -> str:
    """ffmpeg filtre içinde kullanılacak Windows yolu (C\\:/...)."""
    return str(Path(p).resolve()).replace("\\", "/").replace(":", "\\:")


_HTTP = None


def http():
    """Ağ hatalarında bekleyip yeniden deneyen ortak requests oturumu (Pixabay/Pexels)."""
    global _HTTP
    if _HTTP is None:
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        _HTTP = requests.Session()
        retry = Retry(total=5, connect=5, read=5, backoff_factor=2,
                      status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
        _HTTP.mount("https://", HTTPAdapter(max_retries=retry))
        _HTTP.mount("http://", HTTPAdapter(max_retries=retry))
    return _HTTP
