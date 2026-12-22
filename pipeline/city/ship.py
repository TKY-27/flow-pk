"""The ferry São Brandão and quay crane 3 as they are seen: hull, deck paint, timber, lettering, machinery.

What a body meets is built by `backdrop.ferry` and `backdrop.portal_crane` into the chunk `mole_harbour`, and the navigation map
is made from it. This chunk has no collision. So whatever is added here lies flat, or out of reach, or inside those shapes.
"""
from __future__ import annotations

import functools

import numpy as np
import shapely
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

from geo import shapes as g
from geo.mesh import MAT, NO_CHART, PIPELINE, Builder

from . import kit, props
from .backdrop import ferry
from .kit import BARK, CLEAR, COLOUR, DARK, DECK, ENAMEL, FABRIC, GALV, RUST, UP, WHITE

GRIT, POLYMER = MAT["bitumen_mineral"], MAT["polymer_black"]
#: Places in the tint table of `paint_colour`.
NAVY, GREEN, OCHRE, CHARCOAL, GREY, OXIDE = 0.15, 0.35, 0.55, 0.75, 0.85, 0.95
#: The ferry's decks, as in `backdrop.ferry`, and her hull.
MAIN, PROM, BOAT, ROOF = 5.2, 8.05, 10.9, 13.7
LENGTH, BEAM, DEPTH = 78.0, 13.0, 5.5


# --- small things ------------------------------------------------------------------------------------------------------------
@functools.cache
def _glyphs(text, face="BarlowCondensed-SemiBold"):
    """A line of lettering cut from plate: points, centred, capitals one unit high, and triangles."""
    font = FontProperties(fname=str(PIPELINE / "textures/fonts" / f"{face}.ttf"))
    outline = lambda t: TextPath((0, 0), t, size=100, prop=font)
    shape = shapely.Polygon()
    for ring in outline(text).to_polygons(closed_only=True):
        shape = shape.symmetric_difference(shapely.make_valid(shapely.Polygon(ring).simplify(0.6)))
    P, F = g.triangulate(shape)
    return (P - (np.mean(shape.bounds[::2]), 0)) / outline("H").get_extents().height, F


def letters(b, text, h, place, mat, el=None, lods=(0, 1)):
    """`place` turns metres to the right and up into points and normals."""
    P, F = _glyphs(text)
    Q, N = place(P[:, 0] * h, P[:, 1] * h)
    b.put(Q + 0.012 * N, N, P * h, F, mat, lods, el=el)


def plane(o, right, n):
    return lambda s, z: (np.asarray(o, float) + s[:, None] * np.asarray(right, float) + z[:, None] * UP, np.broadcast_to(np.asarray(n, float), (len(s), 3)))


def ridge(b, P, n, mat, el=None, w=0.026, h=0.005, lods=(0,)):
    """A weld bead or a clinker edge along points on a surface."""
    P = np.asarray(P, float)
    n = np.broadcast_to(np.asarray(n, float), P.shape)
    d = np.gradient(P, axis=0)
    s = g.unit(np.cross(n, d))
    m, k = len(P), np.arange(len(P) - 1)
    V = np.concatenate([P - s * w / 2 + n * 0.0005, P + n * h, P + n * h, P + s * w / 2 + n * 0.0005])
    N = np.concatenate([g.unit(n - 0.5 * s)] * 2 + [g.unit(n + 0.5 * s)] * 2)
    F = np.concatenate([np.stack([a + k, a + k + 1, a + m + k + 1], 1) for a in (0, 2 * m)] + [np.stack([a + k, a + m + k + 1, a + m + k], 1) for a in (0, 2 * m)])
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    b.put(V, N, np.stack([np.tile(along, 4), np.repeat([0, 1, 1, 2], m) * w / 2], 1), F, mat, lods, el=el)


def disc(b, c, n, r, mat, el=None, sides=14, lods=(0, 1)):
    n = g.unit(np.asarray(n, float))
    u = g.unit(np.cross(n, UP if abs(n[2]) < 0.9 else (1.0, 0, 0)))
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)[:, None]
    q = np.cos(a) * u + np.sin(a) * np.cross(n, u)
    b.put(np.asarray(c, float) + np.concatenate([q * r, [0 * u]]), n, np.concatenate([np.hstack([np.cos(a), np.sin(a)]) * r, [[0, 0]]]),
          [(i, (i + 1) % sides, sides) for i in range(sides)], mat, lods, el=el)


def sheave(b, c, r, w, mat=DARK, along="x", lods=(0, 1)):
    """Grooved wheel; `along` is its axle."""
    R = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]]) if along == "y" else np.array([[0, 0, 1.0], [0, 1.0, 0], [-1.0, 0, 0]])
    with b.at(*c, R=R):
        g.lathe(b, [(0, -w), (r, -w), (r, -0.7 * w), (0.84 * r, 0), (r, 0.7 * w), (r, w), (0, w)], mat, sides=18, lods=lods, flat=0.004)


def blob(rng, x, y, r, stretch=1.0, yaw=0.0):
    """Outline of a worn or rusted patch."""
    a = np.linspace(0, 2 * np.pi, 15, endpoint=False)
    q = r * (1 + sum(rng.normal() * 0.17 / k**0.5 * np.cos(k * a + rng.uniform(0, 6.3)) for k in (2, 3, 5)))
    c, s = np.cos(yaw), np.sin(yaw)
    u, v = q * np.cos(a) * stretch, q * np.sin(a)
    return shapely.make_valid(shapely.Polygon(np.column_stack([x + u * c - v * s, y + u * s + v * c])))


def runs(b, rng, p, n, up, w, h, opacity=0.8, kind="rust_weep"):
    """What runs from `p` down a wall, or across a deck towards its edge: rust from a fitting, or `leak`, the dirt of an edge."""
    p, n, up = (np.asarray(v, float) for v in (p, n, up))
    up = g.unit(up - n * (up @ n))
    if kind == "rust_weep":  # only the upper quarter of the picture is strong
        w, opacity = 1.6 * w, min(1.0, 1.4 * opacity)
    b.decal(f"{kind}_{'abcd'[int(rng.integers(4))]}", p - up * h / 2 + n * 0.008, n, up, (w, h), opacity, bool(rng.random() < 0.5))


def areas(shape):
    """Only what has an area: cutting polygons leaves stray lines."""
    return shapely.unary_union([p for p in shapely.get_parts(shape) if p.geom_type == "Polygon" and p.area > 0.004])


def flakes(b, rng, z, spots, spread=0.22):
    """Where paint has come off in chips, down to primer or rust: a loose cluster at each spot."""
    for x, y in spots:
        for _ in range(int(rng.integers(3, 9))):
            a = np.linspace(0, 2 * np.pi, 5, endpoint=False) + rng.uniform(0, 1)
            r = rng.lognormal(-3.5, 0.55) * rng.uniform(0.6, 1.4, 5)
            c = np.array([x + rng.normal() * spread, y + rng.normal() * spread, z + 0.0015])
            q = c + np.column_stack([1.5 * r * np.cos(a), r * np.sin(a), 0 * a])
            mat, el = (RUST, None) if rng.random() < 0.6 else (COLOUR, GREY)
            b.put(np.concatenate([q, [c]]), UP, np.concatenate([q, [c]])[:, :2], [(i, (i + 1) % 5, 5) for i in range(5)], mat, (0,), el=el)


