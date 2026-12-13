"""Metin -> WAV. Motorlar: Chatterbox (en doğal, TR+EN, ayrı sunucu), Kokoro (İngilizce), Piper (Türkçe dahil), Windows SAPI (yedek)."""
from __future__ import annotations

import wave
from functools import lru_cache
from pathlib import Path

import urllib.error

from .common import ffmpeg, resolve, run


@lru_cache(maxsize=4)
def _load_voice(model: str):
    from piper_tts import PiperVoice  # pip paketi: piper-tts
    return PiperVoice.load(model)


@lru_cache(maxsize=1)
def _load_kokoro(model: str, voices: str):
    from kokoro_onnx import Kokoro  # pip paketi: kokoro-onnx
    return Kokoro(model, voices)


def kokoro_available(cfg: dict) -> bool:
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    k = cfg.get("kokoro") or {}
    return bool(k) and resolve(k["model"]).exists() and resolve(k["voices"]).exists()


def _kokoro(text: str, out: Path, cfg: dict) -> None:
    """kokoro_voice: 'bm_george' ya da karışım: {'am_onyx': 0.6, 'am_michael': 0.4}"""
    import numpy as np
    k = cfg["kokoro"]
    kok = _load_kokoro(str(resolve(k["model"])), str(resolve(k["voices"])))
    v = cfg["kokoro_voice"]
    if isinstance(v, dict):
        total = sum(v.values())
        v = sum(kok.get_voice_style(name) * (w / total) for name, w in v.items())
        first = next(iter(cfg["kokoro_voice"]))
    else:
        first = v
    lang = cfg.get("lang") or ("en-gb" if first.startswith("b") else "en-us")
    samples, sr = kok.create(text, voice=v, speed=float(cfg.get("speed", 1.0)), lang=lang)
    pause = float(cfg.get("sentence_silence", 0) or 0)
    if pause:  # sonda kısa nefes payı
        samples = np.concatenate([samples, np.zeros(int(sr * pause), dtype=samples.dtype)])
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    _apply_fx(out, cfg)


SYN_KEYS = ("length_scale", "noise_scale", "noise_w_scale", "sentence_silence", "volume")


def apply_profile(cfg: dict) -> dict:
    """Ses profilini (ses + hız + vurgu) tts ayarlarına uygular. Senaryodaki 'voice' önceliklidir."""
    # Senaryo sadece 'voice' verdiyse (ör. voice: tr) varsayılan profil uygulanmaz
    name = cfg.get("profile") or (None if cfg.get("voice") else cfg.get("default_profile"))
    if not name:
        return cfg
    profiles = cfg.get("profiles") or {}
    if name not in profiles:
        raise ValueError(f"Bilinmeyen ses profili: {name} (seçenekler: {', '.join(profiles)})")
    out = dict(cfg)
    for k, v in profiles[name].items():
        if (k == "voice" and cfg.get("voice")) or k == "description":
            continue
        out[k] = v
    return out


def model_path(cfg: dict) -> Path:
    """Senaryodaki 'voice' (en/tr...) ya da varsayılan sesin model yolu."""
    voices = cfg.get("voices") or {}
    name = cfg.get("voice") or cfg.get("default_voice")
    if name and name in voices:
        return resolve(voices[name])
    if name and voices:
        raise ValueError(f"Bilinmeyen ses: {name} (config.yaml > tts.voices: {', '.join(voices)})")
    return resolve(cfg["piper_model"])


def _piper(text: str, out: Path, cfg: dict) -> None:
    from piper_tts import SynthesisConfig
    voice = _load_voice(str(model_path(cfg)))
    syn = SynthesisConfig(**{k: float(cfg[k]) for k in SYN_KEYS if cfg.get(k) is not None})
    with wave.open(str(out), "wb") as wf:
        voice.synthesize_wav(text, wf, syn_config=syn)
    _apply_fx(out, cfg)


def _apply_fx(wav: Path, cfg: dict) -> None:
    """Profilin 'fx' ayarı: hazır ses işleme zinciri adı (fx_presets) ya da doğrudan ffmpeg filtresi."""
    fx = cfg.get("fx")
    if not fx:
        return
    chain = (cfg.get("fx_presets") or {}).get(fx, fx)
    tmp = wav.with_name(wav.stem + "_fx.wav")
    ffmpeg("-i", wav, "-af", f"aresample=48000,{chain}", "-ar", "48000", tmp)
    tmp.replace(wav)


def _sapi(text: str, out: Path, cfg: dict) -> None:
    txt = out.with_suffix(".txt")
    txt.write_text(text, encoding="utf-8")
    voice = cfg.get("sapi_voice") or ""
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        + (f"$s.SelectVoice('{voice}');" if voice else "")
        + f"$s.SetOutputToWaveFile('{out}');"
        + f"$s.Speak([IO.File]::ReadAllText('{txt}',[Text.Encoding]::UTF8));$s.Dispose()"
    )
    run(["powershell", "-NoProfile", "-Command", ps])


def piper_available(cfg: dict) -> bool:
    try:
        import piper_tts  # noqa: F401
    except ImportError:
        return False
    return model_path(cfg).exists()


# ---------------------------------------------------------------- Chatterbox (tools/tts-venv sunucusu)
TTS_URL = "http://127.0.0.1:8190"
_server = None
LAST_REPORT: dict = {}


