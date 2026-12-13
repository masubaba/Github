"""Senaryodan 9:16 dikey video üretimi (ffmpeg)."""
from __future__ import annotations

import random
import re
import textwrap
from pathlib import Path

from . import music, stock, tts
from .common import OUTPUT, ROOT, duration, ff_path, ffmpeg


def slugify(s: str) -> str:
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.translate(tr)).strip("-").lower()
    return s[:60] or "video"


def _drawtext(text_file: Path, sub: dict) -> str:
    extra = ""
    if sub.get("fade_in") or sub.get("fade_out"):  # yazı yumuşakça belirip kaybolsun (arka plan akmaya devam eder)
        fi, fo, d = float(sub.get("fade_in") or 0.01), float(sub.get("fade_out") or 0.01), float(sub["dur"])
        st0 = float(sub.get("delay", 0))
        extra = (f":alpha='if(lt(t,{st0:.2f}),0,if(lt(t,{st0 + fi:.2f}),(t-{st0:.2f})/{fi:.2f},"
                 f"if(gt(t,{d - fo:.2f}),max(0,({d:.2f}-t)/{fo:.2f}),1)))'")
    if sub.get("shadow"):
        extra += ":shadowcolor=black@0.55:shadowx=0:shadowy=4"
    return (
        f"drawtext=fontfile='{ff_path(sub['font'])}':textfile='{ff_path(text_file)}':expansion=none"
        f":fontsize={sub['size']}:fontcolor={sub['color']}"
        f":borderw={sub['border_width']}:bordercolor={sub['border_color']}"
        f":line_spacing={sub.get('line_spacing', 12)}:text_align=C:x=(w-text_w)/2:y={sub['y']}{extra}"
    )


def _tf(work: Path, name: str, text: str) -> Path:
    p = work / name
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _label(work: Path, i: int, label: str, st: dict) -> str:
    """Üstte sabit etiket kutusu (ör. PSYCHOLOGY FACTS / Which one would you pick?)."""
    t = _tf(work, f"s{i:02d}_label.txt", "\n".join(textwrap.wrap(label, int(st.get("label_wrap", 24)))))
    return (
        f"drawtext=fontfile='{ff_path(st['font'])}':textfile='{ff_path(t)}':expansion=none"
        f":fontsize={st.get('label_size', 54)}:fontcolor={st.get('label_color', 'white')}"
        f":box=1:boxcolor={st.get('label_box', 'black@0.85')}:boxborderw=22"
        f":borderw={st.get('label_border', 0)}:bordercolor=black"
        f":line_spacing=10:text_align=C:x=(w-text_w)/2:y={st.get('label_y', 'h*0.12')}"
    )


def _word_captions(work: Path, i: int, text: str, dur: float, st: dict) -> list[str]:
    """Kelime kelime büyük altyazı. *yıldızlı* kelimeler vurgu renginde. Zamanlama harf sayısına göre."""
    words = text.split()
    total = sum(len(w) + 2 for w in words) or 1
    speech = max(0.1, dur - st.get("tail", 0.35))
    t, out = 0.0, []
    for k, w in enumerate(words):
        d = speech * (len(w) + 2) / total
        hi = w.startswith("*") or w.rstrip(".,!?;:").endswith("*")
        clean = w.replace("*", "").strip()
        if st.get("upper", True):
            clean = clean.upper()
        tf = _tf(work, f"s{i:02d}_w{k:02d}.txt", clean)
        color = st.get("accent", "yellow") if hi else st.get("word_color", "white")
        out.append(
            f"drawtext=fontfile='{ff_path(st['font'])}':textfile='{ff_path(tf)}':expansion=none"
            f":fontsize={st.get('word_size', 96)}:fontcolor={color}:borderw={st.get('word_border', 7)}:bordercolor=black"
            f":x=(w-text_w)/2:y={st.get('word_y', 'h*0.50')}"
            f":enable='between(t,{t:.3f},{t + d:.3f})'"
        )
        t += d
    return out


def _local(p: str) -> Path:
    return Path(p) if Path(p).is_absolute() else ROOT / p


_UNITS = [  # sayıdan sonra gelen birimler (seslendirme için açık yazılır)
    (r"km/h", "kilometers per hour"), (r"km/s", "kilometers per second"), (r"m/s", "meters per second"),
    (r"mph", "miles per hour"), (r"km", "kilometers"), (r"cm", "centimeters"), (r"mm", "millimeters"),
    (r"kg", "kilograms"), (r"mg", "milligrams"), (r"lbs?", "pounds"), (r"ft", "feet"), (r"kcal", "calories"),
    (r"KB", "kilobytes"), (r"MB", "megabytes"), (r"GB", "gigabytes"),
]
_SAY = {  # harf harf okunması gereken / yanlış okunan kısaltmalar
    "UV": "U V", "US": "U S", "UK": "U K", "GPS": "G P S", "DNA": "D N A", "ISS": "I S S", "TV": "T V",
    "PC": "P C", "MRI": "M R I", "NYC": "New York City", "WWII": "World War Two", "WWI": "World War One",
    "AD": "A D", "BC": "B C", "AC": "A C", "SOS": "S O S", "REM": "R E M", "WHO": "W H O", "OK": "okay",
    "vs": "versus", "vs.": "versus", "e.g.": "for example", "i.e.": "that is", "etc.": "and so on",
    "Dr.": "Doctor", "Mr.": "Mister", "Mrs.": "Missus", "St.": "Saint",
}


