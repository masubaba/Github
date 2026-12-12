"""Referans video analizi: indir, kare çıkar, altyazı al, temel ölçümleri yaz, videoyu sil.

Çıktı: analysis/<video-id>/  (frames/, scenes/, subtitles, summary.md, summary.json)
Sadece tarz incelemesi içindir; indirilen video iş bitince silinir.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .common import ROOT, duration, ffmpeg, need_binary

OUT = ROOT / "analysis"


def _ytdlp(url: str, work: Path) -> dict:
    import yt_dlp
    opts = {
        "outtmpl": str(work / "video.%(ext)s"),
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["en", "en-orig", "tr"],
        "subtitlesformat": "vtt",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    opts["subtitleslangs"] = ["en", "en-orig"]
    opts["sleep_interval_subtitles"] = 2
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=True)
    except Exception as e:  # altyazı sınırı (429) videoyu engellemesin: altyazısız tekrar dene
        if "subtitle" not in str(e).lower():
            raise
        opts.update(writesubtitles=False, writeautomaticsub=False)
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=True)


def _scene_times(video: Path, threshold: float = 0.3) -> list[float]:
    proc = subprocess.run(
        [need_binary("ffmpeg"), "-hide_banner", "-i", str(video), "-vf",
         f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", proc.stderr)]


def _loudness(video: Path) -> str:
    proc = subprocess.run(
        [need_binary("ffmpeg"), "-hide_banner", "-i", str(video), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", proc.stderr)
    return f"{m[-1]} LUFS" if m else "?"


def _vtt_to_text(vtt: Path) -> str:
    lines, last = [], None
    for ln in vtt.read_text(encoding="utf-8", errors="replace").splitlines():
        if "-->" in ln or not ln.strip() or ln.startswith(("WEBVTT", "Kind:", "Language:")) or ln.strip().isdigit():
            continue
        t = re.sub(r"<[^>]+>", "", ln).strip()
        if t and t != last:
            lines.append(t)
            last = t
    return "\n".join(lines)


def analyze(url: str, every: float = 1.5, keep_video: bool = False, log=print) -> Path:
    with tempfile.TemporaryDirectory(prefix="shorts_ref_") as tmp:
        work = Path(tmp)
        log("İndiriliyor...")
        info = _ytdlp(url, work)
        vid = info.get("id", "video")
        out = OUT / vid
        if out.exists():
            shutil.rmtree(out)
        (out / "frames").mkdir(parents=True)
        (out / "scenes").mkdir()

        video = next(work.glob("video.*mp4"), None) or next(p for p in work.glob("video.*") if p.suffix not in (".vtt",))
        dur = duration(video)
        log(f"Süre {dur:.1f} sn. Kareler çıkarılıyor...")
        ffmpeg("-i", video, "-vf", f"fps=1/{every},scale=360:-2", "-q:v", "4", out / "frames" / "f_%03d.jpg")
        cuts = _scene_times(video)
        for i, t in enumerate(cuts[:40]):
            ffmpeg("-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "4",
                   out / "scenes" / f"cut_{i:02d}_{t:05.1f}s.jpg")
        # tek bakışta görmek için kare kolajı
        ffmpeg("-i", video, "-vf", f"fps=1/{max(every, dur / 16):.2f},scale=240:-2,tile=8x2", "-frames:v", "1",
               out / "contact_sheet.jpg")

        subs = sorted(work.glob("*.vtt"))
        sub_text = ""
        if subs:
            pick = next((s for s in subs if ".en" in s.name), subs[0])
            sub_text = _vtt_to_text(pick)
            (out / "subtitles.txt").write_text(sub_text, encoding="utf-8")

        words = len(sub_text.split())
        avg_shot = dur / (len(cuts) + 1)
        summary = {
            "url": url, "id": vid, "title": info.get("title"), "channel": info.get("channel"),
            "duration_s": round(dur, 1), "width": info.get("width"), "height": info.get("height"),
            "fps": info.get("fps"), "views": info.get("view_count"), "likes": info.get("like_count"),
            "upload_date": info.get("upload_date"), "tags": info.get("tags"),
            "description": (info.get("description") or "")[:1000],
            "scene_cuts": len(cuts), "avg_shot_s": round(avg_shot, 2),
            "cut_times_s": [round(c, 2) for c in cuts],
            "loudness": _loudness(video), "subtitle_words": words,
            "words_per_min": round(words / dur * 60) if words else 0,
        }
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        md = [f"# {summary['title']}", "",
              f"- Kanal: {summary['channel']} | İzlenme: {summary['views']} | Beğeni: {summary['likes']}",
              f"- Süre: {summary['duration_s']} sn, {summary['width']}x{summary['height']}, {summary['fps']} fps",
              f"- Kesme sayısı: {summary['scene_cuts']} (ortalama çekim {summary['avg_shot_s']} sn)",
              f"- Ses seviyesi: {summary['loudness']}",
              f"- Konuşma: {words} kelime (~{summary['words_per_min']} kelime/dk)" if words else "- Konuşma/altyazı: yok",
              "", "## Altyazı", "", sub_text[:3000] or "(yok)"]
        (out / "summary.md").write_text("\n".join(md), encoding="utf-8")
        if keep_video:
            shutil.copy(video, out / video.name)
    log(f"Bitti: {out}  (indirilen video silindi)" if not keep_video else f"Bitti: {out}")
    return out
