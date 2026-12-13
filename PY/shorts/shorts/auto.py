"""Tam otomasyon: kuyruktan sıradaki senaryoyu al, üret, YouTube'a private yükle, arşivle, kayıt tut.

Klasörler:
  content/queue/<konu>/*.yaml   sırada bekleyenler (konu = relax | facts | psychology)
  content/done/<konu>/          yüklenenler buraya taşınır
  logs/auto_log.csv             her işin kaydı
  logs/auto_state.json          üretildi ama yüklenmedi bilgisi, son konu
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import upload as yt
from .upload import AuthError, QuotaError
from . import validate, video
from .common import ROOT, load_script

QUEUE = ROOT / "content" / "queue"
DONE = ROOT / "content" / "done"
LOGS = ROOT / "logs"
STATE = LOGS / "auto_state.json"
LOG_CSV = LOGS / "auto_log.csv"


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"built": {}, "last_topic": None}


def _save_state(st: dict) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def _log(row: dict) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    new = not LOG_CSV.exists()
    with open(LOG_CSV, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["zaman", "konu", "senaryo", "baslik", "durum", "video", "youtube"])
        if new:
            w.writeheader()
        w.writerow(row)


def _uploaded_today() -> int:
    if not LOG_CSV.exists():
        return 0
    today = datetime.now().strftime("%Y-%m-%d")
    with open(LOG_CSV, encoding="utf-8-sig", newline="") as f:
        return sum(1 for r in csv.reader(f)
                   if len(r) > 4 and r[0].startswith(today) and r[4] == "yüklendi")


def queue_status(topics: list[str]) -> dict[str, int]:
    return {t: len(list((QUEUE / t).glob("*.yaml"))) for t in topics}


def _next_publish_at(hhmm: str) -> str | None:
    """'18:00' -> bir sonraki 18:00 (yerel saat), YouTube'un istediği UTC ISO biçiminde."""
    if not hhmm:
        return None
    h, m = map(int, hhmm.split(":"))
    now = datetime.now().astimezone()
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if t <= now + timedelta(minutes=30):
        t += timedelta(days=1)
    return t.isoformat(timespec="seconds")


def _delete_output(out: Path, log) -> None:
    """Yüklemesi doğrulanan videonun output/<ad> klasörünü siler (yalnızca output altında)."""
    from . import common
    out_root = common.OUTPUT.resolve()
    d = Path(out).resolve().parent
    if d.parent == out_root:
        shutil.rmtree(d, ignore_errors=True)
        log(f"  bilgisayardan silindi: {d.name}")


def _order_key(f: Path):
    """Önce 'priority' (büyük olan önce, ör. Noel videoları), sonra doğal sıra (f11 < f100)."""
    try:
        head = f.read_text(encoding="utf-8")[:600]
        m = re.search(r"^priority:\s*(-?\d+)", head, re.M)
        prio = int(m.group(1)) if m else 0
    except OSError:
        prio = 0
    num = re.search(r"(\d+)", f.stem)
    return (-prio, int(num.group(1)) if num else 0, f.name)


def _pick(topics: list[str], st: dict, only: str | None, uploading: bool, skip=(), only_built: bool = False) -> Path | None:
    order = topics
    if only:
        order = [only]
    elif st.get("last_topic") in topics:  # sırayı son konudan sonrasından başlat
        i = st.get("last_rot")  # rotasyonda aynı konu birden çok kez geçebilir (ör. m,v,s,d,v,c)
        if not (isinstance(i, int) and 0 <= i < len(topics) and topics[i] == st["last_topic"]):
            i = topics.index(st["last_topic"])
        idx = list(range(i + 1, len(topics))) + list(range(0, i + 1))
        order = [topics[k] for k in idx]
        st["_order_idx"] = idx
    for n, t in enumerate(order):
        for f in sorted((QUEUE / t).glob("*.yaml"), key=_order_key):
            key = f.relative_to(ROOT).as_posix()
            if key in skip:
                continue  # bu çalışmada hata verdi, sıradakine geç
            if only_built and not (key in st["built"] and Path(st["built"][key]).exists()):
                continue  # yükleme saatinde sadece önceden üretilmiş videolar
            nb = re.search(r'^not_before:\s*"?(\d{4}-\d{2}-\d{2})', f.read_text(encoding="utf-8")[:600], re.M)
            if nb and nb.group(1) > datetime.now().strftime("%Y-%m-%d"):
                continue  # tarihi gelmedi (ör. yılbaşı videoları)
            if key in st["built"] and not uploading:
                continue  # üretilmiş, yükleme bekliyor; yükleme kapalıysa sıradakine geç
            idx = st.pop("_order_idx", None)
            if not only:
                st["last_rot"] = idx[n] if idx else topics.index(t)
            return f
    st.pop("_order_idx", None)
    return None