def speech_text(text: str) -> str:
    """Ekrandaki metni seslendirmeye hazırlar: vurgu yıldızları, emoji, sembol ve birimler okunur hale gelir."""
    t = text.replace("*", "")
    t = re.sub("[\U0001F000-\U0001FAFF☀-➿️‍]", "", t)  # emoji
    t = re.sub(r"(?<![\w.])-(?=\d)", "minus ", t)  # -180 derece
    t = re.sub(r"(\d)\s*[–—-]\s*(\d)", r"\1 to \2", t)  # 100-400
    t = re.sub(r"\s*°\s*C\b", " degrees Celsius", t)
    t = re.sub(r"\s*°\s*F\b", " degrees Fahrenheit", t)
    t = re.sub(r"\s*°", " degrees", t)
    t = re.sub(r"(\d)\s*%", r"\1 percent", t)
    t = re.sub(r"(\d)\s*[x×]\b", r"\1 times", t)
    for u, w in _UNITS:
        t = re.sub(r"(\d)\s*" + u + r"\b", r"\1 " + w, t)
    t = re.sub(r"~\s*(?=\d)", "about ", t)
    t = t.replace("&", " and ").replace("#", "number ").replace("—", ", ").replace("–", ", ")
    t = t.replace("24/7", "twenty-four seven")
    t = re.sub(r"/(year|day|hour|second|minute|week|month)\b", r" per \1", t)
    t = re.sub(r"(?<=\d)/(?=\d)", " out of ", t)  # 9/10
    t = re.sub(r"(?<=[A-Za-z])/(?=[A-Za-z])", " or ", t)
    for k, v in _SAY.items():
        t = re.sub(r"(?<![\w.])" + re.escape(k) + r"(?!\w)", v, t)
    t = _spell_numbers(t)
    return re.sub(r"\s{2,}", " ", t).strip()


def _spell_numbers(t: str) -> str:
    """Sayıları yazıyla yazar: ses motoru '2,300' ya da '4.4' gibi sayıları bölerek okuyabiliyor."""
    try:
        from num2words import num2words as nw
    except ImportError:
        return t
    w = lambda x, **k: nw(x, **k).replace(",", "")
    t = re.sub(r"^\s*(\d{1,2})\.\s+", lambda m: f"Number {w(int(m.group(1)))}. ", t)  # liste: "2. ..."
    t = re.sub(r"\$\s?(\d[\d,]*(?:\.\d+)?)(\s?(?:million|billion|trillion))?",
               lambda m: f"{m.group(1)}{m.group(2) or ''} dollars", t)

    def decade(m):
        y = w(int(m.group(1)), to="year")
        return (y[:-1] + "ies") if y.endswith("y") else y + "s"
    t = re.sub(r"\b(1[0-9]\d0|20[0-9]0)s\b", decade, t)
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: w(int(m.group(1)), to="ordinal"), t)
    t = re.sub(r"(?<![\d,.])(1[1-9]\d\d|20\d\d)(?!\d|[,.]\d|\s*(?:km|kilo|meters|people|years|feet|miles|light))",
               lambda m: w(int(m.group(1)), to="year"), t)

    def num(m):
        s = m.group(0).replace(",", "")
        try:
            return w(float(s)) if "." in s else w(int(s))
        except ValueError:
            return m.group(0)
    return re.sub(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])", num, t)


def _text_dur(scene: dict, st: dict) -> float:
    """Yazı formatında sahne süresi: kelime sayısına göre (stil ayarlarıyla yavaşlatılabilir)."""
    words = len(((scene.get("text") or "") + " " + (scene.get("highlight") or "")).split())
    return max(float(st.get("text_min", 2.5)), float(st.get("text_base", 1.2)) + float(st.get("text_per_word", 0.32)) * words)


def _tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def _source_label(scenes: list) -> str | None:
    """Son sahnedeki kaynak satırından ('— İsrâ Suresi, 37') üst etiket üretir: 'İSRÂ SURESİ · 37'."""
    for sc in reversed(scenes):
        t = (sc.get("text") or "").strip()
        if t[:1] in "—–-" and len(t) > 2:
            src = t.lstrip("—–- ").strip()
            return _tr_upper(re.sub(r",\s*", " · ", src))
    return None


