"""Metin -> WAV. Piper (ücretsiz, yerel, Türkçe ses) varsa onu, yoksa Windows SAPI kullanır."""
from __future__ import annotations

import wave
from functools import lru_cache
from pathlib import Path

from .common import ffmpeg, resolve, run


@lru_cache(maxsize=4)
def _load_voice(model: str):
    from piper_tts import PiperVoice  # pip paketi: piper-tts
    return PiperVoice.load(model)


SYN_KEYS = ("length_scale", "noise_scale", "noise_w_scale", "sentence_silence", "volume")


def apply_profile(cfg: dict) -> dict:
    """Ses profilini (ses + hız + vurgu) tts ayarlarına uygular. Senaryodaki 'voice' önceliklidir."""
    name = cfg.get("profile") or cfg.get("default_profile")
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


def synthesize(text: str, out: Path, cfg: dict) -> str:
    """WAV üretir, kullanılan motorun adını döner."""
    out.parent.mkdir(parents=True, exist_ok=True)
    cfg = apply_profile(cfg)
    if cfg.get("engine", "piper") == "piper" and piper_available(cfg):
        _piper(text, out, cfg)
        return "piper"
    _sapi(text, out, cfg)
    return "sapi"
