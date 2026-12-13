"""YouTube Shorts üretim hattı.

Kullanım:
  python main.py check                        # ortamı kontrol et
  python main.py build content/ornek.yaml     # video üret
  python main.py build content/ornek.yaml --upload            # üret + private yükle
  python main.py upload output/x/x.mp4 content/ornek.yaml     # var olan videoyu yükle
"""
from __future__ import annotations

import argparse
import re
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
    for name, model in (cfg["tts"].get("voices") or {}).items():
        t = dict(cfg["tts"], voice=name)
        mark = " (varsayılan)" if name == cfg["tts"].get("default_voice") else ""
        print(f"[{'OK' if tts.piper_available(t) else 'YOK'}] Piper sesi '{name}'{mark}: {model} (yoksa Windows SAPI)")
    print(f"[{'OK' if env('PEXELS_API_KEY') else 'YOK'}] PEXELS_API_KEY")
    pk = env("PIXABAY_API_KEY")
    pk_state = "YOK" if not pk else ("OK" if re.fullmatch(r"\d+-[0-9a-fA-F]+", pk) else "HATALI")
    print(f"[{pk_state}] PIXABAY_API_KEY" + (" (biçimi yanlış; tekrar gir: python main.py set-key pixabay)" if pk_state == "HATALI" else ""))
    act = stock.active_sources(cfg)
    print(f"[{'OK' if act else 'YOK'}] Video kaynağı ({cfg.get('stock', {}).get('source', 'auto')}): "
          f"{', '.join(act) if act else 'hiçbiri, düz renk arka plan kullanılır'}")
    sec = resolve(env("YOUTUBE_CLIENT_SECRETS", "credentials/client_secret.json"))
    print(f"[{'OK' if sec.exists() else 'YOK'}] YouTube OAuth: {sec}")
    print(f"[{'OK' if Path(cfg['subtitles']['font']).exists() else 'YOK'}] Font: {cfg['subtitles']['font']}")
    return 0 if ok else 1


DEMO_TEXT = {
    "hype_facts": "Did you know an octopus has three hearts? Two of them pump blood to the gills. And the third one? It keeps the rest of the body going.",
    "documentary": "Deep beneath the ocean's surface, where sunlight never reaches, life has found a way to survive. Here, in total darkness, some animals make their own light.",
    "calm_therapist": "Take a slow breath. Naming your feelings can make them a little easier to handle.",
    "bestie": "Okay, this tiny habit changed my mornings. Seriously, you have to try it.",
    "british_storyteller": "In the winter of sixteen sixty six, a small bakery fire changed London forever.",
    "british_elegant": "Confidence is not about being perfect. It is about being comfortable with who you are.",
    "casual_guy": "Here are three things nobody tells you about saving money. Number one is my favorite.",
    "mystery_night": "Nobody knows who sent the letters. And to this day, the case remains unsolved.",
}


def cmd_voices(cfg: dict, text: str | None, only: str | None) -> int:
    from shorts.common import OUTPUT, ffmpeg
    out_dir = OUTPUT / "ses_ornekleri"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in (cfg["tts"].get("profiles") or {}):
        if only and not name.startswith(only):
            continue
        wav = out_dir / f"{name}.wav"
        base = name.rsplit("_", 1)[0] if name.rsplit("_", 1)[-1] in ("a", "b", "c") else name
        if name.startswith("doc_"):
            base = "documentary"
        engine = tts.synthesize(text or DEMO_TEXT.get(name) or DEMO_TEXT.get(base, "This is a sample of my voice."), wav, dict(cfg["tts"], profile=name))
        mp3 = wav.with_suffix(".mp3")
        ffmpeg("-i", wav, "-b:a", "128k", mp3)
        wav.unlink()
        print(f"  {name}: {mp3} ({engine})")
    return 0


KEY_NAMES = {"pixabay": "PIXABAY_API_KEY", "pexels": "PEXELS_API_KEY"}


