"""The voice of the Directorate: a galvanised column with four horns, a cabinet for the amplifier, and a wall grille for stair heads."""
from __future__ import annotations

import numpy as np

from textures.core import smooth

from ..kit import mesh
from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.mesh import Model, pipe, solid
from ..kit.paint import base, dust, enamel, grime, label, over, plain, polymer, rubber, scratches, screw_head, steel, tone, worn


def zinc(t):
    """Hot-dip galvanising: spangle under a grey bloom, a drip edge at the bottom, white rust where water stands."""
    r = base(t, (.36, .37, .375), .52, 1.0)
    n = t.noise(16, 2, 1)
    tone(r, .16 * np.floor(n * 3) / 3 + .06 * t.noise(90, 3, 2))
    over(r, .55 * smooth(-.3, .7, t.noise(120, 4, 3)), (.43, .435, .43), .68, 0.0)
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 1.0, 16.0])
    over(r, .4 * smooth(.2, .8, q.noise(16, 4, 4)), (.30, .29, .27), .72)
    a, c = grime(t, .7)
    over(r, a, c, .85, 0.0)
    return over(r, smooth(.6, .85, t.noise(30, 4, 6)) * np.clip(1 - t.ao, 0, 1), (.36, .17, .06), .85, 0.0)


def horn(D, L):
    """Re-entrant horn along +Y: flare, inner bell, driver housing behind. Mouth centre at the origin."""
    x = np.linspace(0, 1, 18)
    rad = lambda q: 30 + (D / 2 - 30) * np.exp(-3.1 * q)
    out = [(rad(q), -q * L * .72) for q in x]
    prof = [(D / 2 + 7, 2), (D / 2 + 9, -4), *[(a + 5.2, b - 3) for a, b in out], (24, -L * .74), (0, -L * .74), (0, -L * .72), *[(max(a - 1.2, 0), b) for a, b in out[::-1]], (D / 2, 2)]
    f = s.lathe(prof, (0, 0, 0), (0, 1, 0), .6)
    inner = s.lathe([(0, -L * .30), (17, -L * .26), (30, -L * .30), (46, -L * .52), (49, -L * .60), (40, -L * .60), (22, -L * .36), (0, -L * .34)], (0, 0, 0), (0, 1, 0), 1.5)
    back = s.join(s.cyl((0, -L * .70, 0), (0, -L * .98, 0), 52, 8), s.cyl((0, -L * .97, 0), (0, -L, 0), 40, 3), s.around(s.cyl((44, -L * .975, 0), (44, -L * .995, 0), 5, .8), "y", 6), r=4)
    return s.join(f, inner, r=1), back


