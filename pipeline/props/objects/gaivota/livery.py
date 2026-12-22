"""Paint, seams, rivets, placards and dirt of Gaivota."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from textures.core import smooth
from textures.signs import font

from ...kit import paint as pt
from ...kit.atlas import Stamp
from ...kit.paint import base, dust, enamel, fabric, grime, over, plain, polymer, rubber, scratches, steel, tone, worn
from . import shape as k

WHITE, ORANGE, NAVY = np.array([.70, .695, .675]), np.array([.735, .165, .012]), np.array([.010, .024, .070])


def sweep(y):
    """Height in metres where white meets orange, rising towards the tail like a wing at the top of its beat."""
    return np.interp(y, [-6.9, -5.6, -4.2, -2.6, -1.5, -.6, .4, 1.3, 2.2, 2.8], [2.6, 2.20, 1.98, 1.72, 1.36, 1.10, .985, .965, 1.02, 1.10])


def livery(t):
    y, z = t.w[:, 1] / 1000, t.w[:, 2] / 1000
    h = sweep(y)
    c = np.where((z < h)[:, None], ORANGE, WHITE)
    # A navy line under the white, tapering out over the cabin.
    wide = np.interp(y, [-6.9, -4, -1, 1.8, 2.8], [.10, .085, .055, .030, .010])
    c = np.where(((z > h - wide) & (z < h))[:, None], NAVY, c)
    tail = (y < -5.45) & (z > 2.06)  # the fin is white, its leading edge and top orange
    fin = y + (z - 2.05) * .60 < -5.92
    c = np.where((tail & fin)[:, None], WHITE, np.where(tail[:, None], ORANGE, c))
    c = np.where(((z > 2.93) & (y < -5.9))[:, None], NAVY, c)
    # Black in front of the screen, so that the nose does not dazzle.
    glare = (y > 2.17) & (z > 1.085 + .0 * y) & (np.abs(t.w[:, 0]) < 330)
    return np.where(glare[:, None], np.array([.018, .018, .019]), c).astype(np.float32)


def painted(t):
    """Two-pack paint over filler and aluminium, washed often, sandblasted in front, sooted behind the exhausts."""
    r = enamel(livery, rough=.20, wear=.20, dirt=.45, primer=(.33, .36, .24), under=(.50, .50, .50))(t)
    y, z = t.w[:, 1] / 1000, t.w[:, 2] / 1000
    r["rough"] += .10 * smooth(-.2, .7, t.noise(260, 4, 3))
    # Soot trail along the cowling and the boom.
    trail = np.exp(-((z - 2.30 + .05 * (y + 1.9)) / (.10 + .05 * np.clip(-1.9 - y, 0, 4))) ** 2) * smooth(-1.85, -2.1, y) * np.clip(1 - (-2.0 - y) / 3.6, 0, 1) * (np.abs(t.w[:, 0]) > 25)
    over(r, trail * (.50 + .28 * t.noise(120, 4, 61)), (.035, .032, .030), .62)
    # Grit chips on everything that meets the air first.
    front = np.clip(t.n[:, 1] - .25, 0, 1)
    chips = smooth(.60, .68, t.noise(11, 3, 71)) * smooth(-.1, .5, t.noise(160, 2, 72)) * front
    over(r, chips, (.42, .43, .36), .6)
    # Rain and wash water leave the belly last.
    belly = smooth(-.3, -.95, t.n[:, 2])
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 9.0, 1.0])
    over(r, belly * smooth(.0, .7, q.noise(32, 4, 81)) * .45, (.06, .05, .04), .6)
    streak = t.sub(slice(None)); streak.p = t.p / np.array([1.0, 1.0, 16.0])
    over(r, .16 * smooth(.25, .8, streak.noise(9, 3, 82)) * np.clip(1 - np.abs(t.n[:, 2]) * 1.4, 0, 1), (.20, .18, .15), .5)
    return over(r, dust(t, .16), (.34, .31, .27), .75)


# --- the drawing laid over each side ------------------------------------------------------------------------------------

class Sheet:
    """A side elevation at `px` pixels per metre: seams, rivets and lettering, drawn once and projected."""

    def __init__(self, y0, y1, z0, z1, px=620):
        self.y0, self.z0, self.px = y0, z0, px
        self.w, self.h = int((y1 - y0) * px), int((z1 - z0) * px)
        self.size = ((y1 - y0) * 1000, (z1 - z0) * 1000)
        self.centre = ((y0 + y1) / 2, (z0 + z1) / 2)
        self.groove = Image.new("L", (self.w, self.h), 0)
        self.bump = Image.new("L", (self.w, self.h), 0)
        self.ink = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        self.flip = False

    def xy(self, y, z):
        """Forward is right on the starboard side and left on port; the flag mirrors for port."""
        x = (y - self.y0) * self.px
        return (self.w - x if self.flip else x, self.h - (z - self.z0) * self.px)

    def seam(self, pts, w=2.0, d=150, rivets=0.0, close=False, off=.011):
        """Joint `w` mm wide, with a row of flush rivets each `rivets` metres on either side."""
        p = np.asarray(pts, float)
        if close:
            p = np.vstack([p, p[:1]])
        q = [self.xy(a, b) for a, b in p]
        ImageDraw.Draw(self.groove).line(q, fill=d, width=max(1, round(w * self.px / 1000)), joint="curve")
        if rivets:
            for a, b in zip(p[:-1], p[1:]):
                L = np.linalg.norm(b - a)
                n = np.array([-(b - a)[1], (b - a)[0]]) / max(L, 1e-9)
                for s_ in np.arange(rivets / 2, L, rivets):
                    for sg in (1, -1):
                        self.rivet(*(a + (b - a) * s_ / L + n * sg * off))

    def rivet(self, y, z, r=2.2):
        x, v = self.xy(y, z)
        e = r * self.px / 1000
        ImageDraw.Draw(self.bump).ellipse((x - e, v - e, x + e, v + e), fill=200)

    def box(self, y, z, w, h, r=.02, screws=0.0, hinge=False):
        """Access panel, centre and size in metres."""
        a, b = self.xy(y - w / 2, z + h / 2), self.xy(y + w / 2, z - h / 2)
        d = ImageDraw.Draw(self.groove)
        d.rounded_rectangle((min(a[0], b[0]), a[1], max(a[0], b[0]), b[1]), r * self.px, outline=150, width=max(1, round(.002 * self.px)))
        if screws:
            i = .012
            for s_ in np.arange(-w / 2 + i, w / 2, screws):
                self.rivet(y + s_, z + h / 2 - i, 3); self.rivet(y + s_, z - h / 2 + i, 3)
            for s_ in np.arange(-h / 2 + i, h / 2, screws):
                self.rivet(y - w / 2 + i, z + s_, 3); self.rivet(y + w / 2 - i, z + s_, 3)
        if hinge:
            for s_ in (-.3, .3):
                self.seam([(y + s_ * w - .025, z + h / 2 + .006), (y + s_ * w + .025, z + h / 2 + .006)], 9, 90)

    def text(self, s, y, z, cap, face="Inter", weight=700, ink=(.01, .02, .06), anchor="mm", track=0.0, lean=0.0):
        f = font(face, cap * self.px * 1.375, weight)
        im = Image.new("L", (int(f.getlength(s) + (track * self.px) * len(s)) + 40, int(cap * self.px * 2.2)), 0)
        d, x = ImageDraw.Draw(im), 20.0
        for ch in s:
            d.text((x, im.height / 2), ch, font=f, fill=255, anchor="lm")
            x += f.getlength(ch) + track * self.px
        if lean:
            im = im.transform(im.size, Image.AFFINE, (1, lean, -lean * im.height / 2, 0, 1, 0), Image.BICUBIC)
        X, Y = self.xy(y, z)
        X -= {"m": im.width / 2, "l": 20, "r": im.width - 20}[anchor[0]]
        self.ink.alpha_composite(Image.merge("RGBA", (*[Image.new("L", im.size, int(np.sqrt(c) * 255)) for c in ink], im)), (int(max(X, 0)), int(max(Y - im.height / 2, 0))))

    def stamp(self, **kw):
        g, b = np.asarray(self.groove, np.float32) / 255, np.asarray(self.bump, np.float32) / 255
        g, b = ndimage.gaussian_filter(g, .6), ndimage.gaussian_filter(b, .8)
        ink = np.asarray(self.ink, np.float32) / 255
        ring = np.clip(ndimage.gaussian_filter(b, 1.6) - b * .8, 0, 1)
        dark = np.clip(g * 1.1 + ring * .22, 0, 1)
        a = np.maximum(ink[..., 3], dark)
        c = np.where((dark > ink[..., 3])[..., None], np.array([.030, .028, .026], np.float32), ink[..., :3] ** 2)
        return dict(alpha=a, colour=c.astype(np.float32), height=(-.8 * g + .10 * b).astype(np.float32), size=self.size, **kw)


def mark(sh, y, z, s):
    """The service's badge: a gull made of two strokes over three lines of water, in a ring."""
    n = int(s * sh.px)
    im = Image.new("RGBA", (n * 4, n * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n * 4 / 100
    navy, white, orange = tuple(int(np.sqrt(c) * 255) for c in NAVY), (236, 235, 231), tuple(int(np.sqrt(c) * 255) for c in ORANGE)
    d.ellipse((1 * u, 1 * u, 99 * u, 99 * u), fill=(*white, 255))
    d.ellipse((5 * u, 5 * u, 95 * u, 95 * u), fill=(*navy, 255))
    wing = lambda f: [(50 + f * a, b) for a, b in ((0, 52), (6, 44), (14, 34), (25, 29), (38, 31), (28, 34), (20, 40), (13, 50), (5, 60), (0, 62))]
    for f in (1, -1):
        d.polygon([(a * u, b * u) for a, b in wing(f)], fill=(*white, 255))
    for i in range(3):
        w = [(x * u, (71 + 6.5 * i + 1.8 * np.sin(x / 5.2 + i)) * u) for x in np.linspace(26 + 5 * i, 74 - 5 * i, 40)]
        d.line(w, fill=(*(orange if i == 1 else white), 255), width=int(2.4 * u), joint="curve")
    X, Y = sh.xy(y, z)
    sh.ink.alpha_composite(im.resize((n, n), Image.LANCZOS), (int(X - n / 2), int(Y - n / 2)))


def flank(port):
    sh = Sheet(-7.0, 2.85, .42, 3.15)
    sh.flip = port
    # Frames of the pod: the real joints are cut in the skin; these are doublers and hatches.
    sh.seam([(-.62, .55), (-.60, 1.16)], rivets=.03)
    sh.seam([(-1.32, .66), (-1.32, 1.98)], 1.5, rivets=.028)
    sh.seam([(1.10, .53), (1.10, .68)], rivets=.03)
    sh.seam([(2.3, .72), (2.3, 1.08)], 1.5, rivets=.03)
    sh.seam([(-2.44, 1.30), (-2.44, 2.02)], 1.0, rivets=.022)
    sh.seam([(-2.56, 1.33), (-2.56, 2.02)], 1.0, rivets=.022)
    for y in (-3.35, -4.25, -5.10):
        sh.seam([(y, 1.45), (y, 2.0)], 1.6, rivets=.024)
    sh.seam([(-2.56, 1.985), (-5.5, 1.99)], 1.0, 70, rivets=.045)
    # Cowling doors.
    for y in (.70, -.05, -.98, -1.52):
        sh.seam([(y, 2.05), (y - .02, 2.50)], 2.4)
    sh.seam([(.95, 2.070), (-2.55, 2.062)], 5, 235)
    sh.seam([(.70, 2.415), (-.5, 2.455), (-1.52, 2.40)], 1.6, 110)
    for y in (.45, -.35, -.72, -1.22):
        sh.box(y, 2.125, .055, .034, .008)
    # Hatches.
    sh.box(-1.62, 1.55, .34, .30, .03, screws=.055)
    sh.box(-.86, .86, .22, .24, .025, hinge=True)
    sh.box(1.72, .67, .30, .10, .02, screws=.05)
    sh.box(-3.0, 1.75, .20, .14, .02, screws=.045)
    # Fuel filler on the starboard side, ground power on the port side.
    if port:
        sh.box(-.90, 1.44, .15, .15, .02, hinge=True)
        sh.text("28 V CC", -.90, 1.345, .013); sh.text("TOMADA EXTERNA  EXTERNAL POWER", -.90, 1.325, .008, weight=600)
    else:
        X, Y = sh.xy(-.90, 1.44)
        for r, w in ((.075, 2), (.052, 3)):
            e = r * sh.px
            ImageDraw.Draw(sh.groove).ellipse((X - e, Y - e, X + e, Y + e), outline=170, width=w)
        sh.text("JET A-1", -.90, 1.345, .016); sh.text("560 L   COMBUSTÍVEL  FUEL", -.90, 1.322, .009, weight=600)
    # Lettering.
    sh.text("SALVAMENTO", -2.02 if not port else -2.02, 1.735, .125, weight=800, ink=NAVY, track=.006, lean=.10)
    sh.text("RESCUE", -1.52, 1.62, .040, weight=700, ink=NAVY, track=.010, lean=.10) if False else None
    sh.text("AL-SGV", -4.12, 1.83, .150, weight=800, ink=(.80, .79, .77), track=.012)
    sh.text("GAIVOTA", .16, 2.27, .085, weight=700, ink=NAVY, track=.016, lean=.10)
    sh.text("SERVIÇO CIVIL DE SALVAMENTO DE ALVAR", .30, .845, .036, weight=600, ink=(.80, .79, .77), track=.003)
    sh.text("ALVAR CIVIL RESCUE SERVICE", .30, .790, .022, weight=500, ink=(.80, .79, .77), track=.003)
    mark(sh, -6.27 if port else -6.27, 2.42 if False else 2.30, .24)
    # Placards a hand would look for.
    for y, z, s in ((1.27, .955, "PUXAR  PULL"), (.90, .955, "ABRIR  OPEN"), (-1.62, 1.375, "ACESSO CONTROLOS  CONTROL ACCESS"), (.33, 2.115, "NÃO PISAR  NO STEP"), (-5.78, 2.02, "PERIGO ROTOR  DANGER ROTOR"), (-.86, .725, "BATERIA  BATTERY 24 V")):
        sh.text(s, y, z, .0105 if z != 2.02 else .020, weight=700, ink=(.62, .02, .01) if "PERIGO" in s else (.012, .012, .014))
    # Arrow beside the tail rotor.
    for i in range(4):
        y = -4.72 - i * .085
        a = [sh.xy(y, 1.93), sh.xy(y - .045, 1.86), sh.xy(y, 1.79), sh.xy(y - .03, 1.79), sh.xy(y - .075, 1.86), sh.xy(y - .03, 1.93)]
        ImageDraw.Draw(sh.ink).polygon(a, fill=(205, 60, 30, 255))
    return sh.stamp()


def roof():
    """Plan view: seams of the cowling top and the walkway."""
    sh = Sheet(-7.0, 2.85, -.95, .95)
    for y in (.70, -.05, -.98, -1.52):
        sh.seam([(y, -.6), (y, .6)], 2.4)
    for x in (.33, -.33):
        sh.seam([(1.0, x), (-.05, x), (-1.52, x), (-2.3, x * .6)], 1.8, 120)
    for y in (-3.35, -4.25, -5.10):
        sh.seam([(y, -.2), (y, .2)], 1.4)
    for s_ in (1, -1):
        sh.box(-.52, .47 * s_, .16, .10, .015, screws=.05)
    return sh.stamp()


def belly():
    sh = Sheet(-3.0, 2.85, -.95, .95)
    sh.seam([(2.2, .0), (-1.4, .0)], 1.6, 110, rivets=.035)
    for y in (1.75, 1.10, .55, -.05, -.55, -1.10):
        sh.seam([(y, -.62), (y, .62)], 1.6, rivets=.032)
    for y, x, w, h in ((.82, .24, .30, .26), (.25, -.24, .34, .26), (-.30, .24, .34, .26), (-.82, -.02, .3, .34)):
        sh.box(y, x, w, h, .02, screws=.045)
    sh.text("GANCHO MÁX. 900 kg  HOOK MAX 900 kg", .1, .02, .016)
    return sh.stamp()


def stamps(m):
    c = lambda sh, x: (x, (sh["size"][0] / 2 - 7000), 0)
    for port in (False, True):
        d = flank(port)
        at = np.array([0, (-7.0 + 2.85) / 2, (.42 + 3.15) / 2]) * 1000
        m.stamps.append(Stamp(at, (-1 if port else 1, 0, 0), (0, 0, 1), depth=3000, facing=.30, parts=SKINNED, **d))
    # In plan the drawing's right is the nose, so its up axis is the port side seen from above.
    r = roof()
    m.stamps.append(Stamp((0, (-7.0 + 2.85) / 2 * 1000, 2500), (0, 0, 1), (-1, 0, 0), depth=560, facing=.62, parts=SKINNED, **r))
    b = belly()
    m.stamps.append(Stamp((0, (-3.0 + 2.85) / 2 * 1000, 500), (0, 0, -1), (1, 0, 0), depth=260, facing=.62, parts=SKINNED, **b))


SKINNED = ["skin", "door", "boom", "cowl", "fin", "endplate", "stabiliser", "spine", "mast_fairing"]


def exhaust(t):
    r = steel((.34, .29, .25), .42)(t)
    y = t.w[:, 1] / 1000
    heat = smooth(-1.45, -1.9, y)
    over(r, heat * (.6 + .4 * t.noise(60, 4, 5)), (.20, .13, .10), .55)
    over(r, .5 * smooth(.2, .7, t.noise(45, 3, 6)) * heat, (.10, .12, .20), .40)
    return over(r, smooth(-1.86, -1.95, y) * .8, (.03, .028, .026), .8)


def skid_paint(t):
    r = enamel((.030, .031, .033), rough=.44, wear=.44, dirt=.5)(t)
    under = smooth(35, 8, t.w[:, 2])
    over(r, under * smooth(-.4, .5, t.noise(24, 4, 9)), (.44, .43, .42), .36, 1.0)
    return over(r, dust(t, .35), (.36, .33, .28), .9)


def tread(t):
    """Non-slip board: coarse grit in paint, polished where boots land."""
    top = t.n[:, 2] > .6
    g = np.where(top, np.abs(t.noise(3.2, 2, 1)), 0)
    r = base(t, (.028, .028, .029), .86, 0, .55 * g)
    foot = np.exp(-((t.w[:, 1] - 80) / 260) ** 2) * top
    over(r, foot * smooth(.1, .6, t.noise(50, 4, 3) + .3) * .7, (.16, .155, .15), .5)
    over(r, worn(t, .4, 8), (.45, .44, .43), .4, 1.0)
    return over(r, dust(t, .4), (.36, .33, .28), .92)


def mesh_wire(t):
    """Woven wire over an intake, too fine to model."""
    u, v = t.p[:, 0] / 7.0, t.p[:, 1] / 7.0
    line = np.minimum(np.abs(u - np.round(u)), np.abs(v - np.round(v)))
    w = smooth(.17, .11, line)
    r = base(t, (.006, .006, .007), .9, 0, 1.2 * w)
    return over(r, w, (.30, .295, .29), .45, 1.0)


def paints():
    lens = lambda c: plain(c, .08, 0, .05)
    return dict(paint=painted, frit=plain((.008, .008, .009), .16, 0, .1), seal=rubber((.016, .016, .017), .72), seal_in=rubber((.030, .030, .032), .75), trim=polymer((.30, .305, .30), .02, .55, 1.4, .2),
                handle=enamel((.05, .05, .052), .4, wear=.45), rail=steel((.50, .50, .49), .36, 1), exhaust=exhaust, soot=plain((.012, .011, .010), .95), steel_dark=steel((.16, .16, .165), .45), steel=steel(), mesh=mesh_wire,
                gearbox=enamel((.22, .23, .235), .45, wear=.3, dirt=.8), skid=skid_paint, clamp=enamel((.030, .031, .033), .46, wear=.4, dirt=.8), shoe=steel((.36, .35, .34), .42, 1), tread=tread, boot=rubber((.022, .022, .023), .8),
                aerial=plain((.03, .03, .032), .4), lens_red=lens((.35, .008, .006)), lens_green=lens((.01, .22, .05)), lens_clear=lens((.62, .62, .60)))
