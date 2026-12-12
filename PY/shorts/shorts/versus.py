"""Orbit Mindset - 'versus' renderer (mode: versus).

Draws an animated comparison: 2-3 lanes (e.g. MOTIVATION / DISCIPLINE / OBSESSION),
each with a glowing stick figure doing the same action, a live counter, and short
speech bubbles. Stages jump in time (DAY 1 -> DAY 30 -> ...). Lanes can quit.
Ends with a question card ("WHICH ONE ARE YOU?"). No voice; music is added by the pipeline.

Usage:  python render_versus.py script.yaml out.mp4 [--music file.mp3] [--fps 30]
Needs:  Pillow, PyYAML, numpy, ffmpeg on PATH.
"""
import math, os, subprocess, sys, argparse
import yaml
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FFMPEG = "ffmpeg"  # build() bunu yapılandırılmış ffmpeg yoluyla değiştirir
FONT_CANDIDATES = {
    "black": ["C:/Windows/Fonts/ariblk.ttf", "/usr/share/fonts/opentype/inter/Inter-Black.otf"],
    "bold": ["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/opentype/inter/Inter-Bold.otf"],
}


def font(kind, size):
    for p in FONT_CANDIDATES[kind]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- figures
# A figure is a dict of joints in a local box (0..1 x 0..1, y down), drawn scaled.
def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def pose(action, t, quit=False):
    """Return (joints, props). t in [0,1) is the cycle phase."""
    s = 0.5 - 0.5 * math.cos(2 * math.pi * t)  # 0..1..0
    if quit:
        # sitting on the floor, head down, hugging knees (props of the action stay visible)
        props = pose(action, 0.0)[1]
        props.pop("barbell", None)
        return ({"head": (0.38, 0.60), "neck": (0.40, 0.68), "hip": (0.46, 0.90),
                 "le": (0.50, 0.76), "re": (0.52, 0.77), "lh": (0.60, 0.76), "rh": (0.62, 0.77),
                 "lk": (0.60, 0.72), "rk": (0.62, 0.73), "lf": (0.68, 0.90), "rf": (0.70, 0.90)}, props)
    if action == "pullup":
        dy = 0.22 * (1 - s)  # top position when s=1
        y = 0.18 + dy
        return ({"head": (0.5, y + 0.08), "neck": (0.5, y + 0.16), "hip": (0.5, y + 0.44),
                 "lh": (0.40, 0.12), "rh": (0.60, 0.12),
                 "le": (0.36 + 0.02 * s, y + 0.06 - 0.02 * s), "re": (0.64 - 0.02 * s, y + 0.06 - 0.02 * s),
                 "lk": (0.48, y + 0.60), "rk": (0.52, y + 0.60), "lf": (0.47, y + 0.74), "rf": (0.53, y + 0.74)},
                {"bar": ((0.25, 0.12), (0.75, 0.12))})
    if action == "pushup":
        up = 0.10 * s
        return ({"head": (0.24, 0.70 - up), "neck": (0.30, 0.73 - up), "hip": (0.58, 0.78 - up * 0.55),
                 "lh": (0.30, 0.90), "rh": (0.32, 0.90),
                 "le": (0.36 - 0.05 * s, 0.82 - up * 0.4), "re": (0.38 - 0.05 * s, 0.82 - up * 0.4),
                 "lk": (0.72, 0.84 - up * 0.25), "rk": (0.73, 0.84 - up * 0.25), "lf": (0.86, 0.90), "rf": (0.87, 0.90)},
                {"floor": ((0.15, 0.91), (0.92, 0.91))})
    if action == "run":
        a = math.sin(2 * math.pi * t)
        return ({"head": (0.53, 0.22), "neck": (0.52, 0.30), "hip": (0.49, 0.56),
                 "le": (0.50 + 0.10 * a, 0.42), "lh": (0.58 + 0.10 * a, 0.36 + 0.04 * a),
                 "re": (0.50 - 0.10 * a, 0.42), "rh": (0.58 - 0.10 * a, 0.36 - 0.04 * a),
                 "lk": (0.55 + 0.10 * a, 0.70), "rk": (0.55 - 0.10 * a, 0.70),
                 "lf": (0.47 + 0.18 * a, 0.86 - 0.05 * max(0, a)), "rf": (0.47 - 0.18 * a, 0.86 - 0.05 * max(0, -a))},
                {"floor": ((0.15, 0.88), (0.85, 0.88))})
    if action == "lift":
        # overhead press with a barbell
        hy = 0.40 - 0.24 * s
        return ({"head": (0.5, 0.26), "neck": (0.5, 0.34), "hip": (0.5, 0.60),
                 "lh": (0.38, hy), "rh": (0.62, hy), "le": (0.34, (hy + 0.38) / 2 + 0.02), "re": (0.66, (hy + 0.38) / 2 + 0.02),
                 "lk": (0.46, 0.74), "rk": (0.54, 0.74), "lf": (0.44, 0.88), "rf": (0.56, 0.88)},
                {"barbell": ((0.24, hy), (0.76, hy)), "floor": ((0.15, 0.89), (0.85, 0.89))})
    # read / study: seated at a desk, page turns
    flip = max(0.0, math.sin(2 * math.pi * t)) ** 6
    return ({"head": (0.42, 0.40), "neck": (0.44, 0.48), "hip": (0.44, 0.72),
             "lh": (0.62, 0.60), "rh": (0.64 - 0.04 * flip, 0.58 - 0.04 * flip),
             "le": (0.54, 0.66), "re": (0.56, 0.64),
             "lk": (0.58, 0.74), "rk": (0.59, 0.75), "lf": (0.58, 0.90), "rf": (0.60, 0.90)},
            {"desk": ((0.50, 0.66), (0.86, 0.66)), "book": (0.68, 0.62, flip), "chair": (0.44, 0.74)})


