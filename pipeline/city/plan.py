"""The master plan as data: terrain, streets, parcels and buildings. Everything else reads geometry from here."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).parent
SLICE = (380.0, 180.0, 540.0, 340.0)
DISTRICT = (0.0, 0.0, 1000.0, 700.0)

#: Ground level by northing. The district falls 15 m from the escarpment to the quay.
_Y = [-1e4, 70, 180, 340, 365, 560, 700, 1e4]
_Z = [2.6, 2.6, 5.2, 8.4, 8.4, 13.0, 18.0, 18.0]


def ground(x, y):
    """Street level in metres above the sea."""
    return np.interp(np.asarray(y, float), _Y, _Z)


#: Linha 2: axis, half width of the deck, top of the walkway, underside.
LINHA = dict(y=340.0, half=4.6, top=16.6, under=14.7, x0=-60.0, x1=1060.0, span=26.0)


HALLS = {"sawtooth", "vaults", "acoteia"}
TOWERS = {"Q23.1", "Q25.1", "Q18.1", "Q02.4"}


@dataclass
class Part:
    """A piece of a building whose roof lies at another floor level than the main one."""

    poly: Polygon
    k: int
    what: str


@dataclass
class Building:
    id: str
    address: str
    use: str
    year: int
    rect: tuple[float, float, float, float]
    floors: int
    gf: float
    fh: float
    structure: str
    wall: str
    roof: str
    upkeep: float
    core: tuple[float, float]
    note: str
    neighbours: list[str] = field(default_factory=list)
    parts: list[Part] = field(default_factory=list)

    @cached_property
    def poly(self) -> Polygon:
        return box(*self.rect)

    @property
    def base(self) -> float:
        """Finished ground floor: the street at the middle of the plot."""
        x0, y0, x1, y1 = self.rect
        return float(ground((x0 + x1) / 2, (y0 + y1) / 2)) + 0.12

    @property
    def low(self) -> float:
        """Where walls go into the ground."""
        return float(ground(0, self.rect[1])) - 0.6

    def level(self, k: int) -> float:
        """Structural floor level k. level(floors) is the roof."""
        return self.base + (0 if k == 0 else self.gf + (k - 1) * self.fh)

    @property
    def court(self) -> Polygon | None:
        """Courtyard of a deep plot. Rooms need a window within 13 m, so only halls stay solid."""
        x0, y0, x1, y1 = self.rect
        if min(x1 - x0, y1 - y0) < 34 or self.roof in HALLS or in_slice(self) or self.id in TOWERS or "car park" in self.use:
            return None
        wing = 11.5 if "flats" in self.use or "house" in self.use else 13.0
        # Off centre, toward the street side that has the deeper rooms.
        yard = box(x0 + wing, y0 + wing, x1 - wing - self.year % 3, y1 - wing - self.year % 2)
        # Terrace steps and the rooms behind them come first; the yard takes the shape that is left.
        for p in self.parts:
            yard = yard.difference(p.poly.buffer(3.6, join_style="mitre"))
        yard = max(getattr(yard, "geoms", [yard]), key=lambda g: g.area)
        return yard if yard.area > 60 else None

    @property
    def main(self) -> Polygon:
        """The plot without its lower parts and its courtyard."""
        cut = [p.poly for p in self.parts] + ([self.court] if self.court else [])
        return self.poly.difference(unary_union(cut)) if cut else self.poly

    def regions(self) -> list[tuple[Polygon, float, str]]:
        """Every roof of the building as (outline, level, what it is), main roof first."""
        return [(self.main, self.top, "main roof")] + [(p.poly, self.level(p.k), p.what) for p in self.parts]

    @property
    def top(self) -> float:
        return self.level(self.floors)

    @property
    def slug(self) -> str:
        return self.id.replace(".", "_").lower()

    @property
    def soil(self) -> float:
        """Dirt multiplier from upkeep and age."""
        return float(np.clip(1.45 - self.upkeep + min(2026 - self.year, 100) / 400, 0.3, 1.5))


def load(paths=(HERE / "buildings.tbl", HERE / "district.tbl")) -> list[Building]:
    """Every building of the district, with the ids of the buildings within 7 m of it."""
    out = []
    for path, no, line in ((p, i, l) for p in paths for i, l in enumerate(p.read_text().splitlines(), 1)):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        c = [x.strip() for x in line.split("|")]
        if len(c) != 12:
            raise ValueError(f"{path.name}:{no}: expected 12 columns, found {len(c)}")
        n, gf, fh = c[5].split()
        out.append(Building(c[0], c[1], c[2], int(c[3]), tuple(map(float, c[4].split())), int(n), float(gf), float(fh), c[6], c[7], c[8], float(c[9]),
                            tuple(map(float, c[10].split())), c[11]))
    ids = [b.id for b in out]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate building ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    for a in out:
        a.neighbours = [b.id for b in out if b is not a and a.poly.distance(b.poly) < 7.0]
    by = {b.id: b for b in out}
    for line in (HERE / "parts.tbl").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            i, rect, k, what = (c.strip() for c in line.split("|"))
            by[i].parts.append(Part(box(*map(float, rect.split())), int(k), what))
    for a in out:
        if not in_slice(a):
            a.parts = steps(a, by)
    return out


STEP = 3.6  # depth of one terrace


def steps(a: Building, by: dict[str, Building]) -> list[Part]:
    """Building code of 1936: next to a lower neighbour a house comes down in terraces of one floor each.

    The terraces take a stretch of the side, not all of it, placed toward the stair that serves them.
    """
    if a.id in TOWERS:
        return []
    out: list[Part] = []
    x0, y0, x1, y1 = a.rect
    for n in a.neighbours:
        c = by[n]
        gap = a.poly.distance(c.poly)
        if a.top - c.top < 1.4 or gap > 5.6 or c.id in TOWERS:
            continue
        k = max([i for i in range(1, a.floors) if a.level(i) <= c.top + 1.3], default=0)
        if k == 0 or a.level(k) < c.top - 4.6 or a.floors - k > 4:
            continue
        cx0, cy0, cx1, cy1 = c.rect
        vertical = cx0 >= x1 - 0.1 or cx1 <= x0 + 0.1  # neighbour lies east or west
        lo, hi = (max(y0, cy0), min(y1, cy1)) if vertical else (max(x0, cx0), min(x1, cx1))
        run, depth = hi - lo, (x1 - x0 if vertical else y1 - y0)
        count = a.floors - k
        if run < 6 or depth < STEP * count + 8:
            continue
        w = min(run, 7.0 + (a.year % 5) * 1.3)
        core = a.core[1] if vertical else a.core[0]
        s = float(np.clip(core - w / 2, lo, hi - w))
        for i in range(count):
            d0, d1 = STEP * i, STEP * (i + 1)
            if vertical:
                r = (x1 - d1, s, x1 - d0, s + w) if cx0 >= x1 - 0.1 else (x0 + d0, s, x0 + d1, s + w)
            else:
                r = (s, y1 - d1, s + w, y1 - d0) if cy0 >= y1 - 0.1 else (s, y0 + d0, s + w, y0 + d1)
            p = box(*r)
            if any(p.intersection(q.poly).area > 0.01 for q in out):
                break
            out.append(Part(p, k + i, f"terrace step toward {n}"))
    return out


def in_slice(b: Building) -> bool:
    x0, y0, x1, y1 = b.rect
    return x0 < SLICE[2] and x1 > SLICE[0] and y0 < SLICE[3] and y1 > SLICE[1] + 10