def cmd_set_key(service: str) -> int:
    import getpass
    from dotenv import set_key

    env_file = ROOT / ".env"
    if not env_file.exists():
        env_file.write_text((ROOT / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
    value = getpass.getpass(f"{service} anahtarını yapıştır (ekranda görünmez) ve Enter'a bas: ").strip()
    if not value:
        print("Boş girildi, bir şey değişmedi.")
        return 1
    if " " in value or "main.py" in value or len(value) < 15:
        print("Bu bir anahtara benzemiyor (boşluk ya da komut metni içeriyor). Sadece anahtarı yapıştır.")
        return 1
    set_key(str(env_file), KEY_NAMES[service], value, quote_mode="never")
    print(f"Kaydedildi: {env_file} ({KEY_NAMES[service]}, {len(value)} karakter)")
    return 0


def _config(a) -> dict:
    cfg = load_config(a.config)
    if a.channel:
        from shorts import channel
        cfg = channel.apply(a.channel, cfg)
    return cfg


def main() -> int:
    ap = argparse.ArgumentParser(description="YouTube Shorts üretici")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--channel", help="Ek kanal (channels/<ad>); boşsa Calmtime")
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
    vo = sp.add_parser("voices", help="Her ses profili için örnek mp3 üretir")
    vo.add_argument("--text", help="Tüm profillerde okunacak metin (boşsa profile özel örnek)")
    vo.add_argument("--profile", help="Sadece bu profil (ya da 'hype_facts_' gibi bir önek)")
    au = sp.add_parser("auto", help="Kuyruktan sıradaki senaryoyu üret ve yükle")
    au.add_argument("--count", type=int, help="Kaç video (varsayılan: config auto.per_run)")
    au.add_argument("--topic")
    au.add_argument("--no-upload", action="store_true")
    au.add_argument("--only-built", action="store_true", help="Sadece önceden üretilmiş videoları yükle (yeni üretim yok)")
    dy = sp.add_parser("day", help="Günlük düzen: sabahtan 16:00'ya kadar üret, 16:00'da hepsini yükle")
    dy.add_argument("phase", choices=["produce", "upload", "status"])
    sp.add_parser("queue", help="Kuyruk durumunu göster")
    sp.add_parser("auth", help="YouTube hesabına bağlan (tarayıcı açılır), bağlı kanalı gösterir")
    an = sp.add_parser("analyze", help="Referans YouTube videosunu tarz için incele (video sonra silinir)")
    an.add_argument("url")
    an.add_argument("--every", type=float, default=1.5, help="Kaç saniyede bir kare")
    im = sp.add_parser("import-music", help="İndirilen müzikleri konularına göre assets\\music altına taşır")
    im.add_argument("--from", dest="src", default=str(Path.home() / "Downloads"))
    im.add_argument("--apply", action="store_true", help="Gerçekten taşı (yoksa sadece listeler)")
    k = sp.add_parser("set-key", help="API anahtarını .env dosyasına güvenle yazar")
    k.add_argument("service", choices=list(KEY_NAMES))
    a = ap.parse_args()

    if a.cmd == "analyze":
        from shorts import analyze
        analyze.analyze(a.url, a.every)
        return 0
    if a.cmd in ("auto", "queue"):
        from shorts import auto
        cfg = _config(a)
        if a.cmd == "queue":
            for k, v in auto.queue_status(cfg["auto"]["rotation"]).items():
                print(f"  {k}: {v} senaryo")
            return 0
        auto.run(cfg, a.count, a.topic, a.no_upload, only_built=a.only_built)
        return 0
    if a.cmd == "day":
        from shorts import daily
        return daily.main(a.phase)
    if a.cmd == "import-music":
        from shorts import music
        music.import_music(Path(a.src), a.apply)
        return 0
    if a.cmd == "set-key":
        return cmd_set_key(a.service)
    cfg = _config(a)
    if a.cmd == "check":
        return cmd_check(cfg)
    if a.cmd == "auth":
        from shorts import upload
        from googleapiclient.discovery import build as gbuild
        creds = upload._credentials()
        print("Bağlantı tamam, anahtar kaydedildi.")
        try:  # yalnızca yükleme izni varsa kanal adı okunamaz; sorun değil
            yt = gbuild("youtube", "v3", credentials=creds, cache_discovery=False)
            items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
            if items:
                print("Bağlı kanal:", items[0]["snippet"]["title"])
        except Exception:
            pass
        return 0
    if a.cmd == "voices":
        return cmd_voices(cfg, a.text, a.profile)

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
