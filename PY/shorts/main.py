"""YouTube Shorts üretim hattı.

Kullanım:
  python main.py check                        # ortamı kontrol et
  python main.py build content/ornek.yaml     # video üret
  python main.py build content/ornek.yaml --upload            # üret + private yükle
  python main.py upload output/x/x.mp4 content/ornek.yaml     # var olan videoyu yükle
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from shorts import stock, tts
from shorts.common import ROOT, env, load_config, load_script, resolve

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")


def cmd_check(cfg: dict) -> int:
    ok = True
    for b in ("ffmpeg", "ffprobe"):
        p = shutil.which(b)
        print(f"[{'OK' if p else 'YOK'}] {b}: {p or '-'}")
        ok &= bool(p)
    print(f"[{'OK' if tts.piper_available(cfg['tts']) else 'YOK'}] Piper: {resolve(cfg['tts']['piper_model'])} (yoksa Windows SAPI kullanılır)")
    print(f"[{'OK' if env('PEXELS_API_KEY') else 'YOK'}] PEXELS_API_KEY")
    print(f"[{'OK' if env('PIXABAY_API_KEY') else 'YOK'}] PIXABAY_API_KEY")
    act = stock.active_sources(cfg)
    print(f"[{'OK' if act else 'YOK'}] Video kaynağı ({cfg.get('stock', {}).get('source', 'auto')}): "
          f"{', '.join(act) if act else 'hiçbiri, düz renk arka plan kullanılır'}")
    sec = resolve(env("YOUTUBE_CLIENT_SECRETS", "credentials/client_secret.json"))
    print(f"[{'OK' if sec.exists() else 'YOK'}] YouTube OAuth: {sec}")
    print(f"[{'OK' if Path(cfg['subtitles']['font']).exists() else 'YOK'}] Font: {cfg['subtitles']['font']}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="YouTube Shorts üretici")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check")
    b = sp.add_parser("build")
    b.add_argument("script")
    b.add_argument("--name")
    b.add_argument("--upload", action="store_true")
    b.add_argument("--privacy", choices=["private", "unlisted", "public"])
    u = sp.add_parser("upload")
    u.add_argument("video")
    u.add_argument("script")
    u.add_argument("--privacy", choices=["private", "unlisted", "public"])
    a = ap.parse_args()

    cfg = load_config(a.config)
    if a.cmd == "check":
        return cmd_check(cfg)

    from shorts import upload, video  # ağır içe aktarmaları geciktir

    script = load_script(a.script)
    if a.cmd == "build":
        print(f"Üretiliyor: {script.get('title')}")
        out = video.build(script, cfg, a.name)
        if a.upload:
            upload.upload(out, script, cfg, a.privacy)
    else:
        upload.upload(Path(a.video), script, cfg, a.privacy)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FileNotFoundError, ValueError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        sys.exit(1)
