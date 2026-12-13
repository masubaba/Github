"""Günlük düzen (bilgisayar sabah açılınca):

  python main.py day produce   sabahtan son başlama saatine kadar kanallara sırayla video üretir (yüklemez)
  python main.py day upload    16:00'da üretilenlerin hepsini yükler (üretim sürüyorsa bitmesini bekler)
  python main.py day status    bugünkü durum

Ayarlar config.yaml > day. Üretim sırasında bilgisayarın uykuya geçmesi engellenir
(ayar değiştirmeden, sadece bu süreç çalışırken). Her şey logs/daily.log dosyasına yazılır.
"""
from __future__ import annotations

import csv
import ctypes
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .common import ROOT, load_config

LOG = ROOT / "logs" / "daily.log"
LOCK = ROOT / "logs" / "daily_produce.lock"
PY = sys.executable


def _log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _dirs(ch: str) -> Path:
    return ROOT / "channels" / ch if ch else ROOT


def _built(ch: str) -> int:
    """Kanalda üretilmiş, yükleme bekleyen video sayısı."""
    try:
        st = json.loads((_dirs(ch) / "logs" / "auto_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return sum(1 for k, v in st.get("built", {}).items() if Path(v).exists() and (ROOT / k).exists())


def _today_rows(ch: str) -> list[dict]:
    f = _dirs(ch) / "logs" / "auto_log.csv"
    if not f.exists():
        return []
    today = datetime.now().strftime("%Y-%m-%d")
    with f.open(encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0] if rows and rows[0] and rows[0][0] == "zaman" else ["zaman", "konu", "senaryo", "baslik", "durum", "video", "youtube"]
    return [dict(zip(head, r)) for r in rows if r and r[0].startswith(today)]


def _cmd(ch: str, *args: str) -> list[str]:
    return [PY, "-u", str(ROOT / "main.py"), *(["--channel", ch] if ch else []), *args]


def _name(ch: str) -> str:
    return ch or "calmtime"


def _awake(on: bool) -> None:
    """Üretim sürerken Windows uykuya geçmesin (ES_CONTINUOUS | ES_SYSTEM_REQUIRED)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
    except Exception:
        pass


def _alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    except Exception:
        return False


def produce() -> int:
    d = load_config().get("day") or {}
    chans = d.get("channels", ["", "orbit", "huzur"])
    target = int(d.get("per_channel", 3))
    last = d.get("last_start", "15:20")
    if LOCK.exists():
        try:
            if _alive(int(LOCK.read_text())):
                _log("Üretim zaten çalışıyor, çıkılıyor.")
                return 0
        except ValueError:
            pass
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    _awake(True)
    _log(f"=== Günlük üretim başladı (kanal başı {target} video, son başlama {last})")
    made, fails = 0, {c: 0 for c in chans}
    try:
        while True:
            need = [c for c in chans if _built(c) < target and fails[c] < 3]
            if not need:
                _log("Tüm kanallar hedefe ulaştı.")
                break
            # en az videosu olan kanaldan başla: süre biterse kanallar dengeli kalsın
            for c in sorted(need, key=_built):
                if datetime.now().strftime("%H:%M") >= last:
                    _log(f"Son başlama saati ({last}) geçti, üretim durdu.")
                    return made
                before, t0 = _built(c), time.time()
                _log(f"[{_name(c)}] üretiliyor ({before}/{target} hazır)")
                with (ROOT / "logs" / f"daily_{_name(c)}.log").open("a", encoding="utf-8") as fh:
                    rc = subprocess.run(_cmd(c, "auto", "--count", "1", "--no-upload"), stdout=fh, stderr=subprocess.STDOUT,
                                        env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode
                ok = _built(c) > before
                made += ok
                fails[c] += 0 if ok else 1
                _log(f"[{_name(c)}] {'hazır' if ok else 'BAŞARISIZ (rc=' + str(rc) + ')'} ({(time.time() - t0) / 60:.1f} dk)")
                break  # her videodan sonra sırayı yeniden hesapla
    finally:
        _awake(False)
        LOCK.unlink(missing_ok=True)
        _log(f"=== Günlük üretim bitti: {made} yeni video; hazır: " + ", ".join(f"{_name(c)} {_built(c)}" for c in chans))
    return made


def upload() -> int:
    d = load_config().get("day") or {}
    chans = d.get("channels", ["", "orbit", "huzur"])
    for _ in range(int(d.get("wait_minutes", 45)) * 2):  # yarım kalan üretim bitsin
        try:
            if not (LOCK.exists() and _alive(int(LOCK.read_text()))):
                break
        except ValueError:
            break
        time.sleep(30)
    _log("=== 16:00 yüklemesi: " + ", ".join(f"{_name(c)} {_built(c)}" for c in chans))
    for c in chans:
        if not _built(c):
            continue
        with (ROOT / "logs" / f"daily_{_name(c)}.log").open("a", encoding="utf-8") as fh:
            subprocess.run(_cmd(c, "auto", "--only-built"), stdout=fh, stderr=subprocess.STDOUT,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        up = [r for r in _today_rows(c) if r.get("durum") == "yüklendi"]
        _log(f"[{_name(c)}] bugün yüklenen: {len(up)}; bekleyen: {_built(c)}")
    status()
    return 0


def status() -> int:
    d = load_config().get("day") or {}
    rep = {"tarih": datetime.now().strftime("%Y-%m-%d"), "kanallar": {}}
    for c in d.get("channels", ["", "orbit", "huzur"]):
        rows = _today_rows(c)
        rep["kanallar"][_name(c)] = {
            "yuklenen": [{"baslik": r.get("baslik"), "link": r.get("youtube")} for r in rows if r.get("durum") == "yüklendi"],
            "hata": [f"{r.get('senaryo')}: {r.get('durum')}" for r in rows if str(r.get("durum", "")).startswith(("hata", "durdu"))],
            "bekleyen": _built(c)}
    f = ROOT / "logs" / f"daily_report_{rep['tarih']}.json"
    f.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


def main(phase: str) -> int:
    return {"produce": produce, "upload": upload, "status": status}[phase]()