def _resplit(scenes: list, max_words: int = 12) -> list:
    """Yazı formatı: ortadaki sahneleri birleştirip cümleleri doğal yerlerinden yeniden böler.
    İlk sahne (kanca, highlight'lı) ve son sahne (— kaynak) olduğu gibi kalır.
    Meal metnine dokunulmaz, sadece bölme yerleri değişir."""
    if len(scenes) < 3:
        return scenes
    head = [scenes[0]] if scenes[0].get("highlight") else []
    tail = [scenes[-1]] if (scenes[-1].get("text") or "").strip()[:1] in "\u2014\u2013-" else []
    body = scenes[len(head):len(scenes) - len(tail)]
    if not body or any(sc.get("highlight") or sc.get("duration") for sc in body):
        return scenes
    text = " ".join((sc.get("text") or "").strip() for sc in body)
    text = re.sub(r"\s+", " ", text).strip()
    # 1) güçlü noktalama: . ! ? ; :
    parts = [p.strip() for p in re.findall(r"[^.!?;:]+[.!?;:]*", text) if p.strip()]
    out = []
    for p in parts:
        out.extend(_split_long(p, max_words))
    # çok kısa parçayı (1-2 kelime) bir öncekine ekle
    merged, carry = [], ""
    for p in out:  # çok kısa parça (ör. "Rabbim!", "Rabbin bal arısına:") tek başına ekrana gelmesin
        p = (carry + " " + p).strip() if carry else p
        carry = ""
        if len(p.split()) <= 3:
            if merged and merged[-1].rstrip()[-1:] in ",":  # önceki cümlenin devamı: ona ekle
                merged[-1] = merged[-1] + " " + p
            else:
                carry = p
        else:
            merged.append(p)
    if carry:
        if merged:
            merged[-1] = merged[-1] + " " + carry
        else:
            merged.append(carry)
    merged = [q for m in merged for q in _split_long(m, max_words)]
    base = {k: v for k, v in body[0].items() if k not in ("text",)}
    return head + [{**base, "text": p} for p in merged] + tail


def _split_long(p: str, max_words: int) -> list:
    w = p.split()
    if len(w) <= max_words:
        return [p]
    depth, inside = 0, set()  # parantez içinden bölme
    for i, x in enumerate(w):
        if depth > 0:
            inside.add(i)
        depth += x.count("(") - x.count(")")
    # 2) ortaya en yakın virgülden böl
    cuts = [i + 1 for i, x in enumerate(w[:-1]) if x.endswith(",")]
    cuts = [c for c in cuts if 3 <= c <= len(w) - 3 and c not in inside]
    if not cuts:  # 3) bağlaçtan önce böl (ve, ama, fakat, çünkü, ki, ancak)
        cuts = [i for i, x in enumerate(w) if x.lower().strip(",") in ("ve", "ama", "fakat", "çünkü", "ancak", "yahut", "veya")
                and 3 <= i <= len(w) - 3 and i not in inside]
    if not cuts:
        return [p]  # doğal kesim yeri yoksa bölme (yarım cümle göstermektense uzun satır)
    c = min(cuts, key=lambda c: abs(c - len(w) / 2))
    return _split_long(" ".join(w[:c]), max_words) + _split_long(" ".join(w[c:]), max_words)


_CLIP_INFO: dict[str, tuple[float, int, int]] = {}


def _clip_info(clip) -> tuple[float, int, int]:
    """(süre, genişlik, yükseklik) — ffprobe ile, önbellekli."""
    k = str(clip)
    if k not in _CLIP_INFO:
        import json as _j, subprocess as _sp
        from .common import need_binary
        try:
            o = _j.loads(_sp.run([need_binary("ffprobe"), "-v", "error", "-select_streams", "v:0",
                                  "-show_entries", "stream=width,height:format=duration", "-of", "json", k],
                                 capture_output=True, text=True).stdout)
            st = (o.get("streams") or [{}])[0]
            _CLIP_INFO[k] = (float(o.get("format", {}).get("duration") or 0), int(st.get("width") or 0), int(st.get("height") or 0))
        except Exception:
            _CLIP_INFO[k] = (0.0, 0, 0)
    return _CLIP_INFO[k]


_PART_DUR: dict = {}


