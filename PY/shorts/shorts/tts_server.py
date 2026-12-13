"""Doğal ses sunucusu (ayrı ortamda çalışır: tools/tts-venv).

Chatterbox (MIT) ile cümle cümle seslendirir, her cümleyi Whisper ile geri dinler:
metin tutmuyorsa (kekeleme, yutulan/uydurulan kelime, gürültü) farklı tohumla yeniden üretir.
Ana program bu sunucuya http://127.0.0.1:8190 üzerinden istek gönderir (shorts/tts.py).

Çalıştırma: tools\\tts-venv\\Scripts\\python.exe shorts\\tts_server.py
"""
from __future__ import annotations

import difflib
import gc
import json
import re
import sys
import threading
import time
import traceback
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:  # yurt ağı / antivirüs SSL'i araya giriyor: Windows sertifika deposunu kullan
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import numpy as np
import torch

PORT = 8190
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
_models: dict = {}
_lock = threading.Lock()


# ---------------------------------------------------------------- modeller
def _tts(kind: str):
    if kind not in _models:
        if kind == "en":
            from chatterbox.tts import ChatterboxTTS
            _models[kind] = ChatterboxTTS.from_pretrained(device=DEVICE)
        elif kind == "mtl":
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS
            local = Path(__file__).resolve().parents[1] / "tools" / "chatterbox_mtl"
            _models[kind] = (ChatterboxMultilingualTTS.from_local(local, DEVICE) if (local / "t3_mtl23ls_v2.safetensors").exists()
                             else ChatterboxMultilingualTTS.from_pretrained(device=DEVICE))
        elif kind == "freya":
            from freyatts import FreyaTTS
            _models[kind] = FreyaTTS.from_pretrained("freyavoice/freya-tts", device=DEVICE)
        else:
            raise ValueError(f"bilinmeyen model: {kind}")
    return _models[kind]


def _asr():
    if "asr" not in _models:
        from transformers import pipeline
        _models["asr"] = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3-turbo",
                                  torch_dtype=torch.float16 if DEVICE == "cuda" else torch.float32, device=DEVICE)
    return _models["asr"]


def depth(image: str, out: str) -> dict:
    """Derinlik haritası (Depth Anything V2 Small, Apache 2.0): yakın = beyaz. Parallax hareketi için."""
    from PIL import Image
    if "depth" not in _models:
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        d = Path(__file__).resolve().parents[1] / "tools" / "depth_anything_v2_small"
        _models["depth"] = (AutoImageProcessor.from_pretrained(d), AutoModelForDepthEstimation.from_pretrained(d).to(DEVICE).eval())
    proc, model = _models["depth"]
    img = Image.open(image).convert("RGB")
    with torch.no_grad():
        pred = model(**{k: v.to(DEVICE) for k, v in proc(images=img, return_tensors="pt").items()}).predicted_depth
        pred = torch.nn.functional.interpolate(pred.unsqueeze(1), size=img.size[::-1], mode="bicubic", align_corners=False)[0, 0]
    a = pred.float().cpu().numpy()
    a = (a - a.min()) / max(1e-6, a.max() - a.min())
    Image.fromarray((a * 65535).astype(np.uint16)).save(out)
    return {"ok": True, "out": out}


NEG = ["a picture with a plain white border or frame around it", "a framed poster hanging on a wall",
       "a collage or grid of several photos", "a photo with text, letters or a caption", "a brand logo",
       "a person with deformed hands or extra fingers", "two copies of the same person", "a blurry low quality photo"]


def score(images: list, prompt: str, negatives: list | None = None) -> dict:
    """CLIP ile aday görselleri puanla: isteme benzerlik - hata türlerine (çerçeve, kolaj, yazı, logo...) benzerlik."""
    from PIL import Image
    if "clip" not in _models:
        from transformers import CLIPModel, CLIPProcessor
        d = Path(__file__).resolve().parents[1] / "tools" / "clip_vit_b16"
        _models["clip"] = (CLIPProcessor.from_pretrained(d), CLIPModel.from_pretrained(d).to(DEVICE).eval())
    proc, model = _models["clip"]
    negs = negatives or NEG
    texts = [f"a high quality cinematic photo of {prompt}"] + negs
    ims = [Image.open(p).convert("RGB") for p in images]
    with torch.no_grad():
        inp = proc(text=texts, images=ims, return_tensors="pt", padding=True, truncation=True)
        out = model(**{k: v.to(DEVICE) for k, v in inp.items()})
        probs = out.logits_per_image.float().cpu().numpy() / 100.0  # benzerlik (kosinüs) [görsel, metin]
    res = []
    for i, p in enumerate(images):
        pos, worst = float(probs[i, 0]), float(probs[i, 1:].max())
        res.append({"image": p, "score": round(pos - worst, 4), "pos": round(pos, 4),
                    "worst_issue": negs[int(probs[i, 1:].argmax())], "worst_p": round(worst, 4)})
    return {"ok": True, "results": res}


