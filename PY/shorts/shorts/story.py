"""Orbit Mindset - 'story' renderer (mode: story).

Hikaye tarzı çöp adam animasyonu (referanslar: Simply Animated, Stick Guy, MindFrame):
çekim çekim ilerleyen kısa bir hikaye. Her çekimin kendi mekanı (yapay zeka arka planı),
karakterleri yürür/koşar/merdiven çıkar/düşer/sevinir, nesnelerle (sınav kağıdı, kaya,
hedef tabelası, kupa, merdiven) etkileşir. Kavram adı karakterin başının üstünde yazar.
Kesmeler müziğin vuruşuna oturur, her çekimde yavaş kamera yaklaşması vardır.

YAML:
  mode: story
  hook: "HOW FAR WILL *YOU* GO?"      # tüm video boyunca üstte duran kanca (isteğe bağlı)
  cast:
    hero: {label: DISCIPLINE, color: '#7FD1FF'}
    ego:  {label: EGO, color: '#FF5A6E'}
  shots:
    - seconds: 3.5
      scene: "empty classroom at night with rows of desks"   # yapay zeka mekan istemi
      caption: "3 STUDENTS. *1* TEST."                        # *kelime* = vurgu rengi
      counter: {label: "DAY", from: 1, to: 30}                # üstte sayaç (isteğe bağlı)
      big: "CRASH"                                            # ortada patlayan büyük yazı
      fx: rain | stars | flash | shake
      dark: 0.6                                               # arka plan parlaklığı
      actors:
        - who: hero
          pose: stand|walk|run|climb|sit|sad|lie|kneel|fall|celebrate|push|phone|point|lift|pullup|pushup|read
          x: [0.25, 0.7]        # ekran genişliğine oranla başlangıç -> bitiş
          floor: [0.80, 0.80]   # ayak çizgisi (ekran yüksekliğine oranla) başlangıç -> bitiş
          scale: 1.0
          face: right | left
          bubble: "Watch this."
          dim: false            # gri / sönük (pes etmiş)
      props:
        - {type: paper, x: 0.5, y: 0.45, grade: "A", color: "#2ECC71", title: "PRACTICE TEST", checks: 5, size: 1.0}
        - {type: rock, x: 0.62, floor: 0.80, size: 1.0}
        - {type: sign, x: 0.75, floor: 0.80, text: "SUCCESS"}
        - {type: trophy, x: 0.6, floor: 0.80}
        - {type: stairs, x: [0.05, 0.95], floor: [0.92, 0.40], steps: 12}
        - {type: bar, x: [0.3, 0.7], y: 0.5}
  ending: {text: "WHICH ONE ARE *YOU*?", sub: "Comment below", seconds: 3}
"""
from __future__ import annotations

import math
import os
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import versus as V
from .versus import W, H, mk, shift, font, text_w, draw_marked_center, wrap, hex2rgb, clamp, ease_io, ease_out, ease_back

WHITE = (238, 242, 255)
GOLD = (255, 196, 64)


# ------------------------------------------------------------------ poses (local units, floor y = 0, facing +x)
def p_stand(tt, ctx):
    br = 0.004 * math.sin(tt * 2.4)
    return mk((0, -0.465 + br), 0, (("fk", 6, 12), ("fk", -6, -12)), (("fk", 3, 3), ("fk", -3, -3)), 0.085, 0.045)


def p_walk(tt, ctx):
    return V._gait(tt / ctx.get("period", 1.05), 0.3, ctx, 4)


def p_run(tt, ctx):
    return V._gait(tt / ctx.get("period", 0.62), 0.6, ctx, 13)


def p_climb(tt, ctx):
    J = V._gait(tt / ctx.get("period", 0.9), 0.5, ctx, 16)
    return J


