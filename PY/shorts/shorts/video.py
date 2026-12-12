"""Senaryodan 9:16 dikey video üretimi (ffmpeg)."""
from __future__ import annotations

import random
import re
import textwrap
from pathlib import Path

from . import pexels, tts
from .common import OUTPUT, ROOT, duration, ff_path, ffmpeg


def slugify(s: str) -> str:
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.translate(tr)).strip("-").lower()
    return s[:60] or "video"


def _drawtext(text_file: Path, sub: dict) -> str:
    return (
        f"drawtext=fontfile='{ff_path(sub['font'])}':textfile='{ff_path(text_file)}':expansion=none"
        f":fontsize={sub['size']}:fontcolor={sub['color']}"
        f":borderw={sub['border_width']}:bordercolor={sub['border_color']}"
        f":line_spacing=12:text_align=C:x=(w-text_w)/2:y={sub['y']}"
    )


def render_scene(i: int, scene: dict, work: Path, cfg: dict, log=print) -> Path:
    v, sub = cfg["video"], cfg["subtitles"]
    W, H, fps = v["width"], v["height"], v["fps"]

    wav = work / f"s{i:02d}.wav"
    engine = tts.synthesize(scene["text"], wav, cfg["tts"])
    dur = duration(wav) + float(v.get("scene_padding", 0.3))

    clip = None
    if scene.get("query"):
        try:
            clip = pexels.fetch_clip(scene["query"], dur, cfg["pexels"], W)
        except Exception as e:  # ağ hatası vb. -> düz arka plan
            log(f"  ! Pexels hatası ({scene['query']}): {e}")
    if scene.get("clip"):  # senaryoda yerel klip verilmişse o kullanılır
        clip = (ROOT / scene["clip"]) if not Path(scene["clip"]).is_absolute() else Path(scene["clip"])

    if clip:
        bg = ["-stream_loop", "-1", "-i", str(clip)]
    else:
        bg = ["-f", "lavfi", "-i", f"color=c={v['background_color']}:s={W}x{H}:r={fps}"]

    filters = [f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", f"fps={fps}", "setsar=1"]
    if sub.get("enabled", True):
        txt = work / f"s{i:02d}_sub.txt"
        txt.write_text("\n".join(textwrap.wrap(scene["text"], sub["max_chars_per_line"])), encoding="utf-8", newline="\n")
        filters.append(_drawtext(txt, sub))
    filters.append("format=yuv420p")

    out = work / f"s{i:02d}.mp4"
    ffmpeg(
        *bg, "-i", wav,
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", ",".join(filters), "-af", "apad,aresample=48000", "-ac", "2",
        "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", v["preset"], "-crf", str(v["crf"]), "-r", str(fps),
        "-c:a", "aac", "-b:a", "160k", out,
    )
    log(f"  sahne {i + 1}: {dur:.1f} sn, ses={engine}, arka plan={'pexels' if clip else 'düz renk'}")
    return out


def build(script: dict, cfg: dict, name: str | None = None, log=print) -> Path:
    name = name or slugify(script.get("title", "video"))
    work = OUTPUT / name / "parts"
    work.mkdir(parents=True, exist_ok=True)

    parts = [render_scene(i, sc, work, cfg, log) for i, sc in enumerate(script["scenes"])]

    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    joined = work / "joined.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined)

    final = OUTPUT / name / f"{name}.mp4"
    music_dir = ROOT / "assets" / "music"
    tracks = sorted(music_dir.glob("*.mp3")) + sorted(music_dir.glob("*.m4a"))
    vol = float(cfg["video"].get("music_volume", 0))
    if script.get("music") is False or not tracks or vol <= 0:
        ffmpeg("-i", joined, "-c", "copy", "-movflags", "+faststart", final)
    else:
        track = random.choice(tracks)
        ffmpeg(
            "-i", joined, "-stream_loop", "-1", "-i", track,
            "-filter_complex", f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", final,
        )
        log(f"  müzik: {track.name}")

    total = duration(final)
    log(f"Bitti: {final} ({total:.1f} sn)")
    if total > 180:
        log("  ! Uyarı: Shorts için 3 dakikadan uzun.")
    return final