def stains(b, rng, z, area, n):
    """Tide marks of puddles that dried on the paint."""
    x0, y0, x1, y1 = area.bounds
    while n:
        x, y, k = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(1.4, 3.2)
        if area.buffer(-k / 2).contains(shapely.Point(x, y)):
            b.decal(f"puddle_stain_{'abc'[int(rng.integers(3))]}", (x, y, z + 0.004), UP, (0, 1, 0), (k, k), rng.uniform(0.45, 0.9), bool(rng.random() < 0.5))
            n -= 1


def field(b, z, area, paint, zones=(), rust=(), seams=(2.4, 6.0)):
    """A painted steel deck. `zones` (polygon, material, tint, yaw) are laid first, then come rusted patches, and the paint fills
    the rest: no surface lies on another. Patches exist at the finest level only."""
    rest = area
    for poly, mat, el, yaw in zones:
        here = areas(poly.intersection(rest))
        g.floor(b, here, mat, z, cell=0, band=0, el=el, yaw=yaw)
        rest = areas(rest.difference(here))
    taken = areas(shapely.unary_union(list(rust)).intersection(rest.buffer(-0.08)))
    x0, y0, x1, y1 = rest.bounds
    one = b.chart(x1 - x0, y1 - y0)
    with b._muted(chart=lambda *a: one):  # the same light for every level
        g.floor(b, areas(rest.difference(taken)), COLOUR, z, cell=5.0, band=0.0, lods=(0,), el=paint)
        g.floor(b, rest, COLOUR, z, cell=0, band=0, lods=(1, 2), el=paint)
    if not taken.is_empty:
        g.floor(b, taken, RUST, z, cell=0, band=0, lods=(0,))
    clear = rest.difference(taken).buffer(-0.03)
    lines = [shapely.LineString([(x0, y), (x1, y)]) for y in np.arange(y0 + seams[0] / 2, y1, seams[0])]
    lines += [shapely.LineString([(x, y0), (x, y1)]) for x in np.arange(x0 + seams[1] / 2, x1, seams[1])]
    for part in shapely.get_parts(shapely.unary_union(lines).intersection(clear)):
        if part.length > 0.3:
            ridge(b, [(*q, z) for q in part.coords], UP, COLOUR, paint, w=0.03, h=0.004)


def plate(b, poly, z0, z1, side, under):
    """Edge and soffit of a deck whose top is a `field`."""
    poly = shapely.geometry.polygon.orient(poly)
    g.floor(b, poly, under, z0, 5.0, 0.35, down=True)
    pts = np.asarray(poly.exterior.coords)[:-1]
    h = z1 - z0  # corners of a tall edge lie under its flanges, and a dark corner would darken the whole side
    g.sweep(b, [(0, 0), (0, 0.16), (0, h - 0.16), (0, h)] if h > 1 else [(0, 0), (0, h)], np.column_stack([pts, np.full(len(pts), z0)]), side, closed=True, prof_closed=False)


# --- the ferry ---------------------------------------------------------------------------------------------------------------
def _half(u):
    """Half breadth at the deck from stern (0) to bow (1): straight between the fifteen frames of the shape below."""
    k = np.linspace(0, 1, 15)
    w = BEAM / 2 * np.where(k < 0.68, np.minimum(1.0, 0.93 + k), np.sqrt(np.clip(1 - ((k - 0.68) / 0.32) ** 2, 0, 1)))
    w[-1] = 0.02
    return np.interp(u, k, w)


def skin(u, z, side):
    """Points of the hull: raked at both ends, narrowing towards the keel."""
    u, z = np.broadcast_arrays(np.asarray(u, float), np.asarray(z, float))
    sheer = DEPTH * (0.78 + 0.22 * u**2)
    k = np.clip((sheer - z) / (sheer + 0.35), 0, 1)
    t = np.clip((5.0 - z) / 2.6, 0, 1)
    t = t * t * (3 - 2 * t)
    x = (u - 0.5) * LENGTH * (1 + t * (0.96 - 0.05 * k - 1))
    y = _half(u) * (0.97 + t * (1 - 0.32 * k - 0.97))
    return np.stack([x, side * y, z], -1)


def normal(u, z, side):
    u, z = np.broadcast_arrays(np.asarray(u, float), np.asarray(z, float))
    along = skin(np.minimum(u + 0.01, 1), z, side) - skin(np.maximum(u - 0.01, 0), z, side)
    up = skin(u, z + 0.05, side) - skin(u, z - 0.05, side)
    return g.unit(np.cross(up, along) * side)


def on_hull(x0, side, z0):
    """For `letters`: to the right as one looks at that side from the water."""
    def place(s, z):
        x, h = x0 + side * -s, z0 + z
        u = x / LENGTH + 0.5
        for _ in range(8):
            u = np.clip(u + (x - skin(u, h, side)[..., 0]) / LENGTH, 0, 1)
        return skin(u, h, side), normal(u, h, side)
    return place