def p_celebrate(tt, ctx):
    b = abs(math.sin(tt * 5.0)) * 0.03
    w = 8 * math.sin(tt * 5.0)
    return mk((0, -0.465 - b), 0, (("ik", (-0.30 - w * 0.004, -1.17 - b), -1), ("ik", (0.30 + w * 0.004, -1.17 - b), 1)),
              (("fk", 6, 6), ("fk", -6, -6)), 0.085, 0.045)


def p_kneel(tt, ctx):
    br = 1.5 * math.sin(tt * 2.0)
    return mk((0, -0.27), 18 + br, (("fk", 20, 40), ("fk", 10, 30)), (("ik", (0.22, 0.0), -1), ("fk", 95, 0)), tilt=25)


def p_fall(tt, ctx):
    k = ease_out(clamp(tt / 0.45))
    if k >= 1:
        return V.q_lie(tt)
    hip = (0.1 * k, -0.46 + 0.41 * k)
    return mk(hip, -90 * k, (("fk", -40 - 60 * k, -60 - 90 * k), ("fk", -20 - 40 * k, 0)),
              (("fk", 30 * k + 3, 30 * k + 3), ("fk", -3 + 60 * k, -3 + 60 * k)), tilt=8 * k)


def p_push(tt, ctx):
    ph = 2 * math.pi * tt / 1.3
    def leg(off):
        a = ph + off
        th = -20 + 16 * math.sin(a)
        return ("fk", th, th - 20 - 30 * max(0.0, math.cos(a)))
    J = mk((0, -0.40), 42, (("ik", (0.40, -0.62), 1), ("ik", (0.42, -0.56), 1)), (leg(0), leg(math.pi)), tilt=-15)
    low = max(J["lf"][1], J["rf"][1])
    return shift(J, 0, -low)


def p_point(tt, ctx):
    return mk((0, -0.465), -4, (("fk", 85 + 4 * math.sin(tt * 3), 90), ("fk", -8, -14)), (("fk", 4, 4), ("fk", -4, -4)), 0.085, 0.045)


def p_sad(tt, ctx):
    return V.q_sit_side(tt)


POSES = {"stand": p_stand, "walk": p_walk, "run": p_run, "climb": p_climb, "celebrate": p_celebrate,
         "kneel": p_kneel, "fall": p_fall, "push": p_push, "point": p_point, "sad": p_sad,
         "sit": lambda tt, c: V.q_sit_front(tt), "lie": lambda tt, c: V.q_lie(tt),
         "phone": lambda tt, c: V.q_phone(tt)}
ACTION_POSES = {"lift", "pullup", "pushup", "read", "laptop", "boxing", "squat", "deadlift", "jumprope", "plank", "treadmill"}


def pose(name, tt, ctx):
    if name in ACTION_POSES:
        afn, view, ext, period, _, _ = V.ACTIONS[name]
        J, props, ex = afn((tt / period) % 1.0, 0.4, {**ctx, "time": tt, "amp": 1.0})
        return J, props
    return POSES.get(name, p_stand)(tt, ctx), []


def mirror(J, props):
    J = {k: (-x, y) for k, (x, y) in J.items()}  # yakın/uzak uzuvlar aynı kalır
    out = []
    for pr in props:
        pr = list(pr)
        pr[1:] = [_mx(v) for v in pr[1:]]
        out.append(tuple(pr))
    return J, out


def _mx(v):
    if isinstance(v, tuple) and len(v) == 2 and all(isinstance(q, (int, float)) for q in v):
        return (-v[0], v[1])
    if isinstance(v, list):
        return [_mx(q) for q in v]
    return v


