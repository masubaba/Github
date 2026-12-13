"""Durağan görselden yumuşak hareketli arka plan klibi (Ken Burns: yakınlaşma, uzaklaşma, kaydırma).

ffmpeg'in zoompan filtresi tam piksele yuvarladığı için titrer. Burada her kare OpenCV ile
alt-piksel hassasiyetinde (bicubic) hesaplanır, hareket yumuşak hızlanıp yavaşlar (ease-in-out).
"""
from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

from .common import need_binary

MOVES = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "drift")


def _ease(x: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, x)))


def _path(move: str, strength: float):
    """t (0..1) -> (zoom, dx, dy). dx/dy: görüntünün kayabileceği boşluğun oranı (-1..1)."""
    z0, z1 = 1.0 + 0.25 * strength * 0.2, 1.0 + 0.25 * strength
    if move == "zoom_in":
        return lambda t: (z0 + (z1 - z0) * t, 0.0, 0.0)
    if move == "zoom_out":
        return lambda t: (z1 - (z1 - z0) * t, 0.0, 0.0)
    zp = 1.0 + 0.2 * strength  # kaydırmada kenar payı için hafif büyütme
    if move == "pan_left":
        return lambda t: (zp, 1 - 2 * t, 0.0)
    if move == "pan_right":
        return lambda t: (zp, -1 + 2 * t, 0.0)
    if move == "pan_up":
        return lambda t: (zp, 0.0, 1 - 2 * t)
    if move == "pan_down":
        return lambda t: (zp, 0.0, -1 + 2 * t)
    # drift: yavaş yakınlaşma + çapraz kayma
    sx, sy = random.choice((-1, 1)), random.choice((-1, 1))
    return lambda t: (z0 + (z1 - z0) * t, sx * (-0.6 + 1.2 * t), sy * (-0.4 + 0.8 * t))


def render(image: Path, out: Path, dur: float, W: int = 1080, H: int = 1920, fps: int = 30,
           move: str | None = None, strength: float = 0.5, seed: int | None = None, crf: int = 16,
           depth: Path | None = None, parallax: float = 0.012) -> Path:
    """image -> out.mp4 (sessiz, dur saniye). strength 0..1: hareketin büyüklüğü.
    depth verilirse 2.5B parallax: yakın nesneler uzaktakilerden biraz daha fazla kayar (derinlik hissi)."""
    import cv2
    import numpy as np

    rnd = random.Random(seed)
    move = move if move in MOVES else rnd.choice(MOVES)
    random.seed(seed)
    f = _path(move, strength)

    img = cv2.imread(str(image), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(image)
    ih, iw = img.shape[:2]
    base = max(W / iw, H / ih)  # kadrajı dolduracak en küçük ölçek

    dep = None
    if depth is not None and Path(depth).exists():
        d = cv2.imread(str(depth), cv2.IMREAD_UNCHANGED)
        if d is not None:
            d = cv2.resize(d.astype(np.float32) / (65535.0 if d.dtype == np.uint16 else 255.0), (iw, ih), interpolation=cv2.INTER_AREA)
            dep = cv2.GaussianBlur(d, (0, 0), sigmaX=max(2.0, iw / 200)) - 0.5  # yumuşak: kenarlarda yırtılma olmasın
            ang = rnd.uniform(0, 2 * math.pi)
            pdx, pdy = math.cos(ang) * parallax * W, math.sin(ang) * parallax * W * 0.6
            ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)

    n = max(1, int(round(dur * fps)))
    cmd = [need_binary("ffmpeg"), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium",
           "-crf", str(crf), "-pix_fmt", "yuv420p", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for k in range(n):
            z, dx, dy = f(_ease(k / max(1, n - 1)))
            s = base * z
            # görüntünün kadraj dışında kalan payı; dx/dy bu payın ne kadarının kullanılacağı
            mx, my = (iw * s - W) / 2, (ih * s - H) / 2
            tx = W / 2 - iw * s / 2 + dx * mx
            ty = H / 2 - ih * s / 2 + dy * my
            M = np.array([[s, 0, tx], [0, s, ty]], dtype=np.float64)
            if dep is None:
                frame = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            else:
                ph = _ease(k / max(1, n - 1)) * 2 - 1  # -1 -> 1
                dd = cv2.warpAffine(dep, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                mx_ = (xs - tx - ph * pdx * dd) / s
                my_ = (ys - ty - ph * pdy * dd) / s
                frame = cv2.remap(img, mx_, my_, interpolation=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            p.stdin.write(frame.tobytes())
    finally:
        p.stdin.close()
        p.wait()
    if p.returncode:
        raise RuntimeError(f"ffmpeg hareket klibi hatası ({p.returncode})")
    return out
