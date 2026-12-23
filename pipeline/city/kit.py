"""How things are built in Alvar: facades with joinery, roofs with upstands and outlets, and what people fix to them.

A `Face` is one wall plane: s runs to the right seen from outside, z is height above the sea, out is away from the wall.
Dimensions follow docs/reference/visual-standard.md section 2.
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from geo import shapes as g
from geo.mesh import MAT, Builder, material

UP = g.UP
RENDER, WARM, PRECAST, RAW, SCREED = (MAT[n] for n in ("render_white", "render_warm", "precast_white", "concrete_raw", "concrete_screed"))
GRAVEL, MEMBRANE, FELT, PAVER, DECK = (MAT[n] for n in ("gravel_roof", "membrane_white", "bitumen_mineral", "paver_roof", "timber_deck"))
GALV, WHITE, DARK, ALU, RUST, ZINC = (MAT[n] for n in ("galvanised", "steel_painted_white", "steel_painted_dark", "aluminium_brushed", "rust", "copper_patina"))
STONE, TILE, ENAMEL, OAK, PLASTIC, RUBBER = (MAT[n] for n in ("granite_kerb", "tile_white_glazed", "enamel_white", "timber_oak", "plastic_white", "rubber_floor"))
GLASS, CLEAR, FABRIC, BRICK, SOIL = (MAT[n] for n in ("glass_facade", "glass_clear", "fabric_awning", "brick_common", "soil"))
LEAF, BARK, CLAY, COLOUR = material("foliage", "copper_patina"), material("bark", "timber_deck"), material("terracotta", "brick_common"), material("paint_colour", "fabric_awning")


#: In the town's middle level only windows this close to the roof keep their recess, in metres.
RECESS = 4.0


class Face:
    """A wall that collects its openings first and is meshed once by `close`."""

    def __init__(self, b: Builder, p, q, z0, z1, mat, el=None):
        self.b, self.p, self.q, self.z0, self.z1, self.mat = b, np.asarray(p, float), np.asarray(q, float), z0, z1, mat
        self.len = float(np.linalg.norm(self.q - self.p))
        self.d = np.array([*(self.q - self.p) / self.len, 0.0])
        self.n = np.array([self.d[1], -self.d[0], 0.0])
        self.el, self.holes, self.fill = el, [], []
        #: Dirt multiplier and year of the house, where a chunk holds several.
        self.soil: float | None = None
        self.year: int | None = None
        #: Floor levels behind the wall, for the rooms that show through coated glass.
        self.floors: list[float] = []
        #: What the weathering pass needs to know. A house sets the first three for its own walls.
        self.street, self.base, self.top = False, z0, z1
        #: Where a bridge meets the wall, (s0, s1, z0, z1): no balcony there.
        self.taken: list[tuple] = []
        #: Steel fixings (s, z) that rust, and undersides of slabs and mouldings (s0, s1, z) that drip.
        self.weeps: list[tuple[float, float]] = []
        self.ledges: list[tuple[float, float, float]] = []

    def room(self, z):
        """Floor line and storey height behind windows whose lower edges are at heights z."""
        z = np.asarray(z, float)
        if len(self.floors) < 2:
            return z - 0.9, np.full(z.shape, 3.0)
        f = np.array(self.floors)
        k = np.clip(np.searchsorted(f, z + 0.3) - 1, 0, len(f) - 2)
        return f[k], np.clip(f[k + 1] - f[k], 2.4, 7.5)

    @property
    def side(self) -> str:
        return "snew"[int(np.argmax([-self.n[1], self.n[1], self.n[0], -self.n[0]]))]

    def pt(self, s, z, out=0.0):
        s, z, out = (np.asarray(v, float)[..., None] for v in (s, z, out))
        return np.array([*self.p, 0.0]) + s * self.d + z * UP + out * self.n

    def block(self, s0, s1, z0, z1, o0, o1, mat, bevel=0.008, skip="", **kw):
        """Box in wall coordinates; o0 to o1 is the range away from the wall. Skip letters: f outside, k wall side, l r t b."""
        c = self.pt((s0 + s1) / 2, (z0 + z1) / 2, (o0 + o1) / 2)
        g.boxes(self.b, c, [[abs(s1 - s0) / 2, abs(o1 - o0) / 2, abs(z1 - z0) / 2]], mat, bevel, skip, R=self.R, **kw)

    @property
    def R(self):
        return np.stack([self.d, -self.n, UP], 1)[None]

    def blocks(self, S0, S1, Z0, Z1, o0, o1, mat, bevel=0.006, skip="", **kw):
        S0, S1, Z0, Z1, o0, o1 = np.broadcast_arrays(*(np.atleast_1d(np.asarray(v, float)) for v in (S0, S1, Z0, Z1, o0, o1)))
        if len(S0):
            H = np.stack([(S1 - S0) / 2, (o1 - o0) / 2, (Z1 - Z0) / 2], 1)
            g.boxes(self.b, self.pt((S0 + S1) / 2, (Z0 + Z1) / 2, (o0 + o1) / 2), H, mat, bevel, skip, R=np.repeat(self.R, len(S0), 0), **kw)

    def opening(self, s, z, w, h, kind="casement", depth=0.16, blind=None, sill=True, frame=WHITE, surround=0.0, col=GLASS):
        """Opening centred on s with its sill at z. blind: None for no roller shutter, else how far it is down, 0-1."""
        if self.b.units:
            w, h, depth = round(w * 20) / 20, round(h * 20) / 20, round(depth, 2)
        s0, s1 = s - w / 2, s + w / 2
        if s0 < 0.12 or s1 > self.len - 0.12 or z < self.z0 or z + h > self.z1 - 0.05:
            return False
        if any(s0 < q[2] + 0.04 and s1 > q[0] - 0.04 and z < q[3] + 0.04 and z + h > q[1] - 0.04 for q in self.holes):
            return False
        self.holes.append((s0, z, s1, z + h, depth))
        self.fill.append(dict(s0=s0, z0=z, s1=s1, z1=z + h, kind=kind, depth=depth, blind=blind, sill=sill, frame=frame, surround=surround, col=col))
        return True

    # --- joinery, meshed in batches ------------------------------------------------------------------------------------
    def close(self, base=None, arris=0.012):
        b = self.b
        with b.element(self.el):
            g.wall(b, self.p, self.q, self.z0, self.z1, self.mat, self.holes, arris=0 if b.units else arris, pane=GLASS, streaks=not b.units, step=1e3 if b.units else 6.0, flush=self.top - RECESS if b.units else None, grip=self.top - 4.5 if b.units else None, skins=[self.skin(q) if not b.coarse_ships or self.low(q[3]) else None for q in self.holes] if b.units or not b.coarse_ships else None)
        b.walls.append(self)
        self.shut()
        if self.fill and b.units:
            self.units()
        elif self.fill:
            self.fittings(self.fill)
        return self

    def low(self, z1):
        """Windows of the lower storeys. Where a chunk has no finest level they are a picture on the wall."""
        return z1 <= self.top - RECESS

    def shut(self):
        """Collision of every opening that is closed: one flat surface over all of it. Panes alone leave slits at the frames."""
        for f in self.fill:
            if f["kind"] != "void" and f["col"] != CLEAR and not (f["kind"] == "garage" and not self.b.units and (f["blind"] or 1.0) <= 0.98) and not (self.b.units and f["z1"] <= self.top - 4.5 and f["depth"] <= 0.5):  # there the wall runs flat, see `grip`
                self.b.hit([self.pt(f["s0"], f["z0"], -f["depth"]), self.pt(f["s1"], f["z0"], -f["depth"]), self.pt(f["s1"], f["z1"], -f["depth"]), self.pt(f["s0"], f["z1"], -f["depth"])], [(0, 1, 2), (0, 2, 3)], f["frame"] if f["kind"] in ("door", "garage", "louvre") else GLASS)

    def skin(self, hole):
        """How an opening looks from 45 m on, see `geo.shapes.wall`. None: it stays a hole, as loggias, gaps and clear panes do."""
        f = next((f for f in self.fill if f["s0"] == hole[0] and f["z0"] == hole[1]), None)
        if f is None or f["kind"] == "void" or f["col"] == CLEAR or hole[4] > 0.5:
            return None
        if f["kind"] in ("door", "louvre", "garage"):
            return (GALV if f["kind"] == "garage" else f["frame"], 0, 0.0, PLASTIC)
        w = f["s1"] - f["s0"]
        if self.b.units and not self.b.coarse_ships and hole[3] < self.top - 2 * RECESS:  # low storeys of the town: a pane is enough
            return GLASS, 0, f["blind"] or 0.0, PLASTIC
        return f["frame"], {"fix": 1, "shop": max(1, round(w / 1.5))}.get(f["kind"], 2 if w > 0.85 else 1), f["blind"] or 0.0, PLASTIC

    def units(self):
        """Everything in the openings as shared props. The wall keeps the glass, which knows its room, and what can be touched."""
        b = self.b
        glazed = [f for f in self.fill if f["kind"] not in ("void", "door", "garage", "louvre")]
        for gm in {f["col"] for f in glazed}:
            s0, s1, z0, z1, dep = np.array([[f[k] for k in ("s0", "s1", "z0", "z1", "depth")] for f in glazed if f["col"] == gm], float).T
            high = z1 > self.top - RECESS  # lower ones are painted on the wall at the coarse level, see `wall`
            for some, lods in ((high, (0, 1) if b.coarse_ships else (0,)), (~high, (0,))):
                g.panes(b, self.pt(s0 + 0.03, z0 + 0.03, 0.03 - dep)[some], self.d, (s1 - s0 - 0.06)[some], (z1 - z0 - 0.06)[some], gm, lods=lods, col=False, floor=self.room(z0)[0][some], storey=self.room(z0)[1][some])
        for f in self.fill:
            w, h = f["s1"] - f["s0"], f["z1"] - f["z0"]
            if f["kind"] == "void":
                continue
            if f["kind"] == "door":
                self.door(f["s0"], f["s1"], f["z0"], f["z1"])
            sill = 0 if not f["sill"] else STONE if self.mat != RENDER else PRECAST
            if b.coarse_ships and self.low(f["z1"]) and not f["surround"]:  # behind its own picture nobody sees the unit
                if sill:
                    self.block(f["s0"] - 0.04, f["s1"] + 0.04, f["z0"] - 0.045, f["z0"] + 0.012, 0, 0.05, sill, 0, "klr", lods=(1,), chart=False, col=False)
                continue
            blind = "x" if f["blind"] is None else round(f["blind"] * 4)
            self.prop("-".join(map(str, ("unit", f["kind"], *(round(v * 100) for v in (w, h, f["depth"], f["surround"])), f["frame"], sill, blind))), f["s0"], f["z0"])

    def fittings(self, F, glass=True):
        """Frames, sashes, panes, sills, surrounds, shutters and leaves of the openings F."""
        b = self.b
        col = lambda k, fs: np.array([f[k] for f in fs], float)
        for frame in {f["frame"] for f in F}:
            fs = [f for f in F if f["frame"] == frame and f["kind"] not in ("void", "door", "garage", "louvre")]
            if fs and b.far:  # from a distance a window is a recess, a pane and a sill
                s0, s1, z0, z1, dep = (col(k, fs) for k in ("s0", "s1", "z0", "z1", "depth"))
                g.panes(b, self.pt(s0, z0, 0.04 - dep), self.d, s1 - s0, z1 - z0, GLASS, lods=(1,), col=False, floor=self.room(z0)[0], storey=self.room(z0)[1])
                continue
            if not fs:
                continue
            s0, s1, z0, z1, dep = (col(k, fs) for k in ("s0", "s1", "z0", "z1", "depth"))
            g.ring_frame(b, self.pt(s0, z0, 0.07 - dep), self.d, s1 - s0, z1 - z0, [(0, 0), (0.05, 0), (0.05, -0.03)], frame, lods=(0, 1) if glass and b.coarse_ships else (0,))
            if not glass:
                g.ring_frame(b, self.pt(s0, z0, 0.06 - dep), self.d, s1 - s0, z1 - z0, [(0, 0), (0.09, 0)], frame, lods=(1,))
            leaves = []  # each sash: s0, z0, w, h, plane
            bars = []
            for f in fs:
                a, c, lo, hi, w = f["s0"] + 0.05, f["s1"] - 0.05, f["z0"] + 0.05, f["z1"] - 0.05, f["s1"] - f["s0"]
                k, out = f["kind"], 0.055 - f["depth"]
                if k == "transom":
                    bars.append((a, c, hi - 0.48, hi - 0.42, out - 0.03, out + 0.02))
                    leaves.append((a, hi - 0.42, c - a, 0.42, out, f))
                    hi, k = hi - 0.48, "casement"
                if k in ("casement", "french"):
                    n = 2 if w > 0.85 else 1
                    if w > 2.0:
                        n = 3
                    ww = (c - a) / n
                    if k == "french":
                        bars.append((a + 0.02, c - 0.02, lo, lo + 0.42, out - 0.02, out + 0.008))
                    leaves += [(a + i * ww, lo, ww, hi - lo, out, f) for i in range(n)]
                elif k == "slide":
                    ww = (c - a) / 2 + 0.03
                    leaves += [(a, lo, ww, hi - lo, out, f), (c - ww, lo, ww, hi - lo, out - 0.035, f)]
                elif k == "shop":
                    n = max(1, round((c - a) / 1.5))
                    leaves += [(a + i * (c - a) / n, lo, (c - a) / n, hi - lo, out, f) for i in range(n)]
                elif k == "fix":
                    leaves.append((a, lo, c - a, hi - lo, out, f))
            L = np.array([l[:5] for l in leaves])
            rail = 0.035 if fs[0]["kind"] in ("fix", "shop") else 0.05
            g.ring_frame(b, self.pt(L[:, 0], L[:, 1], L[:, 4]), self.d, L[:, 2], L[:, 3], [(0, 0), (rail, 0), (rail, -0.022)], frame, lods=(0,))
            for gm in sorted({l[5]["col"] for l in leaves}) if glass else ():
                m = np.array([l[5]["col"] == gm for l in leaves])
                g.panes(b, self.pt(L[m, 0] + 0.03, L[m, 1] + 0.03, L[m, 4] - 0.018), self.d, L[m, 2] - 0.06, L[m, 3] - 0.06, gm, lods=(0, 1) if b.coarse_ships or gm == CLEAR else (0,), back=gm == CLEAR, col=False, floor=self.room(L[m, 1])[0], storey=self.room(L[m, 1])[1])
                if gm == CLEAR:  # a body can go through these, so the game keeps them, not the static collision
                    for s, z, w, h, out in L[m]:
                        b.fact("panes", centre=tuple(self.pt(s + w / 2, z + h / 2, out - 0.018)), toward=self.n, half=[round(w / 2 - 0.03, 3), round(h / 2 - 0.03, 3)])
            for f in fs:  # joints between sashes and frame
                if f["col"] != CLEAR and glass:
                    self.dark(f["s0"], f["s1"], f["z0"], f["z1"], -0.02 - f["depth"])
            if bars:
                B = np.array(bars)
                self.blocks(*B.T, frame, 0.003, "k", lods=(0, 1) if b.coarse_ships or not glass else (0,), chart=False)
        sills = [f for f in F if f["sill"]]
        if sills:
            s0, s1, z0, dep = (col(k, sills) for k in ("s0", "s1", "z0", "depth"))
            self.blocks(s0 - 0.04, s1 + 0.04, z0 - 0.045, z0 + 0.012, -dep + 0.05, 0.05, STONE if self.mat != RENDER else PRECAST, 0.006 if glass else 0, "k", lods=(0, 1))
        sur = [f for f in F if f["surround"] > 0 and not b.far]
        if sur:
            s0, s1, z0, z1, w = (col(k, sur) for k in ("s0", "s1", "z0", "z1", "surround"))
            w = float(w[0])
            g.ring_frame(b, self.pt(s0, z0), self.d, s1 - s0, z1 - z0, [(-w, 0), (-w, 0.022), (-w + 0.008, 0.03), (-0.008, 0.03), (0.0, 0.022), (0.0, -0.02)], STONE, col=True)
        for f in F:
            w, h, out = f["s1"] - f["s0"], f["z1"] - f["z0"], 0.09 - f["depth"]
            if f["blind"] is not None:
                self.roller(f["s0"] + 0.01, f["s1"] - 0.01, f["z1"], f["blind"] * (h - 0.05), out, box_=0.16)
            if f["kind"] == "garage":
                self.roller(f["s0"], f["s1"], f["z1"], h * (f["blind"] or 1.0), out, box_=0.0, pitch=0.09, mat=GALV)
                if (f["blind"] or 1.0) > 0.98:
                    self.dark(f["s0"], f["s1"], f["z0"] - 0.02, f["z1"], out - 0.03)
            if f["kind"] == "louvre":
                k = max(2, int(h / (0.45 if b.far else 0.09)))
                zz = f["z0"] + (np.arange(k) + 0.5) * h / k
                R = self.R @ np.array([[1, 0, 0], [0, 0.72, -0.69], [0, 0.69, 0.72]])
                g.boxes(b, self.pt(np.full(k, (f["s0"] + f["s1"]) / 2), zz, np.full(k, -0.06)), (w / 2, 0.055, 0.004), f["frame"], 0, R=np.repeat(R, k, 0), lods=(0, 1), col=False, chart=False)
                self.block(f["s0"], f["s1"], f["z0"], f["z1"], -f["depth"] - 0.02, -f["depth"], DARK, 0, lods=(0, 1), chart=False)
            if f["kind"] == "door":
                self.leaf(f["s0"], f["s1"], f["z0"], f["z1"], -f["depth"], f["frame"])
        return self

    def roller(self, s0, s1, top, drop, out, box_=0.16, pitch=0.055, mat=PLASTIC):
        """Roller shutter: housing, guides and individual slats."""
        b = self.b
        with b.element():
            if box_:
                self.block(s0, s1, top - box_, top, out - 0.05, out + 0.03, mat, 0, "ktlr", lods=(0, 1), chart=False)
            z1, n = top - box_, int(max(0, drop - box_) / pitch)
            if n < 2:
                return
            z = z1 - np.arange(n + 1) * pitch
            for lod, m in ((0, n), (1, 1)):
                zt, zb = (z[:-1], z[1:]) if lod == 0 else (z[:1], z[-1:])
                gap = 0.009 if lod == 0 else 0.0
                face = np.stack([self.pt(np.full(m, s0), zb + gap, out + 0.006), self.pt(np.full(m, s1), zb + gap, out + 0.006), self.pt(np.full(m, s1), zt, out), self.pt(np.full(m, s0), zt, out)], 1)
                T = np.stack([np.stack([0 * zt, zb + gap], 1), np.stack([0 * zt + s1 - s0, zb + gap], 1), np.stack([0 * zt + s1 - s0, zt], 1), np.stack([0 * zt, zt], 1)], 1)
                F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(m)[:, None, None]).reshape(-1, 3)
                b.put(face, self.n * 0.99 + UP * 0.12, T, F, mat, (lod,))
                if lod == 0:
                    slot = np.stack([self.pt(np.full(m, s0), zb, out - 0.004), self.pt(np.full(m, s1), zb, out - 0.004), self.pt(np.full(m, s1), zb + gap, out + 0.004), self.pt(np.full(m, s0), zb + gap, out + 0.004)], 1)
                    S = np.stack([np.stack([0 * zt, 0 * zt], 1), np.stack([0 * zt + s1 - s0, 0 * zt], 1), np.stack([0 * zt + s1 - s0, 0 * zt + 0.012], 1), np.stack([0 * zt, 0 * zt + 0.012], 1)], 1)
                    b.put(slot, -UP * 0.8 + self.n * 0.6, S, F, mat, (0,), wear=0)
            b.hit([self.pt(s0, z[-1], out), self.pt(s1, z[-1], out), self.pt(s1, z1, out), self.pt(s0, z1, out)], [(0, 1, 2), (0, 2, 3)], mat)
            self.block(s0, s1, z[-1] - 0.03, z[-1], out - 0.01, out + 0.014, mat, 0, "klr", lods=(0,), chart=False, col=False)

    def leaf(self, s0, s1, z0, z1, plane, mat, panels=2, handle=True):
        """Door leaf in a frame, with a kick plate, lever and hinges."""
        self.door(s0, s1, z0, z1)
        self.blocks([s0, s1 - 0.06, s0 + 0.06], [s0 + 0.06, s1, s1 - 0.06], [z0, z0, z1 - 0.06], [z1, z1, z1], plane - 0.02, plane + 0.07, mat, 0.005, "k", lods=(0, 1))
        self.block(s0 + 0.064, s1 - 0.064, z0 + 0.012, z1 - 0.064, plane - 0.02, plane + 0.03, mat, 0.004, "k")
        self.dark(s0, s1, z0 - 0.02, z1, plane - 0.024)
        if panels:
            h = (z1 - z0 - 0.3) / panels
            for i in range(panels):
                g.ring_frame(self.b, self.pt(s0 + 0.17, z0 + 0.15 + i * h, plane + 0.03), self.d, s1 - s0 - 0.34, h - 0.1, [(0, 0), (0.012, 0.012), (0.03, 0.012), (0.045, -0.004)], mat, lods=(0,))
        if handle:
            self.block(s1 - 0.16, s1 - 0.12, z0 + 0.95, z0 + 1.15, plane + 0.03, plane + 0.036, ALU, 0.002, lods=(0,), chart=False)
            g.tube(self.b, [self.pt(s1 - 0.14, z0 + 1.08, plane + 0.03), self.pt(s1 - 0.14, z0 + 1.08, plane + 0.08), self.pt(s1 - 0.27, z0 + 1.08, plane + 0.08)], 0.009, ALU, bend=0.015, lods=(0,), col=False)

    def dark(self, s0, s1, z0, z1, out):
        """The unlit room behind the joints of a door or shutter. Without it the sea shows through a 4 mm gap."""
        m = 0.06  # it reaches behind the wall, or a slanting look slips past its edge
        g.quad(self.b, self.pt([s0 - m, s1 + m, s1 + m, s0 - m], [z0 - m, z0 - m, z1 + m, z1 + m], out), DARK, (0, 1) if self.b.coarse_ships else (0,), col=False, chart=False)

    def door(self, s0, s1, z0, z1):
        low = z0 < self.base + 0.6
        self.b.fact("doors", "street" if self.street and low else "roof", pos=self.pt((s0 + s1) / 2, z0, 0.35), toward=self.n, width=round(float(s1 - s0), 3), height=round(float(z1 - z0), 3))

    # --- fixed to the wall ---------------------------------------------------------------------------------------------
    def band(self, z, prof, mat, s0=0.0, s1=None, ends=0.0, lods=(0, 1, 2)):
        """Moulding along the wall. Profile is (out, up), counter-clockwise."""
        s1 = self.len if s1 is None else s1
        if max(q[0] for q in prof) >= 0.04:
            self.ledges.append((s0, s1, z + min(q[1] for q in prof)))
        a, c = self.pt(s0 - ends, z), self.pt(s1 + ends, z)
        g.sweep(self.b, prof, [a, c], mat, lods=lods)

    def balcony(self, s0, s1, z, depth=1.05, rail="balusters", slab=PRECAST, th=0.16, mat=WHITE, h=1.05, dividers=()):
        """Slab with a drip nib, a drain spout and a guard on three sides."""
        b = self.b
        if any(s0 < q[1] and s1 > q[0] and z - th < q[3] and z + h > q[2] for q in self.taken):
            return
        if b.units:
            s1, depth = s0 + round((s1 - s0) * 10) / 10, round(depth, 1)
            rail = "half" if b.far else rail  # a solid breast reads from afar, bars do not
        self.weeps += [(s0 + 0.1, z - th), (s1 - 0.1, z - th)]
        self.ledges.append((s0, s1, z - th))
        with b.element():
            self.block(s0, s1, z - th, z, 0, depth, slab, 0.012, "k")
            self.block(s0 + 0.03, s1 - 0.03, z - th - 0.02, z - th, depth - 0.07, depth - 0.04, slab, 0, "tk", lods=(0,), chart=False)
        i = 0.05
        if rail in ("solid", "half"):
            hh, t = (h if rail == "solid" else 0.62), 0.1
            with b.element():
                self.block(s0, s1, z, z + hh, depth - t, depth, slab, 0.01, "b")
                self.block(s0, s0 + t, z, z + hh, 0, depth - t, slab, 0.01, "bk")
                self.block(s1 - t, s1, z, z + hh, 0, depth - t, slab, 0.01, "bk")
            if rail == "half":
                pts = [self.pt(s0 + i, z + h, 0.02), self.pt(s0 + i, z + h, depth - i), self.pt(s1 - i, z + h, depth - i), self.pt(s1 - i, z + h, 0.02)]
                g.tube(b, pts, 0.02, mat, bend=0.06)
                for s in np.linspace(s0 + 0.1, s1 - 0.1, max(2, int((s1 - s0) / 1.1) + 1)):
                    g.tube(b, [self.pt(s, z + hh, depth - i), self.pt(s, z + h, depth - i)], 0.012, mat, caps=False, lods=(0, 1))
        else:
            pts = np.array([self.pt(s0 + i, z, 0.02), self.pt(s0 + i, z, depth - i), self.pt(s1 - i, z, depth - i), self.pt(s1 - i, z, 0.02)])
            if b.units:
                self.prop("-".join(map(str, ("guard", *(round(v * 100) for v in (s1 - s0, depth, h)), rail, mat))), s0, z)
                top = np.array([0, 0, h])
                for a, c in zip(pts[:-1], pts[1:]):
                    b.rod(a + top, c + top, 0.022, mat)
                    b.hit([a + top * 0.09, c + top * 0.09, c + top, a + top], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], mat, infill=True)
            else:
                g.railing(b, pts, h, rail, mat, plates=False)
        for s in dividers:
            self.block(s - 0.04, s + 0.04, z, z + 1.9, 0, depth - 0.06, slab, 0.006, "kb")
        g.tube(b, [self.pt(s0 + 0.3, z - 0.03, depth - 0.02), self.pt(s0 + 0.3, z - 0.05, depth + 0.13)], 0.016, GALV, lods=(0,), col=False)

    def downpipe(self, s, z0, z1, r=0.045, mat=GALV, shoe=True):
        """Rainwater pipe with hopper, brackets and a cast shoe at street level."""
        b = self.b
        with b.element():
            path = [self.pt(s, z1, r + 0.05), self.pt(s, z0 + 0.12, r + 0.05)] + ([self.pt(s, z0 + 0.06, r + 0.16)] if shoe else [])
            g.tube(b, path, r, mat, bend=0.08)
            zs = np.arange(z0 + 0.6, z1, 1.9)
            self.weeps += [(s, float(q)) for q in zs[1::3]]  # the bracket whose screw was never galvanised
            self.blocks(np.full(len(zs), s - r - 0.02), s + r + 0.02, zs - 0.018, zs + 0.018, 0, 2 * r + 0.058, mat, 0.003, "k", lods=(0,), chart=False, col=False)
            self.block(s - 0.13, s + 0.13, z1 - 0.02, z1 + 0.22, 0.0, 0.2, mat, 0.01, "k", lods=(0, 1))
            if shoe:
                g.tube(b, [self.pt(s, z0 + 0.1, r + 0.05), self.pt(s, z0 + 1.3, r + 0.05)], r + 0.012, DARK, lods=(0, 1))

    def cable(self, pts, r=0.006, sag=0.02, mat=RUBBER, clips=0.8):
        """Loose cable clipped along the wall through (s, z) points."""
        out, clips = [], 3 * clips if self.b.units else clips
        for (s0, z0), (s1, z1) in zip(pts[:-1], pts[1:]):
            n = max(2, int(abs(s1 - s0) / clips) + 1)
            for i in range(2 * n):
                t = i / (2 * n)
                out.append(self.pt(s0 + (s1 - s0) * t, z0 + (z1 - z0) * t - (sag if i % 2 else 0) * (abs(s1 - s0) > abs(z1 - z0)), r + 0.004))
        out.append(self.pt(*pts[-1], r + 0.004))
        g.tube(self.b, out, r, mat, lods=(0,), col=False, sides=4)

    def prop(self, name, s, z, out=0.0, yaw=0.0, **kw):
        """Library prop on the wall. Its -Y side faces away from the wall."""
        p = self.pt(s, z, out)
        self.b.prop(name, *p, yaw=np.degrees(np.arctan2(self.d[1], self.d[0])) + yaw, **kw)

    def condenser(self, s, z, name="ac_small", drip=True):
        """Split unit on brackets with its insulated pipe pair into the wall and a condensate tail."""
        if not self.b.small_props:  # no machine, no pipes; their draws stay, or everything after them would turn
            self.b.rng.random((1 + drip) * (1 if self.b.el is not None else 2))
            return
        self.weeps += [(s - 0.29, z), (s + 0.29, z)]
        self.prop(name, s, z, 0.06)
        g.tube(self.b, [self.pt(s + 0.36, z + 0.2, 0.2), self.pt(s + 0.47, z + 0.2, 0.16), self.pt(s + 0.47, z + 0.75, 0.03), self.pt(s + 0.47, z + 0.75, -0.02)], 0.02, PLASTIC, bend=0.05, lods=(0, 1), col=False)
        if drip:
            g.tube(self.b, [self.pt(s + 0.2, z, 0.15), self.pt(s + 0.25, z - 0.25, 0.02), self.pt(s + 0.25, z - 0.9, 0.015)], 0.007, PLASTIC, bend=0.03, lods=(0,), col=False)

    def awning(self, s0, s1, z, out=1.2, drop=0.55, tone=None):
        """Drop-arm awning: sagging cloth, valance, front bar and arms."""
        b = self.b
        n, m = 6, 5
        S, U = np.meshgrid(np.linspace(s0, s1, n), np.linspace(0, 1, m))
        sag = 0.05 * np.sin(np.pi * U) + 0.015 * np.cos(S * 7)
        P = self.pt(S, z - drop * U - sag, 0.05 + out * U).reshape(-1, 3)
        T = np.stack([S.ravel(), (U * np.hypot(out, drop)).ravel()], 1)
        i, j = np.meshgrid(np.arange(m - 1), np.arange(n - 1), indexing="ij")
        k = (i * n + j).ravel()
        F = np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)])
        nn = g.unit(UP * out + self.n * drop)
        with b.element(tone):
            for sg in (1, -1):
                b.put(P - 0.002 * (sg < 0) * nn, sg * nn, T, F, FABRIC, (0, 1, 2))
            e = np.linspace(s0, s1, 15)
            hem = 0.17 + 0.035 * (np.arange(15) % 2)
            Q = np.concatenate([self.pt(e, np.full(15, z - drop - 0.0), out + 0.05), self.pt(e, z - drop - hem, out + 0.05)])
            H = [(a, a + 15, a + 16) for a in range(14)] + [(a, a + 16, a + 1) for a in range(14)]
            uv = np.concatenate([np.stack([e, 0 * e], 1), np.stack([e, hem], 1)])
            b.put(Q, self.n, uv, H, FABRIC, (0, 1))
            b.put(Q, -self.n, uv, H, FABRIC, (0, 1))
        b.hit(P, F, FABRIC)
        g.tube(b, [self.pt(s0, z - drop, out + 0.05), self.pt(s1, z - drop, out + 0.05)], 0.016, WHITE, lods=(0, 1))
        for s in (s0 + 0.04, s1 - 0.04):
            g.tube(b, [self.pt(s, z - drop - 0.1, 0.0), self.pt(s, z - drop, out + 0.05)], 0.011, WHITE, lods=(0, 1))


def unit(b: Builder, name: str):
    """Library prop for a name made by `Face.units` or `Face.balcony`: one window, shutter, door or balcony guard, lower left at the origin."""
    b.units = True
    kind, *spec = name.split("-")
    if kind == "guard":
        w, d, h = (int(v) / 100 for v in spec[:3])
        g.railing(b, [(0.05, -0.02, 0), (0.05, 0.05 - d, 0), (w - 0.05, 0.05 - d, 0), (w - 0.05, -0.02, 0)], h, spec[3], int(spec[4]), plates=False)
    else:
        what, w, h, depth, surround = spec[0], *(int(v) / 100 for v in spec[1:5])
        frame, sill, blind = int(spec[5]), int(spec[6]), None if spec[7] == "x" else int(spec[7]) / 4
        f = Face(b, (0, 0), (w, 0), 0, h, RENDER if sill == PRECAST else PRECAST)
        f.fittings([dict(s0=0.0, z0=0.0, s1=w, z1=h, kind=what, depth=depth, blind=blind, sill=sill > 0, frame=frame, surround=surround, col=GLASS)], glass=False)
        # The last level is what still counts from across a square: a drawn blind, a gate, a door.
        shut = 1.0 if what in ("door", "garage", "louvre") else blind or 0.0
        if shut:
            g.quad(b, f.pt([0.0, w, w, 0.0], [h * (1 - shut), h * (1 - shut), h, h], 0.06 - depth), frame if what in ("door", "louvre") else GALV if what == "garage" else PLASTIC, (2,), chart=False)
    b.col.parts, b.col.count, b.rods, b.facts = [], 0, [], []  # the wall keeps what can be touched


def back_room(b, f, s, width, depth, z, h, wall=RENDER, floor=SCREED, things=()):
    """The room behind an open shutter on face `f` at `s`: floor, walls, ceiling, a threshold, and what stands in it.

    things: (prop, metres right of the middle, metres in, yaw against the wall).
    """
    c = [f.pt(s + a, 0, -o)[:2] for a, o in ((-width / 2, 0.2), (width / 2, 0.2), (width / 2, depth), (-width / 2, depth))]
    room = shapely.geometry.polygon.orient(Polygon(c), 1.0)
    front = LineString(c[:2])
    with b.element():
        g.floor(b, room, floor, z, cell=1.5)
        g.floor(b, room, RAW, z + h, cell=2.0, down=True)
        f.block(s - width / 2, s + width / 2, z - 0.4, z, -0.24, -0.02, floor, 0.0, "b")
    gap = [q for q in f.holes if q[0] < s < q[2]][0]
    for w in ring_faces(b, room, z, z + h, wall, inward=True):
        if front.distance(Point((w.p + w.q)[:2] / 2)) < 0.05:  # the back of the street wall, with the same opening
            m = float(np.dot(f.pt(s, 0, -0.2)[:2] - w.p[:2], w.d[:2]))
            w.holes.append((m - (gap[2] - gap[0]) / 2, max(gap[1], z + 0.001), m + (gap[2] - gap[0]) / 2, min(gap[3], z + h - 0.06), 0.01))
        w.close(arris=0)
    yaw = np.degrees(np.arctan2(f.d[1], f.d[0]))
    for name, a, o, turn in things:
        b.prop(name, *f.pt(s + a, z, -o), yaw=yaw + turn)


def ring_faces(b, poly, z0, z1, mat, el=None, inward=False):
    """A Face for every edge of a polygon (outside is right of a counter-clockwise ring)."""
    out = []
    shape = shapely.geometry.polygon.orient(poly, 1.0)
    for ring in (shape.exterior, *shape.interiors):
        c = np.asarray(ring.coords)[:-1]
        if inward:
            c = c[::-1]
        out += [Face(b, p, q, z0, z1, mat, el) for p, q in zip(c, np.roll(c, -1, 0)) if np.linalg.norm(q - p) > 0.02]
    return out


# --- roofs -------------------------------------------------------------------------------------------------------------------
def wander(line_or_poly, amp, step, rng):
    """Move the points of an outline a little, the way hand-laid edges run."""
    p = shapely.segmentize(line_or_poly, step)
    c = np.asarray(p.exterior.coords)[:-1]
    n = len(c)
    ph = rng.random(3) * 7
    t = np.arange(n) / n * 2 * np.pi
    k = amp * (np.sin(5 * t + ph[0]) + 0.6 * np.sin(11 * t + ph[1]) + 0.5 * rng.normal(size=n)) / 2
    d = np.roll(c, -1, 0) - np.roll(c, 1, 0)
    d = g.unit(d)
    out = Polygon(c + np.stack([d[:, 1], -d[:, 0]], 1) * k[:, None])
    return shapely.simplify(out.buffer(0), 0.004)


def coping(b: Builder, poly, z, kind="stone", over=0.04, rng=None):
    """Cap of a parapet over its footprint, in lengths with open joints."""
    rng = b.rng if rng is None else rng
    if kind == "render":
        g.slab(b, poly, z - 0.02, z + 0.02, RENDER, bevel=0.018, cell=0, band=0, bottom=False)
        return
    if b.units and kind != "render":
        return town_coping(b, poly, z, kind, over)
    th, mat, length = {"stone": (0.05, STONE, 1.2), "precast": (0.06, PRECAST, 2.4), "metal": (0.028, GALV, 3.0), "alu": (0.03, ENAMEL, 3.0), "tile": (0.03, CLAY, 0.5)}[kind]
    cap = poly.buffer(over, join_style="mitre")
    x0, y0, x1, y1 = cap.bounds
    cuts = []
    for lo, hi, vert in ((x0, x1, True), (y0, y1, False)):
        n = int((hi - lo) / length)
        for i in range(1, 0 if b.far else n):
            q = lo + (hi - lo) * i / n + rng.normal() * 0.01
            w = 0.0035
            cuts.append(box(q - w, y0 - 1, q + w, y1 + 1) if vert else box(x0 - 1, q - w, x1 + 1, q + w))
    # Joints only cross the parapet, they never run along it.
    keep = [c for c in cuts for part in shapely.get_parts(cap.intersection(c)) if part.area < 0.007 * 0.75]
    pieces = cap.difference(unary_union(keep)) if keep else cap
    for part in shapely.get_parts(pieces):
        if part.area > 1e-3:
            with b.element():
                dz = rng.normal() * 0.0015
                g.slab(b, part, z + dz, z + th + dz, mat, bevel=0.007 if kind != "metal" else 0.004, cell=0, band=0, lods=(0, 1, 2) if b.coarse_ships else (0,))
    if not b.coarse_ships:  # one plain cap instead of a stone every 1.2 m
        with b.aside():
            for part in shapely.get_parts(cap):
                g.floor(b, part, mat, z + th, 0, 0, lods=(1, 2))
                for ring in (part.exterior, *part.interiors):
                    c = np.asarray(ring.coords)[:-1]
                    g.sweep(b, [(0, 0), (0, th)], np.column_stack([c, np.full(len(c), z)]), mat, closed=True, prof_closed=False, lods=(1,), chart=False)
    if kind in ("metal", "alu"):  # folded edge
        for part in shapely.get_parts(cap):
            for ring in (part.exterior, *part.interiors):
                c = np.asarray(ring.coords)[:-1]
                g.sweep(b, [(0.001, 0), (0.001, -0.07), (-0.006, -0.07), (-0.006, 0)][::-1], np.column_stack([c, np.full(len(c), z)]), mat, closed=True, flat=0.004, chart=False, col=False, lods=(0, 1))


def town_coping(b: Builder, poly, z, kind, over):
    """The same cap for the town: joints as dark lines at the finest level, one plain piece at the others."""
    th, mat, length = {"stone": (0.05, STONE, 1.2), "precast": (0.06, PRECAST, 2.4), "metal": (0.028, GALV, 3.0), "alu": (0.03, ENAMEL, 3.0), "tile": (0.03, CLAY, 0.5)}[kind]
    cap = shapely.simplify(poly.buffer(over, join_style="mitre"), 0.02)
    for part in shapely.get_parts(cap):
        g.slab(b, part, z - 0.01, z + th, mat, bevel=0.006, cell=0, band=0, bottom=False, lods=(0,))
        g.floor(b, part, mat, z + th, 0, 0, lods=(1, 2), col=False)
        for ring in (part.exterior, *part.interiors):
            c = np.asarray(ring.coords)[:-1]
            g.sweep(b, [(0, 0), (0, th + 0.01)], np.column_stack([c, np.full(len(c), z - 0.01)]), mat, closed=True, prof_closed=False, lods=(1,), chart=False, col=False)
            if kind in ("metal", "alu"):
                continue
            for a, q in zip(c, np.roll(c, -1, 0)):
                run = np.linalg.norm(q - a)
                m = int(run / max(length, 2.4))
                if m < 2:
                    continue
                s = (np.arange(1, m) / m)[:, None]
                d = (q - a) / run
                nn = np.array([d[1], -d[0]])
                if not part.exterior.is_ccw:
                    nn = -nn
                mid = a + s * (q - a) + nn * 0.002
                g.boxes(b, np.column_stack([mid, np.full(m - 1, z + th / 2)]), [(0.004, 0.004, th / 2 + 0.002)], DARK, 0, "tb", lods=(0,), col=False, chart=False)


def upstand(b: Builder, poly, z, mat, h=0.2):
    """Roofing turned up the walls over a cant strip and held by a screwed bar."""
    for part in shapely.get_parts(poly):
        part = shapely.geometry.polygon.orient(part, 1.0)
        for ring in (part.exterior, *part.interiors):
            c = np.asarray(ring.coords)[:-1][::-1]
            path = np.column_stack([c, np.full(len(c), z)])
            with b.element():
                g.sweep(b, [(0.085, 0.004), (0.014, 0.07), (0.014, h), (0.0, h)], path, mat, closed=True, prof_closed=False, lods=(0, 1) if b.coarse_ships else (0,), flat=0.03)
                g.sweep(b, [(0.014, h - 0.045), (0.021, h - 0.045), (0.021, h - 0.012), (0.014, h - 0.012)], path, GALV, closed=True, lods=(0,), flat=0.004, chart=False, col=False)


def outlet(b: Builder, x, y, z):
    """Roof outlet: a sump, a leaf guard, and the tide marks that prove it works."""
    b.prop("roof_drain", x, y, z)
    b.stains += [(x, y, 1.6, 0.5), (x, y, 0.5, 0.5)]


def roof_surface(b: Builder, poly, z, kind, outlets=(), cell=1.3):
    """Weathering layer with its edge detail. Kinds follow the roof programme in the plan."""
    rng = b.rng
    b.surfaces.append((poly, z, kind))
    base = {"gravel": FELT, "felt": FELT, "membrane": MEMBRANE, "terrace": PAVER, "plant": MEMBRANE, "deck": MEMBRANE, "screed": SCREED, "tile": SCREED}[kind]
    with b.element():
        g.floor(b, poly, base, z, cell=cell, band=0.3)
    upstand(b, poly, z, {PAVER: MEMBRANE, SCREED: RENDER}.get(base, base), 0.12 if kind in ("screed", "tile") else 0.2)
    if kind == "gravel":
        field = poly.buffer(-0.42, join_style="mitre")
        for o in outlets:
            field = field.difference(Point(o).buffer(0.55, 5))
        for part in shapely.get_parts(field):
            if part.area < 2:
                continue
            w = wander(part, 0.06, 0.8, rng)
            for part in shapely.get_parts(w):
                top = part.buffer(-0.12)
                if top.is_empty:
                    continue
                with b.element():
                    for t in shapely.get_parts(top):
                        g.floor(b, t, GRAVEL, z + 0.05, cell=cell, band=0.25)
                    ring = part.difference(top)
                    g.floor(b, ring, GRAVEL, lambda x, y, t=top: z + 0.004 + 0.046 * np.clip(1 - shapely.distance(shapely.points(np.asarray(x), np.asarray(y)), t) / 0.12, 0, 1), cell=0, band=0, chart=False)
    for o in outlets:
        outlet(b, *o, z)


def roof_edge(region, walls, t):
    """Split a roof outline into parapet footprint and the floor inside it. `walls` are the edges that need a parapet."""
    strips = [LineString(e).buffer(t, cap_style="square", join_style="mitre") for e in walls]
    para = unary_union(strips).intersection(region) if strips else Polygon()
    floor = region.difference(para)
    return para, max(shapely.get_parts(floor), key=lambda p: p.area)


def parapet(b: Builder, region, walls, z, h, t, mat, cap="stone", el=None, vents=True, gaps=None):
    """Inner face and coping of a parapet whose outer face belongs to the facade. Returns the clear roof area.

    gaps: where a bridge lands, the parapet stands open.
    """
    para, inside = roof_edge(region, walls, t)
    if gaps is not None and not gaps.is_empty:
        para = para.difference(gaps)
        inside = max(shapely.get_parts(region.difference(para)), key=lambda p: p.area)
    edge = region.boundary.buffer(0.01)
    for f in ring_faces(b, inside, z - 0.02, z + h, mat, el, inward=True):
        mid = f.pt(f.len / 2, 0)[:2]
        if not edge.contains(Point(mid)):
            with b.element(el):
                g.wall(b, f.p, f.q, f.z0, f.z1, mat, streaks=True)
    for part in shapely.get_parts(para):
        coping(b, part, z + h, cap)
    return inside


# --- roof furniture that is built, not bought ---------------------------------------------------------------------------------
def stair_head(b: Builder, x0, y0, x1, y1, z, h, mat, door="s", at=0.5, cap="precast", louvre=True, open_door=False, el=None, ladder=None):
    """Stair or lift house with a door over a raised sill, vent, lamp, conduit and an overhanging lid. Returns its faces."""
    poly = box(x0, y0, x1, y1)
    faces = {f.side: f for f in ring_faces(b, poly, z - 0.05, z + h, mat, el)}
    f = faces[door]
    s = f.len * at
    f.opening(s, z + 0.17, 0.88, 2.02, "void" if open_door else "door", 0.1, sill=False, frame=DARK if b.rng.random() < 0.4 else GALV)
    if louvre:
        k = {"s": "e", "n": "w", "e": "n", "w": "s"}[door]
        faces[k].opening(faces[k].len * 0.5, z + h - 0.75, 0.7, 0.45, "louvre", 0.12, sill=False, frame=GALV)
    for q in faces.values():
        q.close()
    f.block(s - 0.5, s + 0.5, z, z + 0.17, -0.1, 0.32, SCREED, 0.01, "b")  # step over the upstand
    if s + 0.75 < f.len:
        f.prop("lamp_bulkhead", s + 0.62, z + 2.0)
        f.cable([(s + 0.62, z + 2.05), (s + 0.62, z + h - 0.05)], 0.008, 0, PLASTIC)
    lid = poly.buffer(0.14, join_style="mitre")
    with b.element():
        g.slab(b, lid, z + h, z + h + 0.13, FELT if cap == "felt" else PRECAST, side=PRECAST, bevel=0.012, cell=1.5, band=0.25)
    if ladder:
        k = faces[ladder]
        c = k.pt(k.len * 0.25, 0, 0.17)
        yaw = np.degrees(np.arctan2(k.d[1], k.d[0]))
        with b.at(c[0], c[1], 0, yaw):
            g.ladder(b, z + 0.05, z + h + 0.13)
    return faces


def chimney(b: Builder, x, y, w, d, z0, z1, pots=2, mat=WARM, along="x"):
    """Rendered stack with a corbel and clay pots or slotted caps, one flue per kitchen."""
    with b.element():
        g.box(b, x - w / 2, y - d / 2, z0 - 0.05, x + w / 2, y + d / 2, z1, mat, 0.015, "b")
        g.box(b, x - w / 2 - 0.05, y - d / 2 - 0.05, z1 - 0.16, x + w / 2 + 0.05, y + d / 2 + 0.05, z1 - 0.06, mat, 0.012)
        g.box(b, x - w / 2 - 0.02, y - d / 2 - 0.02, z1, x + w / 2 + 0.02, y + d / 2 + 0.02, z1 + 0.05, MAT["concrete_raw"], 0.012, "b")
    run = (w if along == "x" else d) - 0.3
    for i in range(pots):
        o = -run / 2 + run * (i + 0.5) / pots
        px, py = (x + o, y) if along == "x" else (x, y + o)
        b.prop("chimney_pot" if (i + int(x)) % 3 else "chimney_cowl", px, py, z1 + 0.05, yaw=float(b.rng.uniform(0, 360)))
    b.stains.append((x, y, max(w, d) * 0.9, 0.35))


def rooflight(b: Builder, x, y, w, d, z, pitched=True, el=None):
    """Curbed rooflight with an aluminium frame and putty-dirty glass."""
    c = 0.26
    with b.element(el):
        g.box(b, x - w / 2, y - d / 2, z, x + w / 2, y + d / 2, z + c, MEMBRANE, 0.02, "b")
        rise = 0.28 * d / 2 if pitched else 0.04
        for sg in (-1, 1) if pitched else (1,):
            y0, y1 = (y, y + sg * (d / 2 + 0.03)) if pitched else (y - d / 2 - 0.03, y + d / 2 + 0.03)
            za, zb = z + c + 0.05 + (rise if pitched else 0), z + c + 0.05
            pts = [(x - w / 2 - 0.03, y1, zb), (x + w / 2 + 0.03, y1, zb), (x + w / 2 + 0.03, y0, za), (x - w / 2 - 0.03, y0, za)]
            pts = pts[::-1] if sg > 0 and pitched else pts
            if not pitched:
                pts = [(p[0], p[1], zb) for p in (pts[3], pts[2], pts[1], pts[0])]
            g.quad(b, pts, GLASS, chart=False)
            n = max(2, round(w / 0.7) + 1)
            for q in np.linspace(x - w / 2, x + w / 2, n):
                g.beam(b, (q, y1, zb + 0.012), (q, y0, za + 0.012), 0.045, 0.03, ALU, 0.004, lods=(0, 1), chart=False)
        if pitched:
            g.beam(b, (x - w / 2 - 0.04, y, z + c + rise + 0.075), (x + w / 2 + 0.04, y, z + c + rise + 0.075), 0.16, 0.025, ALU, 0.004, chart=False)
            for e in (-1, 1):  # cheeks close the gable
                q = x + e * (w / 2 + 0.01)
                tri = np.array([(q, y - d / 2, z + c), (q, y + d / 2, z + c), (q, y, z + c + 0.05 + rise)])
                b.put(tri, (e, 0, 0), tri[:, 1:], [(0, 1, 2)], ALU, (0, 1))
        g.box(b, x - w / 2 - 0.04, y - d / 2 - 0.04, z + c, x + w / 2 + 0.04, y + d / 2 + 0.04, z + c + 0.045, ALU, 0.006, lods=(0, 1), chart=False)


def corrugated(b: Builder, o, u, v, mat=GALV, pitch=0.076, amp=0.009, lap=0.86):
    """Corrugated sheet from corner o, spanning u across the waves and v along them, laid in lapped sheets."""
    o, u, v = (np.asarray(k, float) for k in (o, u, v))
    w, l = np.linalg.norm(u), np.linalg.norm(v)
    U, V = u / w, v / l
    n = np.cross(U, V)
    n *= np.sign(n[2]) if abs(n[2]) > 1e-6 else 1
    for i in range(int(np.ceil(w / lap))):
        a0, a1 = i * lap, min(w, (i + 1) * lap + 0.05)
        k = max(2, int((a1 - a0) / pitch * 4))
        s = np.linspace(a0, a1, k + 1)
        lift = 0.004 * (i % 2)
        end = v * (1 + 0.012 * b.rng.normal())
        with b.element():
            for lod, idx in ((0, np.arange(k + 1)), (1, np.array([0, k]))):
                q = s[idx]
                z = (amp * np.sin(2 * np.pi * q / pitch) if lod == 0 else 0 * q) + lift
                dz = amp * 2 * np.pi / pitch * np.cos(2 * np.pi * q / pitch) if lod == 0 else 0 * q
                N = g.unit(n - dz[:, None] * U)
                A = o + q[:, None] * U + z[:, None] * n
                m = len(q)
                P = np.concatenate([A, A + end])
                arc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(q), np.diff(z)))])  # measured over the waves
                T = np.concatenate([np.stack([arc, 0 * q], 1), np.stack([arc, 0 * q + l], 1)])
                F = [(j, j + 1, j + m + 1) for j in range(m - 1)] + [(j, j + m + 1, j + m) for j in range(m - 1)]
                for sg in (1, -1):
                    b.put(P, sg * np.concatenate([N, N]), T, F, mat, (0,) if lod == 0 else (1, 2))
    b.hit([o, o + u, o + u + v, o + v], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], mat)


def lean_to(b: Builder, x0, y0, x1, y1, z, h0, h1, posts=True, mat=GALV, axis="y"):
    """Shed roof of corrugated sheet on timber rails; h0 at the low side (y0 or x0), h1 at the high side."""
    if axis == "y":
        a, c = np.array([x0, y0, z + h0]), np.array([x0, y1, z + h1])
        across = np.array([x1 - x0, 0, 0])
    else:
        a, c = np.array([x0, y1, z + h0]), np.array([x1, y1, z + h1])
        across = np.array([0, y0 - y1, 0])
    corrugated(b, a - 0.1 * g.unit(c - a), across, (c - a) * 1.06, mat)
    for t in (0.04, 0.5, 0.96):
        p = a + (c - a) * t - (0, 0, 0.05)
        g.beam(b, p, p + across, 0.05, 0.08, DECK, 0.004, lods=(0, 1), chart=False)
    if posts:
        run = np.linalg.norm(across)
        for t in np.linspace(0.02, 0.98, max(2, int(run / 1.9) + 1)):
            p = a + across * t
            g.box(b, p[0] - 0.04, p[1] - 0.04, z, p[0] + 0.04, p[1] + 0.04, p[2] - 0.08, DECK, 0.005, "tb", lods=(0, 1, 2), chart=False)


def screen_wall(b: Builder, p, q, z, h, t=0.12, mat=RENDER, cap="render", el=None):
    """Low wall between two terraces."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = g.unit(q - p)
    n = np.array([-d[1], d[0]]) * t / 2
    poly = Polygon([p - n, q - n, q + n, p + n])
    for f in ring_faces(b, poly, z - 0.02, z + h, mat, el):
        f.close()
    coping(b, poly, z + h, cap, 0.03)


