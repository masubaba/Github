"""Calmtime 'pick' formatı: "Pick one. Your choice says what you need" manzara videosu.

Akış (~21 sn):
  1. Hook (1.6 sn): dört manzara hızlı art arda + büyük kalın yazı ("PICK ONE.")
  2. Dört şık (her biri ~4 sn): gerçek hareketli yapay zeka videosu (Wan), üstte soru,
     büyük harf etiketi ("A · Forest cabin"), sahneye göre kar/yağmur/kıvılcım katmanı
  3. Sonuç (3.5 sn): 2x2 ızgara, her şıkkın anlamı ("A = PEACE") + "Comment yours"

YAML:
  mode: pick
  title: ...
  hook: "Pick one. Your choice says what you *need* right now."
  question: "Where would you sleep tonight?"
  reveal_title: "What you need right now:"
  ending: "Comment your letter"
  ambient: rain                  # isteğe bağlı (assets/ambient/<ad>)
  options:
    - {letter: A, name: "Forest cabin", meaning: "PEACE", fx: snow, seconds: 4,
       query: "a small wooden cabin ... gentle snowfall, smoke rising from the chimney"}
"""
from __future__ import annotations

import math
import os
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .versus import font, text_w, draw_marked_center, wrap, clamp, ease_out, ease_back, ease_io

GOLD = (255, 214, 120)


def _load_clip(path, W, H, need):
    """Klibin karelerini (W x H, RGB float) ve fps'ini döndürür."""
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        h, w = f.shape[:2]
        sc = max(W / w, H / h)
        f = cv2.resize(f, (round(w * sc), round(h * sc)), interpolation=cv2.INTER_LANCZOS4 if sc > 1 else cv2.INTER_AREA)
        y0, x0 = (f.shape[0] - H) // 2, (f.shape[1] - W) // 2
        frames.append(cv2.cvtColor(f[y0:y0 + H, x0:x0 + W], cv2.COLOR_BGR2RGB))
        if len(frames) / fps > need + 1:
            break
    cap.release()
    if not frames:
        raise RuntimeError(f"klip okunamadı: {path}")
    return frames, fps


def _frame_at(clip, t):
    frames, fps = clip
    i = int(t * fps)
    if i >= len(frames):  # klip yetmezse geri sar (ping-pong): ani sıçrama olmaz
        n = len(frames)
        k = i % (2 * n - 2) if n > 1 else 0
        i = k if k < n else 2 * n - 2 - k
    return frames[i]


class Particles:
    def __init__(self, kind, W, H, seed=1):
        rng = np.random.default_rng(seed)
        self.kind, self.W, self.H = kind, W, H
        n = {"snow": 220, "rain": 260, "embers": 60, "fireflies": 50}.get(kind, 0)
        self.x = rng.uniform(0, W, n)
        self.y = rng.uniform(0, H, n)
        self.z = rng.uniform(0.3, 1.0, n)  # derinlik: yakın parçacık büyük ve hızlı
        self.ph = rng.uniform(0, 6.28, n)

    def draw(self, d, t):
        W, H = self.W, self.H
        if self.kind == "snow":
            for x, y, z, ph in zip(self.x, self.y, self.z, self.ph):
                yy = (y + t * 110 * z) % (H + 20) - 10
                xx = (x + 30 * math.sin(t * 0.9 + ph) * z) % W
                r = 1.5 + 4.5 * z
                c = int(170 + 85 * z)
                d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(c, c, c))
        elif self.kind == "rain":
            for x, y, z in zip(self.x, self.y, self.z):
                yy = (y + t * 1400 * z) % (H + 80) - 80
                xx = (x - yy * 0.08) % W
                c = int(110 + 80 * z)
                d.line([xx, yy, xx - 4 * z, yy + 40 * z], fill=(c, c, c + 20), width=max(1, int(2 * z)))
        elif self.kind in ("embers", "fireflies"):
            col = (255, 170, 70) if self.kind == "embers" else (220, 255, 140)
            for x, y, z, ph in zip(self.x, self.y, self.z, self.ph):
                sp = 60 if self.kind == "embers" else 12
                yy = (y - t * sp * z) % H
                xx = x + 24 * math.sin(t * 1.3 + ph)
                a = 0.5 + 0.5 * math.sin(t * 3 + ph)
                r = 2 + 3 * z
                d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=tuple(int(c * a) for c in col))


def _shadow_text(d, x, y, txt, f, col, sh=4, spacing=0):
    d.text((x + sh, y + sh), txt, font=f, fill=(0, 0, 0))
    d.text((x, y), txt, font=f, fill=col)