def shell(b, rng):
    """Plating in strakes: navy sheer, white sides, a dark line at the water and oxide below. No row of points lies under the
    rubbing strake, where it would be dark and shade the plates in triangles."""
    fine = np.unique(np.r_[np.linspace(0, 0.68, 70), 0.68 + 0.32 * np.sin(np.linspace(0, np.pi / 2, 30))])
    coarse = np.linspace(0, 1, 15)
    for top, foot, mat, el, rows in ((5.2, 4.3, COLOUR, NAVY, (4.3, 5.2)), (4.3, 0.9, ENAMEL, 0.4, (0.9, 2.1, 3.3, 4.3)),
                                     (0.9, 0.5, COLOUR, CHARCOAL, (0.5, 0.9)), (0.5, -0.35, COLOUR, OXIDE, (-0.35, 0.5))):
        for side in (-1, 1):
            chart = b.chart(LENGTH, top - foot)
            for lods, U in (((0,), fine), ((1, 2), coarse)):
                Z = np.array(rows if lods == (0,) else (foot, top))
                u, z = np.meshgrid(U, Z, indexing="ij")
                P, N = skin(u, z, side), normal(u, z, side)
                if lods == (0,):  # plates pulled in between the frames
                    N = g.unit(N + (0.03 * (-1.0) ** np.arange(len(U)))[:, None, None] * (1.0, 0, 0))
                n, m = u.shape
                i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij")
                k = (i * m + j).ravel()
                b.put(P, N.reshape(-1, 3), np.stack([P[..., 0], z], -1), np.concatenate([np.stack([k, k + 1, k + m + 1], 1), np.stack([k, k + m + 1, k + m], 1)]), mat, lods, chart,
                      np.stack([u * LENGTH, z - foot], -1), 0.0, el)
        a, c = skin(0.0, foot, 1), skin(0.0, top, 1)
        g.quad(b, [a, a * (1, -1, 1), c * (1, -1, 1), c], mat, el=el)
    U = np.linspace(0.004, 0.985, 60)
    for side in (-1, 1):
        g.tube(b, skin(U, 4.62, side) + 0.04 * normal(U, 4.62, side), 0.09, DARK, lods=(0, 1, 2), sides=8)  # rubbing strake
        for z in (3.4, 2.1):
            ridge(b, skin(U, z, side), normal(U, z, side), ENAMEL, 0.4)
        for r, (z0, z1) in enumerate(((3.4, 4.28), (2.1, 3.4), (0.92, 2.1))):  # butts, staggered from strake to strake
            for u in np.arange(0.05 + 0.03 * r, 0.97, 0.09):
                Z = np.linspace(z0, z1, 3)
                ridge(b, skin(u, Z, side), normal(u, Z, side), ENAMEL, 0.4)
        for x in np.arange(-24.0, 22.0, 2.7):  # portholes of the lower deck
            P, N = on_hull(x, side, 3.8)(np.zeros(1), np.zeros(1))
            disc(b, P[0] + 0.012 * N[0], N[0], 0.23, GALV, sides=16)
            disc(b, P[0] + 0.02 * N[0], N[0], 0.175, DARK, sides=16)
            if rng.random() < 0.45:
                runs(b, rng, P[0] - 0.2 * UP, N[0], UP, 0.26, rng.uniform(0.7, 1.7), rng.uniform(0.4, 0.9))
        for x in np.arange(-33.0, 32.0, 4.6):  # scuppers under the deck edge, each with what the deck has shed
            P, N = on_hull(x + rng.normal() * 0.3, side, 4.86)(np.zeros(1), np.zeros(1))
            along = g.unit(np.cross(UP, N[0]))
            g.quad(b, [P[0] + 0.012 * N[0] + s * 0.17 * along + t * 0.05 * UP for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))], DARK, (0, 1), chart=False)
            below, m = (q[0] for q in on_hull(x, side, 4.2)(np.zeros(1), np.zeros(1)))
            runs(b, rng, below, m, UP, rng.uniform(0.3, 0.5), rng.uniform(1.6, 3.0), rng.uniform(0.6, 1.0))
            runs(b, rng, below, m, UP, rng.uniform(0.9, 1.5), rng.uniform(1.4, 2.8), rng.uniform(0.4, 0.9), "leak")
        letters(b, "SÃO BRANDÃO", 0.8, on_hull(27.6, side, 3.12), COLOUR, NAVY, lods=(0, 1, 2))
        for x, first in ((34.4, 26), (-35.6, 28)):  # draught in decimetres
            for k in range(9):
                letters(b, str(first + 2 * k), 0.1, on_hull(x, side, 0.98 + 0.2 * k), DARK, lods=(0,))
        P, N = on_hull(33.2, side, 3.8)(np.zeros(1), np.zeros(1))  # anchor in its hawse pipe
        p, n = P[0], N[0]
        along = g.unit(np.cross(UP, n))
        disc(b, p + 0.012 * n, n, 0.34, DARK, sides=18)
        for q in (-1, 1):
            g.beam(b, p + 0.12 * n - 0.75 * UP + q * 0.1 * along, p + 0.14 * n - 0.1 * UP + q * 0.42 * along, 0.16, 0.08, DARK, 0.01, up=n, lods=(0, 1), chart=False)
        g.beam(b, p + 0.12 * n - 0.82 * UP - 0.3 * along, p + 0.12 * n - 0.82 * UP + 0.3 * along, 0.2, 0.16, DARK, 0.02, up=n, lods=(0, 1), chart=False)
        g.beam(b, p + 0.1 * n - 0.8 * UP, p + 0.08 * n + 0.1 * UP, 0.14, 0.12, DARK, 0.01, up=n, lods=(0, 1), chart=False)
        runs(b, rng, p - 0.85 * UP, n, UP, 0.7, 2.3, 1.0)


