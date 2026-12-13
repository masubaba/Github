"""Yerel yapay zeka görseli (ComfyUI + Z-Image-Turbo, Apache 2.0) -> yumuşak hareketli arka plan klibi.

ComfyUI arka planda (pencere açmadan) çalışır, HTTP API ile istek gönderilir.
Stok video yerine kullanılır: config.yaml > visual.source: ai
"""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import motion
from .common import ROOT

COMFY_DIR = ROOT / "tools" / "ComfyUI_windows_portable"
CACHE = ROOT / "cache" / "ai"
_proc: subprocess.Popen | None = None


def _url(cfg: dict) -> str:
    return (cfg.get("comfy_url") or "http://127.0.0.1:8188").rstrip("/")


def _get(url: str, timeout: float = 10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def _post(url: str, data: dict, timeout: float = 30):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def running(cfg: dict) -> bool:
    try:
        _get(_url(cfg) + "/system_stats", 3)
        return True
    except Exception:
        return False


def start(cfg: dict, log=print) -> None:
    """ComfyUI çalışmıyorsa gizli pencerede başlatır ve hazır olmasını bekler."""
    global _proc
    if running(cfg):
        return
    py = COMFY_DIR / "python_embeded" / "python.exe"
    if not py.exists():
        raise RuntimeError(f"ComfyUI kurulu değil: {COMFY_DIR}")
    log("  ComfyUI başlatılıyor...")
    logf = open(ROOT / "logs" / "comfyui.log", "ab")
    _proc = subprocess.Popen(
        [str(py), "-s", "ComfyUI/main.py", "--listen", "127.0.0.1", "--port", "8188",
         "--disable-auto-launch", *(cfg.get("comfy_args") or [])],
        cwd=COMFY_DIR, stdout=logf, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(180):
        if running(cfg):
            return
        if _proc.poll() is not None:
            raise RuntimeError("ComfyUI açılamadı (logs/comfyui.log)")
        time.sleep(1)
    raise RuntimeError("ComfyUI 3 dakikada hazır olmadı (logs/comfyui.log)")


def free(cfg: dict) -> None:
    """Ekran kartı belleğini boşalt (ses modeline yer açmak için)."""
    try:
        _post(_url(cfg) + "/free", {"unload_models": True, "free_memory": True}, 10)
    except Exception:
        pass


def stop(cfg: dict | None = None) -> None:
    """ComfyUI'yi tamamen kapat (ekran kartı belleği kesin boşalsın). Önceki çalıştırmadan kalan süreci de bulur."""
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
        try:
            _proc.wait(20)
        except Exception:
            _proc.kill()
    _proc = None
    port = _url(cfg or {}).rsplit(":", 1)[-1]
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=20).stdout
        pids = {l.split()[-1] for l in out.splitlines() if f"127.0.0.1:{port} " in l and "LISTENING" in l}
        for pid in pids:
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, timeout=20)
        for _ in range(20):
            if not running(cfg or {}):
                break
            time.sleep(0.5)
    except Exception:
        pass


def _workflow(prompt: str, seed: int, ac: dict) -> dict:
    w, h = int(ac.get("gen_width", 1088)), int(ac.get("gen_height", 1920))
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": ac.get("unet", "z_image_turbo_int8_convrot.safetensors"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": ac.get("text_encoder", "qwen_3_4b_fp8_mixed.safetensors"), "type": "lumina2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": ac.get("vae", "ae.safetensors")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "7": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": float(ac.get("shift", 3))}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": ["7", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
            "seed": seed, "steps": int(ac.get("steps", 8)), "cfg": 1.0,
            "sampler_name": ac.get("sampler", "res_multistep"), "scheduler": ac.get("scheduler", "simple"), "denoise": 1.0}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "shorts"}},
    }


def build_prompt(query: str, ac: dict) -> str:
    q = (query or "").strip().rstrip(".")
    style = (ac.get("style") or "").strip()
    return f"{q}. {style}" if style else q


