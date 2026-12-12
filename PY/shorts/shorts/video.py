"""Senaryodan 9:16 dikey video üretimi (ffmpeg)."""
from __future__ import annotations

import random
import re
import textwrap
from pathlib import Path

from . import music, stock, tts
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


def _local(p: str) -> Path:
    return Path(p) if Path(p).is_absolute() else ROOT / p


def render_scene(i: int, scene: dict, work: Path, cfg: dict, mode: str, log=print) -> Path:
    v, sub = cfg["video"], dict(cfg["subtitles"])
    W, H, fps = v["width"], v["height"], v["fps"]
    text = (scene.get("text") or "").strip()

    if mode == "relax":
        # Konuşma yok: süre senaryodan, ses kanalı sessiz (müzik sonra eklenir)
        rx = cfg["relax"]
        dur = float(scene.get("duration", rx["scene_duration"]))
        audio_in = ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        engine = "yok"
        sub["y"] = rx.get("text_y", sub["y"])
        fade = float(rx.get("fade", 0))
    else:
        if not text:
            raise ValueError(f"Sahne {i + 1}: bilgi modunda 'text' zorunlu")
        wav = work / f"s{i:02d}.wav"
        engine = tts.synthesize(text, wav, cfg["tts"])
        dur = duration(wav) + float(v.get("scene_padding", 0.3))
        audio_in = ["-i", str(wav)]
        fade = 0.0

    clip, source = None, None
    if scene.get("clip"):  # yerel klip verilmişse stok siteye gidilmez
        clip, source = _local(scene["clip"]), "yerel"
    elif scene.get("query"):
        clip, source = stock.fetch_clip(scene["query"], dur, cfg, W, log)

    if clip:
        bg = ["-stream_loop", "-1", "-i", str(clip)]
    else:
        bg = ["-f", "lavfi", "-i", f"color=c={v['background_color']}:s={W}x{H}:r={fps}"]

    filters = [f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", f"fps={fps}", "setsar=1"]
    if text and sub.get("enabled", True):
        txt = work / f"s{i:02d}_sub.txt"
        txt.write_text("\n".join(textwrap.wrap(text, sub["max_chars_per_line"])), encoding="utf-8", newline="\n")
        filters.append(_drawtext(txt, sub))
    if fade > 0 and dur > 2 * fade:
        filters += [f"fade=t=in:st=0:d={fade}", f"fade=t=out:st={dur - fade:.3f}:d={fade}"]
    filters.append("format=yuv420p")

    out = work / f"s{i:02d}.mp4"
    ffmpeg(
        *bg, *audio_in,
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", ",".join(filters), "-af", "apad,aresample=48000", "-ac", "2",
        "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", v["preset"], "-crf", str(v["crf"]), "-maxrate", v.get("maxrate", "8M"), "-bufsize", v.get("bufsize", "16M"), "-r", str(fps),
        "-c:a", "aac", "-b:a", "160k", out,
    )
    log(f"  sahne {i + 1}: {dur:.1f} sn, ses={engine}, arka plan={source or 'düz renk'}")
    return out


def _pick_music(script: dict) -> Path | None:
    m = script.get("music")
    if m is False:
        return None
    if isinstance(m, str):
        p = _local(m)
        if not p.exists():
            raise FileNotFoundError(f"Müzik dosyası yok: {p}")
        return p
    return music.pick(script)[0]


def build(script: dict, cfg: dict, name: str | None = None, log=print) -> Path:
    mode = script.get("mode", "info")
    if mode not in ("info", "relax"):
        raise ValueError(f"Bilinmeyen mode: {mode} (info ya da relax olmalı)")
    name = name or slugify(script.get("title", "video"))
    work = OUTPUT / name / "parts"
    work.mkdir(parents=True, exist_ok=True)

    cfg = {**cfg, "tts": {**cfg["tts"], "voice": script.get("voice"), "profile": script.get("profile")}}
    auto = (cfg.get("music") or {}).get("auto_import_from")
    if auto and Path(auto).expanduser().exists():  # yeni inen müzikleri sormadan doğru klasöre al
        music.import_music(Path(auto).expanduser(), apply=True, log=lambda m: log(m) if "taşındı" in m else None)
    track = _pick_music(script)
    if mode == "relax" and not track:
        raise FileNotFoundError(
            "Rahatlatıcı videolar için müzik zorunlu: assets\\music\\relax klasörüne müzik koy "
            "(python main.py import-music) "
            "ya da senaryoda 'music: dosya.mp3' yaz."
        )

    log(f"Format: {'rahatlatıcı (konuşmasız)' if mode == 'relax' else 'bilgi (seslendirmeli)'}")
    parts = [render_scene(i, sc, work, cfg, mode, log) for i, sc in enumerate(script["scenes"])]

    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    joined = work / "joined.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined)

    final = OUTPUT / name / f"{name}.mp4"
    vol = float(cfg["relax"]["music_volume"] if mode == "relax" else cfg["video"].get("music_volume", 0))
    if not track or vol <= 0:
        ffmpeg("-i", joined, "-c", "copy", "-movflags", "+faststart", final)
    else:
        total = duration(joined)
        fo = min(2.0, total / 4)
        ffmpeg(
            "-i", joined, "-stream_loop", "-1", "-i", track,
            "-filter_complex",
            f"[1:a]volume={vol},afade=t=in:d=1,afade=t=out:st={total - fo:.3f}:d={fo:.3f}[m];"
            f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", final,
        )
        log(f"  müzik ({music.category_for(script)}): {track.name}")

    total = duration(final)
    log(f"Bitti: {final} ({total:.1f} sn)")
    if total > 180:
        log("  ! Uyarı: Shorts için 3 dakikadan uzun.")
    return final