def decks(b, rng):
    walk = lambda x0, x1, y0, y1: shapely.unary_union([kit.box(x0, y0, x1, y1), kit.box(x0, -y1, x1, -y0)])
    halo = lambda spots: [blob(rng, x, y, r + rng.uniform(0.05, 0.17)) for x, y, r in spots]


    chips = lambda n, x0, x1, y: [blob(rng, rng.uniform(x0, x1), rng.uniform(-y, y), min(0.13, rng.lognormal(-2.9, 0.5)), rng.uniform(1, 2)) for _ in range(n)]
    spots = lambda n, x0, x1, y0, y1: np.column_stack([rng.uniform(x0, x1, n), rng.uniform(y0, y1, n) * rng.choice((-1, 1), n)])
    edge = [*np.column_stack([(np.linspace(0, 1, 15) - 0.5) * LENGTH, 0.97 * _half(np.linspace(0, 1, 15))])]
    hull = shapely.Polygon([*edge, *(np.array(edge) * (1, -1))[::-1]])
    post = lambda xa, xb, w: [(x, s * w, 0.03) for x in np.linspace(xa, xb, max(2, int(round((xb - xa) / 1.9)) + 1)) for s in (-1, 1) if rng.random() < 0.55]

    # Car deck: green, gritty lanes for walkers, worn yellow edges.
    bitts = [(x, y, 0.42) for x in (-34.0, -22.5) for y in (-5.0, 5.0)]
    lines = [(kit.box(-36.2, s * 4.42 - 0.05, -14.6, s * 4.42 + 0.05), COLOUR, OCHRE, 0) for s in (-1, 1)]
    dashes = [(kit.box(x, s * 1.45 - 0.06, x + 1.6, s * 1.45 + 0.06), COLOUR, 0.05, 0) for s in (-1, 1) for x in np.arange(-35.4, -30, 3.0)] + \
             [(kit.box(x, s * 1.45 - 0.06, x + 1.6, s * 1.45 + 0.06), COLOUR, 0.05, 0) for s in (-1, 1) for x in np.arange(-26.0, -15, 3.0)]
    field(b, MAIN, hull.difference(kit.box(-13.95, -4.35, 30.95, 4.35)), GREEN,
          [(walk(-36.2, -14.6, 4.6, 5.55), GRIT, None, 90), (kit.box(-38.0, -3.5, -36.9, 3.5), GRIT, None, 0), *lines, *dashes],
          halo([*bitts, (-27.8, 0, 1.5), (-28.4, 2.5, 0.3), (-38.5, 5.9, 0.36), (-38.5, -5.9, 0.36), *post(-36, 13, 6.0), (-21.9, 5.2, 0.4)]) + chips(26, -37, -15, 5.5))
    flakes(b, rng, MAIN, np.concatenate([spots(46, -37.5, -15, 0.2, 5.8), np.column_stack([rng.normal(-37.2, 0.4, 14), rng.uniform(-3.4, 3.4, 14)])]))
    stains(b, rng, MAIN, kit.box(-37, -4.3, -14.5, 4.3), 11)
    for x in np.arange(-35.0, -15.0, 2.5):  # lashing pots
        for y in (-3.1, 0.0, 3.1):
            if abs(x + 27.8) > 1.4 and not (x < -21 and y > 2):
                disc(b, (x, y, MAIN + 0.003), UP, 0.11, DARK, sides=10, lods=(0,))
    for x, y in ((-32.0, 0.9), (-19.5, -0.8), (-34.5, -0.4)):
        b.decal("tyre_marks_" + "ab"[int(rng.integers(2))], (x, y, MAIN + 0.004), UP, (0, 1, 0), (3.0, 0.69), 0.8)
    for x, y in ((-20.5, 1.4), (-31.5, -2.0), (-27.2, 3.0)):
        b.decal("oil_stain_" + "abc"[int(rng.integers(3))], (x, y, MAIN + 0.004), UP, (0, 1, 0), (0.9, 0.9), 0.8)

    # Promenade deck: timber between the lounge and the lockers, where people stood to wave.
    prom = kit.box(-18.0, -6.2, 31.6, 6.2)
    field(b, PROM, prom.difference(kit.box(-6.95, -3.55, 30.95, 3.55)), GREEN,
          [(kit.box(-14.6, -4.4, -7.02, 4.4), DECK, None, 90), (walk(-17.7, 31.2, 4.55, 5.45), GRIT, None, 90)],
          halo([(-15.25, -4.3, 0.2), (-15.25, 3.3, 0.2), (-13.9, 5.2, 0.35), *post(-17.9, 31.4, 6.0)]) + chips(18, -17.6, 31, 6.0))
    flakes(b, rng, PROM, spots(34, -17.6, 31, 3.7, 6.1))
    # Boat deck: benches on teak, and two gritty lanes past the casing.
    boat = kit.box(-10.0, -6.0, 31.6, 6.0)
    davits = [(xc + s, w * 3.2, 0.12) for xc in (15.0, 4.0) for s in (-2.6, 2.6) for w in (-1, 1)]
    vents = [(2.6, -1.7, 0.44), (2.6, 1.7, 0.44), (19.6, -3.4, 0.44)]
    field(b, BOAT, boat.difference(kit.box(22.05, -4.95, 30.95, 4.95)), GREEN,
          [(kit.box(-9.75, -5.3, -1.0, 4.35), DECK, None, 90), (walk(-0.9, 21.3, 2.42, 3.02), GRIT, None, 90)],
          halo([*davits, *vents, (21.0, 0, 0.16), (8.5, 2.2, 0.2), (8.5, -2.2, 0.2), *post(-9.9, 21.4, 5.8)]) + chips(26, -1, 21, 5.8))
    flakes(b, rng, BOAT, spots(52, -0.8, 21, 0.3, 5.8))
    stains(b, rng, BOAT, kit.box(-0.9, 2.4, 21.3, 5.9), 6)
    stains(b, rng, BOAT, kit.box(-0.9, -5.9, 21.3, -2.4), 6)
    field(b, ROOF, kit.box(21.4, -5.4, 31.8, 5.4), GREY, [(kit.box(21.7, -1.1, 31.5, 1.1), GRIT, None, 90)],
          halo([(27.0, 2.9, 0.5), (25.0, -3.0, 0.2)]) + chips(14, 21.6, 31.6, 5.2))
    flakes(b, rng, ROOF, spots(26, 21.6, 31.6, 1.2, 5.3))
    stains(b, rng, ROOF, kit.box(21.5, -5.3, 31.7, 5.3), 7)
    for x, y, r, z in [*((x, y, r, BOAT) for x, y, r in davits), *((x, y, r, MAIN) for x, y, r in bitts)]:  # across the deck to the scupper
        if rng.random() < 0.7:
            s = np.sign(y)
            runs(b, rng, (x, y + s * r, z), UP, (0, -s, 0), 0.4, rng.uniform(0.9, 1.7), 0.8)

    for poly, z, thick in ((hull, MAIN, 0.2), (prom, PROM, 0.14), (boat, BOAT, 0.14), (kit.box(21.4, -5.4, 31.8, 5.4), ROOF, 0.14)):
        plate(b, poly, z - thick, z, COLOUR if z == MAIN else WHITE, WHITE)
    with b.element():
        for z, x0, x1, inner, outer in ((PROM, -17.4, 31.0, 4.4, 6.1), (BOAT, -9.4, 31.0, 3.6, 5.9)):  # deck beams, and stanchions along the rail
            for x in np.arange(x0, x1, 1.8):
                for s in (-1, 1):
                    near = inner if x > (-14 if z == PROM else -7) else 0.0
                    g.beam(b, (x, s * near, z - 0.2), (x, s * outer, z - 0.2), 0.07, 0.12, WHITE, 0, lods=(0, 1), chart=False)
            for x in np.arange(x0 + 0.9, x1, 3.6):
                for s in (-1, 1):
                    foot = MAIN if z == PROM else PROM
                    if not (s > 0 and x < x0 + 1.5):  # where the stairs land
                        g.tube(b, [(x, s * (outer - 0.06), foot), (x, s * (outer - 0.06), z - 0.14)], 0.045, WHITE, caps=False, lods=(0, 1, 2))
        for z, xa, xb, w in ((MAIN, -36.0, 13.0, 6.1), (PROM, -17.9, 31.4, 6.1), (BOAT, -9.9, 21.4, 5.9)):  # fish plate under the rails
            for s in (-1, 1):
                g.beam(b, (xa, s * w, z + 0.05), (xb, s * w, z + 0.05), 0.012, 0.1, WHITE, 0, lods=(0, 1), chart=False)


def houses(b, rng):
    """Seams, rust and name boards on the walls that `ferry` has put up."""
    for f in b.walls:
        n = max(2, int(f.len / 1.7))
        for i in range(n + 1):
            s = np.clip(i * f.len / n, 0.02, f.len - 0.02)
            ridge(b, [f.pt(s, f.z0 + 0.02), f.pt(s, f.z1 - 0.02)], f.n, ENAMEL, f.el)
        for z in (f.z0 + 0.09, f.z0 + 2.42):
            ridge(b, [f.pt(0.02, z), f.pt(f.len - 0.02, z)], f.n, ENAMEL, f.el)
        for q in f.fill:
            for s in (q["s0"] + 0.05, q["s1"] - 0.05):
                room = q["z0"] - f.z0
                if room > 0.5 and rng.random() < 0.4:
                    runs(b, rng, f.pt(s, q["z0"] - 0.02), f.n, UP, rng.uniform(0.12, 0.24), rng.uniform(0.4, 1.0) * room, rng.uniform(0.4, 0.95))
        for s in rng.uniform(0.3, max(0.4, f.len - 0.3), int(f.len / 4)):
            runs(b, rng, f.pt(s, f.z1 - 0.02), f.n, UP, rng.uniform(0.15, 0.3), rng.uniform(0.3, 0.6), rng.uniform(0.3, 0.8))
        if f.z0 == BOAT and f.side in "sn":  # name board under the wheelhouse windows
            g.quad(b, [f.pt(f.len / 2 + s, BOAT + z, 0.03) for s, z in ((-1.75, 0.32), (1.75, 0.32), (1.75, 0.86), (-1.75, 0.86))], COLOUR, el=NAVY)
            letters(b, "SÃO BRANDÃO", 0.32, plane(f.pt(f.len / 2, BOAT + 0.43, 0.03), f.d, f.n), WHITE)