def column():
    """5.2 m high. The horns look north, east, south and west; the cabinet door faces -Z."""
    m = Model("column")
    mesh.coarse[0] = 1.6
    H = 5200.0
    m.add("body", solid(s.join(s.cone((0, 0, 0), (0, 0, H), 78, 46, 4), s.box((0, 0, 9), (330, 330, 18), 5), *[s.move(s.prism([(18, 60), (18, 150), (30, 150), (150, 70)], "y", -5, 5, 2), (0, 0, 0), s.rot("z", a)) for a in (0, 90, 180, 270)], s.cone((0, 0, H - 4), (0, 0, H + 34), 50, 20, 6), r=5), (-170, -170, -4), (170, 170, H + 40), "zinc", h=16, error=1.6, name="pole", density=.8))
    bolts = s.join(*[s.join(s.cyl((x, y, 18), (x, y, 52), 9, 1), s.around(s.box((x, y, 27), (28, 24, 15), 2), "z", 1), s.cyl((x, y, 18), (x, y, 21), 19, 1)) for x in (132, -132) for y in (132, -132)])
    m.add("body", solid(bolts, (-156, -156, 16), (156, 156, 56), "bolt", h=2.5, error=.35, name="bolts", levels=2))
    door = s.groove(s.box((0, 102, 1180), (150, 82, 560), 12), s.cut(s.box((0, 150, 1180), (128, 40, 520), 8), s.box((0, 150, 1180), (123, 60, 515), 6)), 3, 1)
    door = s.join(door, s.box((0, 146, 1470), (166, 30, 8), 3), s.cyl((48, 140, 1180), (48, 149, 1180), 11, 2), r=2)
    m.add("body", solid(door, (-90, 55, 890), (90, 185, 1482), "cabinet", h=4, error=.5, name="amplifier"))
    band = s.join(*[s.cut(s.cyl((0, 0, z - 9), (0, 0, z + 9), 78, 2), s.cyl((0, 0, z - 20), (0, 0, z + 20), 72, 1)) for z in (980, 1380)])
    m.add("body", solid(band, (-82, -82, 966), (82, 82, 1394), "bolt", h=3, error=.5, name="band", levels=2))
    flare, back = horn(330, 340)
    for i, (a, z) in enumerate(((0, 4780), (90, 4780), (180, 4430), (270, 4430))):
        R = s.rot("z", a) @ s.rot("x", -9)
        at = np.array([0, 0, z]) / 1000 + s.rot("z", a) @ np.array([0, .435, 0])
        m.add("body", solid(flare, (-180, -262, -180), (180, 12, 180), "horn", h=2.8, error=.45, R=R, t=at, name="horn"), solid(back, (-60, -345, -60), (60, -230, 60), "driver", h=3, error=.4, R=R, t=at, name="driver"))
        yoke = s.join(s.box((0, -190, -96), (30, 60, 6), 2), s.box((0, -215, -50), (30, 6, 96), 2), s.box((0, -290, -92), (30, 200, 8), 3), s.cut(s.cyl((0, -435, -112), (0, -435, -72), 62, 3), s.cyl((0, -435, -130), (0, -435, -50), 48, 1)), r=3)
        m.add("body", solid(yoke, (-70, -505, -118), (70, -150, 4), "bolt", h=3.4, error=.5, R=s.rot("z", a), t=at, name="yoke"))
        w = [at + R @ [0.0, -.33, -.03], at + s.rot("z", a) @ [.03, -.37, -.16], at + s.rot("z", a) @ [.05, -.39, -.33]]
        m.add("body", pipe(w, .006, "cable", sides=6, bend=6, name="cable", levels=2))
    n = (0, 1, 0)
    m.stamps += [Stamp((0, 143, 1290), n, (0, 0, 1), depth=10, parts=["amplifier"], **label([("DIREÇÃO DO INTERIOR", "Inter", 700, 6, (0, 16)), ("INFORMAÇÃO PÚBLICA", "Inter", 800, 7.4, (0, 4)), ("PUBLIC INFORMATION", "Inter", 500, 5, (0, -7)), ("AVARIAS  FAULTS  116", "Inter", 500, 4, (0, -19))], (104, 54), px=9, ink=(.70, .70, .68), paper=(.014, .030, .085), corner=3)),
                 Stamp((0, 143, 1040), n, (0, 0, 1), depth=10, parts=["amplifier"], **label([("230 V", "Inter", 800, 11, (0, 5)), ("PERIGO DE MORTE", "Inter", 700, 4.6, (0, -9))], (58, 34), px=10, ink=(.02, .02, .02), paper=(.70, .44, .01), corner=2)),
                 Stamp((0, 74, 1700), n, (0, 0, 1), depth=30, parts=["pole"], facing=.5, **label([("C-17", "Inter", 800, 26, (0, 0))], (92, 44), px=5, ink=(.02, .03, .07)))]
    m.paints = dict(zinc=zinc, bolt=zinc, horn=enamel((.50, .50, .48), .42, wear=.25, dirt=.9), driver=enamel((.36, .365, .36), .46, wear=.3, dirt=.9), cabinet=enamel((.40, .405, .40), .44, wear=.35, dirt=.9), cable=rubber())
    m.atlases = dict(column=dict(res=1024, reach=.25, edge_scale=3.0, rays=8))
    m.errors = (.003, .012, .04)
    m.extras = dict(lod=[7, 24, 70], points={f"horn_{i}": [float(q) for q in ((s.rot("z", a) @ np.array([0, .45, 0]))[0], z / 1000, -(s.rot("z", a) @ np.array([0, .45, 0]))[1])] for i, (a, z) in enumerate(((0, 4780), (90, 4780), (180, 4430), (270, 4430)))})
    return m


def grille():
    """Loudspeaker let into the wall beside a stair door. The wall is the plane z = 0 in game space; it looks towards -Z."""
    m = Model("grille")
    p = s.box((0, 4, 0), (190, 16, 260), 5)
    p = s.cut(p, s.meet(s.repeat(s.box((0, 0, 0), (142, 40, 5.4), 2), "z", 11, -5, 9), s.box((0, 0, 22), (400, 400, 160), 2)), r=.8)
    p = s.join(p, s.box((0, -6, 0), (170, 6, 240), 1), s.box((0, 13, -92), (92, 4, 34), 1.4), r=1)
    m.add("body", solid(p, (-98, -10, -133), (98, 17, 133), "enamel", h=1.8, error=.22, name="grille"), solid(s.sphere((70, 11, -92), 4.2), (64, 6, -98), (76, 17, -86), "lamp#light", h=.6, error=.06, name="light"))
    for i, (x, z) in enumerate(((-84, 119), (84, 119), (-84, -119), (84, -119))):
        m.stamps.append(Stamp((x, 12, z), (0, 1, 0), (0, 0, 1), depth=4, parts=["grille"], **screw_head(9, 16, "slot", i)))
    m.stamps.append(Stamp((0, 15, -92), (0, 1, 0), (0, 0, 1), depth=4, parts=["grille"], **label([("INFORMAÇÃO", "Inter", 700, 6.6, (0, 5)), ("INFORMATION", "Inter", 500, 4.6, (0, -6))], (88, 30), px=16, ink=(.70, .70, .68), paper=(.014, .030, .085), corner=1)))
    m.paints = dict(enamel=enamel((.48, .475, .45), .36, wear=.35, dirt=1.0), lamp=plain((.05, .30, .06), .12))
    m.atlases = dict(grille=dict(res=1024, reach=.03, edge_scale=1.0))
    m.errors = (.0006, .0025, .009)
    m.extras = dict(lod=[1.4, 5, 16])
    return m