def _http(path: str, data: dict | None = None, timeout: float = 900):
    import json
    import urllib.request
    if data is None:
        with urllib.request.urlopen(TTS_URL + path, timeout=timeout) as r:
            return json.loads(r.read())
    req = urllib.request.Request(TTS_URL + path, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ses sunucusu hatası: {e.read().decode('utf-8', 'replace')[:400]}") from None


def server_running() -> bool:
    try:
        _http("/", timeout=3)
        return True
    except Exception:
        return False


def start_server(log=print) -> None:
    global _server
    import subprocess
    import time
    from .common import ROOT
    if server_running():
        return
    py = ROOT / "tools" / "tts-venv" / "Scripts" / "python.exe"
    if not py.exists():
        raise RuntimeError("Chatterbox ortamı yok: tools/tts-venv")
    log("  ses sunucusu başlatılıyor...")
    (ROOT / "logs").mkdir(exist_ok=True)
    logf = open(ROOT / "logs" / "tts_server.log", "ab")
    env = {**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    _server = subprocess.Popen([str(py), "-u", str(ROOT / "shorts" / "tts_server.py")], cwd=ROOT, stdout=logf,
                               stderr=subprocess.STDOUT, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(120):
        if server_running():
            return
        if _server.poll() is not None:
            raise RuntimeError("ses sunucusu açılamadı (logs/tts_server.log)")
        time.sleep(1)
    raise RuntimeError("ses sunucusu 2 dakikada hazır olmadı")


def unload_server() -> None:
    """Ekran kartı belleğini görsel üretimine bırak."""
    if server_running():
        try:
            _http("/unload", {}, 60)
        except Exception:
            pass


def stop_server() -> None:
    global _server
    if server_running():
        try:
            _http("/shutdown", {}, 10)
        except Exception:
            pass
    _server = None


def _voice_ref(cfg: dict) -> str | None:
    """Klonlanacak referans ses. cb_ref: wav yolu; cb_ref_kokoro: Kokoro sesinden bir kez üretilen temiz örnek."""
    from .common import ROOT
    if cfg.get("cb_ref"):
        return str(resolve(cfg["cb_ref"]))
    kv = cfg.get("cb_ref_kokoro")
    if not kv:
        return None
    name = kv if isinstance(kv, str) else "_".join(f"{k}{int(v * 100)}" for k, v in kv.items())
    ref = ROOT / "tools" / "voice_refs" / f"kokoro_{name}.wav"
    if not ref.exists():
        ref.parent.mkdir(parents=True, exist_ok=True)
        text = cfg.get("cb_ref_text") or (
            "Every morning you get a choice. You can stay where you are, or you can take one more step. "
            "Nobody is coming to do it for you, and that is the good news. It means the power is yours.")
        _kokoro(text, ref, {**cfg, "kokoro_voice": kv, "speed": float(cfg.get("cb_ref_speed", 0.95)), "fx": None, "sentence_silence": 0})
    return str(ref)


def _chatterbox(text: str, out: Path, cfg: dict, log=print) -> None:
    global LAST_REPORT
    try:  # görsel modeli ekran kartındaysa boşalt
        from . import aiimage
        if aiimage.running(cfg.get("_ai_image") or {}):  # /free belleği tam bırakmıyor: kapat
            aiimage.stop(cfg.get("_ai_image") or {})
    except Exception:
        pass
    start_server(log)
    lang = cfg.get("cb_lang") or ("tr" if cfg.get("voice") == "tr" else "en")
    opts = {k[3:]: cfg[k] for k in ("cb_exaggeration", "cb_cfg_weight", "cb_temperature", "cb_seed", "cb_min_similarity",
                                     "cb_max_tries", "cb_sentence_gap") if cfg.get(k) is not None}
    ref = _voice_ref(cfg)
    if ref:
        opts["ref"] = ref
    r = _http("/synth", {"text": text, "out": str(out.resolve()), "lang": lang, "model": cfg.get("cb_model"), "opts": opts})
    LAST_REPORT = r
    if not r.get("ok"):
        bad = [s for s in r.get("sentences", []) if s["similarity"] < float(opts.get("min_similarity", 0.86))]
        log(f"  ! ses kontrolü zayıf (en düşük {r.get('worst')}): " + "; ".join(f"'{b['text']}' -> '{b['heard']}'" for b in bad)[:300])
        if cfg.get("cb_strict", True) and r.get("worst", 0) < float(cfg.get("cb_reject_below", 0.7)):
            raise RuntimeError(f"seslendirme hatalı çıktı, video üretilmedi: {bad[:2]}")
    if cfg.get("speed") and float(cfg["speed"]) != 1.0:  # Chatterbox hız ayarı yok: perdeyi bozmadan hızlandır/yavaşlat
        tmp = out.with_name(out.stem + "_sp.wav")
        ffmpeg("-i", out, "-af", f"atempo={float(cfg['speed']):.3f}", tmp)
        tmp.replace(out)
    _apply_fx(out, cfg)


def synthesize(text: str, out: Path, cfg: dict, log=print) -> str:
    """WAV üretir, kullanılan motorun adını döner."""
    out.parent.mkdir(parents=True, exist_ok=True)
    cfg = apply_profile(cfg)
    if cfg.get("engine") == "chatterbox":
        _chatterbox(text, out, cfg, log)
        return "chatterbox"
    if cfg.get("engine") == "kokoro":
        if not kokoro_available(cfg):
            raise RuntimeError("Kokoro kurulu değil ya da model dosyaları eksik (tools/kokoro).")
        _kokoro(text, out, cfg)
        return "kokoro"
    if cfg.get("engine", "piper") == "piper" and piper_available(cfg):
        _piper(text, out, cfg)
        return "piper"
    _sapi(text, out, cfg)
    return "sapi"