def lifeboat(b):
    """White clinker boat with a navy sheer, laced under a canvas cover; keel at the origin's height minus a hand."""
    L, W, D = 7.0, 2.3, 1.45  # as `backdrop.lifeboat` has it
    u = np.linspace(0, 1, 15)
    w = W / 2 * np.sin(np.pi * np.clip(0.18 + u * 0.82, 0, 1)) ** 0.7
    w[-1] = 0.02
    sheer = D * (0.78 + 0.22 * u**2)
    at = lambda k, s: np.stack([(u - 0.5) * L * (0.96 - 0.05 * k), s * w * (1 - 0.32 * k), sheer * (1 - k) - 0.35 * k], -1)
    strip = lambda A, C, n, mat, el, lods=(0, 1, 2): b.put(np.stack([A, C]), np.concatenate([n, n]), np.stack([A, C])[..., [0, 2]],
                                                          np.concatenate([np.stack([i, i + 1, i + 16], 1), np.stack([i, i + 16, i + 15], 1)]), mat, lods, el=el)
    i = np.arange(14)
    keel = np.stack([(u - 0.5) * L * 0.9, 0 * u, np.full(15, -0.52)], -1)
    ridge_line = np.stack([(u - 0.5) * L * 0.94, 0 * u, sheer + 0.34 * np.sin(np.pi * np.clip(u * 0.96 + 0.03, 0, 1)) ** 0.6], -1)
    for s in (-1, 1):
        out = g.unit(np.stack([0.5 * (u - 0.4), np.full(15, float(s)), np.full(15, -0.2)], -1))
        strip(at(0, s), at(0.14, s), out, COLOUR, NAVY)
        strip(at(0.14, s), at(1, s), out, WHITE, 0.5)
        strip(at(1, s), keel, g.unit(np.stack([0 * u, 0.25 * s + 0 * u, -np.ones(15)], -1)), WHITE, 0.5)
        strip(at(0, s) + (0, 0, 0.01), ridge_line, g.unit(np.stack([0 * u, 0.5 * s + 0 * u, np.ones(15)], -1)), FABRIC, 0.35)
        for k in (0.14, 0.32, 0.5, 0.68, 0.86):
            ridge(b, at(k, s), out, WHITE, 0.5, w=0.035, h=0.012, lods=(0, 1))
        g.tube(b, at(0, s) + 0.02 * out, 0.028, DECK, lods=(0, 1), sides=6)
        for a in range(1, 13, 2):  # grab line in loops
            p, q = at(0.17, s)[a] + 0.03 * out[a], at(0.17, s)[a + 2 if a < 12 else a + 1] + 0.03 * out[a]
            t = np.linspace(0, 1, 7)[:, None]
            g.tube(b, p + (q - p) * t - 0.16 * UP * np.sin(np.pi * t), 0.011, BARK, caps=False, lods=(0,), sides=5)
    stern = [at(1, 1)[0], at(1, -1)[0], at(0, -1)[0], at(0, 1)[0]]
    g.quad(b, stern, WHITE, chart=False, el=0.5)
    for x in (-2.6, 2.6):  # block of the falls
        g.box(b, x - 0.05, -0.07, 1.5, x + 0.05, 0.07, 1.78, DARK, 0.02, lods=(0, 1), chart=False)


def rigging(b, rng):
    """What stands out of reach: stern portal, funnel, mast, cowls."""
    letters(b, "SÃO BRANDÃO  ·  ALVAR", 0.34, plane((-38.9, 0, MAIN + 4.53), (0, -1, 0), (-1, 0, 0)), COLOUR, NAVY)
    for s in (-1, 1):
        for z in (0.3, 0.9, 1.5):  # hazard bands on the posts one drives between
            g.quad(b, [(-38.912, s * 5.9 + q, MAIN + z + h) for q, h in ((0.29, 0), (-0.29, 0), (-0.29, 0.3), (0.29, 0.3))], COLOUR, (0, 1), chart=False, el=OCHRE)
        runs(b, rng, (-38.9, s * 5.75, MAIN + 4.4), (-1, 0, 0), UP, 0.3, 1.8, 0.9)
    for x in (8.2, 9.6):  # exhaust pipes in the funnel
        g.tube(b, [(x, 0, BOAT + 5.8), (x, 0, BOAT + 6.7), (x - 0.3, 0, BOAT + 6.95)], 0.16, DARK, bend=0.2, lods=(0, 1))
    for y in (-1, 1):
        for z in np.arange(3.0, 5.2, 0.7):  # rungs, and the seams of its plates
            ridge(b, [(7.9, y * (1.0 - (z - 2.4) * 0.032 + 0.001), BOAT + z), (9.9, y * (1.0 - (z - 2.4) * 0.032 + 0.001), BOAT + z)], (0, y, 0), COLOUR, NAVY)
    for xv, yv, turn in ((2.6, -1.7, 20), (2.6, 1.7, -35), (-2.2, 0.0, 180), (19.6, -3.4, 10)):  # the dark mouth of each cowl
        with b.at(xv, yv, BOAT, turn):
            d = g.unit(np.array([0.42, 0, 0.17]))
            disc(b, np.array([0.42, 0, 1.72]) + 0.006 * d, d, 0.29, DARK, sides=18)
    with b.element():  # mast: radar scanner, lights, stays, and the dish that needs a clear sky
        g.box(b, 20.0, -0.9, BOAT + 8.3, 20.2, 0.9, BOAT + 8.45, WHITE, 0.02, lods=(0, 1))
        g.box(b, 20.0, -0.16, BOAT + 7.95, 20.36, 0.16, BOAT + 8.28, WHITE, 0.03, lods=(0, 1))
        for z in (5.2, 6.9, 8.9):
            g.box(b, 20.82, -0.09, BOAT + z, 21.02, 0.09, BOAT + z + 0.24, DARK, 0.02, lods=(0, 1), chart=False)
        for s in (-1, 1):
            g.tube(b, [(20.6, 0, BOAT + 8.9), (13.0, s * 5.8, BOAT + 0.1)], 0.012, GALV, lods=(0, 1), sides=5)
        for y in (-1.6, -0.9, 0.9, 1.6):
            g.tube(b, [(20.8, y, BOAT + 6.0), (20.8, y, BOAT + 7.6 + 0.3 * abs(y))], 0.012, WHITE, lods=(0, 1), sides=5)
    with b.at(20.78, -0.14, BOAT + 4.3, 0):
        props.dish(b)


