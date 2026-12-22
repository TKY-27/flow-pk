"""Pictures on the vehicle page: lamps, plates, dials, cloth, badges and flat colours."""
from __future__ import annotations

import numpy as np

from .sheets import Art, flat, item, srgb

S = "sheet_vehicle"
for _name, _rgb, _rough, _metal in (
        ("black", (.018, .018, .019), .55, 0), ("gloss", (.010, .010, .011), .10, 0), ("silver", (.46, .47, .48), .36, 1), ("steel", (.11, .112, .115), .5, 0), ("cream", (.50, .48, .42), .42, 0),
        ("chrome", (.80, .80, .80), .10, 1), ("mirror", (.86, .87, .88), .04, 1), ("glass", (.013, .015, .016), .05, 0), ("bulb", (.85, .85, .82), .10, 0), ("amber", (.46, .15, .012), .10, 0),
        ("red", (.20, .010, .012), .09, 0), ("lining", (.17, .165, .15), .95, 0), ("trim", (.022, .023, .025), .78, 0), ("trim_brown", (.085, .062, .045), .78, 0), ("carpet", (.030, .030, .032), .98, 0),
        ("zinc", (.30, .30, .29), .5, 1), ("rusty", (.14, .062, .030), .9, 0), ("white", (.72, .72, .70), .28, 0), ("green", (.030, .13, .055), .3, 0), ("exhaust", (.12, .10, .085), .6, 1), ("vinyl", (.028, .027, .026), .45, 0),
        ("saddle", (.10, .055, .032), .5, 0), ("wood", (.30, .19, .10), .8, 0), ("yellow", (.62, .40, .03), .35, 0), ("grey", (.17, .175, .18), .6, 0), ("blue", (.03, .075, .16), .35, 0)):
    flat(S, "sw_" + _name, _rgb, _rough, _metal)

INK = np.array([.012, .012, .014])
PLATES = ["63·418·K", "27·905·C", "81·154·R", "14·760·M", "90·237·T", "38·612·L", "72·043·F", "55·881·P", "46·329·N", "19·574·V", "08·146·A", "67·390·S"]


def _plate(a: Art, text, yellow=False, two=False):
    a.mm = 520 / a.w if not two else 200 / a.w
    a.lay(np.ones((a.h, a.w)), srgb("#d9d6ca") if not yellow else srgb("#d2ac2f"), .32, 0, 0)
    frame = 1 - a.rect(5, 5, a.w - 5, a.h - 5, 7)
    a.lay(frame, (.50, .49, .46), None, None, 0)
    a.lay(a.rect(8, 8, a.w - 8, a.h - 8, 6) - a.rect(11, 11, a.w - 11, a.h - 11, 5), INK, .4, 0, .6)
    if two:
        l, r = text.split("·")[0], text[text.index("·") + 1:].replace("·", " ")
        m = np.maximum(a.text(l + " AV", a.w / 2, a.h * .30, a.h * .40), a.text(r, a.w / 2, a.h * .70, a.h * .46))
    else:
        band = a.rect(13, 13, 13 + a.h * .36, a.h - 13, 3)
        a.lay(band, srgb("#1d5a44"), .3)
        a.lay(a.text("AV", 13 + a.h * .18, a.h * .70, a.h * .22), (.7, .7, .66))
        a.lay(np.abs(np.hypot(a.x - 13 - a.h * .18, a.y - a.h * .36) - a.h * .085) < 1.4, (.7, .7, .66))
        m = a.text(text.replace("·", " · "), a.w * .56, a.h * .52, a.h * .92, spacing=1.5)
    a.lay(m, INK, .35, 0, 1.0)
    for x in (a.w * .16, a.w * .86):
        a.lay(a.disc(x if not two else a.w * (.2 if x < a.w / 2 else .8), a.h * .13 if not two else 14, 4), (.35, .35, .34), .4, 1)
    d = np.clip(.35 + .5 * a.noise(90, 4) + .5 * (1 - a.v) ** 3, 0, 1)
    a.rgb *= (1 - .38 * d)[..., None] * (1 - .05 * a.noise(6, 2, 3))[..., None]
    a.rough += .3 * d


for _i, _t in enumerate(PLATES):
    item(S, f"plate_{_i}", 400, 86, text=_t)(_plate)
for _i, _t in enumerate(("41·206·B", "77·918·D", "12·653·G")):
    item(S, f"plate_bike_{_i}", 150, 120, text=_t, two=True)(_plate)