CLOTHES = ("cloth_sheet", "cloth_shirt", "cloth_towel", "cloth_trousers", "cloth_shirt", "cloth_towel", "cloth_small")


def washing(b: Builder, p, q, load=0.7, sag=0.06, seed=0):
    """A line between two points with things pegged to it, bunched the way people hang them."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    n = 5
    t = np.linspace(0, 1, n)
    line = p + (q - p) * t[:, None] - np.array([0, 0, 1]) * (4 * sag * t * (1 - t))[:, None]
    g.tube(b, line, 0.0025, PLASTIC, lods=(0,), col=False, sides=3)
    b.rod(p, q, 0.004, PLASTIC)
    b.fact("lines", a=tuple(p), b=tuple(q))
    rng = np.random.default_rng([seed, int(abs(p[0] * 10)), int(abs(p[1] * 10))])
    L = np.linalg.norm(q - p)
    yaw = np.degrees(np.arctan2(*(q - p)[1::-1]))
    s = 0.25 + rng.random() * 0.4
    kind = rng.integers(len(CLOTHES))
    while s < L - 0.3:
        name = CLOTHES[(kind + rng.integers(2)) % len(CLOTHES)]
        w = {"cloth_sheet": 1.5, "cloth_shirt": 0.62, "cloth_towel": 0.55, "cloth_trousers": 0.45, "cloth_small": 0.3}[name]
        if rng.random() < load and s + w < L - 0.1:
            c = p + (q - p) * ((s + w / 2) / L)
            u = (s + w / 2) / L
            b.prop(name, c[0], c[1], c[2] - 4 * sag * u * (1 - u), yaw=yaw + (180 if rng.random() < 0.5 else 0), tilt=(float(rng.normal() * 4), 0))
            s += w + 0.04 + 0.05 * rng.random()
        else:
            s += 0.3 + rng.random() * 0.6
            kind = rng.integers(len(CLOTHES))


def drying_frame(b: Builder, x0, y0, x1, y1, z, h=1.95, lines=4, load=0.6, seed=0, mat=WHITE):
    """Two T-posts and lines along X or Y, whichever is longer."""
    lx = x1 - x0 > y1 - y0
    for e in (0, 1):
        x, y = (x0 if e == 0 else x1, (y0 + y1) / 2) if lx else ((x0 + x1) / 2, y0 if e == 0 else y1)
        g.tube(b, [(x, y, z), (x, y, z + h)], 0.024, mat)
        a, c = ((x, y0, z + h), (x, y1, z + h)) if lx else ((x0, y, z + h), (x1, y, z + h))
        g.tube(b, [a, c], 0.018, mat, lods=(0, 1))
        g.box(b, x - 0.16, y - 0.16, z, x + 0.16, y + 0.16, z + 0.1, RAW, 0.012, "b", lods=(0, 1))
    for i in range(lines):
        t = (i + 0.5) / lines
        if lx:
            washing(b, (x0, y0 + (y1 - y0) * t, z + h), (x1, y0 + (y1 - y0) * t, z + h), load * (0.4 + (i % 3) * 0.4), seed=seed + i)
        else:
            washing(b, (x0 + (x1 - x0) * t, y0, z + h), (x0 + (x1 - x0) * t, y1, z + h), load * (0.4 + (i % 3) * 0.4), seed=seed + i)


def wash_tank(b: Builder, x, y, z, yaw=0.0):
    """Concrete lavadouro: two basins, one with a ribbed board, on brick legs, with a tap."""
    with b.at(x, y, z, yaw), b.element():
        for q in (-0.62, 0.0, 0.62):
            g.box(b, q - 0.05, -0.28, 0, q + 0.05, 0.28, 0.5, WARM, 0.008, "bt")
        for x0, x1 in ((-0.7, 0.0), (0.0, 0.7)):
            g.box(b, x0, -0.32, 0.5, x1, 0.32, 0.56, SCREED, 0.006, "")
            for a in ((x0, -0.32, x1, -0.26), (x0, 0.26, x1, 0.32), (x0, -0.26, x0 + 0.05, 0.26), (x1 - 0.05, -0.26, x1, 0.26)):
                g.box(b, a[0], a[1], 0.56, a[2], a[3], 0.86, SCREED, 0.012, "b", lods=(0, 1))
        k = np.arange(9)
        R = np.array([[1, 0, 0], [0, 0.86, -0.5], [0, 0.5, 0.86]])
        g.boxes(b, np.stack([0 * k + 0.35, -0.22 + k * 0.045, 0.80 - k * 0.025], 1), (0.29, 0.012, 0.012), SCREED, 0.003, R=np.repeat(R[None], 9, 0), lods=(0,), col=False, chart=False)
        g.tube(b, [(0, 0.36, 0), (0, 0.36, 1.12), (0, 0.18, 1.12), (0, 0.18, 1.05)], 0.011, GALV, bend=0.03, lods=(0, 1))


def pipe_run(b: Builder, pts, z, r=0.02, count=2, gap=0.09, mat=PLASTIC, foot=True):
    """Parallel service pipes over the roof on small rubber blocks. pts are (x, y) corners."""
    p = np.asarray(pts, float)
    d = g.unit(np.diff(p, axis=0))
    m = np.empty_like(p)
    for i in range(len(p)):
        a, c = d[max(i - 1, 0)], d[min(i, len(d) - 1)]
        v = g.unit(np.array([a[1] + c[1], -a[0] - c[0]]))
        m[i] = v / max(v @ np.array([c[1], -c[0]]), 0.4)
    h = z + (0.11 if foot else 0.01) + r
    for i in range(count):
        q = p + m * (i - (count - 1) / 2) * gap
        g.tube(b, np.column_stack([q, np.full(len(q), h)]), r, mat if i % 3 != 2 else GALV, bend=0.06, lods=(0, 1))
    if foot:
        for a, c, e in zip(p[:-1], p[1:], d):
            for s in np.arange(0.5, np.linalg.norm(c - a), 1.5):
                q = a + e * s
                w = (count - 1) * gap / 2 + 0.09
                with b.at(q[0], q[1], z, np.degrees(np.arctan2(e[1], e[0]))):
                    g.box(b, -0.06, -w, 0, 0.06, w, 0.1, RUBBER, 0.01, "b", lods=(0, 1), chart=False)


def walkway(b: Builder, pts, z, w=0.5):
    """Loose 500 mm pavers laid as a path to the plant, not quite in line."""
    p = np.asarray(pts, float)
    for a, c in zip(p[:-1], p[1:]):
        L = np.linalg.norm(c - a)
        d = (c - a) / L
        n = int(L / 0.52)
        s = (np.arange(n) + 0.5) * L / n
        j = b.rng.normal(size=(n, 2)) * 0.012
        yaw = np.arctan2(d[1], d[0]) + b.rng.normal(size=n) * 0.012
        R = np.stack([np.stack([np.cos(yaw), -np.sin(yaw), 0 * yaw], 1), np.stack([np.sin(yaw), np.cos(yaw), 0 * yaw], 1), np.tile([0, 0, 1.0], (n, 1))], 1)
        g.boxes(b, np.column_stack([a + s[:, None] * d + j, np.full(n, z + 0.022)]), (0.248, w / 2, 0.022), PAVER, 0.005, "b", R=R, lods=(0, 1))


def plant_curb(b: Builder, x0, y0, x1, y1, z, h=0.25):
    """Wrapped curb or steel rails that carry a machine clear of the roofing."""
    g.box(b, x0, y0, z, x1, y1, z + h, MEMBRANE, 0.02, "b")


def condenser_row(b: Builder, x, y, z, n, step=1.05, yaw=0.0, name="ac_small", to=None):
    """Machines on two steel rails with their pipe tails gathered to one run ending at `to`."""
    with b.at(x, y, z, yaw):
        L = n * step
        for q in (-0.16, 0.16):
            g.beam(b, (-0.1, q, 0.13), (L - 0.05, q, 0.13), 0.05, 0.05, GALV, 0.003, lods=(0, 1), chart=False)
        for s in np.arange(0.1, L, 1.0):
            g.box(b, s - 0.08, -0.26, 0, s + 0.08, 0.26, 0.105, RUBBER, 0.01, "b", lods=(0, 1), chart=False)
        for i in range(n):
            b.prop(name, i * step + 0.45, 0.14, 0.155, yaw=float(b.rng.normal() * 0.8))
            g.tube(b, [(i * step + 0.82, 0.05, 0.4), (i * step + 0.9, 0.12, 0.4), (i * step + 0.9, 0.36, 0.13)], 0.017, PLASTIC, bend=0.05, lods=(0,), col=False)
    if to is not None:
        R = g.unit(np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw))]))
        n2 = np.array([-R[1], R[0]])
        a, c = np.array([x, y]) + R * (L - 0.1) + n2 * 0.42, np.array([x, y]) + n2 * 0.42
        pipe_run(b, [a, c, *np.atleast_2d(to)], z, 0.017, min(4, n + 1), 0.055)