# --- quay crane 3 ------------------------------------------------------------------------------------------------------------
def crane(b, n, zq, rng):
    """Municipal yellow, thirty summers old. The machinery house and its stair stand inside the block that `portal_crane` puts in the way."""
    x0, y0, x1, y1 = n.poly.bounds
    y0, top = max(y0, 1.2), n.hi
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    X, Y = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    with b.element(OCHRE):
        for x in (x0 + 0.8, x1 - 0.8):
            for y in (y0 + 0.8, y1 - 0.8):
                g.box(b, x - 0.45, y - 0.45, zq + 0.8, x + 0.45, y + 0.45, top - 1.4, COLOUR, 0.03, "tb")
                for z in (zq + 1.0, zq + 5.2, zq + 9.4, top - 1.55):  # bolted flanges
                    g.box(b, x - 0.53, y - 0.53, z, x + 0.53, y + 0.53, z + 0.09, COLOUR, 0.008, lods=(0, 1), chart=False)
                for q in (-1, 1):
                    for z in (zq + 5.2, zq + 9.4, top - 1.55):
                        runs(b, rng, (x, y + q * 0.45, z), (0, q, 0), UP, 0.45, rng.uniform(1.4, 2.6), 0.9)
                        runs(b, rng, (x + q * 0.45, y, z), (q, 0, 0), UP, 0.8, rng.uniform(1.5, 3.0), rng.uniform(0.5, 1.0), "leak")
                g.box(b, x - 0.88, y - 0.34, zq + 0.45, x + 0.88, y + 0.34, zq + 0.8, COLOUR, 0.03, lods=(0, 1, 2))  # bogie on its rail
                for q in (-0.48, 0.48):
                    sheave(b, (x + q, y, zq + 0.37), 0.35, 0.11, RUST, "y", (0, 1, 2))
                    disc(b, (x + q, y + 0.345, zq + 0.6), Y, 0.1, DARK)
                    disc(b, (x + q, y - 0.345, zq + 0.6), -Y, 0.1, DARK)
                for q in (-1, 1):
                    g.beam(b, (x + q * 0.88, y, zq + 0.62), (x + q * 0.9, y, zq + 0.62), 0.3, 0.3, DARK, 0.01, lods=(0, 1), chart=False)
            g.beam(b, (x, y0 + 0.8, (zq + top) / 2), (x, y1 - 0.8, (zq + top) / 2), 0.4, 0.6, COLOUR, 0.02)
            for q in (-1, 1):  # knee braces under the girder
                y = y0 + 0.8 if q < 0 else y1 - 0.8
                g.beam(b, (x, y - q * 0.3, top - 4.4), (x, y - q * 3.2, top - 1.5), 0.26, 0.3, COLOUR, 0.01, lods=(0, 1, 2), chart=False)
        deck = kit.box(x0, y0, x1, y1)
        plate(b, deck, top - 1.4, top, COLOUR, COLOUR)
        for x in np.linspace(x0 + 0.8, x1 - 0.8, 4):
            g.beam(b, (x, y0 + 0.2, top - 1.58), (x, y1 - 0.2, top - 1.58), 0.3, 0.36, COLOUR, 0.01, lods=(0, 1, 2), chart=False)
        for y in np.linspace(y0 + 0.8, y1 - 0.8, 6):
            g.beam(b, (x0 + 0.2, y, top - 1.5), (x1 - 0.2, y, top - 1.5), 0.2, 0.2, COLOUR, 0.01, lods=(0, 1), chart=False)
        # Girders: a flange below, ribs beside the lettering.
        for o, d, m, L in ((np.array([x0, y0, 0]), X, -Y, x1 - x0), (np.array([x1, y1, 0]), -X, Y, x1 - x0), (np.array([x1, y0, 0]), Y, X, y1 - y0), (np.array([x0, y1, 0]), -Y, -X, y1 - y0)):
            wide = L < 15
            g.beam(b, o + m * 0.07 + (top - 1.37) * UP, o + d * L + m * 0.07 + (top - 1.37) * UP, 0.14, 0.06, COLOUR, 0, lods=(0, 1), chart=False)
            g.beam(b, o + m * 0.03 + (top - 0.05) * UP, o + d * L + m * 0.03 + (top - 0.05) * UP, 0.06, 0.1, COLOUR, 0, lods=(0, 1), chart=False)
            for s in np.arange(0.75, L, 1.5):
                if abs(s - L / 2) > (4.6 if wide else 4.0):
                    g.beam(b, o + d * s + m * 0.05 + (top - 1.34) * UP, o + d * s + m * 0.05 + (top - 0.1) * UP, 0.06, 0.1, COLOUR, 0, up=d, lods=(0, 1), chart=False)
                if rng.random() < 0.8:
                    runs(b, rng, o + d * (s + 0.4) + (top - 0.1) * UP, m, UP, rng.uniform(0.2, 0.45), rng.uniform(0.9, 1.25), rng.uniform(0.6, 1.0))
                runs(b, rng, o + d * s + (top - 0.1) * UP, m, UP, 1.4, 1.24, rng.uniform(0.5, 1.0), "leak")
            face = lambda s, z: plane(o + d * (L / 2 + s) + (top + z) * UP, d, m)
            letters(b, "PORTO DE ALVAR", 0.62, face(0.7 if wide else 0.9, -1.0), COLOUR, CHARCOAL, (0, 1, 2))
            letters(b, "3", 0.92, face(-3.7 if wide else -3.4, -1.15), COLOUR, CHARCOAL, (0, 1, 2))
            letters(b, "12 t", 0.2, face(4.0 if wide else 4.6, -1.18), COLOUR, CHARCOAL, (0,))
    # Rails, and a toe board, open where the ferry lies below.
    way = [(x0 + 0.2, y0 + 0.2, top), (x0 + 0.2, y1 - 0.2, top), (x1 - 0.2, y1 - 0.2, top), (x1 - 0.2, y0 + 0.2, top)]
    g.railing(b, way, 1.05, "bars", GALV, plates=False)
    for p, q in zip(way[:-1], way[1:]):
        g.beam(b, np.add(p, (0, 0, 0.06)), np.add(q, (0, 0, 0.06)), 0.012, 0.12, COLOUR, 0, lods=(0, 1), chart=False, el=OCHRE)
    posts = [(x, y, 0.03) for x, y in ((x0 + 0.2, y) for y in np.arange(y0 + 0.2, y1, 1.4))] + [(x1 - 0.2, y, 0.03) for y in np.arange(y0 + 0.2, y1, 1.4)]
    round_house = kit.box(cx - 3.5, cy - 2.9, cx + 3.5, cy + 5.9).difference(kit.box(cx - 2.6, cy - 2.0, cx + 2.6, cy + 5.0))
    front = kit.box(x0 + 0.5, y0 + 0.35, x1 - 0.5, y0 + 1.5)
    field(b, top, deck, GREY, [(front, GRIT, None, 0), (kit.box(x0 + 0.5, y0 + 0.1, x1 - 0.5, y0 + 0.2), COLOUR, OCHRE, 0), (round_house, GRIT, None, 0)],
          [blob(rng, x, y, r + rng.uniform(0.05, 0.15)) for x, y, r in posts if rng.random() < 0.6] + [blob(rng, rng.uniform(x0 + 0.5, x1 - 0.5), rng.uniform(y0 + 1.5, y1 - 0.5), min(0.14, rng.lognormal(-2.6, 0.6)), 1.5) for _ in range(26)])
    flakes(b, rng, top, np.column_stack([rng.uniform(x0 + 0.4, x1 - 0.4, 44), rng.uniform(y0 + 0.3, y1 - 0.4, 44)]))
    stains(b, rng, top, kit.box(x0 + 0.2, y0 + 0.2, x1 - 0.2, cy - 2.2), 5)
    stains(b, rng, top, kit.box(x0 + 0.2, cy + 5.2, x1 - 0.2, y1 - 0.2), 4)
    with b.at(x0 + 1.6, y1 - 0.1, 0, 0):
        g.ladder(b, zq, top, cage=True)

    machinery(b, cx, cy, top, rng)
    cabin(b, cx, cy, top)
    jib(b, cx, cy, top)
    for y in (y0 + 0.8, y1 - 0.8):  # the track in the quay
        g.box(b, x0 - 22.0, y - 0.13, zq - 0.02, x1 + 26.0, y + 0.13, zq + 0.004, DARK, 0, "b", lods=(0, 1), chart=False)
        g.box(b, x0 - 22.0, y - 0.035, zq, x1 + 26.0, y + 0.035, zq + 0.02, GALV, 0.004, "b", lods=(0, 1), chart=False)