def built_count() -> int:
    """Üretilmiş, yükleme bekleyen video sayısı (dosyası ve senaryosu duran)."""
    st = _load_state()
    return sum(1 for k, v in st.get("built", {}).items() if Path(v).exists() and (ROOT / k).exists())


def run(cfg: dict, count: int | None = None, topic: str | None = None,
        no_upload: bool = False, log=print, only_built: bool = False) -> int:
    acfg = cfg.get("auto", {})
    if only_built:  # 16:00 yüklemesi: yeni üretim yok, sabahtan hazırlananlar yüklenir
        count = built_count()
        if not count:
            log("Yüklenecek hazır video yok.")
            return 0
    topics = acfg.get("rotation", ["relax", "facts", "psychology"])
    manual = count is not None
    per_run = int(acfg.get("per_run", 1))
    count = count or per_run
    can_upload = acfg.get("upload", True) and not no_upload and yt.has_credentials()
    if acfg.get("upload", True) and not no_upload and not can_upload:
        log("! YouTube izin dosyası yok: videolar üretilecek, yükleme izin dosyası gelince yapılacak.")

    if can_upload:
        left = int(acfg.get("daily_limit", 6)) - _uploaded_today()
        if left <= 0:
            log("Bugünkü yükleme sınırına ulaşıldı. Çıkılıyor.")
            return 0
        if not manual and not only_built:  # kaçan çalışmayı telafi et: o saate kadar yüklenmiş olması gereken kadar
            now = datetime.now().strftime("%H:%M")
            passed = sum(1 for x in acfg.get("slots", []) if x <= now)
            count = per_run * max(1, passed) - _uploaded_today()
            if count <= 0:
                log("Bu saate kadarki yüklemeler zaten tamam. Çıkılıyor.")
                return 0
        count = min(count, left)

    lock = LOGS / "auto.lock"
    LOGS.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < 4 * 3600 and _alive(lock):
        log("Başka bir üretim zaten çalışıyor (logs/auto.lock). Çıkılıyor.")
        return 0
    lock.write_text(str(os.getpid()), encoding="utf-8")
    gpu = None if only_built else _gpu_lock(log)  # kanallar aynı ekran kartını kullanıyor: sırayla üret
    try:
        return _run(cfg, topics, count, topic, can_upload, acfg, log, only_built)
    finally:
        try:  # ekran kartı/bellek boşalsın
            from . import aiimage, tts
            aiimage.stop(cfg.get("ai_image") or {})
            tts.stop_server()
        except Exception:
            pass
        if gpu:
            gpu.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def _gpu_lock(log, wait_h: float = 4.0) -> Path | None:
    """Tüm kanallar için ortak kilit: başka kanal üretiyorsa bitmesini bekle (en fazla wait_h saat)."""
    from .common import ROOT
    g = ROOT / "logs" / "gpu.lock"
    g.parent.mkdir(parents=True, exist_ok=True)
    t0, said = time.time(), False
    while time.time() - t0 < wait_h * 3600:
        try:
            fd = os.open(g, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return g
        except FileExistsError:
            if not _alive(g):  # sahibi ölmüş kilit
                g.unlink(missing_ok=True)
                continue
            if not said:
                log("Başka bir kanal üretim yapıyor, sıra bekleniyor...")
                said = True
            time.sleep(30)
    log("! 4 saat sıra beklendi, yine de başlanıyor")
    return None


def _alive(lock: Path) -> bool:
    """Kilidi yazan süreç hâlâ çalışıyor mu? (yarıda kesilen çalışma kilidi bırakmasın)"""
    try:
        pid = int(lock.read_text(encoding="utf-8").strip())
    except Exception:
        return True
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return code.value == 259  # STILL_ACTIVE


def _quarantine(f: Path, t: str, reason: str, log) -> None:
    """Defalarca hata veren senaryo kuyruktan çıkarılır (content/failed), sıradakine geçilir."""
    bad = QUEUE.parent / "failed" / t / f.name
    bad.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(f), str(bad))
    log(f"  ! {f.name} tekrar tekrar hata verdi, content/failed klasörüne alındı: {reason[:150]}")


def _summary(cfg, done_count: int, errors: list[str], left: dict, can_upload: bool, stopped: str = "") -> None:
    """Tüm kanallar için tek dosyada kısa günlük özet: logs/daily_summary.log (ana klasör)."""
    ch = cfg.get("_channel") or "calmtime"
    total = sum(left.values())
    low = [k for k, v in left.items() if v < 10]
    parts = [datetime.now().strftime("%Y-%m-%d %H:%M"), f"{ch:<9}",
             f"bu çalışma {done_count} {'yüklendi' if can_upload else 'üretildi'}",
             f"bugün toplam {_uploaded_today()} yüklendi", f"kuyruk {total}"]
    if errors:
        parts.append(f"{len(errors)} hata: " + " | ".join(e[:80] for e in errors[:3]))
    if stopped:
        parts.append("DURDU: " + stopped[:160])
    if total < 30 or low:
        parts.append("UYARI kuyruk azalıyor: " + (", ".join(low) if low else str(total)))
    p = ROOT / "logs" / "daily_summary.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write("  ·  ".join(parts) + "\n")