def render_scene(i: int, scene: dict, work: Path, cfg: dict, mode: str, log=print) -> Path:
    v, sub = cfg["video"], dict(cfg["subtitles"])
    W, H, fps = v["width"], v["height"], v["fps"]
    text = (scene.get("text") or "").strip()

    st = {**cfg["subtitles"], **(cfg.get("style") or {}), **(scene.get("_style") or {})}
    if mode == "text":
        # Konuşmasız yazı formatı: süre kelime sayısından, müzik sonra eklenir
        dur = float(scene.get("duration") or _text_dur(scene, st))
        audio_in = ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        engine = "yok"
        sub["y"] = st.get("text_y", "(h-text_h)/2")
        fade = 0.0
    elif mode == "relax":
        # Konuşma yok: süre senaryodan, ses kanalı sessiz (müzik sonra eklenir)
        rx = cfg["relax"]
        dur = float(scene.get("duration", rx["scene_duration"]))
        audio_in = ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        engine = "yok"
        sub["y"] = rx.get("text_y", sub["y"])
        fade = float(st.get("fade", rx.get("fade", 0)))
    else:
        if not text:
            raise ValueError(f"Sahne {i + 1}: bilgi modunda 'text' zorunlu")
        wav = work / f"s{i:02d}.wav"
        if scene.get("_wav") and Path(scene["_wav"]).exists():  # ön turda üretildi
            engine = scene.get("_engine", "?")
        else:
            engine = tts.synthesize(speech_text(text), wav, cfg["tts"], log)
        dur = duration(wav) + float(v.get("scene_padding", 0.3))
        audio_in = ["-i", str(wav)]
        fade = 0.0

    # sahneler arası yumuşak geçiş için görüntü biraz uzun üretilir (ses aynı kalır)
    tail = float(v.get("transition", 0) or 0) if fade == 0 and not scene.get("_last") else 0.0

    clip, source = None, None
    if scene.get("clip"):  # yerel klip verilmişse stok siteye gidilmez
        clip, source = _local(scene["clip"]), "yerel"
    elif scene.get("query"):
        clip, source = stock.fetch_clip(scene["query"], dur + tail, cfg, W, log)

    pre = []
    if clip:
        cdur = _clip_info(clip)[0]
        start = float(scene.get("clip_start") or 0)
        if cdur and start and start + dur + tail > cdur:  # ortak klipte sona yaklaşıldı: başa sar
            start = max(0.0, cdur - dur) if cdur > dur else 0.0
        if cdur and cdur - start < dur:
            # Klip sahneden kısa: döngü (aynı görüntünün baştan başlaması) yerine hafifçe yavaşlat
            slow = min(1.6, dur / max(0.5, cdur - start) * 1.03)
            pre.append(f"setpts={slow:.3f}*PTS")
            log(f"  (klip kısa: {cdur:.1f} sn, {slow:.2f}x yavaşlatıldı)")
        bg = (["-ss", f"{start:.2f}"] if start else []) + ["-stream_loop", "-1", "-i", str(clip)]
    else:
        bg = ["-f", "lavfi", "-i", f"color=c={v['background_color']}:s={W}x{H}:r={fps}"]

    filters = pre + [f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={W}:{H}"]
    if clip:
        cw, ch = _clip_info(clip)[1:]
        if cw and ch and max(W / cw, H / ch) > 1.15:  # büyütülen klipte yumuşamayı biraz geri al
            filters.append("unsharp=5:5:0.6:5:5:0.0")
    filters += [f"fps={fps}", "setsar=1"]
    if clip and float(v.get("grain", 0) or 0) > 0:  # ince film greni: görsel ve video sahneleri aynı "çekim" gibi dursun
        filters.append(f"noise=c0s={float(v['grain']):g}:c0f=t+u")
    if st.get("dim"):  # yazı okunsun diye arka planı biraz karart
        filters.append(f"eq=brightness={-float(st['dim']):.2f}")
    if st.get("label"):
        filters.append(_label(work, i, st["label"], st))
    if text and sub.get("enabled", True) and st.get("captions") == "word" and mode == "info":
        filters += _word_captions(work, i, text, dur, st)
    elif text and sub.get("enabled", True):
        clean = text.replace("*", "")
        txt = _tf(work, f"s{i:02d}_sub.txt", "\n".join(textwrap.wrap(clean, sub["max_chars_per_line"])))
        if st.get("text_size"):
            sub["size"] = st["text_size"]
        if st.get("text_font"):
            sub["font"] = st["text_font"]
        if st.get("text_fade") and mode == "text":
            f_ = float(st["text_fade"])
            sub.update(fade_in=f_, fade_out=f_ * 0.8, dur=dur, shadow=True)
        filters.append(_drawtext(txt, sub))
        if scene.get("highlight"):  # alt satır vurgu renginde (ör. "fake friend" kırmızı)
            hl = {**sub, "color": st.get("accent", "red"), "delay": float(st.get("highlight_delay", 0)) if st.get("text_fade") else 0, "y": f"({sub['y']})+{int(sub['size'] * 1.3 * len(textwrap.wrap(clean, sub['max_chars_per_line'])))}"}
            filters.append(_drawtext(_tf(work, f"s{i:02d}_hl.txt", scene["highlight"]), hl))
    if fade > 0 and dur > 2 * fade:
        filters += [f"fade=t=in:st=0:d={fade}", f"fade=t=out:st={dur - fade:.3f}:d={fade}"]
    filters.append("format=yuv420p")

    out = work / f"s{i:02d}.mp4"
    ffmpeg(
        *bg, *audio_in,
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", ",".join(filters), "-af", "apad,aresample=48000", "-ac", "2",
        "-t", f"{dur + tail:.3f}",
        "-c:v", "libx264", "-preset", v["preset"], "-crf", str(v["crf"]), "-maxrate", v.get("maxrate", "8M"), "-bufsize", v.get("bufsize", "16M"), "-r", str(fps),
        "-c:a", "aac", "-b:a", "160k", out,
    )
    _PART_DUR[str(out)] = (dur, tail)
    log(f"  sahne {i + 1}: {dur:.1f} sn, ses={engine}, arka plan={source or 'düz renk'}")
    return out


def _pick_music(script: dict) -> Path | None:
    m = script.get("music")
    if m is False:
        return None
    if isinstance(m, str):
        p = _local(m)
        if not p.exists():
            raise FileNotFoundError(f"Müzik dosyası yok: {p}")
        _USED_TRACKS.append(p)
        return p
    t = music.pick(script)[0]
    if t:
        _USED_TRACKS.append(t)
    return t


def _pick_ambient(script: dict) -> Path | None:
    """ambient: rain|water|waves|wind|birds -> assets/ambient/<tür>/ içinden rastgele bir doğa sesi."""
    kind = script.get("ambient")
    if not kind:
        return None
    files = [p for p in (ROOT / "assets" / "ambient" / str(kind)).glob("*")
             if p.suffix.lower() in music.AUDIO_EXT]
    return random.choice(files) if files else None


def _build_pick(script: dict, cfg: dict, name: str | None, log) -> Path:
    """Calmtime 'pick' (mode: pick): kanca + dört hareketli yapay zeka manzarası + anlam açıklaması."""
    from . import aiimage, common, pick, versus
    name = name or slugify(script.get("title", "video"))
    final = OUTPUT / name / f"{name}.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    versus.FFMPEG = common.need_binary("ffmpeg")
    track = _pick_music(script)
    amb = _pick_ambient(script)
    opts = script.get("options") or []
    log(f"Format: seçim (manzara), {len(opts)} şık, hepsi hareketli")
    aiimage.VIDEO_SCENES = None  # her şık gerçek video
    clips = []
    try:
        for i, o in enumerate(opts):
            aiimage.CURRENT_SCENE = i
            clips.append(aiimage.fetch_clip(o["query"], float(o.get("seconds", 4.0)), cfg, cfg["video"]["width"], log))
            log(f"  şık {o.get('letter', 'ABCD'[i])}: {Path(clips[-1]).name}")
    finally:
        try:
            aiimage.stop(cfg)
            from . import tts
            tts.stop_server()
        except Exception:
            pass
    pick.render(script, clips, final, str(track) if track else None, str(amb) if amb else None,
                W=cfg["video"]["width"], H=cfg["video"]["height"], fps=int(script.get("fps", 30)), log=log)
    if track:
        log(f"  müzik ({music.category_for(script)}): {track.name}")
    if amb:
        log(f"  doğa sesi ({script.get('ambient')}): {amb.name}")
    problems = verify(final, "relax")
    if problems:
        raise RuntimeError("son kontrol geçmedi: " + "; ".join(problems))
    log(f"Bitti: {final} ({duration(final):.1f} sn, son kontrol temiz)")
    return final


def _build_story(script: dict, cfg: dict, name: str | None, log) -> Path:
    """Hikaye tarzı çöp adam (mode: story): çekim başına yapay zeka mekanı + animasyon."""
    from . import common, story, versus
    name = name or slugify(script.get("title", "video"))
    final = OUTPUT / name / f"{name}.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    track = _pick_music(script)
    versus.FFMPEG = common.need_binary("ffmpeg")
    vb = cfg.get("versus") or {}
    script = {"look": vb.get("story_look", "moody"), **script}  # kanal varsayılan görünümü (Orbit: drawn)
    bgs = None
    if (cfg.get("visual") or {}).get("source") == "ai" and str(script.get("look", "")).lower() != "drawn":
        try:
            from . import aiimage
            ac = {**(cfg.get("ai_image") or {}), "style": vb.get("sharp_style" if str(script.get("look", "")).lower() == "sharp" else "style", "minimal stylized 3D render, dark moody, empty scene without people")}
            seen, bgs = {}, []
            for i, sh in enumerate(script.get("shots") or []):
                sc_ = sh.get("scene")
                if not sc_:
                    bgs.append(None)
                    continue
                if sc_ not in seen:  # aynı mekan tekrar ederse aynı görsel (tutarlılık)
                    seen[sc_] = str(aiimage.generate(aiimage.build_prompt(sc_, ac), {**cfg, "ai_image": ac},
                                                     seed=random.randrange(2**31), log=log))
                bgs.append(seen[sc_])
            aiimage.stop(cfg)
        except Exception as e:
            log(f"  ! mekan görselleri üretilemedi, düz arka plan kullanılacak: {str(e)[:120]}")
            bgs = None
    script = {**script, **({"loudness": vb["loudness"]} if "loudness" in vb else {})}
    log(f"Format: hikaye (çöp adam), {len(script.get('shots', []))} çekim")
    story.render(script, str(final), str(track) if track else None, int(vb.get("fps", 60)),
                 preset=vb.get("preset", "slow"), crf=int(vb.get("crf", 16)), backgrounds=bgs)
    if track:
        log(f"  müzik ({music.category_for(script)}): {track.name}")
    log(f"Bitti: {final} ({duration(final):.1f} sn)")
    return final


def _build_versus(script: dict, cfg: dict, name: str | None, log) -> Path:
    from . import common, versus
    name = name or slugify(script.get("title", "video"))
    final = OUTPUT / name / f"{name}.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    track = _pick_music(script)
    versus.FFMPEG = common.need_binary("ffmpeg")
    vb = cfg.get("versus") or {}
    script = {**script, **{k: vb[k] for k in ("figure_style", "head_labels", "loudness", "background_mix") if k in vb}}
    if vb.get("stage_stretch") and script.get("stages"):  # referanslar 35-50 sn: aşamalar biraz daha uzun
        script["stages"] = [{**st, "seconds": float(st.get("seconds", 6)) * float(vb["stage_stretch"])} for st in script["stages"]]
    if vb.get("ai_background") and not script.get("background_image") and (cfg.get("visual") or {}).get("source") == "ai":
        try:  # aksiyona uygun mekanlar; her aşama hikayede bir adım ileri (ev -> salon -> sahne gibi)
            from . import aiimage
            act = str(script.get("action", "pullup")).lower()
            ac = {**(cfg.get("ai_image") or {}), "style": vb.get("style", "cinematic film still, moody low-key lighting, no people")}
            seq = (vb.get("stage_scenes") or {}).get(act)
            ns = len(script.get("stages") or [])
            if seq and ns:
                imgs = []
                for i in range(ns):
                    sc_ = seq[min(len(seq) - 1, round(i * (len(seq) - 1) / max(1, ns - 1)))]
                    imgs.append(str(aiimage.generate(aiimage.build_prompt(sc_, ac), {**cfg, "ai_image": ac},
                                                     seed=random.randrange(2**31), log=log)))
                    log(f"  aşama {i + 1} mekanı: {sc_}")
                script = {**script, "stage_backgrounds": imgs}
            else:
                scene = (vb.get("scenes") or {}).get(act) or vb.get("default_scene", "empty dark gym interior at night")
                img = aiimage.generate(aiimage.build_prompt(scene, ac), {**cfg, "ai_image": ac}, seed=random.randrange(2**31), log=log)
                script = {**script, "background_image": str(img)}
                log(f"  arka plan (yapay zeka): {scene}")
            aiimage.stop(cfg)
        except Exception as e:
            log(f"  ! yapay zeka arka planı üretilemedi, çizim arka plan kullanılacak: {str(e)[:120]}")
    log(f"Format: versus (çöp adam animasyonu), {len(script.get('lanes', []))} şerit, {len(script.get('stages', []))} aşama")
    # çöp adam: en yüksek kalite (60 kare/sn akıcı hareket, düşük sıkıştırma)
    versus.render(script, str(final), str(track) if track else None, int(vb.get("fps", 60)),
                  preset=vb.get("preset", "slow"), crf=int(vb.get("crf", 16)))
    if track:
        log(f"  müzik ({music.category_for(script)}): {track.name}")
    else:
        log("  ! müzik bulunamadı: video sessiz")
    log(f"Bitti: {final} ({duration(final):.1f} sn)")
    return final


def _join(parts: list, joined: Path, cfg: dict, work: Path) -> None:
    """Sahneleri birleştir. Geçiş payı olan sahneler arasında yumuşak çapraz geçiş (xfade), ses kesintisiz art arda."""
    v = cfg["video"]
    info = [_PART_DUR.get(str(p), (duration(p), 0.0)) for p in parts]
    if len(parts) < 2 or not any(t > 0 for _, t in info):
        lst = work / "concat.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined)
        return
    args, fl, prev, off = [], [], "[0:v]", 0.0
    for p in parts:
        args += ["-i", p]
    for k in range(1, len(parts)):
        d, t = info[k - 1]
        off += d
        out = f"[v{k}]"
        if t > 0:
            fl.append(f"{prev}[{k}:v]xfade=transition={v.get('transition_type', 'fade')}:duration={t:.3f}:offset={off:.3f}{out}")
        else:  # geçişsiz: düz ekle
            fl.append(f"{prev}trim=0:{off:.3f},setpts=PTS-STARTPTS[a{k}];[{k}:v]setpts=PTS-STARTPTS[b{k}];[a{k}][b{k}]concat=n=2:v=1:a=0{out}")
        prev = out
    for k, (d, t) in enumerate(info):
        fl.append(f"[{k}:a]atrim=0:{d:.3f},asetpts=PTS-STARTPTS[s{k}]")
    fl.append("".join(f"[s{k}]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[a]")
    ffmpeg(*args, "-filter_complex", ";".join(fl), "-map", prev, "-map", "[a]",
           "-c:v", "libx264", "-preset", v["preset"], "-crf", str(v["crf"]), "-maxrate", v.get("maxrate", "8M"),
           "-bufsize", v.get("bufsize", "16M"), "-r", str(v["fps"]), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", joined)


def verify(path: Path, mode: str) -> list[str]:
    """Bitmiş videoyu denetle: siyah kare, donmuş görüntü, ses/görüntü süre farkı, sessiz ses."""
    import json as _j
    import subprocess as _sp
    from .common import need_binary
    probs = []
    o = _j.loads(_sp.run([need_binary("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration",
                          "-of", "json", str(path)], capture_output=True, text=True).stdout or "{}")
    d = {s_.get("codec_type"): float(s_.get("duration") or 0) for s_ in o.get("streams", [])}
    if "video" not in d or "audio" not in d:
        return ["görüntü ya da ses kanalı eksik"]
    if abs(d["video"] - d["audio"]) > 0.25:
        probs.append(f"ses {d['audio']:.2f} sn / görüntü {d['video']:.2f} sn")
    r = _sp.run([need_binary("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path),
                 "-vf", "blackdetect=d=0.4:pix_th=0.06,freezedetect=n=0.0008:d=2.5", "-af", "volumedetect",
                 "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    if "black_start" in r:
        probs.append("siyah kare/bölüm var")
    if "freeze_start" in r:
        probs.append("donmuş görüntü var")
    m = re.search(r"mean_volume: (-?[\d.]+) dB", r)
    if m and float(m.group(1)) < -45:
        probs.append(f"ses neredeyse yok ({m.group(1)} dB)")
    return probs


def _map_profile(t: dict, name: str | None) -> str | None:
    """Eski profil adını yeni karşılığına çevir (tts.profile_map)."""
    return (t.get("profile_map") or {}).get(name, name) if name else name


def build(script: dict, cfg: dict, name: str | None = None, log=print) -> Path:
    """Videoyu üretir. Kullanılan müzik atıf istiyorsa (CC-BY, NCS) atıf satırı videonun
    yanına <ad>.credit.txt olarak yazılır; yükleme bunu açıklamaya ekler (yoksa telif talebi gelir)."""
    _USED_TRACKS.clear()
    out = _build_inner(script, cfg, name, log)
    credits = [c for c in dict.fromkeys(music.credit_for(t) for t in _USED_TRACKS) if c]
    side = Path(out).with_suffix(".credit.txt")
    if credits:
        side.write_text("\n\n".join(credits), encoding="utf-8")
        log("  müzik atfı açıklamaya eklenecek")
    elif side.exists():
        side.unlink()
    return out


_USED_TRACKS: list = []


def _build_inner(script: dict, cfg: dict, name: str | None = None, log=print) -> Path:
    mode = script.get("mode", "info")
    if mode == "versus":
        return _build_versus(script, cfg, name, log)
    if mode == "story":
        return _build_story(script, cfg, name, log)
    if mode == "pick":
        return _build_pick(script, cfg, name, log)
    if mode not in ("info", "relax", "text"):
        raise ValueError(f"Bilinmeyen mode: {mode} (info, relax ya da text olmalı)")
    name = name or slugify(script.get("title", "video"))
    work = OUTPUT / name / "parts"
    work.mkdir(parents=True, exist_ok=True)

    preset = (cfg.get("styles") or {}).get(script.get("style"), {}) if isinstance(script.get("style"), str) else (script.get("style") or {})
    style = {**preset, **(script.get("style_overrides") or {})}
    if script.get("label"):
        style["label"] = script["label"]
    if style.get("label_from_source"):  # Huzur: "AYET" yerine kaynak (sure adı · ayet no)
        style["label"] = _source_label(script.get("scenes") or []) or style.get("label")
    cfg = {**cfg, "style": style,
           "tts": {**cfg["tts"], "voice": script.get("voice"), "profile": _map_profile(cfg["tts"], cfg["tts"].get("force_profile") or script.get("profile") or style.get("profile") or (None if script.get("voice") else cfg["tts"].get("default_profile")))}}
    scenes = script["scenes"]
    if style.get("resplit") and mode == "text":
        scenes = _resplit(scenes, int(style.get("resplit_words", 12)))
    if style.get("shared_clip") and scenes and not any(sc.get("clip") for sc in scenes):
        # tüm sahnelerde aynı sakin arka plan (psikoloji yazı formatı)
        q = style.get("shared_query") or scenes[0].get("query") or "sunset ocean"
        est = lambda sc: float(sc.get("duration") or _text_dur(sc, style))
        tot = sum(est(sc) for sc in scenes)
        clip, _ = stock.fetch_clip(q, tot, cfg, cfg["video"]["width"], log)
        if clip:  # her sahne klibin kaldığı yerden devam eder (sahne başında görüntü sıçramaz)
            off, out_sc = 0.0, []
            for sc in scenes:
                out_sc.append({**sc, "clip": str(clip), "query": None, "clip_start": off})
                off += est(sc)
            scenes = out_sc
    auto = (cfg.get("music") or {}).get("auto_import_from")
    if auto and Path(auto).expanduser().exists():  # yeni inen müzikleri sormadan doğru klasöre al
        music.import_music(Path(auto).expanduser(), apply=True, log=lambda m: log(m) if "taşındı" in m else None)
    track = _pick_music(script)
    amb = _pick_ambient(script)
    if script.get("ambient") and not amb:
        log(f"  ! assets/ambient/{script['ambient']} boş: doğa sesi eklenmedi")
    if mode in ("relax", "text") and not track and not amb:
        raise FileNotFoundError(
            "Rahatlatıcı videolar için müzik zorunlu: assets\\music\\relax klasörüne müzik koy "
            "(python main.py import-music) "
            "ya da senaryoda 'music: dosya.mp3' yaz."
        )

    log(f"Format: {dict(relax='rahatlatıcı (konuşmasız)', text='yazılı (konuşmasız)', info='bilgi (seslendirmeli)')[mode]}"
        + (f", stil: {script.get('style')}" if script.get("style") else ""))
    if mode == "info":
        # Önce tüm sesler (ses modeli bir kez yüklenir), sonra görseller: 8 GB ekran kartında ikisi aynı anda sığmaz
        cfg["tts"]["_ai_image"] = cfg.get("ai_image") or {}
        scenes = [dict(sc) for sc in scenes]
        for i, sc in enumerate(scenes):
            if (sc.get("text") or "").strip():
                wav = work / f"s{i:02d}.wav"
                sc["_engine"] = tts.synthesize(speech_text(sc["text"].strip()), wav, cfg["tts"], log)
                sc["_wav"] = str(wav)
        tts.unload_server()
    if scenes:
        scenes = [*scenes[:-1], {**scenes[-1], "_last": True}]
    from . import aiimage
    aiimage.plan_videos(len(scenes), cfg)
    if script.get("still_scenes"):  # bu sahnelerde gerçek video yok (önceki denemede bozulma görüldü): görsel + hareket
        allv = set(range(len(scenes))) if aiimage.VIDEO_SCENES is None else set(aiimage.VIDEO_SCENES)
        aiimage.VIDEO_SCENES = allv - {int(x) for x in script["still_scenes"]}
    parts = []
    for i, sc in enumerate(scenes):
        aiimage.CURRENT_SCENE = i
        parts.append(render_scene(i, sc, work, cfg, mode, log))

    joined = work / "joined.mp4"
    _join(parts, joined, cfg, work)

    final = OUTPUT / name / f"{name}.mp4"
    vol = float(cfg["relax"]["music_volume"] if mode in ("relax", "text") else cfg["video"].get("music_volume", 0))
    beds = [(p, v) for p, v in ((track, vol), (amb, float(cfg.get("ambient_volume", 0.5)))) if p and v > 0]
    if not beds:
        ffmpeg("-i", joined, "-c", "copy", "-movflags", "+faststart", final)
    else:
        total = duration(joined)
        fo = min(2.0, total / 4)
        args, fl = ["-i", joined], []
        for k, (p, v) in enumerate(beds, 1):
            args += ["-stream_loop", "-1", "-i", p]
            fl.append(f"[{k}:a]volume={v},afade=t=in:d=1,afade=t=out:st={total - fo:.3f}:d={fo:.3f}[b{k}]")
        mix = "[0:a]" + "".join(f"[b{k}]" for k in range(1, len(beds) + 1))
        norm = ",loudnorm=I=-19:TP=-2:LRA=11,aresample=48000" if mode in ("relax", "text") else ""  # sessiz müzik çok kısık kalmasın
        fl.append(f"{mix}amix=inputs={len(beds) + 1}:duration=first:dropout_transition=0:normalize=0{norm}[a]")
        ffmpeg(*args, "-filter_complex", ";".join(fl),
               "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
               "-movflags", "+faststart", final)
        if track:
            log(f"  müzik ({music.category_for(script)}): {track.name}")
        if amb:
            log(f"  doğa sesi ({script.get('ambient')}): {amb.name}")

    total = duration(final)
    problems = verify(final, mode)
    if problems:
        raise RuntimeError("son kontrol geçmedi: " + "; ".join(problems))
    log(f"Bitti: {final} ({total:.1f} sn, son kontrol temiz)")
    if total > 180:
        log("  ! Uyarı: Shorts için 3 dakikadan uzun.")
    return final
