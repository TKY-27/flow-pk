"""Surfaces and the marks of use on them. Each function takes texels and returns colour (linear), roughness, metal, height in mm."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from textures.core import rgb, smooth
from textures.signs import font

from .atlas import Texels


def base(t: Texels, color, rough, metal=0.0, height=0.0):
    n = len(t.p)
    c = np.asarray(color, np.float32)
    return dict(color=np.array(np.broadcast_to(c, (n, 3)), np.float32), rough=np.array(np.broadcast_to(np.float32(rough), n)),
                metal=np.array(np.broadcast_to(np.float32(metal), n)), height=np.array(np.broadcast_to(np.float32(height), n)))


def over(r, a, color=None, rough=None, metal=None, height=None):
    """Lays a coat of coverage a (0..1) over r."""
    a = np.clip(a, 0, 1).astype(np.float32)
    if color is not None:
        r["color"] += (np.asarray(color, np.float32) - r["color"]) * a[:, None]
    if rough is not None:
        r["rough"] += (np.float32(rough) - r["rough"]) * a
    if metal is not None:
        r["metal"] += (np.float32(metal) - r["metal"]) * a
    if height is not None:
        r["height"] += height * a
    return r


def tone(r, k):
    r["color"] *= np.asarray(1 + k, np.float32)[:, None]
    return r


def worn(t: Texels, amount=0.5, scale=4.0, seed=11):
    """Coverage of the marks that hands, cloth and other objects leave on exposed edges."""
    f = 0.5 + 0.5 * t.noise(scale, 5, seed) + 0.25 * t.noise(scale * 9, 2, seed + 1)
    return smooth(1.0 - amount, 1.12 - amount, np.clip(t.edge, 0, 1) * (0.45 + 0.9 * f))


def scratches(t: Texels, density=1.0, scale=1.0, seed=31, axis=0):
    """Fine directionless hairlines: ridges of a field drawn out along a slowly turning direction."""
    a = np.zeros(len(t.p), np.float32)
    ks = [k for k in range(3) if k != axis]
    for i in range(3):
        th = i * 1.05 + 0.4 * t.noise(60 * scale, 1, seed + 7 * i)
        u = t.p[:, ks[0]] * np.cos(th) + t.p[:, ks[1]] * np.sin(th)
        v = -t.p[:, ks[0]] * np.sin(th) + t.p[:, ks[1]] * np.cos(th)
        q = t.sub(slice(None))
        q.p = np.column_stack([u / 14, v, t.p[:, axis] * 0.5])
        f = np.abs(q.noise(1.6 * scale, 2, seed + i))
        gate = smooth(0.25, 0.7, q.noise(9 * scale, 2, seed + 50 + i))
        a = np.maximum(a, smooth(0.035 * density, 0.0, f) * gate)
    return a


def grime(t: Texels, amount=0.6, color=(0.055, 0.048, 0.040), seed=21):
    """What collects in corners: more where the surface is shut in, broken up by how it was wiped."""
    shut = np.clip(1 - t.ao, 0, 1) ** 1.3
    return np.clip(shut * amount * (1.0 + 0.7 * t.noise(14, 4, seed)), 0, 1), color


def dust(t: Texels, amount=0.3, seed=41):
    up = np.clip(t.n[:, 2], 0, 1) ** 1.5
    return np.clip(amount * up * (0.6 + 0.6 * t.noise(30, 5, seed)) * (0.5 + 0.7 * (1 - t.ao)), 0, 1)


# --- surfaces -----------------------------------------------------------------------------------------------------

def polymer(color=(0.028, 0.029, 0.031), grain=0.018, rough=0.56, scale=0.55, shine=0.3):
    """Moulded glass-filled nylon: a fine spark-eroded grain that hands polish at the edges."""
    def f(t):
        g = t.noise(scale, 2, 1)
        r = base(t, color, rough, 0, grain * g)
        tone(r, 0.10 * t.noise(9, 3, 2) + 0.05 * g)
        r["rough"] += 0.05 * t.noise(16, 3, 3)
        w = worn(t, shine, 6)
        over(r, w * 0.8, np.array(color) * 1.35 + 0.004, rough - 0.2)
        s = scratches(t, 0.8, 1.4)
        over(r, s * 0.35, np.array(color) * 1.8 + 0.012, rough - 0.05)
        a, c = grime(t, 0.35, (0.05, 0.045, 0.038))
        return over(over(r, a, c, 0.85), dust(t, 0.10), (0.30, 0.27, 0.23), 0.9)
    return f


def phosphate(color=(0.105, 0.108, 0.112), wear=0.45, rough=0.52, bright=(0.50, 0.49, 0.47)):
    """Parkerised steel: grey-black crystal coat, rubbed to bright steel along the edges, a little oil left in it."""
    def f(t):
        g = t.noise(0.16, 2, 1)
        r = base(t, color, rough, 1.0, 0.004 * g)
        tone(r, 0.14 * g + 0.12 * t.noise(7, 4, 2))
        r["rough"] += 0.06 * t.noise(5, 3, 3)
        oil = smooth(-0.1, 0.8, t.noise(22, 3, 4))
        r["rough"] -= 0.10 * oil
        w = worn(t, wear, 2.6)
        over(r, w * 0.35, np.array(color) * 1.9, rough - 0.12)
        over(r, worn(t, wear * 0.78, 1.7, 13), bright, 0.30)
        s = scratches(t, 0.7, 1.0)
        over(r, s * 0.5, np.array(color) * 2.4, 0.38)
        a, c = grime(t, 0.45, (0.02, 0.019, 0.018))
        return over(r, a, c, 0.75)
    return f


def steel(color=(0.55, 0.54, 0.52), rough=0.34, brush=None, stain=0.25):
    """Bare machined steel or aluminium. `brush` is the axis along which the tool ran."""
    def f(t):
        r = base(t, color, rough, 1.0)
        if brush is not None:
            st = np.ones(3); st[brush] = 40
            g = t.noise(0.22, 3, 1, st)
            r["height"] += 0.0025 * g
            tone(r, 0.05 * g)
        tone(r, 0.06 * t.noise(11, 4, 2))
        r["rough"] += 0.08 * t.noise(6, 4, 3)
        s = scratches(t, 0.8)
        over(r, s * 0.4, np.array(color) * 1.15, rough - 0.08)
        a, c = grime(t, 0.7, (0.05, 0.04, 0.032))
        over(r, a, c, 0.8, None)
        return over(r, stain * smooth(0.15, 0.8, t.noise(17, 5, 5)), np.array(color) * 0.55, rough + 0.12)
    return f


def anodised(color=(0.030, 0.031, 0.034), rough=0.42, wear=0.4):
    def f(t):
        r = base(t, color, rough, 0.0, 0.002 * t.noise(0.3, 2, 1))
        tone(r, 0.08 * t.noise(12, 3, 2))
        over(r, worn(t, wear, 2.2), (0.62, 0.62, 0.61), 0.36, 1.0)
        over(r, scratches(t, 0.6) * 0.3, (0.18, 0.18, 0.18), 0.4)
        a, c = grime(t, 0.4)
        return over(r, a, c, 0.85)
    return f


def rubber(color=(0.020, 0.020, 0.021), rough=0.78, bloom=0.25):
    def f(t):
        r = base(t, color, rough, 0, 0.01 * t.noise(0.5, 2, 1))
        over(r, bloom * smooth(-0.2, 0.9, t.noise(12, 4, 2)), (0.075, 0.073, 0.070), 0.88)
        over(r, worn(t, 0.3, 5) * 0.5, (0.05, 0.05, 0.05), rough - 0.12)
        return over(r, dust(t, 0.18), (0.26, 0.24, 0.21), 0.92)
    return f


def enamel(color, rough=0.30, under=(0.42, 0.42, 0.41), under_metal=1.0, primer=(0.30, 0.31, 0.26), wear=0.28, dirt=0.5, peel=0.0):
    """Sprayed paint over primer over metal. Chips open through both coats at the edges."""
    def f(t):
        c = color(t) if callable(color) else color
        r = base(t, (0, 0, 0), rough)
        r["color"][:] = c
        tone(r, 0.035 * t.noise(180, 3, 2) + 0.02 * t.noise(25, 3, 3))
        r["rough"] += 0.05 * t.noise(40, 4, 4)
        if peel:
            r["height"] += peel * t.noise(3.0, 2, 5)
        a = worn(t, wear, 5)
        b = worn(t, wear * 0.86, 4, 17)
        over(r, a, primer, 0.7, 0.0, -0.03)
        over(r, b, under, 0.42, under_metal, -0.03)
        g, gc = grime(t, dirt)
        over(r, g, gc, 0.8)
        return over(r, scratches(t, 0.5, 3.0) * 0.25, np.asarray(r["color"]) * 0.8 + 0.12, 0.5)
    return f


def fabric(color, pitch=0.7, axes=(0, 1), rough=0.9, depth=0.12, fade=0.25, stain=0.4):
    """Woven cloth. Below the size of a texel the weave turns into tone and roughness by itself."""
    def f(t):
        u, v = t.p[:, axes[0]] / pitch, t.p[:, axes[1]] / pitch
        w = np.sin(np.pi * u) * np.sin(np.pi * v)
        k = np.clip(1.6 - 2.2 * t.size / pitch, 0, 1)
        r = base(t, color, rough, 0, depth * k * w)
        tone(r, 0.16 * k * w + 0.10 * t.noise(3, 3, 2) + 0.10 * t.noise(45, 4, 3))
        over(r, fade * np.clip(t.n[:, 2] * 0.6 + 0.3 + 0.5 * np.clip(t.edge, 0, 1), 0, 1) * (0.7 + 0.4 * t.noise(70, 3, 5)), np.asarray(color) * 0.6 + 0.10)
        s = smooth(0.30, 0.62, t.noise(38, 5, 7))
        over(r, stain * s, np.asarray(color) * 0.45 + (0.012, 0.009, 0.006), 0.85)
        a, c = grime(t, 0.6)
        return over(r, a, c, 0.95)
    return f


def leather(color=(0.045, 0.043, 0.042), rough=0.5, grain=0.05, scale=1.6):
    """Vinyl or leather: pebbled, polished where people sit, grey in the folds."""
    def f(t):
        g = np.abs(t.noise(scale, 2, 1))
        r = base(t, color, rough, 0, grain * g)
        tone(r, 0.12 * t.noise(28, 4, 2) - 0.1 * (g < 0.08))
        r["rough"] += 0.10 * t.noise(50, 4, 3)
        over(r, worn(t, 0.42, 16), np.asarray(color) * 1.7 + 0.02, rough + 0.1)
        s = smooth(0.35, 0.75, t.noise(60, 5, 7))
        over(r, 0.5 * s, np.asarray(color) * 0.6 + 0.004, rough - 0.12)
        a, c = grime(t, 0.7)
        return over(over(r, a, c, 0.9), dust(t, 0.2), (0.32, 0.29, 0.25), 0.9)
    return f


def brass(color=(0.78, 0.53, 0.22), rough=0.28):
    def f(t):
        r = base(t, color, rough, 1.0)
        tone(r, 0.08 * t.noise(4, 4, 1))
        over(r, 0.5 * smooth(0.0, 0.8, t.noise(6, 5, 2)), (0.42, 0.25, 0.10), 0.45)
        over(r, scratches(t, 1.2, 0.5) * 0.4, (0.9, 0.68, 0.35), 0.2)
        a, c = grime(t, 0.7, (0.10, 0.055, 0.02))
        return over(r, a, c, 0.6)
    return f


def plain(color, rough=0.5, metal=0.0, dirt=0.3):
    def f(t):
        r = base(t, color, rough, metal)
        tone(r, 0.05 * t.noise(20, 4, 1))
        a, c = grime(t, dirt)
        return over(r, a, c, 0.85)
    return f


def glow(color):
    """Lamps and screens. Their light is added by the runtime; here they are what they look like switched off."""
    return plain(color, 0.25, 0, 0.1)


# --- lettering and marks ------------------------------------------------------------------------------------------

def label(lines, size, px=12.0, ink=(0.02, 0.02, 0.02), paper=None, corner=0.0, align="centre", height=None, rough=None, border=None):
    """Draws text. `lines` is a list of (text, font, weight, cap size in mm, (x, y) in mm from the centre, y up).

    Returns keyword arguments for a Stamp. Without paper only the ink covers the object.
    """
    w, h = int(size[0] * px), int(size[1] * px)
    ss = 2
    img = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(img)
    for text, face, weight, mm, (x, y) in lines:
        f = font(face, mm * px * ss * 1.38, weight)
        a = {"centre": "mm", "left": "lm", "right": "rm"}[align]
        d.text(((size[0] / 2 + x) * px * ss, (size[1] / 2 - y) * px * ss), text, font=f, fill=255, anchor=a)
    if border:
        b = border * px * ss
        d.rounded_rectangle((b, b, w * ss - b, h * ss - b), corner * px * ss, outline=255, width=max(2, int(b * 0.7)))
    a = np.asarray(img.resize((w, h), Image.LANCZOS), np.float32) / 255
    if paper is None:
        out = dict(alpha=a, colour=np.asarray(ink, np.float32))
    else:
        m = Image.new("L", (w * ss, h * ss), 0)
        ImageDraw.Draw(m).rounded_rectangle((1, 1, w * ss - 2, h * ss - 2), corner * px * ss, fill=255)
        m = np.asarray(m.resize((w, h), Image.LANCZOS), np.float32) / 255
        out = dict(alpha=m, colour=np.asarray(paper, np.float32) * (1 - a[..., None]) + np.asarray(ink, np.float32) * a[..., None])
        if height is None:
            out["height"] = ndimage.gaussian_filter(m, 0.08 * px) * 0.06
    if height is not None:
        out["height"] = ndimage.gaussian_filter(a, 0.05 * px) * height
    if rough is not None:
        out["rough"] = rough
    return out | dict(size=size)


def text_mask(text, face, mm, px=20.0, weight=None, pad=1.0):
    """Boolean mask of lettering for engraving into a shape, and its mm per pixel."""
    f = font(face, mm * px * 1.38, weight)
    x0, y0, x1, y1 = f.getbbox(text)
    p = int(pad * px)
    img = Image.new("L", (int(x1 - x0) + 2 * p, int(y1 - y0) + 2 * p), 0)
    ImageDraw.Draw(img).text((p - x0, p - y0), text, font=f, fill=255)
    return np.asarray(img) > 127, 1 / px


def circle_mark(d, px=12.0, soft=0.05):
    n = int(d * px)
    y, x = np.mgrid[:n, :n] / (n - 1) * 2 - 1
    return np.clip((1 - np.hypot(x, y)) / soft / 2, 0, 1).astype(np.float32)


def screw_head(d=6.0, px=16.0, kind="cross", seed=0):
    """Height and alpha of a countersunk screw seen from above, in a slightly larger hole."""
    n = int(d * 1.25 * px)
    y, x = (np.mgrid[:n, :n] + 0.5) / px - d * 1.25 / 2
    r = np.hypot(x, y)
    a = np.random.default_rng(abs(seed)).uniform(0, np.pi)
    u, v = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    if kind == "hex":
        q = np.maximum(np.abs(u), np.abs(u) * 0.5 + np.abs(v) * 0.866)
        slot = np.clip((0.25 * d - q) * px, 0, 1)
    elif kind == "slot":
        slot = np.clip((0.07 * d - np.abs(v)) * px, 0, 1)
    else:
        slot = np.clip(np.maximum(np.minimum(0.07 * d - np.abs(v), 0.30 * d - np.abs(u)), np.minimum(0.07 * d - np.abs(u), 0.30 * d - np.abs(v))) * px, 0, 1)
    gap = np.exp(-((r - d / 2) / (0.035 * d)) ** 2)
    h = (-0.25 * gap - 0.6 * slot) * d / 6
    al = np.clip((d * 0.56 - r) * px / 2, 0, 1)
    c = np.full((n, n, 3), 0.42, np.float32)
    c *= (1 - 0.85 * np.clip(gap + slot, 0, 1))[..., None]
    return dict(alpha=al.astype(np.float32), colour=c, height=ndimage.gaussian_filter(h, px * 0.03).astype(np.float32), rough=np.where(slot > 0.5, 0.8, 0.38).astype(np.float32), size=(d * 1.25, d * 1.25))


def rivet(d=4.0, px=10.0, rise=0.05):
    """Flush rivet: a ring that dirt has found and a dome one can feel, just."""
    n = int(d * 1.6 * px)
    y, x = (np.mgrid[:n, :n] + 0.5) / px - d * 0.8
    r = np.hypot(x, y)
    ring = np.exp(-((r - d / 2) / 0.22) ** 2)
    h = rise * np.clip(1 - (2 * r / d) ** 2, 0, 1) - 0.10 * ring
    return dict(alpha=(0.35 * ring).astype(np.float32), colour=np.array([0.05, 0.045, 0.04], np.float32), height=h.astype(np.float32), size=(d * 1.6, d * 1.6))