def _run(cfg, topics, count, topic, can_upload, acfg, log, only_built=False) -> int:
    st = _load_state()
    fails = st.setdefault("fails", {})
    skip: set[str] = set()
    errors: list[str] = []
    stopped = ""
    done_count = 0
    tries = 0
    while done_count < count and tries < count + 6:  # hatalı senaryo yüzünden hedef eksik kalmasın
        tries += 1
        f = _pick(topics, st, topic, can_upload, skip, only_built)
        if not f:
            log("Kuyrukta uygun senaryo kalmadı.")
            break
        t = f.parent.name
        key = f.relative_to(ROOT).as_posix()
        errs = validate.check(f, cfg)
        if errs:  # bozuk senaryo üretilmez, ayrı klasöre alınır
            bad = QUEUE.parent / "invalid" / t / f.name
            bad.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(bad))
            log(f"  ! {f.name} geçersiz, content/invalid klasörüne alındı: {'; '.join(errs)}")
            continue
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        title = f.stem
        try:
            script = load_script(f)
            title = script.get("title") or f.stem
            log(f"\n=== [{t}] {title} ({f.name})")
            built = st["built"].get(key)
            if built and Path(built).exists():
                out = Path(built)
                log(f"  daha önce üretilmiş: {out}")
            else:
                for attempt in (1, 2):  # geçici hatalara (ağ, ffmpeg) karşı bir kez daha dene
                    try:
                        out = video.build(script, cfg, name=f.stem, log=log)
                        break
                    except Exception as e:
                        if attempt == 2:
                            raise
                        log(f"  ! üretim hatası ({e}), 60 sn sonra tekrar deneniyor")
                        time.sleep(60)
                st["built"][key] = str(out)
                _save_state(st)

            if not can_upload:
                _log({"zaman": now, "konu": t, "senaryo": f.name, "baslik": title,
                      "durum": "üretildi (yükleme bekliyor)", "video": str(out), "youtube": ""})
                st["last_topic"] = t
                _save_state(st)
                done_count += 1
                continue

            for attempt in (1, 2, 3):
                try:
                    vid = yt.upload(out, script, cfg, log=log,
                                    publish_at=_next_publish_at(acfg.get("publish_at", "")))
                    break
                except (AuthError, QuotaError):
                    raise
                except Exception as e:
                    if attempt == 3:
                        raise
                    log(f"  ! yükleme hatası ({e}), {120 * attempt} sn sonra tekrar deneniyor")
                    time.sleep(120 * attempt)
            if vid and acfg.get("delete_after_upload"):
                _delete_output(out, log)
            dest = DONE / t / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(dest))
            st["built"].pop(key, None)
            fails.pop(key, None)
            st["last_topic"] = t
            _save_state(st)
            _log({"zaman": now, "konu": t, "senaryo": f.name, "baslik": title,
                  "durum": "yüklendi", "video": str(out), "youtube": f"https://youtube.com/shorts/{vid}"})
            done_count += 1
        except (AuthError, QuotaError) as e:  # bunlar senaryonun suçu değil: çalışmayı durdur, video kalsın
            stopped = str(e)
            log(f"  ! DURDU: {e}")
            _log({"zaman": now, "konu": t, "senaryo": f.name, "baslik": title,
                  "durum": f"durdu: {str(e)[:200]}", "video": "", "youtube": ""})
            break
        except Exception as e:  # bir video bozulsa da diğerleri devam etsin
            log(f"  ! HATA: {e}")
            errors.append(f"{f.name}: {e}")
            _log({"zaman": now, "konu": t, "senaryo": f.name, "baslik": title,
                  "durum": f"hata: {str(e)[:200]}", "video": "", "youtube": ""})
            skip.add(key)
            fails[key] = fails.get(key, 0) + 1
            if fails[key] >= 2 and f.exists():
                _quarantine(f, t, str(e), log)
                st["built"].pop(key, None)
                fails.pop(key, None)
            _save_state(st)

    left = queue_status(topics)
    log(f"\nBitti: {done_count} video. Kuyrukta kalan: " + ", ".join(f"{k} {v}" for k, v in left.items()))
    low = [k for k, v in left.items() if v < 10]
    if sum(left.values()) < 30 or low:
        log("! UYARI: kuyruk azalıyor (" + (", ".join(low) or str(sum(left.values()))) + "), yeni senaryo ekle.")
    _summary(cfg, done_count, errors, left, can_upload, stopped)
    return done_count