def optic(a: Art, mask, rgb, kind, pitch=9.0):
    """Moulded lens: prisms or flutes on the inside, seen through a smooth face as brightness."""
    if kind == "flute":
        t = a.x / pitch % 1
        glow = .55 + .6 * np.abs(t - .5) * 2
    elif kind == "prism":
        t, q = a.x / pitch % 1 - .5, a.y / pitch % 1 - .5
        glow = .45 + 1.1 * np.maximum(np.abs(t), np.abs(q)) * (np.sign(t + q) * .35 + .75)
    elif kind == "ring":
        r = np.hypot(a.x - a.w * .5, a.y - a.h * .5) / pitch
        glow = .5 + .7 * np.abs(r % 1 - .5) * 2
    else:
        glow = np.ones((a.h, a.w))
    a.lay(mask, np.asarray(rgb)[None, None] * glow[..., None], .08, 0)


RED, AMBER, CLEAR = (.19, .011, .011), (.44, .135, .011), (.46, .46, .44)


def _cells(a: Art, cells, seam=4):
    """Fields of one lamp body in fractions of its picture: (x0, y0, x1, y1, colour, optic)."""
    a.mm = 1.2
    a.lay(np.ones((a.h, a.w)), (.02, .008, .008), .10, 0)
    for x0, y0, x1, y1, rgb, kind in cells:
        optic(a, a.rect(x0 * a.w + seam / 2, y0 * a.h + seam / 2, x1 * a.w - seam / 2, y1 * a.h - seam / 2, 3), rgb, kind)
    d = np.clip(a.noise(40, 3), 0, 1) * .25 + .25 * (1 - a.v) ** 4
    a.rgb = a.rgb * (1 - d[..., None]) + np.array([.16, .145, .12]) * d[..., None] * .8
    a.rough = a.rough + .35 * d


item(S, "tail_hatch", 112, 224, cells=[(0, 0, 1, .30, AMBER, "flute"), (0, .30, 1, .68, RED, "prism"), (0, .68, .56, 1, CLEAR, "flute"), (.56, .68, 1, 1, RED, "flute")])(_cells)
item(S, "tail_saloon", 256, 96, cells=[(0, 0, .30, .58, CLEAR, "flute"), (.30, 0, .72, .58, RED, "prism"), (.72, 0, 1, .58, AMBER, "flute"), (0, .58, .45, 1, RED, "flute"), (.45, .58, 1, 1, RED, "prism")])(_cells)
item(S, "tail_van", 84, 256, cells=[(0, 0, 1, .27, AMBER, "flute"), (0, .27, 1, .52, RED, "prism"), (0, .52, 1, .74, CLEAR, "flute"), (0, .74, 1, 1, RED, "flute")])(_cells)
item(S, "tail_lorry", 256, 84, cells=[(0, 0, .25, 1, CLEAR, "ring"), (.25, 0, .60, 1, RED, "prism"), (.60, 0, 1, 1, AMBER, "flute")])(_cells)
item(S, "tail_scooter", 128, 80, cells=[(0, 0, .24, 1, AMBER, "flute"), (.24, 0, .76, 1, RED, "prism"), (.76, 0, 1, 1, AMBER, "flute")])(_cells)
item(S, "indicator", 96, 48, cells=[(0, 0, 1, 1, AMBER, "flute")])(_cells)


@item(S, "headlamp", 192, 112)
def headlamp(a: Art):
    """Seen from too far for the real bowl behind the glass."""
    a.lay(np.ones((a.h, a.w)), (.40, .41, .42), .12, 1)
    r = np.hypot((a.x - a.w * .45) / a.h, (a.y - a.h * .5) / a.h)
    a.lay(np.clip((.44 - r) * 40, 0, 1), np.stack([.25 + .5 * np.clip(r * 2, 0, 1)] * 3, -1), .10, 1)
    a.lay(np.clip((.10 - r) * 40, 0, 1), (.7, .7, .66), .1, 0)
    a.lay(1 - a.rect(5, 5, a.w - 5, a.h - 5, 6), (.03, .03, .03), .4, 0)


@item(S, "flutes", 192, 112)
def flutes(a: Art):
    """Back of an old lamp glass: vertical flutes that spread the beam."""
    a.lay(np.ones((a.h, a.w)), (.62, .63, .64), .16, 1)
    a.mm = 1.2
    a.height = 1.1 * np.abs(np.sin(a.x / 9 * np.pi)) + .4 * a.noise(60, 2)


