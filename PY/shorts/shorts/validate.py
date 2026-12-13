"""Senaryo denetimi: biçim, uzunluk ve kanal kuralları. Hata listesi döner (boşsa sorun yok)."""
from __future__ import annotations

from pathlib import Path

import yaml

MODES = {"info", "relax", "text", "versus", "story", "pick"}


def check(path: Path, cfg: dict) -> list[str]:
    errs: list[str] = []
    try:
        d = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as e:  # bozuk YAML
        return [f"YAML okunamadı: {e}"]
    if not isinstance(d, dict):
        return ["YAML bir sözlük değil"]
    mode, style = d.get("mode", "info"), d.get("style")
    title, scenes = d.get("title") or "", d.get("scenes") or []
    if mode not in MODES:
        errs.append(f"geçersiz mode: {mode}")
    if isinstance(style, str) and style not in (cfg.get("styles") or {}):
        errs.append(f"tanımsız stil: {style}")
    if not title or len(title) > 100:
        errs.append(f"başlık boş ya da 100 karakterden uzun ({len(title)})")
    if not d.get("description"):
        errs.append("açıklama yok")
    if mode == "pick":  # Calmtime seçim videosu
        opts = d.get("options") or []
        if not 2 <= len(opts) <= 4:
            errs.append("pick: 2-4 şık (options) olmalı")
        for o in opts:
            if not o.get("query"):
                errs.append("pick: şıkta 'query' yok")
        return errs
    if mode == "story":  # hikaye tarzı çöp adam: çekimler
        shots = d.get("shots") or []
        if not 3 <= len(shots) <= 16:
            errs.append("story: 3-16 çekim (shots) olmalı")
        cast = d.get("cast") or {}
        for i, sh in enumerate(shots):
            for ac in sh.get("actors") or []:
                if ac.get("who") not in cast:
                    errs.append(f"story: çekim {i + 1}: '{ac.get('who')}' cast içinde yok")
        return errs
    if mode == "versus":  # çöp adam animasyonu: sahne yok, şerit ve aşama var
        lanes, stages = d.get("lanes") or [], d.get("stages") or []
        if not 2 <= len(lanes) <= 3:
            errs.append("versus: 2-3 şerit (lanes) olmalı")
        if not stages:
            errs.append("versus: aşama (stages) yok")
        for ln in lanes:
            if len(ln.get("counts") or []) != len(stages):
                errs.append(f"versus: '{ln.get('name')}' counts sayısı aşama sayısına eşit değil")
            if not ln.get("color"):
                errs.append(f"versus: '{ln.get('name')}' rengi yok")
        return errs
    if not scenes:
        errs.append("sahne yok")
    topic = path.parent.name
    if topic == "psychology" and "not medical advice" not in (d.get("description") or "").lower():
        errs.append("psikoloji açıklamasında 'not medical advice' yok")
    for i, s in enumerate(scenes, 1):
        t = (s.get("text") or "").strip()
        if mode == "info":
            if not t:
                errs.append(f"sahne {i}: metin yok")
            elif len(t.split()) > 18:
                errs.append(f"sahne {i}: çok uzun ({len(t.split())} kelime)")
            if not s.get("query") and not s.get("clip"):
                errs.append(f"sahne {i}: görüntü araması (query) yok")
            if t.count("*") % 2:
                errs.append(f"sahne {i}: kapanmamış * vurgusu")
        elif mode == "text":
            if not t:
                errs.append(f"sahne {i}: metin yok")
            elif len(t) > 70:
                errs.append(f"sahne {i}: madde 70 karakterden uzun ({len(t)})")
        elif mode == "relax":
            if not s.get("query") and not s.get("clip"):
                errs.append(f"sahne {i}: görüntü araması (query) yok")
            dur = float(s.get("duration") or 0)
            if dur and not 2 <= dur <= 60:
                errs.append(f"sahne {i}: süre {dur} sn mantıksız")
    return errs
