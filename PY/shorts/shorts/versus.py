"""Orbit Mindset - 'versus' renderer v2 (mode: versus).

Silent stick-figure comparison video: 2-3 characters (MOTIVATION / DISCIPLINE / ...)
do the same action, each with a live counter. Stages jump in time (DAY 1 -> DAY 365),
characters can struggle and quit, speech bubbles pop in, and it ends on
"WHICH ONE ARE YOU?".

v2: skeletal animation (2-bone IK, eased reps, secondary motion), 12 actions,
anti-aliased glowing figures, gym scene with lamps / rain / stars, rolling counters
that tick on each rep, title slams, camera push-in + shake, beat-synced reps
(tempo detected from the music), "365 DAYS LATER" card, animated ending.

Usage:  python render_versus.py script.yaml out.mp4 [--music file.mp3] [--fps 30]
        python render_versus.py script.yaml sheet.png --sheet        (pose debug sheet)
        python render_versus.py script.yaml out.mp4 --frames 1,5.5   (dump PNG stills)
Needs:  Pillow, PyYAML, numpy, ffmpeg (on PATH, or set FFMPEG env / module var).
Fonts:  tools/fonts/ (Anton, Montserrat - SIL OFL), falls back to Windows fonts.

YAML (all v1 scripts still work). Optional new keys:
  action: pullup|pushup|run|treadmill|lift|deadlift|squat|boxing|jumprope|plank|read|laptop
  layout: stage|lanes          (default: stage for upright actions, lanes for floor/desk)
  bpm: 120                     (otherwise detected from the music, else 110)
  stages[].fx: none|rain|stars (default: rain on the 2nd-last stage when >=4 stages, stars on last)
  stages[].card: "365 DAYS LATER"   (black card before the stage; auto for the last stage)
  lanes[].quit_pose: sit|phone|sleep
  bubbles / captions: wrap a word in *stars* to color it red.
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
SS = 2  # supersampling for figures
HERE = os.path.dirname(os.path.abspath(__file__))
FFMPEG = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"

FONTS = {
    "title": ["fonts/Anton-Regular.ttf", "C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/ariblk.ttf"],
    "black": ["fonts/Montserrat-Black.ttf", "C:/Windows/Fonts/ariblk.ttf"],
    "bold": ["fonts/Montserrat-ExtraBold.ttf", "C:/Windows/Fonts/arialbd.ttf"],
}
_FC = {}


def font(kind, size):
    key = (kind, int(size))
    if key not in _FC:
        f = None
        for p in FONTS[kind]:
            q = p if (os.path.isabs(p) or ":" in p) else os.path.join(HERE, p)
            if os.path.exists(q):
                f = ImageFont.truetype(q, int(size))
                break
        _FC[key] = f or ImageFont.load_default()
    return _FC[key]


def hex2rgb(h):
    h = str(h).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


ACCENT = (255, 59, 92)
PROP = (178, 184, 206)
PROP_DARK = (110, 116, 140)


# ------------------------------------------------------------------ easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_io(x):
    x = clamp(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in(x):
    x = clamp(x)
    return x * x


def ease_back(x, k=1.9):
    x = clamp(x) - 1
    return 1 + (k + 1) * x ** 3 + k * x ** 2


def rep(t, up=0.36, top=0.12, down=0.40):
    """Rep profile: 0 = start position, 1 = end of the concentric part."""
    if t < up:
        return ease_io(t / up)
    t -= up
    if t < top:
        return 1.0
    t -= top
    if t < down:
        return 1.0 - ease_io(t / down)
    return 0.0


def hsh(*a):
    """Deterministic pseudo-random in [0,1)."""
    x = math.sin(sum((i + 1) * 12.9898 * v for i, v in enumerate(a)) + 78.233) * 43758.5453
    return x - math.floor(x)


# ------------------------------------------------------------------ skeleton
L_TORSO, L_NECK, R_HEAD = 0.30, 0.045, 0.068
L_UA, L_FA, L_TH, L_SH = 0.155, 0.15, 0.225, 0.225
W_LIMB, W_TORSO = 0.046, 0.056


def V(a):
    r = math.radians(a)
    return (math.sin(r), math.cos(r))  # 0 = down, +90 = +x, 180 = up


def add(p, v, s=1.0):
    return (p[0] + v[0] * s, p[1] + v[1] * s)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def fk(root, a1, a2, l1, l2):
    m = add(root, V(a1), l1)
    return m, add(m, V(a2), l2)


def ik(root, target, l1, l2, bend):
    dx, dy = target[0] - root[0], target[1] - root[1]
    d0 = math.hypot(dx, dy) or 1e-6
    d = clamp(d0, abs(l1 - l2) + 1e-4, l1 + l2 - 1e-4)
    ux, uy = dx / d0, dy / d0
    base = math.atan2(uy, ux)
    ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    A = math.acos(clamp(ca, -1, 1))
    ang = base + bend * A
    m = (root[0] + l1 * math.cos(ang), root[1] + l1 * math.sin(ang))
    return m, (root[0] + ux * d, root[1] + uy * d)


def limb(root, spec, l1, l2):
    if spec[0] == "fk":
        return fk(root, spec[1], spec[2], l1, l2)
    return ik(root, spec[1], l1, l2, spec[2])


def mk(hip, torso, arms, legs, sw=0.0, hw=0.0, tilt=0.0, drop=0.0):
    """Build joints. torso: degrees from vertical-up, + leans toward +x. l* = far side."""
    t = math.radians(torso)
    up, pr = (math.sin(t), -math.cos(t)), (math.cos(t), math.sin(t))
    neck = add(hip, up, L_TORSO)
    h = math.radians(torso + tilt)
    head = add(neck, (math.sin(h), -math.cos(h)), L_NECK + R_HEAD - drop)
    J = dict(hip=hip, neck=neck, head=head, ls=add(neck, pr, -sw), rs=add(neck, pr, sw),
             lp=add(hip, pr, -hw), rp=add(hip, pr, hw))
    for s, spec in zip("lr", arms):
        J[s + "e"], J[s + "h"] = limb(J[s + "s"], spec, L_UA, L_FA)
    for s, spec in zip("lr", legs):
        J[s + "k"], J[s + "f"] = limb(J[s + "p"], spec, L_TH, L_SH)
    return J


def shift(J, dx, dy):
    return {k: (v[0] + dx, v[1] + dy) for k, v in J.items()}


# ------------------------------------------------------------------ actions
# Each action: f(t, eff, ctx) -> (joints, props, extra). Local units: floor y=0, up = -y,
# figure ~0.93 tall. Props: ("line", p1, p2, w, color[, layer]) ("circle", c, r, color[, layer])
# ("ring", c, r, w, color[, layer]) ("poly", pts, color[, layer]) ("bez", p0, c, p1, w, color[, layer]).
# layer: "back" (default) or "front".

def a_pullup(t, eff, ctx):
    amp = ctx.get("amp", 1.0)
    p = rep(t, 0.36, 0.12, 0.40) * amp
    bar = -1.18
    trem = eff * 0.005 * math.sin(ctx["time"] * 55) * (1.0 if p > 0.8 else 0.3)
    ny = bar + 0.295 - 0.19 * p + trem
    hip = (0.0, ny + L_TORSO)
    sw = 7 * math.sin(2 * math.pi * (t - 0.2)) * (0.4 + 0.6 * eff)  # legs lag behind body
    J = mk(hip, 0, (("ik", (-0.21, bar), -1), ("ik", (0.21, bar), 1)),
           (("fk", 3 + sw * 0.3, 9 + sw * 0.5), ("fk", -3 + sw * 0.3, -8 + sw * 0.5)), 0.085, 0.045)
    props = [] if ctx.get("shared") else [("line", (-0.5, bar), (0.5, bar), 0.02, PROP)]
    return J, props, {}


def a_pushup(t, eff, ctx):
    amp = ctx.get("amp", 1.0)
    p = 1 - rep((t + 0.5) % 1.0, 0.42, 0.06, 0.38) * amp  # 1 = top
    h = 0.15 + 0.14 * p
    foot = (-0.44, 0.0)
    th = math.asin(h / 0.745)
    sag = (0.018 * eff + 0.004) * (1 - p) + eff * 0.003 * math.sin(ctx["time"] * 50)
    hip = (foot[0] + 0.45 * math.cos(th), -0.45 * math.sin(th) + sag)
    torso = 90 - math.degrees(th)
    J = mk(hip, torso, (("ik", (0.25, 0.0), 1), ("ik", (0.27, 0.0), 1)),
           (("ik", (-0.44, 0.0), -1), ("ik", (-0.42, 0.0), -1)), tilt=-25)
    return J, [], {}


def _gait(t, eff, ctx, lean=10):
    ph = 2 * math.pi * t

    def leg(off):
        a = ph + off
        th = 34 * math.sin(a)
        bend = 14 + 92 * max(0.0, math.cos(a)) ** 1.3
        return ("fk", th, th - bend)

    def arm(off):
        a = ph + off
        ua = 36 * math.sin(a)
        return ("fk", ua, ua + 82)

    J = mk((0, -0.46), lean, (arm(0), arm(math.pi)), (leg(math.pi), leg(0)), tilt=-lean * 0.6)
    low = max(J["lf"][1], J["rf"][1])
    J = shift(J, 0, -low - 0.016 * max(0.0, math.sin(2 * ph)))
    return J


def a_run(t, eff, ctx):
    J = _gait(t, eff, ctx, 12)
    props = []
    sp = ctx.get("speed", 1.0)
    for k in range(6):
        x = ((k * 0.3 - ctx["time"] * 1.4 * sp) % 1.8) - 0.9
        props.append(("line", (x, 0.012), (x + 0.12, 0.012), 0.012, PROP_DARK))
    return J, props, {"speedlines": True}


TREAD = [("poly", [(-0.46, -0.07), (0.40, -0.07), (0.44, 0.0), (-0.50, 0.0)], PROP_DARK),
         ("line", (0.42, -0.06), (0.50, -0.92), 0.03, PROP),
         ("line", (0.46, -0.62), (0.08, -0.62), 0.022, PROP),
         ("poly", [(0.40, -0.98), (0.58, -0.92), (0.56, -0.86), (0.40, -0.90)], PROP)]


def a_treadmill(t, eff, ctx):
    J = shift(_gait(t, eff, ctx, 8), -0.02, -0.07)
    props = list(TREAD)
    for k in range(5):
        x = 0.38 - ((k * 0.2 + ctx["time"] * 1.1 * ctx.get("speed", 1.0)) % 1.0) * 0.86
        props.append(("line", (x, -0.072), (x + 0.05, -0.072), 0.008, PROP))
    return J, props, {}


def _barbell(y, lx, rx, sag, front=True):
    lay = "front" if front else "back"
    out = [("bez", (lx - 0.2, y + sag), ((lx + rx) / 2, y - sag * 0.6), (rx + 0.2, y + sag), 0.016, PROP, lay)]
    for x in (lx - 0.17, rx + 0.17):
        o = 0.04 if x > (lx + rx) / 2 else -0.04
        out.append(("line", (x, y + sag - 0.11), (x, y + sag + 0.11), 0.045, PROP_DARK, lay))
        out.append(("line", (x + o, y + sag - 0.08), (x + o, y + sag + 0.08), 0.03, PROP_DARK, lay))
    return out


def a_lift(t, eff, ctx):
    amp = ctx.get("amp", 1.0)
    p = rep(t, 0.34, 0.14, 0.36) * amp
    dip = math.exp(-((t - 0.02) / 0.035) ** 2) if t < 0.1 else 0.0
    hip = (0.0, -0.462 + 0.03 * dip)
    ny = hip[1] - L_TORSO
    trem = eff * 0.004 * math.sin(ctx["time"] * 52) * (p > 0.85)
    by = ny + 0.01 - 0.33 * p + trem
    J = mk(hip, 0, (("ik", (-0.22, by), -1), ("ik", (0.22, by), 1)),
           (("ik", (-0.11, 0.0), 1), ("ik", (0.11, 0.0), -1)), 0.09, 0.05)
    return J, _barbell(by, -0.22, 0.22, 0.012 + 0.01 * eff), {}


def a_deadlift(t, eff, ctx):
    amp = ctx.get("amp", 1.0)
    p = rep(t, 0.40, 0.12, 0.34) * amp
    pk = ease_out(min(1.0, p * 1.3))  # knees/hips lead, back angle follows
    hip = lerp((-0.15, -0.35), (-0.01, -0.47), pk)
    torso = 66 + (-4 - 66) * p
    J = mk(hip, torso, (("fk", 0, 0), ("fk", 0, 0)), (("ik", (0.10, 0.0), -1), ("ik", (0.08, 0.0), -1)),
           tilt=-0.7 * torso)
    for s_ in "lr":  # straight arms, a bit longer so the plates reach the floor
        J[s_ + "e"] = add(J[s_ + "s"], (0, 1), 0.18)
        J[s_ + "h"] = add(J[s_ + "s"], (0, 1), 0.355)
    trem = eff * 0.003 * math.sin(ctx["time"] * 50) * (0.3 < p < 0.9)
    bar = (J["rh"][0], J["rh"][1] + trem)
    props = [("ring", bar, 0.10, 0.03, PROP_DARK), ("circle", bar, 0.018, PROP, "front")]
    return J, props, {}


def a_squat(t, eff, ctx):
    amp = ctx.get("amp", 1.0)
    d = rep(t, 0.44, 0.08, 0.34) * amp
    hip = lerp((-0.01, -0.465), (-0.17, -0.25), d)
    torso = 6 + 36 * d
    J0 = mk(hip, torso, (("fk", 0, 0), ("fk", 0, 0)), (("fk", 0, 0), ("fk", 0, 0)))
    bar = add(J0["neck"], V(-90 + torso), 0.06)
    bar = (bar[0], bar[1] + 0.035)
    J = mk(hip, torso, (("ik", add(bar, (0.05, 0.0)), 1), ("ik", add(bar, (0.07, 0.0)), 1)),
           (("ik", (0.07, 0.0), -1), ("ik", (0.05, 0.0), -1)), tilt=-0.6 * torso)
    return J, [("ring", bar, 0.10, 0.03, PROP_DARK), ("circle", bar, 0.018, PROP, "front")], {}


BAG_PIVOT = (0.53, -1.30)


def _bag(ang):
    u = V(ang)
    p = (u[1], -u[0])
    top = add(BAG_PIVOT, u, 0.12)
    bot = add(top, u, 0.62)
    pts = [add(top, p, -0.10), add(top, p, 0.10), add(bot, p, 0.10), add(bot, p, -0.10)]
    return [("line", (BAG_PIVOT[0], -1.42), BAG_PIVOT, 0.012, PROP_DARK),
            ("line", BAG_PIVOT, top, 0.01, PROP_DARK), ("poly", pts, (150, 40, 52))]


def a_boxing(t, eff, ctx):
    per = ctx.get("period", 1.1)

    def punch(u):
        if u < 0.14:
            return ease_out(u / 0.14)
        if u < 0.2:
            return 1.0
        if u < 0.42:
            return 1.0 - ease_io((u - 0.2) / 0.22)
        return 0.0

    u = (t % 0.5) / 0.5
    lp = punch(u) if t < 0.5 else 0.0
    rp = punch(u) if t >= 0.5 else 0.0
    bounce = 0.012 * abs(math.sin(4 * math.pi * t))
    hip = (-0.08 + 0.03 * rp, -0.43 - bounce)
    torso = 9 + 9 * rp - 2 * lp
    J0 = mk(hip, torso, (("fk", 0, 0), ("fk", 0, 0)), (("fk", 0, 0), ("fk", 0, 0)))
    tgt = (0.42, J0["neck"][1] + 0.03)
    lg, rg = add(J0["neck"], (0.13, 0.02)), add(J0["neck"], (0.07, 0.05))
    J = mk(hip, torso, (("ik", lerp(lg, tgt, lp), 1), ("ik", lerp(rg, tgt, rp), 1)),
           (("ik", (0.13, 0.0), -1), ("ik", (-0.24, 0.0), -1)), tilt=-8)
    ang = 0.0  # damped pendulum from recent hits
    for hit, a0 in ((0.07, 5.0), (0.57, 9.0)):
        for k in (0, 1, 2):
            tau = ((t - hit) % 1.0 + k) * per
            ang += a0 * math.exp(-2.2 * tau) * math.sin(2 * math.pi * tau / 0.95)
    extra = {}
    if 0.14 <= u < 0.26 and (lp > 0.9 or rp > 0.9):
        extra["impact"] = (tgt, 1.0 - (u - 0.14) / 0.12)
    return J, _bag(ang), extra


def a_jumprope(t, eff, ctx):
    ph = 2 * math.pi * t  # rope angle: 0 = over the head, pi = under the feet
    air = max(0.0, -math.cos(ph)) ** 1.5
    land = max(0.0, math.cos(ph)) ** 4
    hip = (0.0, -0.462 - 0.06 * air + 0.022 * land)
    fy = -0.06 * air
    J = mk(hip, 0, (("fk", -20, -78), ("fk", 20, 78)), (("ik", (-0.05, fy), 1), ("ik", (0.05, fy), -1)), 0.085, 0.045)
    for s, sg in (("lh", -1), ("rh", 1)):
        J[s] = add(J[s], (0.018 * sg * math.cos(ph), 0.018 * math.sin(ph)))
    props = []
    lh, rh = J["lh"], J["rh"]
    for k, (dp, al) in enumerate(((0.0, 1.0), (0.22, 0.45), (0.42, 0.22))):
        a = ph - dp
        apex_y = -0.505 - 0.525 * math.cos(a)
        mid = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
        ctrl = (0.0, 2 * apex_y - mid[1])
        behind = (a % (2 * math.pi)) < math.pi
        col = tuple(int(c * al) for c in PROP)
        props.append(("bez", lh, ctrl, rh, 0.012 if k == 0 else 0.008, col, "back" if behind else "front"))
    return J, props, {}


def a_plank(t, eff, ctx):
    breath = 0.005 * math.sin(2 * math.pi * t)
    trem = eff * 0.006 * math.sin(ctx["time"] * 47) + eff * 0.003 * math.sin(ctx["time"] * 71)
    foot = (-0.50, 0.0)
    sh = (0.19, -0.175 + trem * 0.5)
    hip = lerp(foot, sh, 0.45 / 0.75)
    hip = (hip[0], hip[1] + breath + trem + 0.01 * eff)
    torso = math.degrees(math.atan2(sh[0] - hip[0], -(sh[1] - hip[1])))
    J = mk(hip, torso, (("ik", (0.35, -0.02), 1), ("ik", (0.37, -0.02), 1)),
           (("ik", (-0.50, 0.0), -1), ("ik", (-0.48, 0.0), -1)), tilt=-30)
    return J, [], {}


DESK = [("line", (0.10, -0.42), (0.62, -0.42), 0.022, PROP), ("line", (0.56, -0.42), (0.56, 0.0), 0.016, PROP_DARK),
        ("line", (0.16, -0.42), (0.16, 0.0), 0.016, PROP_DARK),
        ("line", (-0.22, -0.245), (0.02, -0.245), 0.02, PROP_DARK), ("line", (-0.18, -0.245), (-0.18, 0.0), 0.014, PROP_DARK),
        ("line", (-0.02, -0.245), (-0.02, 0.0), 0.014, PROP_DARK), ("line", (-0.22, -0.245), (-0.25, -0.62), 0.016, PROP_DARK)]


def _seated(torso, tilt, hands, bend=(1, 1)):
    hip = (-0.10, -0.27)
    return mk(hip, torso, (("ik", hands[0], bend[0]), ("ik", hands[1], bend[1])),
              (("fk", 88, 4), ("fk", 92, -2)), tilt=tilt)


def a_read(t, eff, ctx):
    flip = smooth((t - 0.62) / 0.16) if t < 0.86 else 1 - smooth((t - 0.86) / 0.14)
    turning = 0.62 <= t < 0.86
    page = smooth((t - 0.66) / 0.16) if 0.66 <= t < 0.86 else 0.0
    nod = 2.5 * math.sin(2 * math.pi * t * 2)
    rh = lerp((0.36, -0.445), (0.40 - 0.12 * page, -0.47 - 0.07 * math.sin(math.pi * page)), flip)
    J = _seated(14, 26 + nod, ((0.27, -0.445), rh))
    props = list(DESK) + [("poly", [(0.22, -0.425), (0.32, -0.44), (0.42, -0.425), (0.32, -0.432)], (232, 232, 242))]
    if turning and page > 0:
        a = math.pi * page
        tip = (0.32 + 0.10 * math.cos(a), -0.44 - 0.10 * math.sin(a) * 0.9)
        props.append(("line", (0.32, -0.44), tip, 0.01, (255, 255, 255), "front"))
    return J, props, {}


def a_laptop(t, eff, ctx):
    tt = ctx["time"]
    k1 = max(0.0, math.sin(tt * 19)) * 0.012
    k2 = max(0.0, math.sin(tt * 19 + 2.1)) * 0.012
    J = _seated(10, 22 + 1.5 * math.sin(2 * math.pi * t), ((0.29, -0.44 - k1), (0.33, -0.44 - k2)))
    props = list(DESK) + [("line", (0.24, -0.43), (0.40, -0.43), 0.014, PROP),
                          ("line", (0.40, -0.43), (0.43, -0.60), 0.016, PROP),
                          ("line", (0.395, -0.45), (0.42, -0.585), 0.008, (150, 220, 255), "front")]
    return J, props, {}


ACTIONS = {
    #            fn           view     extents (xmin, xmax, ymin)  base period s  rep points   layout
    "pullup":   (a_pullup,   "front", (-0.33, 0.33, -1.24), 1.6, [0.36], "stage"),
    "pushup":   (a_pushup,   "side",  (-0.56, 0.42, -0.46), 1.25, [0.92], "lanes"),
    "run":      (a_run,      "side",  (-0.45, 0.45, -0.95), 0.62, [0.5], "stage"),
    "treadmill": (a_treadmill, "side", (-0.52, 0.60, -1.02), 0.64, [0.5], "stage"),
    "lift":     (a_lift,     "front", (-0.46, 0.46, -1.14), 1.7, [0.34], "stage"),
    "deadlift": (a_deadlift, "side",  (-0.40, 0.42, -0.96), 2.2, [0.40], "stage"),
    "squat":    (a_squat,    "side",  (-0.40, 0.40, -0.98), 2.0, [0.86], "stage"),
    "boxing":   (a_boxing,   "side",  (-0.45, 0.68, -1.42), 1.1, [0.07, 0.57], "stage"),
    "jumprope": (a_jumprope, "front", (-0.36, 0.36, -1.10), 0.5, [0.5], "stage"),
    "plank":    (a_plank,    "side",  (-0.60, 0.44, -0.40), 4.0, [], "lanes"),
    "read":     (a_read,     "side",  (-0.30, 0.64, -0.98), 3.6, [0.74], "lanes"),
    "laptop":   (a_laptop,   "side",  (-0.30, 0.64, -0.98), 0.9, [0.5], "lanes"),
}
STATIC = {  # props that stay when the character quits
    "pullup": lambda shared: [] if shared else [("line", (-0.5, -1.18), (0.5, -1.18), 0.02, PROP)],
    "treadmill": lambda s: list(TREAD), "read": lambda s: list(DESK), "laptop": lambda s: list(DESK),
    "boxing": lambda s: _bag(0.0),
    "lift": lambda s: _barbell(-0.11, 0.18, 0.62, 0.0, False),
    "deadlift": lambda s: [("ring", (0.30, -0.10), 0.10, 0.03, PROP_DARK)],
    "squat": lambda s: [("ring", (0.32, -0.12), 0.12, 0.03, PROP_DARK)],
    "jumprope": lambda s: [("bez", (-0.3, -0.01), (0.1, 0.02), (0.45, -0.01), 0.01, PROP)],
}


# ------------------------------------------------------------------ quit poses
def q_sit_front(tt):
    br = 0.006 * math.sin(tt * 2.2)
    hip = (0.0, -0.07)
    legs = (("fk", -78, 95), ("fk", 78, -95))
    J = mk(hip, 0, (("fk", 0, 0), ("fk", 0, 0)), legs, 0.085, 0.05, drop=0.055 + br)
    J = mk(hip, 0, (("ik", add(J["lk"], (0.02, -0.03)), 1), ("ik", add(J["rk"], (-0.02, -0.03)), -1)),
           legs, 0.085, 0.05, drop=0.055 + br)
    J["head"] = add(J["head"], (0.006 * math.sin(tt * 0.9), 0))
    return J


def q_sit_side(tt):
    br = 1.5 * math.sin(tt * 2.2)
    return mk((-0.06, -0.07), 28 + br, (("ik", (0.17, -0.20), 1), ("ik", (0.19, -0.19), 1)),
              (("ik", (0.24, 0.0), -1), ("ik", (0.21, 0.0), -1)), tilt=38)


def q_phone(tt):
    hip = (-0.06, -0.07)
    J0 = mk(hip, 16, (("fk", 0, 0), ("fk", 0, 0)), (("fk", 0, 0), ("fk", 0, 0)))
    ph = add(J0["neck"], (0.15, 0.10))
    tap = 0.008 * max(0.0, math.sin(tt * 9))
    return mk(hip, 16, (("ik", ph, 1), ("ik", add(ph, (0.0, -tap)), 1)),
              (("ik", (0.30, 0.0), -1), ("ik", (0.22, 0.0), -1)), tilt=42)


def q_phone_seat(tt):
    tap = 0.008 * max(0.0, math.sin(tt * 9))
    return _seated(4, 40, ((0.10, -0.53), (0.10, -0.53 - tap)), (1, 1))


def q_sleep_desk(tt):
    br = 1.2 * math.sin(tt * 1.6)
    return _seated(58 + br, 34, ((0.22, -0.445), (0.26, -0.445)), (1, 1))


def q_lie(tt):
    hip = (0.05, -0.05 + 0.003 * math.sin(tt * 1.6))
    return mk(hip, -90, (("fk", -100, -150), ("fk", -60, 10)), (("fk", 90, 90), ("ik", (0.38, 0.0), -1)), tilt=8)


QUIT_POSES = {"sit_front": q_sit_front, "sit": q_sit_side, "phone": q_phone, "phone_seat": q_phone_seat, "sleep_desk": q_sleep_desk,
              "sleep": q_lie}


def quit_pose_name(action, lane):
    q = str(lane.get("quit_pose") or "").lower()
    seated = action in ("read", "laptop")
    name = str(lane.get("name", "")).upper()
    if not q and any(k in name for k in ("DISTRACT", "PHONE", "SCROLL", "SOCIAL")):
        q = "phone"
    if q == "phone":
        return "phone_seat" if seated else "phone"
    if seated:
        return "sleep_desk"
    if q == "sleep":
        return "sleep"
    return "sit_front" if ACTIONS[action][1] == "front" else "sit"


# ------------------------------------------------------------------ text helpers
def parse_marks(text):
    out = []
    for i, part in enumerate(re.split(r"\*", text)):
        if part:
            out.append((part, i % 2 == 1))
    return out or [("", False)]


def text_w(f, s, spacing=0):
    return f.getlength(s) + spacing * max(0, len(s) - 1)


def draw_spaced(d, x, y, s, f, fill, spacing=0):
    if not spacing:
        d.text((x, y), s, font=f, fill=fill)
        return
    for ch in s:
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch) + spacing


def draw_marked_center(d, cx, y, text, f, fill, accent=ACCENT, spacing=0):
    segs = parse_marks(text)
    tw = sum(text_w(f, s, spacing) for s, _ in segs)
    x = cx - tw / 2
    for s, acc in segs:
        draw_spaced(d, x, y, s, f, accent if acc else fill, spacing)
        x += text_w(f, s, spacing) + spacing


def wrap(text, f, maxw):
    """Word wrap; keeps *marks* balanced on each line."""
    toks = []
    acc = False
    for i, part in enumerate(re.split(r"\*", text)):
        for w_ in part.split():
            toks.append((w_, i % 2 == 1))
    lines, cur = [], []
    for tok in toks:
        test = " ".join(w_ for w_, _ in cur + [tok])
        if cur and f.getlength(test) > maxw:
            lines.append(cur)
            cur = [tok]
        else:
            cur.append(tok)
    if cur:
        lines.append(cur)
    out = []
    for ln in lines:
        s = ""
        for i, (w_, a) in enumerate(ln):
            s += (" " if i else "") + (f"*{w_}*" if a else w_)
        out.append(s.replace("* *", " "))
    return out or [""]


# ------------------------------------------------------------------ beats
def detect_beats(music, seconds):
    try:
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", music, "-t", str(seconds + 2), "-ac", "1", "-ar", "11025",
                              "-f", "s16le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
        hop = 256
        n = len(x) // hop
        if n < 400:
            return None
        e = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-9)
        le = np.log(e + 1e-4)
        on = np.maximum(0.0, np.diff(le, prepend=le[0]))
        on -= on.mean()
        fr = 11025.0 / hop
        ac = np.correlate(on, on, "full")[len(on) - 1:]
        best, bpm_best = -1e9, 110.0
        for bpm in np.arange(78, 165, 0.5):
            lag = 60.0 / bpm * fr
            i0 = int(lag)
            v = ac[i0] + (ac[i0 + 1] - ac[i0]) * (lag - i0)
            w = math.exp(-0.5 * (math.log2(bpm / 118.0) / 0.9) ** 2)
            if v * w > best:
                best, bpm_best = v * w, float(bpm)
        P = 60.0 / bpm_best * fr
        scores = [on[np.arange(ph, n, P).astype(int)].sum() for ph in range(int(P))]
        beat0 = int(np.argmax(scores)) / fr
        return bpm_best, beat0
    except Exception as ex:  # noqa
        print("beat detection failed:", ex, file=sys.stderr)
        return None


# ------------------------------------------------------------------ scene backgrounds
def radial(cx, cy, rx, ry):
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    return np.exp(-(((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2))


def build_bg(layout, floor_y, lanes_geo, night=False):
    top, bot = np.array([11, 13, 24], np.float32), np.array([3, 4, 9], np.float32)
    g = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    bg = np.repeat(top[None, None, :] + (bot - top)[None, None, :] * g, W, axis=1)
    warm = np.array([255, 165, 85], np.float32)
    k = 0.45 if night else 1.0
    if layout == "stage":
        for x in range(0, W, 135):
            bg[floor_y - 900:floor_y, x:x + 2] += 5
        for cx in (W * 0.17, W * 0.5, W * 0.83):
            ly = max(610, floor_y - 900)
            bg += radial(cx, ly + 160, 120, 380)[..., None] * warm * 0.10 * k
            bg += radial(cx, ly, 60, 40)[..., None] * warm * 0.30 * k
            bg[int(ly) - 6:int(ly) + 6, int(cx) - 22:int(cx) + 22] = np.array([255, 214, 160]) * (0.6 + 0.4 * k)
        fl = np.linspace(0, 1, H - floor_y, dtype=np.float32)[:, None, None]
        bg[floor_y:] = np.array([20, 21, 32], np.float32) * (1 - fl * 0.7) + bg[floor_y:] * 0.2
        bg[floor_y:floor_y + 3] = (70, 74, 100)
    else:
        for (y0, y1, fy) in lanes_geo:
            bg += radial(W * 0.42, fy - 260, 380, 240)[..., None] * warm * 0.06 * k
            bg[fy:fy + 3, 40:W - 40] = (64, 68, 94)
            bg[y1 - 2:y1, :] = (24, 26, 44)
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.55 * (((xs - W / 2) / (W * 0.75)) ** 2 + ((ys - H / 2) / (H * 0.7)) ** 2)
    bg *= np.clip(vig, 0.35, 1)[..., None]
    return np.clip(bg, 0, 255).astype(np.float32)


def star_field(seed=3, count=320):
    rng = np.random.default_rng(seed)
    xs = rng.integers(0, W, count)
    ys = rng.integers(0, int(H * 0.9), count)
    br = rng.uniform(60, 255, count)
    ph = rng.uniform(0, 6.28, count)
    big = rng.random(count) < 0.12
    return xs, ys, br, ph, big


# ------------------------------------------------------------------ figure drawing
def draw_props_layer(dr, props, P, s2, layer):
    for pr in props:
        lay = pr[-1] if isinstance(pr[-1], str) else "back"
        if lay != layer:
            continue
        kind = pr[0]
        if kind == "line":
            _, a, b, w_, col = pr[:5]
            wpx = max(2, int(w_ * s2))
            dr.line([P(a), P(b)], fill=col + (255,), width=wpx)
            for q in (a, b):
                x, y = P(q)
                dr.ellipse([x - wpx / 2, y - wpx / 2, x + wpx / 2, y + wpx / 2], fill=col + (255,))
        elif kind == "circle":
            _, c, r, col = pr[:4]
            x, y = P(c)
            dr.ellipse([x - r * s2, y - r * s2, x + r * s2, y + r * s2], fill=col + (255,))
        elif kind == "ring":
            _, c, r, w_, col = pr[:5]
            x, y = P(c)
            dr.ellipse([x - r * s2, y - r * s2, x + r * s2, y + r * s2], outline=col + (255,), width=max(2, int(w_ * s2)))
        elif kind == "poly":
            _, pts, col = pr[:3]
            dr.polygon([P(q) for q in pts], fill=col + (255,))
        elif kind == "bez":
            _, p0, c, p1, w_, col = pr[:6]
            pts = []
            for i in range(25):
                u = i / 24
                pts.append(P(((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * c[0] + u * u * p1[0],
                              (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * c[1] + u * u * p1[1])))
            dr.line(pts, fill=col + (255,), width=max(2, int(w_ * s2)), joint="curve")


SEGS_FAR = [("ls", "le"), ("le", "lh"), ("lp", "lk"), ("lk", "lf")]
SEGS_NEAR = [("rs", "re"), ("re", "rh"), ("rp", "rk"), ("rk", "rf")]


def draw_body(dr, J, P, s2, segs, torso=False):
    wl = W_LIMB * s2
    for a, b in segs:
        pa, pb = P(J[a]), P(J[b])
        dr.line([pa, pb], fill=255, width=int(wl))
        for x, y in (pa, pb):
            dr.ellipse([x - wl / 2, y - wl / 2, x + wl / 2, y + wl / 2], fill=255)
    if torso:
        wt = W_TORSO * s2
        dr.line([P(J["ls"]), P(J["neck"]), P(J["rs"])], fill=255, width=int(wl), joint="curve")
        a, b = P(J["neck"]), P(J["hip"])
        dr.line([a, b], fill=255, width=int(wt))
        for x, y in (a, b):
            dr.ellipse([x - wt / 2, y - wt / 2, x + wt / 2, y + wt / 2], fill=255)
        dr.line([P(J["lp"]), P(J["rp"])], fill=255, width=int(wl))
        hx, hy = P(J["head"])
        r = R_HEAD * s2
        dr.ellipse([hx - r, hy - r, hx + r, hy + r], fill=255)
        dr.line([a, P(lerp(J["neck"], J["head"], 0.45))], fill=255, width=int(wl * 0.9))


class Figure:
    """Composites one character into a float frame region."""

    def __init__(self, ox, fy, s, ext):
        self.ox, self.fy, self.s = ox, fy, s
        xmin, xmax, ymin = ext
        xmin, xmax, ymin = min(xmin, -0.5), max(xmax, 0.55), min(ymin, -0.55)
        self.x0 = int(max(0, ox + (xmin - 0.22) * s))
        self.x1 = int(min(W, ox + (xmax + 0.22) * s))
        self.y0 = int(max(0, fy + (ymin - 0.25) * s))
        self.y1 = int(min(H, fy + 0.12 * s))
        self.x0 -= self.x0 % 4
        self.y0 -= self.y0 % 4
        self.rw, self.rh = self.x1 - self.x0, self.y1 - self.y0

    def to_screen(self, p):
        return (self.ox + p[0] * self.s, self.fy + p[1] * self.s)

    def draw(self, frame, J, props, color, glow=1.0, bright=1.0, prop_bright=1.0):
        s2 = self.s * SS
        ox2, fy2 = (self.ox - self.x0) * SS, (self.fy - self.y0) * SS
        P = lambda p: (ox2 + p[0] * s2, fy2 + p[1] * s2)
        size = (self.rw * SS, self.rh * SS)
        back = Image.new("RGBA", size, (0, 0, 0, 0))
        front = Image.new("RGBA", size, (0, 0, 0, 0))
        far = Image.new("L", size, 0)
        near = Image.new("L", size, 0)
        draw_props_layer(ImageDraw.Draw(back), props, P, s2, "back")
        draw_props_layer(ImageDraw.Draw(front), props, P, s2, "front")
        draw_body(ImageDraw.Draw(far), J, P, s2, SEGS_FAR)
        draw_body(ImageDraw.Draw(near), J, P, s2, SEGS_NEAR, torso=True)
        reg = frame[self.y0:self.y1, self.x0:self.x1]
        col = np.array(color, np.float32)
        core = np.minimum(255, col * 0.42 + 255 * 0.58) * bright
        farc = core * 0.6

        def comp_rgba(im):
            a = np.asarray(im.reduce(SS), np.float32)
            al = a[..., 3:4] / 255.0 * prop_bright
            reg[:] = reg * (1 - al) + a[..., :3] * al

        comp_rgba(back)
        fa = np.asarray(far.reduce(SS), np.float32)[..., None] / 255.0
        na = np.asarray(near.reduce(SS), np.float32)[..., None] / 255.0
        if glow > 0:
            m = Image.fromarray((np.maximum(fa, na)[..., 0] * 255).astype(np.uint8))
            small = m.reduce(4).filter(ImageFilter.GaussianBlur(max(2, self.s * 0.022)))
            gl = np.asarray(small.resize((self.rw, self.rh), Image.BILINEAR), np.float32)[..., None] / 255.0
            reg += col * np.minimum(1.0, gl * 2.2) * 0.75 * glow
        reg[:] = reg * (1 - fa) + farc * fa
        reg[:] = reg * (1 - na) + core * na
        comp_rgba(front)
        np.clip(reg, 0, 255, out=reg)


# ------------------------------------------------------------------ main render
class Lane:
    pass


def render(spec, out, music=None, fps=30, frames=None, sheet=False, preset="medium", crf=19):
    lanes_spec = spec["lanes"]
    stages = spec["stages"]
    action = str(spec.get("action", "pullup")).lower()
    if action not in ACTIONS:
        action = "pullup"
    afn, view, ext, base_period, rep_pts, auto_layout = ACTIONS[action]
    layout = spec.get("layout") or auto_layout
    n = len(lanes_spec)
    ns = len(stages)

    if sheet:
        return pose_sheet(action, out)

    # ---- timing (stage boundaries snap to the beat)
    stage_len = [float(st.get("seconds", 6)) for st in stages]
    end = spec.get("ending") or {}
    end_len = float(end.get("seconds", 4))
    raw_total = sum(stage_len) + end_len
    bt = None
    if spec.get("bpm"):
        bt = (float(spec["bpm"]), 0.0)
    elif music and os.path.exists(music):
        bt = detect_beats(music, raw_total)
    bpm, beat0 = bt or (110.0, 0.0)
    beat = 60.0 / bpm
    bounds = [0.0]
    for L in stage_len:
        tgt = bounds[-1] + L
        snapped = beat0 + round((tgt - beat0) / beat) * beat
        bounds.append(snapped if abs(snapped - tgt) <= beat * 0.55 and snapped > bounds[-1] + 2 else tgt)
    t_end0 = bounds[-1]
    total = t_end0 + end_len
    print(f"versus: action={action} layout={layout} bpm={bpm:.1f} total={total:.1f}s", file=sys.stderr)

    # ---- geometry
    if layout == "stage":
        top_y, bot_y = 640, 1770
        lane_w = W / n
        s = min((bot_y - 90 - top_y) / (-ext[2]), lane_w * 0.92 / (ext[1] - ext[0]), 600)
        floor_y = int(bot_y - max(90, (bot_y - top_y - (-ext[2]) * s) * 0.45))
        geo = [(lane_w * (li + 0.5) - (ext[0] + ext[1]) / 2 * s, floor_y) for li in range(n)]
        lanes_geo = None
    else:
        y_top, y_bot = 330, H - 110
        lh = (y_bot - y_top) / n
        s = min((lh - 75) / (-ext[2]), W * 0.70 / (ext[1] - ext[0]))
        geo, lanes_geo = [], []
        for li in range(n):
            y0 = int(y_top + li * lh)
            fy = int(y0 + lh - 30)
            geo.append((W * 0.47 - (ext[0] + ext[1]) / 2 * s, fy))
            lanes_geo.append((y0, int(y0 + lh), fy))
        floor_y = None

    bgs = {False: build_bg(layout, floor_y, lanes_geo, False), True: build_bg(layout, floor_y, lanes_geo, True)}
    if spec.get("background_image") and os.path.exists(spec["background_image"]):
        # yapay zeka ile üretilmiş sinematik mekan: bulanık ve karartılmış, çizilmiş zemin/ışıkların altında
        im = Image.open(spec["background_image"]).convert("RGB")
        sc = max(W / im.width, H / im.height)
        im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(float(spec.get("background_blur", 5))))
        photo = np.asarray(im, np.float32)
        a = float(spec.get("background_mix", 0.42))
        for k_ in bgs:
            bgs[k_] = np.clip(bgs[k_] * 0.75 + photo * a * (0.6 if k_ else 1.0), 0, 255).astype(np.float32)
    def _photo_bg(path, base, mix):
        im = Image.open(path).convert("RGB")
        sc = max(W / im.width, H / im.height)
        im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(float(spec.get("background_blur", 3))))
        return np.clip(base * 0.55 + np.asarray(im, np.float32) * mix, 0, 255).astype(np.float32)
    # her aşamanın kendi mekanı (ör. evde başlangıç -> spor salonu -> yarışma sahnesi)
    stage_bgs = None
    sb = spec.get("stage_backgrounds") or []
    if len(sb) == ns and all(p_ and os.path.exists(p_) for p_ in sb):
        mix = float(spec.get("background_mix", 0.62))
        stage_bgs = [_photo_bg(p_, bgs[False], mix) for p_ in sb]
    stars = star_field()
    rng = np.random.default_rng(11)
    rain = [(rng.uniform(-200, W), rng.uniform(0, H), rng.uniform(0.7, 1.3)) for _ in range(110)]

    def stage_fx(si):
        fx = stages[si].get("fx")
        if fx:
            return str(fx).lower()
        if ns >= 3 and si == ns - 1:
            return "stars"
        if ns >= 4 and si == ns - 2:
            return "rain"
        return "none"

    def stage_card(si):
        c = stages[si].get("card")
        if c:
            return str(c).upper()
        if si == ns - 1 and ns >= 3:
            m = re.match(r"^\s*(DAY|WEEK|MONTH|YEAR)S?\s+([\d,]+)\s*$", str(stages[si]["title"]).upper())
            if m:
                num = m.group(2)
                return f"{num} {m.group(1)}{'' if num == '1' else 'S'} LATER"
        return None

    CARD = 0.95
    cards = [stage_card(i) for i in range(ns)]

    # ---- lanes
    lanes = []
    for li, ls in enumerate(lanes_spec):
        ln = Lane()
        ln.name = str(ls["name"]).upper()
        ln.col = hex2rgb(ls.get("color", "#E9EEFF"))
        ln.label_col = ln.col
        if spec.get("figure_style") == "mono":
            ln.col = (238, 242, 255)
        ln.counts = [int(c) for c in ls["counts"]]
        st_ = ls.get("states") or ["on"] * ns
        ln.on = [v not in ("off", False, "quit", "no") for v in st_]
        ln.winner = bool(ls.get("winner"))
        sp = float(ls.get("speed", 1.0)) * float(spec.get("tempo", 0.9)) / 0.9
        per = base_period / max(0.2, sp)
        mults = [0.5, 1, 1.5, 2, 3, 4, 6, 8, 12]
        per_b = min(mults, key=lambda m_: abs(math.log(m_ * beat / per)))
        ln.period = per_b * beat
        ln.offset = (li * 0.5 * beat) / ln.period
        ln.quit = quit_pose_name(action, ls)
        ln.bubbles = {int(k): str(v) for k, v in (ls.get("bubbles") or {}).items()}
        ln.fig = Figure(geo[li][0], geo[li][1], s, ext)
        ln.speed = sp
        lanes.append(ln)

    def stage_at(t):
        for i in range(ns):
            if t < bounds[i + 1]:
                return i
        return ns - 1

    def scene_start(si):
        return bounds[si] + (CARD if cards[si] else 0.0)

    def quit_time(ln, si):
        if ln.on[si] or (si > 0 and not ln.on[si - 1]):
            return None
        st0 = scene_start(si)
        return st0 + min(1.6, 0.32 * (bounds[si + 1] - st0))

    ROLL = 0.9
    for ln in lanes:  # rep events (counter ticks) per stage
        ln.events = []
        for si in range(ns):
            st0 = scene_start(si) + ROLL
            st1 = bounds[si + 1]
            qt = quit_time(ln, si)
            if qt is not None:
                st1 = qt
            elif not ln.on[si]:
                st1 = st0
            evs = []
            if action == "plank":
                k = math.ceil(st0)
                while k < st1:
                    evs.append(float(k))
                    k += 1
            else:
                per = ln.period * (1.25 if qt is not None else 1.0)
                c = math.floor((st0 - beat0) / per - ln.offset) - 1
                while c < 10000:
                    stop = False
                    for rp_ in rep_pts:
                        te = beat0 + (c + ln.offset + rp_) * per
                        if te >= st1:
                            stop = True
                            break
                        if te >= st0:
                            evs.append(te)
                    if stop:
                        break
                    c += 1
            prev = ln.counts[si - 1] if si > 0 else 0
            k = min(len(evs), max(0, ln.counts[si] - prev))
            ln.events.append(evs[len(evs) - k:] if k else [])

    def counter(ln, t):
        if t >= t_end0:
            return ln.counts[-1], 99.0
        si = stage_at(t)
        prev = ln.counts[si - 1] if si > 0 else 0
        evs = ln.events[si]
        base = ln.counts[si] - len(evs)
        st0 = scene_start(si)
        if t < st0:
            return prev, 99.0
        if t < st0 + ROLL:
            u = ease_out((t - st0) / ROLL)
            return int(round(prev + (base - prev) * u)), (0.0 if base != prev else 99.0)
        passed = [e for e in evs if e <= t]
        since = t - passed[-1] if passed else 99.0
        return base + len(passed), since

    def lane_pose(ln, t):
        si = stage_at(min(t, t_end0 - 1e-3))
        shared = layout == "stage" and action == "pullup"
        ctx = {"time": t, "shared": shared, "period": ln.period, "speed": ln.speed}
        eff = clamp(0.2 + 0.8 * si / max(1, ns - 1))
        qt = quit_time(ln, si)
        qfn = QUIT_POSES[ln.quit]
        static = STATIC.get(action, lambda sh: [])(shared)
        zzz = ln.quit.startswith("sleep")
        phone = ln.quit.startswith("phone")
        if not ln.on[si] and qt is None:
            return qfn(t), static, {"quit": True, "zzz": zzz, "phone": phone}, 0.0
        if qt is not None:
            prev = ln.counts[si - 1] if si > 0 else 0
            per = ln.period * 1.25
            if t < qt:
                ctx["amp"] = 1.0 if ln.counts[si] > prev else 0.55
                J, props, ex = afn(((t - beat0) / per - ln.offset) % 1.0, 1.0, ctx)
                return J, props, ex, 1.0
            u = (t - qt) / 0.75
            if u < 1:
                ctx["amp"] = 0.55
                Ja, _, _ = afn(((qt - beat0) / per - ln.offset) % 1.0, 1.0, ctx)
                Jb = qfn(t)
                e = ease_in(u / 0.6) if u < 0.6 else 1.0 + 0.06 * math.sin((u - 0.6) / 0.4 * math.pi)
                return {k: lerp(Ja[k], Jb[k], e) for k in Ja}, static, {"quit": True}, 0.0
            return qfn(t), static, {"quit": True, "zzz": zzz, "phone": phone}, 0.0
        phase = ((t - beat0) / ln.period - ln.offset) % 1.0
        J, props, ex = afn(phase, eff, ctx)
        return J, props, ex, eff

    # ---- fonts / text
    f_title = font("title", 150 if layout == "stage" else 120)
    f_lab = font("black", 30 if n == 3 else 34)
    f_num = font("title", 86 if n == 3 else 96)
    f_cap = font("bold", 46)
    f_bub = font("black", 30)
    f_pill = font("black", 38)
    f_card = font("title", 120)
    f_end = font("title", 140)
    f_sub = font("bold", 44)
    title_cache = {}

    def title_img(text, fnt, color=(255, 255, 255), spacing=8):
        key = (text, fnt.size, id(fnt), color, spacing)
        if key not in title_cache:
            tw = int(text_w(fnt, text, spacing)) + 20
            im = Image.new("RGBA", (tw, int(fnt.size * 1.35)), (0, 0, 0, 0))
            draw_spaced(ImageDraw.Draw(im), 10, 0, text, fnt, color + (255,), spacing)
            title_cache[key] = im
        return title_cache[key]

    def paste_center(img, im, cx, cy, scale=1.0, alpha=1.0):
        if abs(scale - 1.0) > 1e-3:
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
        if alpha < 0.999:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
        img.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)

    def bubble(d, x, y, text, sc, tail_x):
        lines = wrap(text, f_bub, 400 if n < 3 else 330)
        lw = max(text_w(f_bub, l.replace("*", "")) for l in lines)
        pad = 18
        bw, bh = lw + pad * 2, len(lines) * 38 + pad * 2 - 4
        bx0 = clamp(x - bw / 2, 24, W - 24 - bw)
        by0 = y - bh
        cxm, cym = bx0 + bw / 2, by0 + bh
        S = lambda px, py: (cxm + (px - cxm) * sc, cym + (py - cym) * sc)
        d.rounded_rectangle([*S(bx0, by0), *S(bx0 + bw, by0 + bh)], radius=max(1, int(16 * sc)), fill=(246, 246, 250))
        tx = clamp(tail_x, bx0 + 26, bx0 + bw - 26)
        d.polygon([S(tx - 14, by0 + bh - 2), S(tx + 14, by0 + bh - 2), S(tx - 4, by0 + bh + 20)], fill=(246, 246, 250))
        if sc > 0.85:
            yy = by0 + pad - 4
            for l in lines:
                draw_marked_center(d, cxm, yy, l, f_bub, (14, 14, 22))
                yy += 38

    def render_frame(fi):
        t = fi / fps
        ending = t >= t_end0
        si = stage_at(min(t, t_end0 - 1e-3))
        st = stages[si]
        lt = t - bounds[si]
        fx = stage_fx(si)
        card = cards[si]
        in_card = bool(card) and lt < CARD and not ending
        sc_t = t - scene_start(si)
        if stage_bgs:
            frame = stage_bgs[si].copy()
            if si > 0 and lt < 0.45:  # aşamalar arası yumuşak geçiş
                k_ = ease_io(lt / 0.45)
                frame = frame * k_ + stage_bgs[si - 1] * (1 - k_)
            if fx == "stars":
                frame *= 0.7
        else:
            frame = bgs[fx == "stars"].copy()
        if fx == "stars":
            xs, ys, br, ph, big = stars
            tw_ = br * (0.65 + 0.35 * np.sin(t * 2.3 + ph))
            frame[ys, xs] = np.maximum(frame[ys, xs], tw_[:, None])
            bx, by = xs[big], ys[big]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy_, xx_ = np.clip(by + dy, 0, H - 1), np.clip(bx + dx, 0, W - 1)
                frame[yy_, xx_] = np.maximum(frame[yy_, xx_], tw_[big, None] * 0.5)
        end_a = ease_io((t - t_end0) / 0.6) if ending else 0.0
        if ending:
            frame *= (1 - 0.5 * end_a)
        if layout == "stage" and action == "pullup":
            by = int(floor_y + (-1.18) * s)
            frame[by - 5:by + 5, 30:W - 30] = np.array(PROP, np.float32) * (1 - 0.5 * end_a)
            for x in (30, W - 40):
                frame[by:floor_y, x:x + 10] = np.array(PROP_DARK, np.float32) * (1 - 0.5 * end_a)
        heads, extras = [], []
        for ln in lanes:
            J, props, ex, eff = lane_pose(ln, t)
            quit_now = ex.get("quit", False)
            dim = (1 - 0.68 * end_a) if (ending and not ln.winner) else 1.0
            col = ln.col
            if quit_now:
                g = sum(col) / 3
                col = tuple(int(0.35 * c + 0.45 * g) for c in col)
            glow = (0.3 if quit_now else 1.0) * dim
            if ending and ln.winner:
                glow *= 1.25 + 0.25 * math.sin(t * 6)
            ln.fig.draw(frame, J, props, col, glow=glow, bright=(0.62 if quit_now else 1.0) * dim, prop_bright=dim)
            heads.append(ln.fig.to_screen(J["head"]))
            if ex.get("phone"):
                ex["phone_xy"] = ln.fig.to_screen(J["rh"])
            extras.append((ex, eff, quit_now, dim))
        img = Image.fromarray(frame.astype(np.uint8))
        d = ImageDraw.Draw(img)
        if fx == "rain" and not in_card:
            for (x, y, sp) in rain:
                yy = (y + t * 1500 * sp) % (H + 100) - 100
                xx = x + (yy / H) * 160
                d.line([(xx, yy), (xx + 9, yy + 46 * sp)], fill=(88, 98, 132), width=2)
        if spec.get("head_labels") and not in_card:  # referanslardaki gibi: kavram adı karakterin başının üstünde
            for li, ln in enumerate(lanes):
                ex, eff, quit_now, dim = extras[li]
                hx, hy = heads[li]
                lc = tuple(int(c * (0.45 if quit_now else 1) * dim) for c in ln.label_col)
                fl_ = font("black", 30)
                draw_spaced(d, hx - text_w(fl_, ln.name, 3) / 2, hy - s * 0.17 - 34, ln.name, fl_, lc, 3)
        for li, ln in enumerate(lanes):
            ex, eff, quit_now, dim = extras[li]
            hx, hy = heads[li]
            if ex.get("impact"):
                (px, py), a = ex["impact"]
                X, Y = ln.fig.to_screen((px, py))
                for k in range(5):
                    ang = -1.2 + k * 0.6
                    r0, r1 = 14, 14 + 44 * a
                    d.line([(X + r0 * math.cos(ang), Y + r0 * math.sin(ang)),
                            (X + r1 * math.cos(ang), Y + r1 * math.sin(ang))], fill=(255, 244, 210), width=4)
            if ex.get("speedlines") and not quit_now:
                for k in range(3):
                    yy = hy + 40 + k * s * 0.16
                    off = (t * 3.0 + k * 0.37) % 1.0
                    x1 = hx - s * 0.2 - off * s * 0.22
                    d.line([(x1, yy), (x1 - s * 0.14 * (1 - off), yy)], fill=tuple(int(c * 0.55 * dim) for c in ln.col), width=3)
            if not quit_now and eff >= 0.5 and not ending:  # sweat
                rate = 0.2
                for k in range(max(0, int((t - 0.8) / rate)), int(t / rate) + 1):
                    age = t - k * rate
                    if age < 0 or age > 0.8:
                        continue
                    r1, r2 = hsh(k, li, 1), hsh(k, li, 2)
                    sx = hx + (r1 - 0.5) * s * 0.09 + (r1 - 0.5) * 0.7 * s * age
                    sy = hy - s * 0.02 + (-0.25 * age + 1.6 * age * age) * s * (0.6 + 0.4 * r2)
                    r = 3.5 * (1 - age / 0.8) + 1
                    c = (185, 228, 255)
                    d.ellipse([sx - r, sy - r, sx + r, sy + r * 1.5], fill=c)
                    d.polygon([(sx - r, sy), (sx + r, sy), (sx, sy - r * 2.2)], fill=c)
            if ex.get("phone_xy"):
                px, py = ex["phone_xy"]
                pw, ph_ = s * 0.035, s * 0.06
                d.rounded_rectangle([px - pw, py - ph_ * 1.4, px + pw, py + ph_ * 0.4], radius=4, fill=(30, 32, 44),
                                    outline=(150, 200, 255), width=2)
                d.rectangle([px - pw + 4, py - ph_ * 1.4 + 5, px + pw - 4, py + ph_ * 0.4 - 5],
                            fill=(int(120 + 60 * math.sin(t * 5)), 190, 255))
            if ex.get("zzz"):
                for k in range(3):
                    u = (t * 0.45 + k / 3) % 1.0
                    a = math.sin(u * math.pi)
                    d.text((hx + 30 + u * 60 + 8 * math.sin(u * 6), hy - 30 - u * 120), "z",
                           font=font("black", int(26 + 18 * u)), fill=tuple(int(c * a * 0.8) for c in (200, 210, 255)))
        if not ending and not in_card:
            for li, ln in enumerate(lanes):
                txt = ln.bubbles.get(si)
                if not txt:
                    continue
                qt = quit_time(ln, si)
                b0 = (qt - 0.5) if qt else scene_start(si) + 0.7
                b1 = min(b0 + 2.8, bounds[si + 1] - 0.25)
                if not (b0 <= t < b1):
                    continue
                if t - b0 < 0.25:
                    scb = ease_back((t - b0) / 0.25)
                elif t > b1 - 0.15:
                    scb = 1 - ease_in((t - (b1 - 0.15)) / 0.15)
                else:
                    scb = 1.0
                hx, hy = heads[li]
                if layout == "stage":
                    bubble(d, hx, hy - s * R_HEAD - 28, txt, max(0.05, scb), hx)
                else:
                    bubble(d, min(W - 200, hx + 260), hy - s * 0.10, txt, max(0.05, scb), hx + 90)
        # camera: slow push-in per stage + beat pulse + shake on slams
        zoom = 1.0 + 0.045 * ease_io(clamp(sc_t / max(1.0, bounds[si + 1] - scene_start(si))))
        zoom += 0.006 * math.exp(-(((t - beat0) / beat) % 1.0) * 9)
        shake = 0.0
        if 0 <= sc_t < 0.35 and si > 0:
            shake = 16 * (1 - sc_t / 0.35)
        if ending and t - t_end0 < 0.3:
            shake = 10 * (1 - (t - t_end0) / 0.3)
        sx, sy = shake * math.sin(t * 91), shake * math.cos(t * 77)
        zoom = max(zoom, 1.0 + 2.2 * shake / W)
        cw, ch = W / zoom, H / zoom
        bx0 = clamp(W / 2 + sx - cw / 2, 0, W - cw)
        by0 = clamp(H * 0.55 + sy - ch * 0.55, 0, H - ch)
        img = img.resize((W, H), Image.BILINEAR, box=(bx0, by0, bx0 + cw, by0 + ch))
        d = ImageDraw.Draw(img)
        # header
        if not ending and not in_card:
            u = sc_t / 0.4 if (si > 0 or card) else 1.0
            tsc = 1.0 + 0.55 * (1 - ease_back(u)) if u < 1 else 1.0
            ty = 160 if layout == "stage" else 120
            paste_center(img, title_img(str(st["title"]).upper(), f_title), W / 2, ty, tsc, clamp(u * 2.5))
            cap = st.get("caption") or ""
            capcol = hex2rgb(st.get("caption_color", "#C9D6FF"))
            if layout == "stage":
                for li, ln in enumerate(lanes):
                    cxl = W / n * (li + 0.5)
                    val, since = counter(ln, t)
                    pop = max(0.0, 1 - since / 0.18)
                    dead = not ln.on[si] and quit_time(ln, si) is None
                    lc = tuple(int(c * 0.5) for c in ln.label_col) if dead else ln.label_col
                    fl = f_lab
                    while text_w(fl, ln.name, 3) > W / n - 30 and fl.size > 18:
                        fl = font("black", fl.size - 2)
                    draw_spaced(d, cxl - text_w(fl, ln.name, 3) / 2, 300, ln.name, fl, lc, 3)
                    fnum = font("title", int(f_num.size * (1 + 0.22 * pop)))
                    txt = f"{val:,}"
                    ncol = tuple(int(255 * (1 - 0.4 * pop) + c * 0.4 * pop) for c in ln.label_col)
                    if ln.winner and si == ns - 1:
                        ncol = ln.label_col
                    if dead:
                        ncol = (120, 124, 140)
                    d.text((cxl - fnum.getlength(txt) / 2, 345 - (fnum.size - f_num.size) * 0.5), txt, font=fnum, fill=ncol)
                for k, l in enumerate(wrap(cap, f_cap, W - 120)[:2] if cap else []):
                    draw_marked_center(d, W / 2, 490 + k * 58, l, f_cap, capcol)
            else:
                for k, l in enumerate(wrap(cap, f_cap, W - 120)[:2] if cap else []):
                    draw_marked_center(d, W / 2, 222 + k * 56, l, f_cap, capcol)
                for li, ln in enumerate(lanes):
                    y0 = lanes_geo[li][0]
                    val, since = counter(ln, t)
                    pop = max(0.0, 1 - since / 0.18)
                    dead = not ln.on[si] and quit_time(ln, si) is None
                    lc = tuple(int(c * (0.5 if dead else 1)) for c in ln.label_col)
                    txt = f"{ln.name}  {val:,}"
                    fp = font("black", int(f_pill.size * (1 + 0.12 * pop)))
                    tw = fp.getlength(txt)
                    d.rounded_rectangle([50, y0 + 22, 50 + tw + 48, y0 + 86], radius=32, outline=lc, width=5, fill=(8, 9, 18))
                    d.text((74, y0 + 54 - fp.size * 0.62), txt, font=fp, fill=lc)
        if 0 <= sc_t < 0.22 and si > 0 and not ending:
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), 0.45 * (1 - sc_t / 0.22))
        if fx == "rain" and not in_card and any(0 <= sc_t - l0 < 0.07 for l0 in (0.55, 0.72)):
            img = Image.blend(img, Image.new("RGB", (W, H), (200, 210, 255)), 0.35)
        if in_card:
            img = Image.new("RGB", (W, H), (0, 0, 0))
            d = ImageDraw.Draw(img)
            a = clamp(lt / 0.2) * clamp((CARD - lt) / 0.15)
            im = title_img(card, f_card, (255, 255, 255), 10)
            paste_center(img, im, W / 2, H / 2 - 30, 1.0 + 0.06 * lt, a)
            lw_ = im.width * 0.6 * ease_out(lt / 0.5)
            d.line([(W / 2 - lw_ / 2, H / 2 + 70), (W / 2 + lw_ / 2, H / 2 + 70)], fill=(int(160 * a),) * 3, width=3)
        if ending:
            et = t - t_end0
            text = str(end.get("text", "WHICH ONE\nARE YOU?")).upper()
            lines_ = [l.strip() for l in text.split("\n") if l.strip()]
            words_total = sum(len(l.split()) for l in lines_)
            yy = 230 if layout == "stage" else H / 2 - 260
            if layout != "stage":  # dark band behind the question, winner lane stays visible
                band = np.asarray(img, np.float32)
                ys_ = np.arange(H, dtype=np.float32)
                m = np.clip(1 - np.abs(ys_ - (yy + 260)) / 420, 0, 1) ** 0.6 * 0.75 * end_a
                for li_, ln_ in enumerate(lanes):
                    if ln_.winner:
                        y0_, y1_, _ = lanes_geo[li_]
                        m[y0_:y1_] *= 0.25
                img = Image.fromarray((band * (1 - m[:, None, None])).astype(np.uint8))
            wi = 0
            for l in lines_:
                ws = l.split()
                widths = [text_w(f_end, w_, 6) for w_ in ws]
                gap = 34
                x = W / 2 - (sum(widths) + gap * (len(ws) - 1)) / 2
                for w_, ww in zip(ws, widths):
                    wt = et - 0.15 - wi * 0.14
                    if wt > 0:
                        im = title_img(w_, f_end, ACCENT if wi == words_total - 1 else (255, 255, 255), 6)
                        sc = 1 + 0.7 * (1 - ease_back(wt / 0.3)) if wt < 0.3 else 1.0
                        paste_center(img, im, x + ww / 2 + 10, yy + f_end.size * 0.62, sc, clamp(wt / 0.12))
                    x += ww + gap
                    wi += 1
                yy += f_end.size * 1.12
            dt = et - 0.15 - words_total * 0.14
            d = ImageDraw.Draw(img)
            if dt > 0:
                for li, ln in enumerate(lanes):
                    cx_ = W / 2 + (li - (n - 1) / 2) * 120
                    r = 28 * ease_back(clamp((dt - li * 0.1) / 0.3))
                    if r > 0:
                        d.ellipse([cx_ - r, yy + 50 - r, cx_ + r, yy + 50 + r], fill=ln.label_col)
                if dt > 0.4:
                    ay = yy + 110 + 10 * abs(math.sin(et * 5))
                    d.polygon([(W / 2 - 18, ay), (W / 2 + 18, ay), (W / 2, ay + 24)], fill=(255, 214, 90))
                    d.line([(W / 2, ay - 26), (W / 2, ay)], fill=(255, 214, 90), width=8)
                sub = str(end.get("sub", "Comment below"))
                sa = clamp((dt - 0.5) / 0.4)
                if sa > 0:
                    d.text(((W - f_sub.getlength(sub)) / 2, yy + 160), sub, font=f_sub,
                           fill=tuple(int(c * sa) for c in (205, 216, 255)))
        return img

    nfr = int(round(total * fps))
    if frames:
        base, _ = os.path.splitext(out)
        for x in frames:
            fi = min(int(round(float(x) * fps)), nfr - 1)
            render_frame(fi).save(f"{base}_{fi / fps:05.1f}s.png")
        return
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-"]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music, "-t", f"{total:.3f}",
                "-af", f"loudnorm=I={float(spec.get('loudness', -14)):g}:TP=-1:LRA=9,aresample=48000,afade=t=in:d=0.15,afade=t=out:st={max(0, total - 1.6):.3f}:d=1.6",
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k"]
    cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(nfr):
        proc.stdin.write(render_frame(fi).tobytes())
    proc.stdin.close()
    proc.wait()


def pose_sheet(action, out):
    afn, view, ext = ACTIONS[action][:3]
    tiles = []
    for k in range(8):
        fr = np.zeros((H, W, 3), np.float32) + 12
        fg = Figure(W / 2 - (ext[0] + ext[1]) / 2 * 700, 1500, 700, ext)
        J, props, ex = afn(k / 8, 0.6, {"time": k * 0.1, "shared": False, "period": ACTIONS[action][3]})
        fg.draw(fr, J, props, (255, 90, 110))
        im = Image.fromarray(fr.astype(np.uint8)).resize((270, 480))
        ImageDraw.Draw(im).text((8, 8), f"{action} t={k / 8:.2f}", fill=(255, 255, 255))
        tiles.append(im)
    for qn in ("sit_front", "sit", "phone", "sleep_desk" if action in ("read", "laptop") else "sleep"):
        fr = np.zeros((H, W, 3), np.float32) + 12
        fg = Figure(W / 2, 1500, 700, ext)
        fg.draw(fr, QUIT_POSES[qn](0.0), STATIC.get(action, lambda s_: [])(False), (120, 200, 255))
        im = Image.fromarray(fr.astype(np.uint8)).resize((270, 480))
        ImageDraw.Draw(im).text((8, 8), qn, fill=(255, 255, 255))
        tiles.append(im)
    sh = Image.new("RGB", (4 * 270, math.ceil(len(tiles) / 4) * 480))
    for i, im in enumerate(tiles):
        sh.paste(im, ((i % 4) * 270, (i // 4) * 480))
    sh.save(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--music")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--frames", help="comma-separated seconds to dump as PNG instead of a video")
    ap.add_argument("--sheet", action="store_true", help="write a pose debug sheet PNG")
    ap.add_argument("--action", help="override the script's action (testing)")
    ap.add_argument("--preset", default="medium")
    a = ap.parse_args()
    spec = yaml.safe_load(open(a.script, encoding="utf-8"))
    if a.action:
        spec["action"] = a.action
    render(spec, a.out, a.music, a.fps, a.frames.split(",") if a.frames else None, a.sheet, a.preset)