def lerp2(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _lerp2(v, u):
    if isinstance(v, (list, tuple)):
        return float(v[0]) + (float(v[-1]) - float(v[0])) * u
    return float(v)


# ------------------------------------------------------------------ props (drawn with PIL on the frame image)
def draw_paper(d, cx, cy, size, a, pr, t):
    w, h = 300 * size, 390 * size
    k = ease_back(clamp(a))
    w, h = w * (0.6 + 0.4 * k), h * (0.6 + 0.4 * k)
    x0, y0 = cx - w / 2, cy - h / 2
    d.rectangle([x0 + 8, y0 + 10, x0 + w + 8, y0 + h + 10], fill=(10, 10, 14))
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(246, 246, 242))
    f1 = font("black", max(10, int(17 * size)))
    if pr.get("name"):
        d.text((x0 + 22 * size, y0 + 18 * size), f"NAME: {pr['name']}".upper(), font=font("bold", max(8, int(12 * size))), fill=(40, 40, 50))
    if pr.get("title"):
        d.text((x0 + 22 * size, y0 + 44 * size), str(pr["title"]).upper(), font=f1, fill=(20, 20, 28))
        d.line([x0 + 22 * size, y0 + 70 * size, x0 + w - 22 * size, y0 + 70 * size], fill=(60, 60, 70), width=max(1, int(2 * size)))
    n = int(pr.get("checks", 5))
    done = int(n * clamp((t - 0.3) / max(0.1, float(pr.get("check_time", 1.2))))) if pr.get("checks") else 0
    for i in range(n):
        yy = y0 + (100 + i * 46) * size
        d.text((x0 + 26 * size, yy - 10 * size), f"{i + 1}.", font=font("bold", max(8, int(14 * size))), fill=(40, 40, 50))
        for j in range(6):  # el yazısı dalgası
            xx = x0 + (60 + j * 18) * size
            d.arc([xx, yy - 6 * size, xx + 18 * size, yy + 6 * size], 0 if j % 2 else 180, 180 if j % 2 else 360, fill=(70, 70, 90), width=max(1, int(2 * size)))
        if i < done:
            cx2 = x0 + w - 60 * size
            d.line([cx2, yy, cx2 + 12 * size, yy + 12 * size, cx2 + 34 * size, yy - 16 * size], fill=(226, 50, 70), width=max(2, int(5 * size)))
    if pr.get("grade"):
        col = hex2rgb(pr.get("color", "#E63946"))
        g = str(pr["grade"])
        gk = clamp((t - float(pr.get("grade_time", 0.4))) / 0.25)
        if gk > 0:
            fs = int(min(h * (0.36 if len(g) <= 2 else 0.24), (150 if len(g) <= 2 else 90) * size) * (1.5 - 0.5 * ease_out(gk)))
            fg = font("title", fs)
            tw = text_w(fg, g)
            gx, gy = x0 + w - tw - 30 * size, y0 + h - fs * 1.3 - 20 * size
            if len(g) > 2:
                gx = cx - tw / 2
            d.text((gx, gy), g, font=fg, fill=col)
            if len(g) <= 2:
                d.arc([gx - 20 * size, gy + fs * 0.85, gx + tw + 20 * size, gy + fs * 1.15], 10, 170, fill=col, width=max(2, int(6 * size)))


def draw_rock(d, cx, fy, size, t):
    r = 150 * size
    cy = fy - r * 0.95
    pts = [(cx + r * math.cos(a) * (0.86 + 0.14 * math.sin(a * 3.1 + 1)), cy + r * math.sin(a) * (0.9 + 0.1 * math.cos(a * 2.3)))
           for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)]
    d.polygon(pts, fill=(92, 92, 98))
    d.polygon([(x - 18 * size, y - 14 * size) for x, y in pts[7:12]] + [(cx, cy)], fill=(118, 118, 124))
    for k in range(3):
        a = 0.6 + k * 1.7
        d.line([cx + r * 0.2 * math.cos(a), cy + r * 0.2 * math.sin(a), cx + r * 0.7 * math.cos(a + 0.3), cy + r * 0.7 * math.sin(a + 0.3)],
               fill=(60, 60, 66), width=max(2, int(4 * size)))