def generate(prompt: str, cfg: dict, seed: int | None = None, log=print) -> Path:
    """Tek görsel üretir (önbellekli). Aynı istem + tohum tekrar istenirse diskten döner."""
    ac = cfg.get("ai_image") or {}
    seed = random.randrange(2**31) if seed is None else seed
    key = hashlib.sha1(json.dumps([prompt, seed, ac.get("unet"), ac.get("steps"), ac.get("gen_width"), ac.get("gen_height")]).encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"{key}.png"
    if out.exists():
        return out
    start(ac, log)
    t0 = time.time()
    pid = json.loads(_post(_url(ac) + "/prompt", {"prompt": _workflow(prompt, seed, ac)}))["prompt_id"]
    for _ in range(900):
        time.sleep(0.5)
        hist = json.loads(_get(f"{_url(ac)}/history/{pid}"))
        if pid in hist:
            h = hist[pid]
            if h.get("status", {}).get("status_str") == "error":
                raise RuntimeError(f"ComfyUI hata: {json.dumps(h['status'])[:400]}")
            imgs = [im for node in h.get("outputs", {}).values() for im in node.get("images", [])]
            if imgs:
                im = imgs[0]
                q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
                out.write_bytes(_get(f"{_url(ac)}/view?{q}", 60))
                (CACHE / f"{key}.txt").write_text(f"{prompt}\nseed={seed}\n", encoding="utf-8")
                log(f"  görsel üretildi ({time.time() - t0:.0f} sn): {prompt[:70]}")
                return out
    raise RuntimeError("ComfyUI 7.5 dakikada görsel üretmedi")


VIDEO_SCENES: set | None = None  # bu videoda gerçek video üretilecek sahneler (None = hepsi)
CURRENT_SCENE = 0


def plan_videos(n: int, cfg: dict) -> None:
    """Video sahnesi bütçesi: üretim yavaş (sahne başı ~10 dk), bu yüzden açılış sahnesi + aralara eşit dağılmış birkaç sahne."""
    global VIDEO_SCENES
    k = int((cfg.get("ai_video") or {}).get("max_per_video", 2))
    VIDEO_SCENES = None if k <= 0 or k >= n else {round(j * (n - 1) / k) for j in range(k)}


def fetch_clip(query: str, min_duration: float, cfg: dict, want_w: int, log=print) -> Path:
    """Stok klip yerine: istemden görsel üret, hareketli klibe çevir."""
    ac = cfg.get("ai_image") or {}
    v = cfg["video"]
    img = best_image(query, cfg, log)
    vc = cfg.get("ai_video") or {}
    max_len = int(vc.get("frames", 121)) / float(vc.get("fps", 24)) - float(vc.get("tail_cut", 0.6))  # yavaşlatma/döngü yok; son kareler (bozulmaya en açık) kullanılmaz
    if vc.get("enabled") and min_duration <= max_len and (VIDEO_SCENES is None or CURRENT_SCENE in VIDEO_SCENES):
        try:
            vid = animate(img, video_prompt(query, vc), cfg, log=log)
            if video_ok(vid, img, vc, log):
                return vid
        except Exception as e:
            log(f"  ! video üretilemedi, görsel + hareket kullanılacak: {str(e)[:160]}")
    seed = random.randrange(2**31)
    out = CACHE / f"{img.stem}_{seed}.mp4"
    dep = depth_map(img, log) if float(ac.get("parallax", 0.012)) > 0 else None
    motion.render(img, out, min_duration + 0.5, v["width"], v["height"], int(v["fps"]),
                  move=ac.get("move"), strength=float(ac.get("motion_strength", 0.5)), seed=seed,
                  depth=dep, parallax=float(ac.get("parallax", 0.012)))
    return out


def has_frame(img: Path) -> bool:
    """Görselin kenarlarında düz renkli çerçeve/boşluk var mı (yapay zeka bazen fotoğrafı beyaz zemine koyuyor)."""
    import cv2
    import numpy as np
    g = cv2.imread(str(img), cv2.IMREAD_GRAYSCALE)
    if g is None:
        return True
    h, w = g.shape
    bw, bh = max(4, w // 25), max(4, h // 40)
    strips = [g[:, :bw], g[:, -bw:], g[:bh, :], g[-bh:, :]]
    flat = [float(np.std(s)) < 7 and (float(np.mean(s)) > 200 or float(np.mean(s)) < 12) for s in strips]
    return sum(flat) >= 2


def best_image(query: str, cfg: dict, log=print) -> Path:
    """N aday üret, çerçeveli olanları ele, kalanları CLIP ile puanla (kolaj, yazı, logo, bozuk el...) ve en iyisini seç."""
    ac = cfg.get("ai_image") or {}
    prompt = build_prompt(query, ac)
    n = max(1, int(ac.get("candidates", 2)))
    cands = []
    for k in range(n + 2):  # çerçeveli çıkanların yerine en fazla 2 ek deneme
        im = generate(prompt, cfg, log=log)
        if has_frame(im):
            log("  ! görselde çerçeve/boşluk var, yeniden üretiliyor")
            continue
        cands.append(im)
        if len(cands) >= n:
            break
    if not cands:
        raise RuntimeError("temiz görsel üretilemedi")
    if len(cands) == 1:
        return cands[0]
    try:
        from . import tts
        tts.start_server(log)
        r = tts._http("/score", {"images": [str(c.resolve()) for c in cands], "prompt": query}, 120)["results"]
        best = max(r, key=lambda x: x["score"])
        log(f"  en iyi aday seçildi (puan {best['score']:+.2f}; elenenin sorunu: "
            + ", ".join(x["worst_issue"][:40] for x in r if x is not best) + ")")
        return Path(best["image"])
    except Exception as e:
        log(f"  ! görsel puanlanamadı, ilki kullanılıyor: {str(e)[:120]}")
        return cands[0]


def video_prompt(query: str, vc: dict) -> str:
    return f"{query}. {vc.get('motion', 'subtle natural motion, slow smooth cinematic camera push-in, realistic physics, stable consistent subject')}"


def video_ok(vid: Path, img: Path, vc: dict, log=print) -> bool:
    """Üretilen videoyu kontrol et: kareler kaynak görselden kopmamalı (bozulma/şekil değiştirme), titreme olmamalı."""
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(vid))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    if len(frames) < 24:
        log("  ! video çok kısa çıktı")
        return False
    g = [cv2.cvtColor(cv2.resize(f, (180, 320)), cv2.COLOR_BGR2GRAY).astype(np.float32) for f in frames]
    diffs = np.array([np.mean(np.abs(g[i] - g[i - 1])) for i in range(1, len(g))])
    med = float(np.median(diffs)) + 0.5
    if float(diffs.max()) > max(12.0, med * float(vc.get("flicker_ratio", 6))):
        log(f"  ! videoda ani sıçrama/titreme var (max {diffs.max():.1f}, ortanca {med:.1f})")
        return False
    if float(np.median(diffs)) < float(vc.get("min_motion", 0.15)):
        log("  ! video neredeyse donuk, görsel + hareket daha iyi")
        return False
    picks = [frames[int(i)] for i in np.linspace(0, len(frames) - 1, 6)]
    tmp = []
    for k, f in enumerate(picks):
        p = vid.with_name(f"{vid.stem}_q{k}.jpg")
        cv2.imwrite(str(p), f)
        tmp.append(str(p.resolve()))
    try:
        from . import tts
        tts.start_server(log)
        r = tts._http("/similar", {"images": tmp, "ref": str(img.resolve())}, 120)
    except Exception as e:
        log(f"  ! video kontrol edilemedi: {str(e)[:120]}")
        return False
    finally:
        for p in tmp:
            Path(p).unlink(missing_ok=True)
    low = min(r["sims"])
    if low < float(vc.get("min_similarity", 0.82)):
        log(f"  ! video kaynaktan fazla uzaklaştı (benzerlik {low:.2f}), görsel + hareket kullanılacak")
        return False
    log(f"  video kontrolü geçti (benzerlik en az {low:.2f})")
    return True


def depth_map(img: Path, log=print) -> Path | None:
    """Görselin derinlik haritası (yardımcı sunucuda, Depth Anything V2). Olmazsa parallax'sız devam."""
    out = img.with_name(img.stem + "_depth.png")
    if out.exists():
        return out
    try:
        from . import tts
        tts.start_server(log)
        tts._http("/depth", {"image": str(img.resolve()), "out": str(out.resolve())}, 120)
        return out if out.exists() else None
    except Exception as e:
        log(f"  ! derinlik haritası alınamadı: {str(e)[:150]}")
        return None


# ---------------------------------------------------------------- görselden video (Wan 2.2 TI2V 5B, Apache 2.0)
def _upload(path: Path, ac: dict) -> str:
    """Görseli ComfyUI'nin input klasörüne yükler, adını döner."""
    boundary = "----shorts" + hashlib.sha1(str(time.time()).encode()).hexdigest()[:12]
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n").encode() + path.read_bytes() + \
           f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(_url(ac) + "/upload/image", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["name"]


def _video_workflow(image_name: str, prompt: str, seed: int, vc: dict) -> dict:
    w, h, frames = int(vc.get("width", 704)), int(vc.get("height", 1280)), int(vc.get("frames", 121))
    neg = vc.get("negative") or ("static, frozen, still image, blurry, low quality, jpeg artifacts, distorted, deformed hands, "
                                 "extra fingers, flicker, subtitles, text, watermark, ugly")
    return {
        "37": {"class_type": "UNETLoader", "inputs": {"unet_name": vc.get("unet", "wan2.2_ti2v_5B_fp16.safetensors"), "weight_dtype": vc.get("weight_dtype", "default")}},
        "38": {"class_type": "CLIPLoader", "inputs": {"clip_name": vc.get("text_encoder", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"), "type": "wan", "device": "default"}},
        "39": {"class_type": "VAELoader", "inputs": {"vae_name": vc.get("vae", "wan2.2_vae.safetensors")}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["38", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["38", 0]}},
        "56": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "55": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["39", 0], "start_image": ["56", 0], "width": w, "height": h, "length": frames, "batch_size": 1}},
        "48": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["37", 0], "shift": float(vc.get("shift", 8))}},
        "3": {"class_type": "KSampler", "inputs": {"model": ["48", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["55", 0],
                                                    "seed": seed, "steps": int(vc.get("steps", 20)), "cfg": float(vc.get("cfg", 5)),
                                                    "sampler_name": vc.get("sampler", "uni_pc"), "scheduler": vc.get("scheduler", "simple"), "denoise": 1.0}},
        # parça parça çözme: 8 GB bellekte tek seferde çözmek takılıyor
        "8": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["3", 0], "vae": ["39", 0], "tile_size": int(vc.get("tile", 512)),
                                                         "overlap": 64, "temporal_size": int(vc.get("temporal_tile", 32)), "temporal_overlap": 8}},
        "57": {"class_type": "CreateVideo", "inputs": {"images": ["8", 0], "fps": float(vc.get("fps", 24))}},
        "58": {"class_type": "SaveVideo", "inputs": {"video": ["57", 0], "filename_prefix": "video/shorts", "format": "mp4", "codec": "h264"}},
    }