def machinery(b, cx, cy, top, rng):
    hx0, hx1, hy0, hy1, z0, z1 = cx - 2.6, cx + 2.6, cy - 2.0, cy + 3.9, top + 0.5, top + 4.35
    with b.element(OCHRE):
        first = len(b.walls)
        for f in kit.ring_faces(b, kit.box(hx0, hy0, hx1, hy1), z0, z1, COLOUR, OCHRE):
            L = f.len
            things = dict(e=[(1.0, 0.06, 0.95, 2.05, "door"), (2.9, 1.3, 1.5, 1.5, "louvre"), (4.8, 1.3, 1.0, 1.0, "fix")], w=[(1.3, 1.1, 1.6, 1.7, "louvre"), (3.4, 1.1, 1.6, 1.7, "louvre"), (5.05, 0.06, 0.95, 2.05, "door")],
                          s=[(L / 2 - 1.3, 1.4, 1.1, 1.1, "fix"), (L / 2 + 1.3, 1.4, 1.1, 1.1, "fix")], n=[(L / 2, 2.0, 1.4, 1.0, "louvre")])[f.side]
            for s, z, w, h, kind in things:
                f.opening(s, z0 + z, w, h, kind, 0.07, sill=False, frame=DARK if kind == "fix" else WHITE if kind == "door" else GALV)
            f.close(arris=0)
        for f in b.walls[first:]:
            for s in np.linspace(0.02, f.len - 0.02, 1 + int(round(f.len / 1.3))):
                if not any(q[0] - 0.06 < s < q[2] + 0.06 for q in f.holes):
                    ridge(b, [f.pt(s, z0 + 0.02), f.pt(s, z1 - 0.02)], f.n, COLOUR, OCHRE, w=0.05, h=0.014, lods=(0, 1))
            for q in f.fill:
                if q["z0"] > z0 + 0.5:
                    runs(b, rng, f.pt(q["s0"] + 0.08, q["z0"] - 0.02), f.n, UP, 0.22, rng.uniform(0.6, 1.1), 0.9)
            for s in np.arange(0.75, f.len - 0.5, 1.4):
                runs(b, rng, f.pt(s, z1 - 0.02), f.n, UP, 1.35, rng.uniform(1.3, 3.0), rng.uniform(0.5, 1.0), "leak")
                if rng.random() < 0.6:
                    runs(b, rng, f.pt(s + rng.uniform(-0.4, 0.4), z1 - 0.02), f.n, UP, 0.35, 1.8, 0.9)
        g.slab(b, kit.box(hx0 - 0.12, hy0 - 0.12, hx1 + 0.12, hy1 + 0.12), z1, z1 + 0.1, COLOUR, cell=0, band=0)
        for x in (hx0 + 0.5, hx1 - 0.5):  # bearers on the slewing ring
            g.beam(b, (x, hy0, top + 0.36), (x, hy1 + 1.0, top + 0.36), 0.22, 0.28, COLOUR, 0.01, lods=(0, 1, 2), chart=False)
    g.lathe(b, [(1.7, 0), (1.7, 0.24), (1.5, 0.24), (1.5, 0.5)], DARK, x=cx, y=cy + 1.0, z=top)
    roof = z1 + 0.1
    g.railing(b, [(hx0 + 0.6, hy1, roof), (hx0, hy1, roof), (hx0, hy0, roof), (hx1, hy0, roof), (hx1, hy1, roof), (hx1 - 0.2, hy1, roof)], 1.0, "bars", GALV, plates=False)
    with b.at(cx + 1.4, cy + 2.6, roof):
        g.lathe(b, [(0.3, 0), (0.3, 0.35), (0.46, 0.35), (0.46, 0.5), (0.1, 0.62), (0, 0.62)], GALV, lods=(0, 1))
    # The stair to the roof climbs along the north wall, behind a gate.
    steps, run = 23, 4.7
    with b.at(hx1 - 0.02, hy1 + 0.98, top, 180), b.element():
        g.stairs(b, steps, (roof - top) / steps, run / steps, 0.86, GALV, waist=0.1)
        rise = (roof - top) * (1 - 1 / steps)
        g.railing(b, [(0, -0.02, 0.15), (run * (1 - 1 / steps), -0.02, 0.15 + rise), (run + 0.45, -0.02, 0.15 + rise + (roof - top) / steps)], 0.95, "bars", GALV, plates=False)
    g.box(b, hx0 - 0.02, hy1, roof - 0.05, hx0 + 0.62, hy1 + 1.0, roof, GALV, 0.004, lods=(0, 1, 2))
    g.railing(b, [(hx1 + 0.0, hy1 + 0.1, top), (hx1 + 0.0, hy1 + 1.0, top)], 1.1, "bars", GALV, plates=False, spacing=0.5)
    g.quad(b, [(hx1 + 0.03, hy1 + 0.3, top + 0.62), (hx1 + 0.03, hy1 + 0.8, top + 0.62), (hx1 + 0.03, hy1 + 0.8, top + 0.92), (hx1 + 0.03, hy1 + 0.3, top + 0.92)], COLOUR, (0, 1), chart=False, el=0.05, two_sided=True)
    b.decal("sign_no_entry_except_site_staff", (hx1 + 0.036, hy1 + 0.55, top + 0.77), (1, 0, 0), UP, (0.46, 0.23))


def cabin(b, cx, cy, top):
    """Driver's cab, glazed on three sides and to the floor in front."""
    x0, x1, y0, y1, z0, z1 = cx + 2.6, cx + 4.4, cy - 3.4, cy - 1.0, top + 1.6, top + 4.0
    with b.element(OCHRE):
        g.box(b, x0, y0, z0, x1, y1, z0 + 0.1, COLOUR, 0.01, lods=(0, 1, 2))
        g.box(b, x0 - 0.08, y0 - 0.2, z1 - 0.1, x1 + 0.1, y1 + 0.08, z1, COLOUR, 0.02, lods=(0, 1, 2))
        g.box(b, x0, y1 - 0.06, z0 + 0.1, x1, y1, z1 - 0.1, COLOUR, 0.005)
        g.box(b, x1 - 0.05, y0 + 0.1, z0 + 0.1, x1, y1 - 0.06, z0 + 0.85, COLOUR, 0.005)
        for y in (y0 + 0.4, y1 - 0.5):  # brackets from the machinery house
            g.beam(b, (cx + 1.4, y, z0 - 0.08), (x1 - 0.1, y, z0 - 0.08), 0.14, 0.16, COLOUR, 0.01, lods=(0, 1, 2), chart=False)
        for x, y in ((x0 + 0.03, y0 + 0.03), (x1 - 0.03, y0 + 0.03), (x1 - 0.03, (y0 + y1) / 2)):
            g.box(b, x - 0.035, y - 0.035, z0 + 0.1, x + 0.035, y + 0.035, z1 - 0.1, COLOUR, 0.004, "tb", lods=(0, 1, 2), chart=False)
        g.beam(b, (x0, y0 + 0.03, z0 + 0.95), (x1, y0 + 0.03, z0 + 0.95), 0.05, 0.05, COLOUR, 0, lods=(0, 1), chart=False)
    for z, h in ((z0 + 0.1, 0.83), (z0 + 0.98, z1 - z0 - 1.08)):
        g.quad(b, [(x0 + 0.05, y0 + 0.02, z), (x1 - 0.05, y0 + 0.02, z), (x1 - 0.05, y0 + 0.02, z + h), (x0 + 0.05, y0 + 0.02, z + h)], CLEAR, two_sided=True, chart=False)
    g.quad(b, [(x1 - 0.02, y0 + 0.05, z0 + 0.87), (x1 - 0.02, y1 - 0.06, z0 + 0.87), (x1 - 0.02, y1 - 0.06, z1 - 0.1), (x1 - 0.02, y0 + 0.05, z1 - 0.1)], CLEAR, two_sided=True, chart=False)
    with b.element():  # seat, desk, levers, a wiper that stopped halfway
        sx, sy = (x0 + x1) / 2, y0 + 1.35
        g.box(b, sx - 0.25, sy - 0.25, z0 + 0.5, sx + 0.25, sy + 0.25, z0 + 0.62, POLYMER, 0.04, lods=(0, 1), chart=False)
        g.box(b, sx - 0.25, sy + 0.2, z0 + 0.62, sx + 0.25, sy + 0.3, z0 + 1.35, POLYMER, 0.04, lods=(0, 1), chart=False)
        g.box(b, sx - 0.08, sy - 0.08, z0 + 0.1, sx + 0.08, sy + 0.08, z0 + 0.5, DARK, 0.01, lods=(0, 1), chart=False)
        for s in (-1, 1):
            g.box(b, sx + s * 0.5 - 0.14, sy - 0.45, z0 + 0.1, sx + s * 0.5 + 0.14, sy + 0.2, z0 + 0.8, GALV, 0.02, lods=(0, 1), chart=False)
            g.tube(b, [(sx + s * 0.5, sy - 0.25, z0 + 0.8), (sx + s * 0.5, sy - 0.32, z0 + 1.02)], 0.014, DARK, lods=(0,), sides=6)
            disc(b, (sx + s * 0.5, sy - 0.33, z0 + 1.03), (0, -0.3, 1), 0.03, DARK, sides=8, lods=(0,))
        g.tube(b, [(sx, y0 + 0.0, z1 - 0.12), (sx + 0.42, y0 - 0.01, z0 + 1.3)], 0.01, DARK, lods=(0,), sides=5)