def draw_sign(d, cx, fy, size, text, t):
    fs = int(54 * size)
    f = font("title", fs)
    tw = text_w(f, text, 6)
    bw, bh = tw + 60 * size, fs + 40 * size
    top = fy - 520 * size
    glow = 0.75 + 0.25 * math.sin(t * 4)
    gc = tuple(int(c * glow) for c in GOLD)
    for x in (cx - bw / 2 + 30 * size, cx + bw / 2 - 30 * size):
        d.line([x, top + bh, x, fy], fill=gc, width=max(2, int(5 * size)))
    d.rounded_rectangle([cx - bw / 2, top, cx + bw / 2, top + bh], radius=int(10 * size), outline=gc, width=max(2, int(5 * size)), fill=(30, 22, 6))
    V.draw_spaced(d, cx - tw / 2, top + 14 * size, text, f, gc, 6)


def draw_trophy(d, cx, fy, size, t):
    s = size * 1.0
    c = GOLD
    d.rectangle([cx - 70 * s, fy - 40 * s, cx + 70 * s, fy], fill=(70, 70, 80))
    d.rectangle([cx - 14 * s, fy - 110 * s, cx + 14 * s, fy - 40 * s], fill=c)
    d.pieslice([cx - 80 * s, fy - 260 * s, cx + 80 * s, fy - 100 * s], 0, 180, fill=c)
    d.rectangle([cx - 80 * s, fy - 200 * s, cx + 80 * s, fy - 180 * s], fill=c)
    d.arc([cx - 120 * s, fy - 230 * s, cx - 50 * s, fy - 150 * s], 90, 270, fill=c, width=max(2, int(8 * s)))
    d.arc([cx + 50 * s, fy - 230 * s, cx + 120 * s, fy - 150 * s], 270, 90, fill=c, width=max(2, int(8 * s)))


def draw_stairs(frame, x0, x1, f0, f1, steps):
    """Merdiven: soldan sağa (f0 -> f1 yüksekliğine) basamaklar. Basamak yüzleri açık, dikler koyu."""
    sx = (x1 - x0) / steps
    sy = (f1 - f0) / steps
    for i in range(steps):
        xa, xb = int(x0 + i * sx), int(x0 + (i + 1) * sx)
        top = int(f0 + (i + 1) * sy)
        prev = int(f0 + i * sy)
        lo, hi = sorted((top, prev))
        frame[lo:H, xa:xb] = frame[lo:H, xa:xb] * 0.25 + np.array((34, 36, 46), np.float32) * 0.75
        frame[lo:min(H, lo + 6), xa:xb] = (150, 156, 178)
        frame[lo:hi, max(0, xa - 2):xa + 2] = (90, 94, 112)


# ------------------------------------------------------------------ render
def _cover(img_path, dark, blur=1.2, vig_k=0.5):
    im = Image.open(img_path).convert("RGB")
    Wb, Hb = int(W * 1.12), int(H * 1.12)  # kamera yaklaşması için pay
    sc = max(Wb / im.width, Hb / im.height)
    im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
    l, t = (im.width - Wb) // 2, (im.height - Hb) // 2
    a = np.asarray(im.crop((l, t, l + Wb, t + Hb)).filter(ImageFilter.GaussianBlur(blur)) if blur > 0 else im.crop((l, t, l + Wb, t + Hb)), np.float32) * dark
    ys, xs = np.mgrid[0:Hb, 0:Wb].astype(np.float32)
    vig = 1 - vig_k * (((xs - Wb / 2) / (Wb * 0.75)) ** 2 + ((ys - Hb / 2) / (Hb * 0.75)) ** 2)
    return a * np.clip(vig, 0.4, 1)[..., None]


def _fallback_bg():
    g = np.linspace(0, 1, int(H * 1.12), dtype=np.float32)[:, None, None]
    top, bot = np.array([16, 18, 30], np.float32), np.array([4, 5, 10], np.float32)
    return np.repeat(top + (bot - top) * g, int(W * 1.12), axis=1)