def animate(image: Path, prompt: str, cfg: dict, seed: int | None = None, log=print) -> Path:
    """Durağan görseli ~5 sn'lik gerçek hareketli videoya çevirir (önbellekli)."""
    ac = cfg.get("ai_image") or {}
    vc = cfg.get("ai_video") or {}
    seed = random.randrange(2**31) if seed is None else seed
    key = hashlib.sha1(json.dumps([str(image), prompt, seed, vc]).encode()).hexdigest()[:16]
    out = CACHE / f"vid_{key}.mp4"
    if out.exists():
        return out
    start(ac, log)
    t0 = time.time()
    name = _upload(image, ac)
    pid = json.loads(_post(_url(ac) + "/prompt", {"prompt": _video_workflow(name, prompt, seed, vc)}))["prompt_id"]
    for _ in range(int(vc.get("timeout", 1800)) * 2):
        time.sleep(0.5)
        hist = json.loads(_get(f"{_url(ac)}/history/{pid}"))
        if pid in hist:
            h = hist[pid]
            if h.get("status", {}).get("status_str") == "error":
                raise RuntimeError(f"ComfyUI video hatası: {json.dumps(h['status'])[:400]}")
            files = [f for node in h.get("outputs", {}).values() for k, v in node.items() if isinstance(v, list)
                     for f in v if isinstance(f, dict) and str(f.get("filename", "")).endswith(".mp4")]
            if files:
                f = files[0]
                q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
                out.write_bytes(_get(f"{_url(ac)}/view?{q}", 120))
                log(f"  video üretildi ({time.time() - t0:.0f} sn): {prompt[:60]}")
                return out
            if h.get("status", {}).get("completed"):
                raise RuntimeError(f"ComfyUI video çıktısı bulunamadı: {list(h.get('outputs', {}).values())[:1]}")
    raise RuntimeError("video üretimi zaman aşımına uğradı")