def render(spec, clips, out, music=None, ambient=None, W=1080, H=1920, fps=30, crf=17, preset="slow", log=print):
    opts = spec["options"]
    n = len(opts)
    secs = [float(o.get("seconds", 4.0)) for o in opts]
    hook_len = float(spec.get("hook_seconds", 2.2))
    lead = int(spec.get("hook_lead", n - 1))  # kancada ilk görünen (en çarpıcı) şık
    order = [lead] + [i for i in range(n) if i != lead]
    reveal_len = float(spec.get("reveal_seconds", 3.8))
    starts = [hook_len]
    for s in secs:
        starts.append(starts[-1] + s)
    t_rev = starts[-1]
    total = t_rev + reveal_len
    data = [_load_clip(c, W, H, s + 0.5) for c, s in zip(clips, secs)]
    parts = [Particles(str(o.get("fx", "")), W, H, seed=i + 3) for i, o in enumerate(opts)]

    f_hook = font("title", 104)
    f_q = font("black", 58)
    f_letter = font("title", 230)
    f_name = font("black", 56)
    f_rev_t = font("black", 54)
    f_rev = font("title", 64)
    f_end = font("black", 46)
    hook = str(spec.get("hook", "Pick one.")).upper()
    hook_sub = str(spec.get("hook_sub", "")).upper()
    f_sub = font("black", 44)
    hwords = hook.split()
    q = str(spec.get("question", "")).upper()

    def vignette():
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        v = 1 - 0.45 * (((xs - W / 2) / (W * 0.8)) ** 2 + ((ys - H / 2) / (H * 0.8)) ** 2)
        top = np.clip(1 - (ys / (H * 0.38)), 0, 1) * 0.45  # üstte yazı okunsun diye hafif karartma
        return (np.clip(v, 0.5, 1) * (1 - top))[..., None]
    VIG = vignette()
    yy_ = np.arange(H, dtype=np.float32)[:, None, None]
    BAND = 1 - 0.55 * np.exp(-((yy_ - H * 0.36) / (H * 0.12)) ** 2)

    def frame(fi):
        t = fi / fps
        if t < hook_len:  # kanca: en çarpıcı şık açılır, sonra diğerleri hızlı akar; yazı kelime kelime vurur
            first = hook_len * 0.45
            if t < first:
                k, lt = order[0], t
            else:
                j = min(n - 2, int((t - first) / ((hook_len - first) / (n - 1))))
                k, lt = order[1 + j], t - first - j * ((hook_len - first) / (n - 1))
            base = _frame_at(data[k], lt + 0.3).astype(np.float32)
            z = 1.10 - 0.05 * clamp(t / hook_len)
            M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, z)
            base = cv2.warpAffine(base, M, (W, H), borderMode=cv2.BORDER_REFLECT) * VIG * 0.72
            base *= BAND  # yazının arkası koyulaşsın: parlak gökyüzünde de okunur
            if t >= first and lt < 0.05:
                base += 90 * (1 - lt / 0.05)
            img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
            d = ImageDraw.Draw(img)
            shown = min(len(hwords), int(t / 0.16) + 1)
            lines = wrap(" ".join(hwords), f_hook, W - 120)
            yy = H * 0.38 - len(lines) * 58
            wi = 0
            for ln in lines:
                ws = ln.split()
                vis = " ".join(ws[:max(0, shown - wi)])
                wi += len(ws)
                if vis:  # henüz çıkmamış kelimeler yer tutar, satır kaymaz
                    full_w = text_w(f_hook, ln.replace("*", ""), 3)
                    x0 = W / 2 - full_w / 2
                    vis_c = vis.count("*") % 2
                    draw_marked_center(d, x0 + text_w(f_hook, vis.replace("*", ""), 3) / 2, yy, vis + ("*" if vis_c else ""), f_hook,
                                       (255, 255, 255), accent=GOLD, spacing=3)
                yy += 116
            if hook_sub and t > len(hwords) * 0.16 + 0.1:
                a = ease_out(clamp((t - len(hwords) * 0.16 - 0.1) / 0.25))
                for k_, ln_ in enumerate(wrap(hook_sub, f_sub, W - 140)):
                    draw_marked_center(d, W / 2, yy + 20 + k_ * 56 + 16 * (1 - a), ln_, f_sub, tuple(int(c * a) for c in (230, 230, 236)),
                                       accent=tuple(int(c * a) for c in GOLD), spacing=2)
            return img
        if t < t_rev:
            k = max(i for i in range(n) if starts[i] <= t)
            lt = t - starts[k]
            base = _frame_at(data[k], lt).astype(np.float32) * VIG
            fade_in = clamp(lt / 0.25)
            fade_out = clamp((secs[k] - lt) / 0.2)
            base *= min(fade_in, fade_out) * 0.85 + 0.15
            img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
            d = ImageDraw.Draw(img, "RGBA")
            parts[k].draw(d, t)
            # soru (tüm şıklarda sabit)
            yy = 180
            for ln in wrap(q, f_q, W - 140):
                draw_marked_center(d, W / 2, yy, ln, f_q, (255, 255, 255), accent=GOLD, spacing=2)
                yy += 70
            # büyük harf + ad
            o = opts[k]
            a = ease_back(clamp((lt - 0.1) / 0.35))
            if a > 0:
                fl = font("title", max(10, int(f_letter.size * (0.5 + 0.5 * a))))
                L = str(o.get("letter", "ABCD"[k]))
                _shadow_text(d, W / 2 - text_w(fl, L) / 2, H * 0.60 - fl.size / 2, L, fl, (255, 255, 255), sh=6)
                nm = str(o.get("name", "")).upper()
                if nm:
                    d.text((W / 2 - text_w(f_name, nm) / 2 + 3, H * 0.60 + 165 + 3), nm, font=f_name, fill=(0, 0, 0))
                    d.text((W / 2 - text_w(f_name, nm) / 2, H * 0.60 + 165), nm, font=f_name, fill=GOLD)
            # ilerleme noktaları
            for i in range(n):
                cx = W / 2 + (i - (n - 1) / 2) * 44
                r = 9 if i == k else 6
                d.ellipse([cx - r, H - 150 - r, cx + r, H - 150 + r], fill=(255, 255, 255, 255 if i <= k else 90))
            return img
        # sonuç: 2x2 ızgara + anlamlar
        lt = t - t_rev
        cols = 2
        rows = math.ceil(n / cols)
        cw, ch = W // cols, int(H * 0.62) // rows
        canvas = np.zeros((H, W, 3), np.float32) + 8
        top = int(H * 0.24)
        for i in range(n):
            fr = _frame_at(data[i], secs[i] * 0.5 + lt).astype(np.float32)
            sc = max(cw / W, ch / H)
            small = cv2.resize(fr, (int(W * sc) + 2, int(H * sc) + 2), interpolation=cv2.INTER_AREA)
            y0, x0 = (small.shape[0] - ch) // 2, (small.shape[1] - cw) // 2
            r, c = divmod(i, cols)
            k = ease_out(clamp((lt - i * 0.12) / 0.3))
            canvas[top + r * ch: top + (r + 1) * ch, c * cw:(c + 1) * cw] = small[y0:y0 + ch, x0:x0 + cw] * (0.35 + 0.25 * k)
        img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img)
        for x in range(1, cols):
            d.line([x * cw, top, x * cw, top + rows * ch], fill=(8, 8, 8), width=8)
        for y in range(1, rows):
            d.line([0, top + y * ch, W, top + y * ch], fill=(8, 8, 8), width=8)
        rt = str(spec.get("reveal_title", "What you need right now:")).upper()
        yy = 150
        for ln in wrap(rt, f_rev_t, W - 120):
            draw_marked_center(d, W / 2, yy, ln, f_rev_t, (255, 255, 255), accent=GOLD, spacing=2)
            yy += 66
        for i, o in enumerate(opts):
            k = ease_back(clamp((lt - 0.2 - i * 0.18) / 0.3))
            if k <= 0:
                continue
            r, c = divmod(i, cols)
            cx, cy = c * cw + cw / 2, top + r * ch + ch / 2
            fl = font("title", int(120 * (0.6 + 0.4 * k)))
            L = str(o.get("letter", "ABCD"[i]))
            _shadow_text(d, cx - text_w(fl, L) / 2, cy - 130, L, fl, (255, 255, 255), sh=5)
            m = str(o.get("meaning", "")).upper()
            fm = font("title", int(f_rev.size * (0.6 + 0.4 * k)))
            _shadow_text(d, cx - text_w(fm, m) / 2, cy + 10, m, fm, GOLD, sh=4)
        if lt > 1.2:
            e = str(spec.get("ending", "Comment your letter")).upper()
            draw_marked_center(d, W / 2, top + rows * ch + 70, e, f_end, (235, 235, 240), accent=GOLD, spacing=2)
        return img

    from .versus import FFMPEG
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    beds = [p for p in (music, ambient) if p]
    for p in beds:
        cmd += ["-stream_loop", "-1", "-i", str(p)]
    hit = bool(spec.get("hook_hit", True)) and beds
    if hit:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=52:sample_rate=48000:duration=0.9"]
    if beds:
        vols = [1.0, float(spec.get("ambient_volume", 0.45))]
        fl = [f"[{k + 1}:a]volume={vols[k]},atrim=0:{total:.3f},afade=t=in:d=0.6,afade=t=out:st={max(0, total - 1.8):.3f}:d=1.8[b{k}]" for k in range(len(beds))]
        mix = "".join(f"[b{k}]" for k in range(len(beds)))
        if hit:
            hi = len(beds) + 1
            fl.append(f"[{hi}:a]afade=t=in:d=0.01,afade=t=out:st=0.05:d=0.85,volume=1.6,aformat=channel_layouts=stereo,apad=whole_dur={total:.3f}[hit]")
            mix += "[hit]"
        fl.append(f"{mix}amix=inputs={len(beds) + (1 if hit else 0)}:duration=longest:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=9,aresample=48000[a]")
        cmd += ["-filter_complex", ";".join(fl), "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}"]
    cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(int(round(total * fps))):
        proc.stdin.write(frame(fi).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg (pick) başarısız")
    return total