@item(S, "dials", 256, 80)
def dials(a: Art):
    a.lay(np.ones((a.h, a.w)), (.010, .010, .011), .35, 0)
    for cx, r, n, top in ((78, 34, 9, 240), (178, 34, 8, 240), (128, 15, 4, 120)):
        cy = 42
        for i in range(n * 2 + 1):
            t = np.radians(210 - i / (n * 2) * top)
            q = np.array([np.cos(t), -np.sin(t)])
            a.lay(a.lines([[(cx + q[0] * r * .80, cy + q[1] * r * .80), (cx + q[0] * r * .95, cy + q[1] * r * .95)]], 1.6 if i % 2 == 0 else .8), (.62, .62, .58))
        a.lay(a.lines([[(cx, cy), (cx - r * .66, cy + r * .42)]], 1.8), (.55, .10, .02))
        a.lay(a.disc(cx, cy, r * .13), (.02, .02, .02))
        a.lay(np.clip(1.2 - np.abs(np.hypot(a.x - cx, a.y - cy) - r * 1.04), 0, 1), (.12, .12, .12), .2)
    a.lay(a.text("km/h", 78, 58, 8), (.5, .5, .48))


def _cloth(a: Art, base, thread, kind):
    a.mm = 2.0
    base, thread = np.array(base), np.array(thread)
    weave = .5 + .5 * np.sin(a.x * 2.1) * np.sin(a.y * 2.1 + (a.x // 3) % 2)
    a.lay(np.ones((a.h, a.w)), base, .96, 0)
    if kind == "stripe":
        m = ((a.x / 28 % 1) < .10) | (np.abs(a.x / 28 % 1 - .22) < .03)
    elif kind == "fleck":
        m = a.noise(4, 1, 5) > .75
    else:
        m = ((a.x // 9 + a.y // 9) % 2 == 0) & ((a.x / 72 % 1 > .5) ^ (a.y / 72 % 1 > .5))
    a.lay(m * .75, thread)
    a.rgb *= (.78 + .35 * weave)[..., None] * (1 + .09 * a.noise(70, 3, 2))[..., None]
    a.height = weave * .35 + .5 * a.noise(80, 2, 9)


item(S, "seat_grey", 192, 192, base=(.030, .032, .036), thread=(.085, .09, .10), kind="stripe")(_cloth)
item(S, "seat_blue", 192, 192, base=(.022, .030, .046), thread=(.06, .07, .08), kind="check")(_cloth)
item(S, "seat_tan", 192, 192, base=(.085, .062, .042), thread=(.14, .11, .08), kind="fleck")(_cloth)


@item(S, "grille_mesh", 160, 80)
def grille_mesh(a: Art):
    a.mm = 2.5
    bars = np.clip(np.abs(a.y / 10 % 1 - .5) * 6 - 1.2, 0, 1)
    posts = np.clip(1.4 - np.abs(a.x / 40 % 1 - .5) * 40, 0, 1) * .8
    m = np.maximum(1 - bars, posts)
    a.lay(np.ones((a.h, a.w)), (.004, .004, .004), .8, 0)
    a.lay(m, (.035, .035, .037), .5, 0, 6)


@item(S, "taxi_sign", 224, 72)
def taxi_sign(a: Art):
    a.lay(np.ones((a.h, a.w)), srgb("#e6ddc2"), .28, 0)
    a.lay(a.text("TÁXI", a.w / 2, a.h * .52, 58, spacing=5), INK)
    a.rgb *= (1 - .15 * np.clip(a.noise(50, 3), 0, 1))[..., None]


@item(S, "taxi_door", 160, 64)
def taxi_door(a: Art):
    a.lay(np.ones((a.h, a.w)), (.55, .54, .50), .3, 0)
    a.lay(a.rect(3, 3, a.w - 3, a.h - 3, 5) - a.rect(6, 6, a.w - 6, a.h - 6, 4), INK)
    a.lay(a.text("ALVAR", a.w / 2, 19, 20, spacing=2), INK)
    a.lay(a.text("Nº 0418", a.w / 2, 43, 26), INK)


@item(S, "council_side", 640, 120)
def council_side(a: Art):
    """Service livery of the city council: a green band with the name of the department."""
    a.lay(np.ones((a.h, a.w)), (.70, .70, .68), .28, 0)
    a.lay(a.rect(-9, a.h * .58, a.w + 9, a.h * .92), srgb("#1f5c46"), .28)
    a.lay(a.rect(-9, a.h * .94, a.w + 9, a.h * .985), srgb("#b9952f"), .28)
    a.lay(a.text("CÂMARA MUNICIPAL DE ALVAR", 104, a.h * .24, 34, anchor="lm"), srgb("#1f3f35"))
    a.lay(a.text("Águas e Saneamento", 104, a.h * .47, 22, "Inter", anchor="lm"), srgb("#3a4a44"))
    a.lay(a.text("PIQUETE  24 h", a.w - 20, a.h * .75, 30, anchor="rm"), (.72, .72, .69))
    for r, c in ((38, "#1f5c46"), (33, "#dcd9cd"), (30, "#1f5c46")):
        a.lay(a.disc(52, 38, r), srgb(c))
    for i in range(3):  # the hill, the arches and the water of the municipal mark
        a.lay(np.clip(1.6 - np.abs(np.abs((a.x - 34 - i * 18)) ** 2 / 9 + a.y - 34), 0, 1) * (a.y < 46), (.72, .72, .68))
    a.lay(np.clip(1.5 - np.abs(a.y - 53 - 2 * np.sin(a.x / 5)), 0, 1) * a.disc(52, 38, 26), (.72, .72, .68))


@item(S, "lorry_side", 640, 160)
def lorry_side(a: Art):
    a.lay(np.ones((a.h, a.w)), (.52, .505, .455), .5, 0)
    a.lay(a.text("ABREU & FILHOS", a.w / 2, 52, 74, spacing=4), srgb("#274a63"))
    a.lay(a.text("MATERIAIS DE CONSTRUÇÃO · ALVAR", a.w / 2, 118, 30, spacing=2), srgb("#274a63"))
    a.rgb *= (1 - .22 * np.clip(a.noise(60, 4), 0, 1))[..., None]


@item(S, "van_side", 448, 128)
def van_side(a: Art):
    a.lay(np.ones((a.h, a.w)), (.72, .72, .70), .28, 0)
    a.lay(a.text("Padaria Aurora", a.w / 2, 50, 66, "PlayfairDisplay"), srgb("#6b4a2a"))
    a.lay(a.text("PÃO QUENTE DESDE 1961", a.w / 2, 100, 24, spacing=2), srgb("#6b4a2a"))


@item(S, "sticker", 48, 48)
def sticker(a: Art):
    """Inspection disc behind the windscreen."""
    a.lay(np.ones((a.h, a.w)), srgb("#d8d4c4"), .5, 0)
    a.lay(a.rect(3, 3, 45, 15), srgb("#2c6b4f"))
    a.lay(a.text("2026", 24, 30, 20), INK)
    for y in (40, 44):
        a.lay(a.lines([[(8, y), (40, y)]], 1.2), (.2, .2, .2))


@item(S, "panel_grey", 160, 160)
def panel_grey(a: Art):
    """Hard moulded plastic of a door card, with grain."""
    a.mm = 2
    a.lay(np.ones((a.h, a.w)), (.075, .078, .083), .74, 0)
    a.height = .12 * a.noise(2.2, 2) + .5 * a.noise(60, 2)
    a.rgb *= (1 + .10 * a.noise(50, 3))[..., None]


@item(S, "speedo", 80, 80)
def speedo(a: Art):
    a.lay(np.ones((a.h, a.w)), (.012, .012, .013), .15, 0)
    for i in range(13):
        t = np.radians(220 - i * 22)
        q = np.array([np.cos(t), -np.sin(t)])
        a.lay(a.lines([[(40 + q[0] * 27, 40 + q[1] * 27), (40 + q[0] * 34, 40 + q[1] * 34)]], 2), (.65, .65, .6))
    a.lay(a.lines([[(40, 40), (22, 54)]], 2.4), (.6, .12, .02))


@item(S, "tread", 256, 64)
def tread(a: Art):
    """Tyre surface: blocks between grooves, polished in the middle."""
    a.mm = 3
    g = np.maximum(np.clip(1.6 - np.abs(a.y / 16 % 1 - .5) * 16, 0, 1), np.clip(1.4 - np.abs((a.x + a.y * .5) / 12 % 1 - .5) * 12, 0, 1) * .7)
    a.lay(np.ones((a.h, a.w)), (.040, .040, .041), .82, 0, 5)
    a.lay(g, (.012, .012, .012), .95, 0, 0)
