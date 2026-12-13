"""Müzik kataloğu, İndirilenler'den içe aktarma ve videoya göre otomatik müzik seçimi."""
from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

import yaml

from .common import CACHE, ROOT

MUSIC_DIR = ROOT / "assets" / "music"
CATEGORIES = ("relax", "facts", "psychology")
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg"}
HISTORY = CACHE / "music_history.json"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def catalog() -> list[dict]:
    f = MUSIC_DIR / "manifest.yaml"
    if not f.exists():
        return []
    return (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("tracks", [])


def match_track(filename: str, tracks: list[dict]) -> dict | None:
    """Dosya adını katalogdaki parça adıyla eşleştirir (en uzun eşleşen ad kazanır)."""
    name = _norm(Path(filename).stem)
    hits = [t for t in tracks if _norm(t["title"]) and _norm(t["title"]) in name]
    # aynı adlı parçalarda sanatçısı da dosya adında geçen kazanır (ör. iki farklı 'Snowfall')
    return max(hits, key=lambda t: (_norm(str(t.get("artist", ""))) in name, len(t["title"]))) if hits else None


def plan_import(src: Path) -> list[tuple[Path, Path, dict]]:
    tracks = catalog()
    plan = []
    for f in sorted(src.iterdir()):
        if f.is_file() and f.suffix.lower() in AUDIO_EXT:
            t = match_track(f.name, tracks)
            if t:
                plan.append((f, MUSIC_DIR / t["category"] / f.name, t))
    return plan


def import_music(src: Path, apply: bool, log=print) -> int:
    plan = plan_import(src)
    if not plan:
        log(f"{src} içinde listedeki parçalardan hiçbiri bulunamadı.")
        return 0
    for f, dest, t in plan:
        state = "zaten var" if dest.exists() else ("taşındı" if apply else "taşınacak")
        log(f"  [{t['category']:<10}] {f.name}  ->  {state}")
        if apply and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(dest))
    if not apply:
        log(f"\n{len(plan)} parça bulundu. Taşımak için aynı komutu --apply ile çalıştır.")
    return len(plan)


def category_for(script: dict) -> str:
    mc = script.get("music_category")
    if mc:  # senaryo kategoriyi açıkça seçtiyse başka konunun müziğine düşme
        return mc
    path = Path(script.get("_path", ""))
    for part in reversed(path.parts):
        if part in CATEGORIES:
            return part
    return "relax" if script.get("mode") == "relax" else "facts"


def _history() -> list[str]:
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _remember(track: Path) -> None:
    hist = [h for h in _history() if h != track.name] + [track.name]
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(hist[-50:], ensure_ascii=False, indent=0), encoding="utf-8")


def credit_for(track) -> str:
    """Parçanın açıklamaya yazılması gereken atıf satırı (manifest 'credit'); yoksa boş."""
    t = match_track(Path(track).name, catalog()) if track else None
    return str((t or {}).get("credit") or "").strip()


def pick(script: dict) -> tuple[Path | None, str]:
    """Videonun konusuna (klasör/mode) ve isteğe bağlı music_mood'a göre parça seçer.
    Son kullanılan parçalar mümkün olduğunca tekrar edilmez. Dönüş: (dosya, açıklama)."""
    cat = category_for(script)
    files = [f for f in (MUSIC_DIR / cat).glob("*") if f.suffix.lower() in AUDIO_EXT] if (MUSIC_DIR / cat).exists() else []
    where = cat
    if not files:  # eski düzen: doğrudan assets\music içindeki dosyalar
        files = [f for f in MUSIC_DIR.glob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXT]
        where = "genel"
    if not files:
        return None, cat

    mood = script.get("music_mood")
    if mood:
        tracks = catalog()
        moody = [f for f in files if (match_track(f.name, tracks) or {}).get("mood") == mood]
        if moody:
            files, where = moody, f"{where}/{mood}"

    hist = _history()
    recent = set(hist[-max(0, min(len(files) - 1, 8)):])  # havuz küçükse daha az parça hariç tut
    fresh = [f for f in files if f.name not in recent] or files
    # hiç kullanılmamışlar önce, sonra en eski kullanılanlar
    never = [f for f in fresh if f.name not in hist]
    choice = random.choice(never) if never else min(fresh, key=lambda f: hist.index(f.name))
    _remember(choice)
    return choice, where
