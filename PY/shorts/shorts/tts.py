"""Metin -> WAV. Piper (ücretsiz, yerel, Türkçe ses) varsa onu, yoksa Windows SAPI kullanır."""
from __future__ import annotations

import wave
from functools import lru_cache
from pathlib import Path

from .common import resolve, run


@lru_cache(maxsize=2)
def _load_voice(model: str):
    from piper_tts import PiperVoice  # pip paketi: piper-tts
    return PiperVoice.load(model)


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
    syn = SynthesisConfig(length_scale=float(cfg.get("length_scale", 1.0)))
    with wave.open(str(out), "wb") as wf:
        voice.synthesize_wav(text, wf, syn_config=syn)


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
    if cfg.get("engine", "piper") == "piper" and piper_available(cfg):
        _piper(text, out, cfg)
        return "piper"
    _sapi(text, out, cfg)
    return "sapi"