def render(spec, out, music=None, fps=60, preset="slow", crf=16, backgrounds=None, frames=None):
    shots = spec["shots"]
    cast = spec.get("cast") or {}
    ns = len(shots)
    end = spec.get("ending") or {}
    end_len = float(end.get("seconds", 3.0)) if end else 0.0
    raw = [float(s.get("seconds", 3.5)) for s in shots]
    total0 = sum(raw) + end_len
    bt = None
    if spec.get("bpm"):
        bt = (float(spec["bpm"]), 0.0)
    elif music and os.path.exists(music):
        bt = V.detect_beats(music, total0)
    bpm, beat0 = bt or (110.0, 0.0)
    beat = 60.0 / bpm
    bounds = [0.0]
    for L in raw:  # kesmeler müziğin vuruşuna otursun
        tgt = bounds[-1] + L
        sn = beat0 + round((tgt - beat0) / beat) * beat
        bounds.append(sn if abs(sn - tgt) <= beat * 0.55 and sn > bounds[-1] + 1.2 else tgt)
    t_end0 = bounds[-1]
    total = t_end0 + end_len

    # görünüm: moody (bulanık, karanlık yapay zeka mekanı) | sharp (net mekan) | drawn (düz renkli çizim mekan)
    look = str(spec.get("look", "moody")).lower()
    bgs = []
    for i, s in enumerate(shots):
        p = (backgrounds or [None] * ns)[i] if backgrounds else None
        if look == "drawn":
            from . import scenes2d
            bgs.append(scenes2d.array(str(s.get("scene", "")), float(s.get("dark", 1.0))))
        elif p and os.path.exists(p):
            if look == "sharp":
                bgs.append(_cover(p, float(s.get("dark", 0.88)), blur=0, vig_k=0.3))
            else:
                bgs.append(_cover(p, float(s.get("dark", 0.62))))
        else:
            bgs.append(_fallback_bg())

    f_cap = font("black", 50)
    f_hook = font("black", 44)
    f_cnt_l = font("bold", 26)
    f_cnt = font("title", 92)
    f_big = font("title", 190)
    f_bub = font("bold", 30)
    f_lab = font("black", 30)
    f_end = font("title", 112)
    f_sub = font("bold", 34)
    hook = spec.get("hook")

    def shot_at(t):
        for i in range(ns):
            if t < bounds[i + 1]:
                return i
        return ns - 1

    def bubble(d, x, y, text, sc):
        lines = wrap(text, f_bub, 360)
        lw = max(text_w(f_bub, l.replace("*", "")) for l in lines)
        pad = 16
        bw, bh = lw + pad * 2, len(lines) * 36 + pad * 2 - 4
        bx0 = clamp(x - bw / 2, 24, W - 24 - bw)
        by0 = y - bh
        cxm, cym = bx0 + bw / 2, by0 + bh
        S = lambda px, py: (cxm + (px - cxm) * sc, cym + (py - cym) * sc)
        d.rounded_rectangle([*S(bx0, by0), *S(bx0 + bw, by0 + bh)], radius=max(1, int(14 * sc)), fill=(246, 246, 250))
        tx = clamp(x, bx0 + 24, bx0 + bw - 24)
        d.polygon([S(tx - 12, by0 + bh - 2), S(tx + 12, by0 + bh - 2), S(tx - 4, by0 + bh + 18)], fill=(246, 246, 250))
        if sc > 0.85:
            yy = by0 + pad - 4
            for l in lines:
                draw_marked_center(d, cxm, yy, l, f_bub, (14, 14, 22))
                yy += 36

    def render_frame(fi):
        t = fi / fps
        ending = t >= t_end0
        si = shot_at(min(t, t_end0 - 1e-3))
        sh = shots[si]
        lt = t - bounds[si]
        dur = bounds[si + 1] - bounds[si]
        u = clamp(lt / dur)
        # kamera: her çekimde yavaş yaklaşma (+ isteğe bağlı sarsıntı)
        z = 1.0 + 0.06 * ease_io(u) + (0.03 * ease_io(clamp((t - t_end0) / 1.0)) if ending else 0)
        bg = bgs[si]
        Hb, Wb = bg.shape[:2]
        sx = sy = 0.0
        if sh.get("fx") == "shake" and lt < 0.5:
            sx, sy = 14 * math.sin(lt * 70) * (1 - lt / 0.5), 10 * math.cos(lt * 55) * (1 - lt / 0.5)
        cw2, ch2 = Wb / (1.12 * z), Hb / (1.12 * z)
        x0, y0 = (Wb - cw2) / 2 + sx, (Hb - ch2) / 2 + sy
        M = np.float32([[W / cw2, 0, -x0 * W / cw2], [0, H / ch2, -y0 * H / ch2]])
        frame = cv2.warpAffine(bg, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

        if sh.get("fx") == "stars":
            rng = np.random.default_rng(si)
            xs, ys = rng.integers(0, W, 260), rng.integers(0, int(H * 0.7), 260)
            br = rng.uniform(80, 255, 260) * (0.6 + 0.4 * np.sin(t * 2 + xs))
            frame[ys, xs] = np.maximum(frame[ys, xs], br[:, None])

        # sahne nesneleri (figürlerin arkasında kalanlar)
        props = sh.get("props") or []
        for pr in props:
            if pr.get("type") == "stairs":
                draw_stairs(frame, _lerp2(pr["x"], 0) * W, _lerp2(pr["x"], 1) * W, _lerp2(pr["floor"], 0) * H,
                            _lerp2(pr["floor"], 1) * H, int(pr.get("steps", 12)))
            if pr.get("type") == "bar":
                yb = int(float(pr["y"]) * H)
                frame[yb - 5:yb + 5, int(_lerp2(pr["x"], 0) * W):int(_lerp2(pr["x"], 1) * W)] = V.PROP

        heads = []
        for ai, ac in enumerate(sh.get("actors") or []):
            who = cast.get(ac.get("who"), {})
            scale = float(ac.get("scale", 1.0))
            s = 470 * scale
            a_u = ease_io(clamp((lt - float(ac.get("start", 0))) / max(0.1, float(ac.get("move_time", dur)))))
            ox = _lerp2(ac.get("x", 0.5), a_u) * W
            fy = _lerp2(ac.get("floor", 0.80), a_u) * H
            name = str(ac.get("pose", "stand"))
            if ac.get("pose_after") and lt >= float(ac.get("switch", dur * 0.6)):
                name, tt = str(ac["pose_after"]), lt - float(ac.get("switch", dur * 0.6))
            else:
                tt = lt + ai * 0.37
            J, pp = pose(name, tt, {"time": tt})
            if ac.get("face", "right") == "left":
                J, pp = mirror(J, pp)
            dim = bool(ac.get("dim"))
            col = hex2rgb(who.get("color", "#EEF2FF")) if who.get("tint") else WHITE
            if dim:
                col = (120, 122, 134)
            # gölge
            sh_w, sh_h = int(0.34 * s), int(0.05 * s)
            yy0, yy1 = int(fy - sh_h / 2), int(fy + sh_h / 2)
            xx0, xx1 = int(ox - sh_w / 2), int(ox + sh_w / 2)
            if 0 <= yy0 < H and xx1 > 0 and xx0 < W:
                ys_, xs_ = np.mgrid[yy0:min(H, yy1), max(0, xx0):min(W, xx1)].astype(np.float32)
                m = np.clip(1 - (((xs_ - ox) / (sh_w / 2)) ** 2 + ((ys_ - fy) / (sh_h / 2)) ** 2), 0, 1)[..., None]
                frame[yy0:min(H, yy1), max(0, xx0):min(W, xx1)] *= (1 - 0.55 * m)
            fig = V.Figure(ox, fy, s, (-0.75, 0.75, -1.35))
            gk = 1.0 / max(1.0, scale) ** 1.3  # yakın çekimde parlama ekranı kaplamasın
            fig.draw(frame, J, pp, col, glow=(0.25 if dim else 1.0) * gk, bright=(0.65 if dim else 1.0))
            heads.append((ac, who, fig.to_screen(J["head"]), dim, s))
            if name == "phone":  # elde parlayan telefon
                hx_, hy_ = fig.to_screen(lerp2(J["lh"], J["rh"]))
                pw, ph_ = 0.05 * s, 0.09 * s
                x0_, y0_ = int(hx_ - pw / 2), int(hy_ - ph_ * 0.8)
                xa, xb, ya, yb = max(0, x0_), min(W, int(x0_ + pw)), max(0, y0_), min(H, int(y0_ + ph_))
                if xb > xa and yb > ya:
                    frame[ya:yb, xa:xb] = (30, 30, 36)
                    m = max(2, int(pw * 0.12))
                    frame[ya + m:yb - m, xa + m:xb - m] = (150, 200, 255)
                    gx0, gx1 = max(0, xa - int(pw)), min(W, xb + int(pw))
                    gy0, gy1 = max(0, ya - int(ph_)), min(H, yb + int(ph_ * 0.5))
                    frame[gy0:gy1, gx0:gx1] += np.array((20, 34, 60), np.float32)

        if sh.get("fx") == "flash" and lt < 0.25:
            frame += 255 * (1 - lt / 0.25) * 0.8
        if si > 0 and lt < 0.12:  # kesmede kısa beyaz parlama
            frame += 120 * (1 - lt / 0.12)
        if ending:
            frame *= (1 - 0.55 * ease_io(clamp((t - t_end0) / 0.6)))
        img = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img)

        if sh.get("fx") == "rain":
            rng = np.random.default_rng(7)
            for x, y, sp in zip(rng.uniform(-200, W, 120), rng.uniform(0, H, 120), rng.uniform(0.7, 1.3, 120)):
                yy = (y + t * 1500 * sp) % (H + 100) - 100
                d.line([(x + yy / H * 160, yy), (x + yy / H * 160 + 9, yy + 46 * sp)], fill=(90, 100, 130), width=2)

        for pr in props:
            ty = pr.get("type")
            pa = clamp((lt - float(pr.get("at", 0))) / 0.3)
            if pa <= 0:
                continue
            if ty == "paper":
                draw_paper(d, float(pr.get("x", 0.5)) * W, float(pr.get("y", 0.45)) * H, float(pr.get("size", 1.0)), pa, pr, lt - float(pr.get("at", 0)))
            elif ty == "rock":
                draw_rock(d, float(pr.get("x", 0.6)) * W + (lt * float(pr.get("roll", 0)) * W), float(pr.get("floor", 0.8)) * H, float(pr.get("size", 1.0)), lt)
            elif ty == "sign":
                draw_sign(d, float(pr.get("x", 0.75)) * W, float(pr.get("floor", 0.8)) * H, float(pr.get("size", 1.0)), str(pr.get("text", "SUCCESS")), t)
            elif ty == "trophy":
                draw_trophy(d, float(pr.get("x", 0.6)) * W, float(pr.get("floor", 0.8)) * H, float(pr.get("size", 1.0)), t)

        if not ending:
            for ac, who, (hx, hy), dim, s in heads:  # kavram etiketi başın üstünde
                lab = str(ac.get("label") or who.get("label") or "").upper()
                if lab:
                    lc = hex2rgb(who.get("color", "#EEF2FF"))
                    lc = tuple(int(c * (0.5 if dim else 1)) for c in lc)
                    tw = text_w(f_lab, lab, 3)
                    V.draw_spaced(d, hx - tw / 2, hy - s * 0.15 - 38, lab, f_lab, lc, 3)
                if ac.get("bubble") and lt > float(ac.get("bubble_at", 0.25)):
                    k = ease_back(clamp((lt - float(ac.get("bubble_at", 0.25))) / 0.25))
                    bubble(d, hx, hy - s * 0.15 - 52, str(ac["bubble"]), k)

            ytop = 150
            if hook:
                draw_marked_center(d, W / 2, ytop, str(hook).upper(), f_hook, (236, 236, 240), accent=GOLD, spacing=2)
                ytop += 70
            if sh.get("caption"):
                ca = ease_out(clamp(lt / 0.25))
                lines = wrap(str(sh["caption"]).upper(), f_cap, W - 140)
                for i, l in enumerate(lines):
                    draw_marked_center(d, W / 2, ytop + i * 62 + 20 * (1 - ca), l, f_cap, tuple(int(255 * ca) for _ in range(3)),
                                       accent=tuple(int(c * ca) for c in V.ACCENT), spacing=2)
                ytop += 62 * len(lines) + 10
            if sh.get("counter"):
                c = sh["counter"]
                v = int(round(float(c.get("from", 0)) + (float(c.get("to", 0)) - float(c.get("from", 0))) * ease_io(clamp(u * 1.15))))
                lab = str(c.get("label", "")).upper()
                V.draw_spaced(d, W / 2 - text_w(f_cnt_l, lab, 4) / 2, ytop + 10, lab, f_cnt_l, (200, 206, 230), 4)
                txt = f"{v:,}" + str(c.get("suffix", ""))
                d.text((W / 2 - text_w(f_cnt, txt) / 2, ytop + 44), txt, font=f_cnt, fill=GOLD)
            if sh.get("big") and lt > float(sh.get("big_at", 0.2)):
                k = clamp((lt - float(sh.get("big_at", 0.2))) / 0.18)
                fb = font("title", int(f_big.size * (1.6 - 0.6 * ease_out(k))))
                txt = str(sh["big"]).upper()
                col = hex2rgb(sh.get("big_color", "#FF3B5C"))
                d.text((W / 2 - text_w(fb, txt) / 2 + 4, H * 0.42 + 4), txt, font=fb, fill=(0, 0, 0))
                d.text((W / 2 - text_w(fb, txt) / 2, H * 0.42), txt, font=fb, fill=col)
        else:
            k = ease_back(clamp((t - t_end0 - 0.2) / 0.4))
            lines = wrap(str(end.get("text", "WHICH ONE ARE *YOU*?")).upper(), f_end, W - 120)
            yy = H * 0.36
            for l in lines:
                fe = font("title", int(f_end.size * (0.6 + 0.4 * k)))
                draw_marked_center(d, W / 2, yy, l, fe, (255, 255, 255), accent=V.ACCENT, spacing=4)
                yy += fe.size * 1.05
            if end.get("sub") and t - t_end0 > 0.8:
                sub = "".join(ch_ for ch_ in str(end["sub"]) if ord(ch_) < 0x2000).strip()  # emoji fontta yok
                draw_marked_center(d, W / 2, yy + 30, sub, f_sub, (210, 214, 230))
        return img

    if frames:
        for x in frames:
            fi = min(int(round(float(x) * fps)), int(total * fps) - 1)
            render_frame(fi).save(f"{os.path.splitext(out)[0]}_{fi / fps:05.1f}s.png")
        return
    cmd = [V.FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music, "-t", f"{total:.3f}",
                "-af", f"loudnorm=I={float(spec.get('loudness', -9)):g}:TP=-1:LRA=9,aresample=48000,afade=t=in:d=0.1,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5",
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k"]
    cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(int(round(total * fps))):
        proc.stdin.write(render_frame(fi).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg (story) başarısız")
    return total