def draw_figure(d, box, joints, props, color, width):
    x0, y0, bw, bh = box
    P = lambda p: (x0 + p[0] * bw, y0 + p[1] * bh)
    for k, v in props.items():
        if k in ("bar", "floor", "desk"):
            d.line([P(v[0]), P(v[1])], fill=(200, 205, 230), width=max(3, width // 2))
        elif k == "barbell":
            d.line([P(v[0]), P(v[1])], fill=(220, 220, 235), width=width // 2 + 2)
            for e in v:
                cx, cy = P(e)
                d.rectangle([cx - 8, cy - 26, cx + 8, cy + 26], fill=(220, 220, 235))
        elif k == "book":
            cx, cy = P(v[:2])
            d.polygon([(cx - 50, cy), (cx, cy - 10), (cx + 50, cy), (cx, cy + 6)], fill=(235, 235, 245))
            if v[2] > 0.05:
                d.line([(cx, cy - 8), (cx + 30 - 60 * v[2], cy - 30 * v[2] - 8)], fill=(255, 255, 255), width=4)
        elif k == "chair":
            cx, cy = P(v)
            d.line([(cx - 40, cy), (cx + 40, cy)], fill=(160, 165, 190), width=6)
            d.line([(cx - 30, cy), (cx - 30, y0 + 0.90 * bh)], fill=(160, 165, 190), width=6)
            d.line([(cx + 30, cy), (cx + 30, y0 + 0.90 * bh)], fill=(160, 165, 190), width=6)
    j = {k: P(v) for k, v in joints.items()}
    segs = [("neck", "hip"), ("neck", "le"), ("le", "lh"), ("neck", "re"), ("re", "rh"),
            ("hip", "lk"), ("lk", "lf"), ("hip", "rk"), ("rk", "rf")]
    for a, b in segs:
        d.line([j[a], j[b]], fill=color, width=width, joint="curve")
    for p in j.values():
        r = width / 2
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)
    hx, hy = j["head"]
    r = bh * 0.07
    d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=color)


def bubble(d, x, y, text, f):
    tw = d.textlength(text, font=f)
    pad = 18
    d.rounded_rectangle([x, y, x + tw + 2 * pad, y + f.size + 2 * pad - 6], radius=14, fill=(245, 245, 250))
    d.polygon([(x + 24, y + f.size + 2 * pad - 6), (x + 44, y + f.size + 2 * pad - 6), (x + 18, y + f.size + 2 * pad + 16)],
              fill=(245, 245, 250))
    d.text((x + pad, y + pad - 4), text, font=f, fill=(15, 15, 25))


# ---------------------------------------------------------------- render
def render(spec, out, music=None, fps=30):
    lanes = spec["lanes"]
    stages = spec["stages"]
    action = spec.get("action", "pullup")
    n = len(lanes)
    header_h = 420
    lane_h = (H - header_h - 140) // n
    f_title = font("black", 108)
    f_cap = font("bold", 50)
    f_lab = font("black", 40)
    f_num = font("black", 46)
    f_bub = font("bold", 34)
    f_end = font("black", 92)
    bg_top, bg_bot = np.array([12, 14, 34]), np.array([4, 5, 14])
    grad = (bg_top[None, :] + (bg_bot - bg_top)[None, :] * np.linspace(0, 1, H)[:, None]).astype(np.uint8)
    bg = Image.fromarray(np.repeat(grad[:, None, :], W, axis=1))
    rng = np.random.default_rng(7)
    bgd = ImageDraw.Draw(bg)
    for _ in range(140):
        x, y = rng.integers(0, W), rng.integers(0, H)
        b = int(rng.uniform(70, 200))
        bgd.point((int(x), int(y)), fill=(b, b, b + 20 if b < 235 else 255))

    timeline = []  # (stage_index, local_t, stage_len)
    for i, st in enumerate(stages):
        L = float(st.get("seconds", 6))
        for k in range(int(L * fps)):
            timeline.append((i, k / fps, L))
    end = spec.get("ending", {"text": "WHICH ONE ARE YOU?", "seconds": 4})
    end_frames = int(float(end.get("seconds", 4)) * fps)
    total = len(timeline) + end_frames

    proc = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                             *(["-stream_loop", "-1", "-i", music, "-shortest", "-af", f"afade=t=out:st={total / fps - 1.5}:d=1.5"] if music else []),
                             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                             *(["-c:a", "aac", "-b:a", "160k"] if music else []), out], stdin=subprocess.PIPE)

    def lane_value(li, si, lt, L):
        vals = lanes[li]["counts"]
        prev = vals[si - 1] if si > 0 else 0
        cur = vals[si]
        return int(round(prev + (cur - prev) * ease(min(1.0, lt / max(0.1, L * 0.8)))))

    for fi in range(total):
        img = bg.copy()
        glow = Image.new("RGB", (W, H), (0, 0, 0))
        gd = ImageDraw.Draw(glow)
        d = ImageDraw.Draw(img)
        ending = fi >= len(timeline)
        si, lt, L = timeline[min(fi, len(timeline) - 1)]
        st = stages[si]
        if ending:
            lt, L = L, L
        # header
        title = st["title"]
        tw = d.textlength(title, font=f_title)
        a = 1.0 if ending else ease(lt / 0.35)
        d.text(((W - tw) / 2, 120 - 30 * (1 - a)), title, font=f_title, fill=(255, 255, 255))
        cap = st.get("caption", "")
        if cap:
            cw = d.textlength(cap, font=f_cap)
            ccol = hex2rgb(st.get("caption_color", "#C9D6FF"))
            d.text(((W - cw) / 2, 270), cap, font=f_cap, fill=ccol)
        for li, lane in enumerate(lanes):
            y = header_h + li * lane_h
            col = hex2rgb(lane["color"])
            states = lane.get("states", ["on"] * len(stages))
            quit_ = states[si] in ("off", False, "quit")
            dim = 0.35 if ending and not lane.get("winner") else 1.0
            c = tuple(int(v * (0.45 if quit_ else 1.0) * dim) for v in col)
            # label + counter
            lab = lane["name"].upper()
            val = lane_value(li, si, lt, L) if not ending else lane["counts"][-1]
            txt = f"{lab}  {val:,}"
            lw = d.textlength(txt, font=f_lab) + 44
            d.rounded_rectangle([60, y + 18, 60 + lw, y + 84], radius=33, outline=c, width=4)
            d.text((82, y + 28), txt, font=f_lab, fill=c)
            # figure
            speed = lane.get("speed", 1.0) * (0 if quit_ else 1)
            phase = (fi / fps * speed * spec.get("tempo", 0.9)) % 1.0
            jts, props = pose(action, phase, quit_)
            box = (W * 0.22, y + 70, W * 0.56, lane_h - 90)
            draw_figure(gd, box, jts, props, c, 30)
            draw_figure(d, box, jts, props, tuple(min(255, int(v * 0.6 + 100 * dim)) for v in c), 14)
            # bubble
            bub = (lane.get("bubbles") or {}).get(si) or (lane.get("bubbles") or {}).get(str(si))
            if bub and not ending and 0.6 < lt < L - 0.3:
                bubble(d, W * 0.62, y + 110, bub, f_bub)
            # separator
            d.line([(60, y + lane_h - 4), (W - 60, y + lane_h - 4)], fill=(40, 44, 80), width=2)
        if ending:
            et = (fi - len(timeline)) / fps
            a = ease(et / 0.5)
            ov = Image.new("RGB", (W, H), (0, 0, 0))
            img = Image.blend(img, ov, 0.55 * a)
            d = ImageDraw.Draw(img)
            text = end.get("text", "WHICH ONE ARE YOU?")
            lines = text.split("\n")
            yy = H / 2 - 120
            for ln in lines:
                ew = d.textlength(ln, font=f_end)
                d.text(((W - ew) / 2, yy), ln, font=f_end, fill=(255, 255, 255))
                yy += 110
            for li, lane in enumerate(lanes):
                cx = W / 2 + (li - (n - 1) / 2) * 110
                d.ellipse([cx - 26, yy + 40, cx + 26, yy + 92], fill=hex2rgb(lane["color"]))
            sub = end.get("sub", "Comment below")
            sw = d.textlength(sub, font=f_cap)
            d.text(((W - sw) / 2, yy + 140), sub, font=f_cap, fill=(201, 214, 255))
        else:
            glow = glow.filter(ImageFilter.GaussianBlur(18))
            img = Image.fromarray(np.minimum(255, np.asarray(img, np.uint16) + np.asarray(glow, np.uint16)).astype(np.uint8))
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--music")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    spec = yaml.safe_load(open(a.script, encoding="utf-8"))
    render(spec, a.out, a.music, a.fps)