def jib(b, cx, cy, top):
    tip = np.array([cx, cy - 26.0, top + 27.0])
    root = lambda s: np.array([cx + s, cy - 2.0, top + 2.0])
    chord = lambda s, up, t: root(s) + (0, 0, up) + (tip + (0, 0, up * 0.2) - root(s) - (0, 0, up)) * t
    with b.element(OCHRE):
        for s in (-1.3, 1.3):
            for up in (0.0, 1.5):
                g.beam(b, chord(s, up, 0), chord(s, up, 1), 0.2, 0.2, COLOUR, 0)
            for k in range(14):
                t0, t1 = k / 14, (k + 1) / 14
                g.beam(b, chord(s, 1.5 * (k % 2), t0), chord(s, 1.5 * (1 - k % 2), t1), 0.09, 0.09, COLOUR, 0, lods=(0, 1), chart=False)
        for k in range(1, 13):  # what keeps the two trusses apart
            for up in (0.0, 1.5):
                g.beam(b, chord(-1.3, up, k / 14), chord(1.3, up, k / 14), 0.07, 0.07, COLOUR, 0, lods=(0, 1), chart=False)
            g.beam(b, chord(-1.3 if k % 2 else 1.3, 1.5, k / 14), chord(1.3 if k % 2 else -1.3, 1.5, (k + 1) / 14), 0.05, 0.05, COLOUR, 0, lods=(0, 1), chart=False)
        head = np.array([cx, cy + 1.0, top + 13.0])
        g.beam(b, (cx, cy + 3.0, top + 4.4), head, 0.35, 0.35, COLOUR, 0)
        for s in (-1, 1):  # the frame that carries the jib
            g.beam(b, (cx + s * 1.9, cy - 1.6, top + 4.4), head + (s * 0.3, 0, 0), 0.22, 0.26, COLOUR, 0.01, lods=(0, 1, 2), chart=False)
            g.beam(b, (cx + s * 1.9, cy + 3.5, top + 4.4), head + (s * 0.3, 0, 0), 0.18, 0.2, COLOUR, 0.01, lods=(0, 1, 2), chart=False)
        g.beam(b, (cx - 1.25, cy - 0.3, top + 8.6), (cx + 1.25, cy - 0.3, top + 8.6), 0.14, 0.14, COLOUR, 0, lods=(0, 1), chart=False)
        g.box(b, cx - 0.5, tip[1] - 0.3, tip[2] - 0.25, cx + 0.5, tip[1] + 0.3, tip[2] + 0.05, COLOUR, 0.02, lods=(0, 1, 2), chart=False)
    for s in (-0.22, 0.22):
        sheave(b, head + (s, 0, 0.2), 0.42, 0.07)
        sheave(b, tip + (s, -0.1, 0.12), 0.46, 0.07)
    for s in (-0.3, 0.0, 0.3):
        g.tube(b, [head + (s * 0.7, 0, 0.6), tip + (s * 0.7, 0, 0.5)], 0.03, DARK, lods=(0, 1, 2), sides=5)
    g.tube(b, [(cx, cy + 2.2, top + 4.45), head + (0, 0.4, 0.2)], 0.022, DARK, lods=(0, 1), sides=5)
    end = tip - (0, 0.1, 21.2)  # hook block over the wheelhouse
    for s in (-0.22, 0.0, 0.22):
        g.tube(b, [tip + (s, -0.1, -0.2), end + (s, 0, 0)], 0.026, DARK, lods=(0, 1, 2), sides=5)
    with b.element(OCHRE):
        for s in (-0.34, 0.34):
            g.box(b, end[0] + s - 0.03, end[1] - 0.36, end[2] - 0.75, end[0] + s + 0.03, end[1] + 0.36, end[2] + 0.2, COLOUR, 0.02, lods=(0, 1, 2), chart=False)
            for k in range(3):
                g.quad(b, [(end[0] + s + np.sign(s) * 0.033, end[1] + np.sign(s) * q, end[2] + z) for q, z in ((-0.34, -0.7 + 0.3 * k), (0.34, -0.55 + 0.3 * k), (0.34, -0.4 + 0.3 * k), (-0.34, -0.55 + 0.3 * k))], DARK, (0, 1), chart=False)
    for s in (-0.17, 0.0, 0.17):
        sheave(b, end + (s, 0, -0.18), 0.33, 0.07)
    a = np.radians(np.linspace(90, -165, 12))
    hook = np.column_stack([0 * a, 0.2 * np.cos(a), 0.2 * np.sin(a) - 0.34])
    g.tube(b, end + (0, 0, -0.9) + np.concatenate([[(0, 0, 0.3), (0, 0, 0.0)], hook[1:]]), 0.055, DARK, lods=(0, 1, 2), sides=8)
    g.box(b, end[0] - 0.36, end[1] - 0.1, end[2] - 0.86, end[0] + 0.36, end[1] + 0.1, end[2] - 0.62, DARK, 0.02, lods=(0, 1), chart=False)


def mole_ferry() -> Builder:
    from .traverse import structures

    b = Builder("mole_ferry", kind="infra")
    rng = np.random.default_rng(1968)
    with b.look_only():
        ferry(b, 580.0, -8.4)
        with b.at(580.0, -8.4, 0.0, 180):
            shell(b, rng)
            decks(b, rng)
            for w in (-1, 1):
                for xc in (15.0, 4.0):
                    with b.at(xc, w * 4.95, BOAT + 1.4):
                        lifeboat(b)
            rigging(b, rng)
            houses(b, rng)
        b.walls = []
        crane(b, next(n for n in structures() if n.id == "Q7"), 2.6, rng)
    b.walls = []
    return b
