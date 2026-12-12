"""Metin -> WAV. Piper (ücretsiz, yerel, Türkçe ses) varsa onu, yoksa Windows SAPI kullanır."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .common import resolve, run


def _piper(text: str, out: Path, cfg: dict) -> None:
    exe, model = resolve(cfg["piper_exe"]), resolve(cfg["piper_model"])
    proc = subprocess.run(
        [str(exe), "--model", str(model), "--output_file", str(out),
         "--length_scale", str(cfg.get("length_scale", 1.0))],
        input=text.encode("utf-8"), capture_output=True,
    )
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f"Piper hatası: {proc.stderr.decode('utf-8', 'replace')[-1000:]}")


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
    return resolve(cfg["piper_exe"]).exists() and resolve(cfg["piper_model"]).exists()


def synthesize(text: str, out: Path, cfg: dict) -> str:
    """WAV üretir, kullanılan motorun adını döner."""
    out.parent.mkdir(parents=True, exist_ok=True)
    engine = cfg.get("engine", "piper")
    if engine == "piper" and piper_available(cfg):
        _piper(text, out, cfg)
        return "piper"
    _sapi(text, out, cfg)
    return "sapi"