def similar(images: list, ref: str) -> dict:
    """Video karelerinin kaynak görsele CLIP benzerliği (kayma/bozulma tespiti) + hata türü benzerliği."""
    from PIL import Image
    score([ref], "photo")  # modeli yükle
    proc, model = _models["clip"]
    ims = [Image.open(p).convert("RGB") for p in [ref, *images]]
    with torch.no_grad():
        e = model.get_image_features(**{k: v.to(DEVICE) for k, v in proc(images=ims, return_tensors="pt").items()})
        if not torch.is_tensor(e):  # yeni transformers: çıktı nesnesi döner
            e = e.image_embeds if getattr(e, "image_embeds", None) is not None else e.pooler_output
        e = torch.nn.functional.normalize(e.float(), dim=-1).cpu().numpy()
    sims = [float(e[0] @ e[i]) for i in range(1, len(ims))]
    issues = score(images, "a natural cinematic video frame")["results"]
    return {"ok": True, "sims": [round(x, 4) for x in sims],
            "issues": [(r["worst_issue"], r["worst_p"], r["pos"]) for r in issues]}


def unload():
    _models.clear()
    gc.collect()
    if DEVICE == "cuda":
        torch.cuda.empty_cache()


# ---------------------------------------------------------------- metin
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.replace("i̇", "i").replace("â", "a").replace("î", "i").replace("û", "u")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def sentences(text: str, max_chars: int = 220) -> list[str]:
    """Cümlelere böl; çok uzun cümleyi virgülden ikiye ayır (uzun parçada model kayabiliyor)."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", text.strip()) if p.strip()]
    out = []
    for p in parts:
        while len(p) > max_chars:
            cut = p.rfind(",", 0, max_chars)
            if cut < 40:
                cut = p.rfind(" ", 0, max_chars)
            out.append(p[:cut + 1].strip())
            p = p[cut + 1:].strip()
        if p:
            out.append(p)
    # çok kısa parçaları (ör. "Ate badly.") komşusuyla birlikte söylet: tek başına daha yapay çıkıyor
    merged: list[str] = []
    for p in out:
        if merged and (len(merged[-1]) < 28 or len(p) < 14) and len(merged[-1]) + len(p) < max_chars:
            merged[-1] = f"{merged[-1]} {p}"
        else:
            merged.append(p)
    return merged


# ---------------------------------------------------------------- ses temizliği
def _trim(wav: np.ndarray, sr: int, keep: float = 0.06) -> np.ndarray:
    """Baş/sondaki sessizliği ve sondaki gürültü kuyruğunu kırp."""
    if wav.size == 0:
        return wav
    win = int(sr * 0.02)
    n = len(wav) // win
    if n < 3:
        return wav
    rms = np.sqrt(np.mean(wav[: n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    thr = max(rms.max() * 0.03, 1e-4)
    on = np.where(rms > thr)[0]
    if on.size == 0:
        return wav
    a = max(0, on[0] * win - int(sr * keep))
    b = min(len(wav), (on[-1] + 1) * win + int(sr * keep))
    out = wav[a:b].copy()
    f = min(len(out) // 4, int(sr * 0.012))  # tık sesi olmasın diye çok kısa yumuşak giriş/çıkış
    if f > 1:
        ramp = np.linspace(0, 1, f, dtype=out.dtype)
        out[:f] *= ramp
        out[-f:] *= ramp[::-1]
    return out


def _resample(wav: np.ndarray, sr: int, to: int = 16000) -> np.ndarray:
    import librosa
    return librosa.resample(wav.astype(np.float32), orig_sr=sr, target_sr=to)


def _gen(kind: str, text: str, lang: str, opts: dict, seed: int) -> tuple[np.ndarray, int]:
    m = _tts(kind)
    torch.manual_seed(seed)
    if kind == "freya":
        wav = m.synthesize(text, seed=opts.get("voice_seed", seed) if opts.get("voice_seed") is not None else None)
        return np.asarray(wav, dtype=np.float32), 48000
    kw = dict(exaggeration=float(opts.get("exaggeration", 0.5)), cfg_weight=float(opts.get("cfg_weight", 0.5)),
              temperature=float(opts.get("temperature", 0.8)))
    if opts.get("ref"):
        kw["audio_prompt_path"] = opts["ref"]
    if kind == "mtl":
        kw["language_id"] = lang
    wav = m.generate(text, **kw)
    return wav.squeeze(0).detach().cpu().numpy().astype(np.float32), m.sr


def synth(text: str, out: str, lang: str = "en", model: str | None = None, opts: dict | None = None) -> dict:
    """Metni cümle cümle üretir, kontrol eder, birleştirip WAV yazar. Rapor döner."""
    import soundfile as sf
    opts = opts or {}
    kind = model or ("en" if lang == "en" else "mtl")
    min_sim = float(opts.get("min_similarity", 0.86))
    tries = int(opts.get("max_tries", 4))
    gap = float(opts.get("sentence_gap", 0.28))
    base_seed = int(opts.get("seed", 1234))
    pieces, report, sr = [], [], None
    for k, s in enumerate(sentences(text)):
        best = None
        for t in range(tries):
            seed = base_seed + k * 101 + t * 7919
            wav, sr = _gen(kind, s, lang, opts, seed)
            wav = _trim(wav, sr)
            dur = len(wav) / sr
            heard = _asr()(_resample(wav, sr), generate_kwargs={"language": lang, "task": "transcribe"})["text"]
            sim = similarity(s, heard)
            # konuşma hızı mantıklı mı (çok uzun = takılma/uzatma, çok kısa = yutma)
            cps = len(_norm(s)) / max(dur, 0.05)
            rate_ok = 6 <= cps <= 22
            score = sim - (0 if rate_ok else 0.2)
            if best is None or score > best[0]:
                best = (score, wav, sim, heard, t + 1, round(cps, 1))
            if sim >= min_sim and rate_ok:
                break
        score, wav, sim, heard, n, cps = best
        report.append({"text": s, "heard": heard.strip(), "similarity": round(sim, 3), "tries": n, "chars_per_sec": cps})
        pieces.append(wav)
        pieces.append(np.zeros(int(sr * gap), dtype=np.float32))
    audio = np.concatenate(pieces[:-1]) if pieces else np.zeros(1, dtype=np.float32)
    peak = float(np.abs(audio).max() or 1)
    audio = audio * min(1.0, 0.95 / peak)
    sf.write(out, audio, sr, subtype="PCM_16")
    worst = min((r["similarity"] for r in report), default=1.0)
    return {"ok": worst >= min_sim, "worst": worst, "sentences": report, "sr": sr, "model": kind}


# ---------------------------------------------------------------- http
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code: int, obj: dict):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send(200, {"ok": True, "loaded": list(_models), "device": DEVICE})

    def do_POST(self):
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            with _lock:
                if self.path == "/unload":
                    unload()
                    return self._send(200, {"ok": True})
                if self.path == "/shutdown":
                    self._send(200, {"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                if self.path == "/score":
                    return self._send(200, score(req["images"], req["prompt"], req.get("negatives")))
                if self.path == "/similar":
                    return self._send(200, similar(req["images"], req["ref"]))
                if self.path == "/depth":
                    return self._send(200, depth(req["image"], req["out"]))
                if self.path == "/synth":
                    t0 = time.time()
                    r = synth(req["text"], req["out"], req.get("lang", "en"), req.get("model"), req.get("opts"))
                    r["seconds"] = round(time.time() - t0, 1)
                    return self._send(200, r)
            self._send(404, {"error": "yok"})
        except Exception as e:
            traceback.print_exc()
            self._send(500, {"error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    print(f"tts sunucusu: http://127.0.0.1:{port} ({DEVICE})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
