"""The master plan as data: terrain, plots and buildings. Everything else reads geometry from here.

`buildings.tbl` and `parts.tbl` are the slice, drawn by hand. `district.tbl` holds institutions with their plots and zones of
houses; `grow.settle` divides the zones along the streets and water lines of `fabric`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
import shapely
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

#: Halls stay solid: they are lit from above.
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
    poly: Polygon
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
    #: Export chunk. The houses of one zone share it.
    chunk: str = ""

    def __post_init__(self):
        self.chunk = self.chunk or self.slug

    @property
    def rect(self) -> tuple[float, float, float, float]:
        """Bounding box. Only plots of the slice and halls are true rectangles."""
        return self.poly.bounds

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

    @cached_property
    def court(self) -> Polygon | None:
        """Courtyard of a deep plot. Rooms need a window within 13 m, so only halls stay solid."""
        x0, y0, x1, y1 = self.rect
        if min(x1 - x0, y1 - y0) < 30 or self.roof in HALLS or in_slice(self) or self.id in TOWERS or "car park" in self.use:
            return None
        wing = 11.5 + self.year % 3
        yard = self.poly.buffer(-wing, join_style="mitre").difference(unary_union([p.poly.buffer(3.6, join_style="mitre") for p in self.parts]))
        yard = max(getattr(yard, "geoms", [yard]), key=lambda g: g.area)
        return yard if yard.area > 60 else None

    @property
    def main(self) -> Polygon:
        """The plot without its lower parts and its courtyard."""
        cut = [p.poly for p in self.parts] + ([self.court] if self.court else [])
        left = self.poly.difference(unary_union(cut)) if cut else self.poly
        return max(getattr(left, "geoms", [left]), key=lambda g: g.area)

    def regions(self) -> list[tuple[Polygon, float, str]]:
        """Every roof of the building as (outline, level, what it is), main roof first."""
        return self._regions

    @cached_property
    def _regions(self):
        main, low = self.main, [p.poly for p in self.parts]
        if low and not in_slice(self):  # a strip of the tall part too thin to stand between terrace and street goes to the terrace
            thick = main.buffer(-0.35, join_style="mitre").buffer(0.36, join_style="mitre")
            for thin in shapely.get_parts(main.difference(thick)):
                i = max(range(len(low)), key=lambda k: thin.buffer(0.02).intersection(low[k].boundary).length)
                if thin.length > 2.4 and thin.area > 0.05 and thin.distance(low[i]) < 0.02:
                    low[i] = max(shapely.get_parts(unary_union([low[i], thin.buffer(0.011, join_style="mitre").intersection(self.poly)])), key=lambda g: g.area)
            main = main.difference(unary_union(low)).buffer(-0.02, join_style="mitre", mitre_limit=20).buffer(0.02, join_style="mitre", mitre_limit=20)  # no hairline spikes
            main = max(shapely.get_parts(main), key=lambda g: g.area)
        return [(main, self.top, "main roof")] + [(q, self.level(p.k), p.what) for q, p in zip(low, self.parts)]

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


def rows(path: Path) -> list[Building]:
    """One table as written, with rectangular plots."""
    out = []
    for no, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        c = [x.strip() for x in line.split("|")]
        if len(c) != 12:
            raise ValueError(f"{path.name}:{no}: expected 12 columns, found {len(c)}")
        n, gf, fh = c[5].split()
        out.append(Building(c[0], c[1], c[2], int(c[3]), box(*map(float, c[4].split())), int(n), float(gf), float(fh), c[6], c[7], c[8], float(c[9]), tuple(map(float, c[10].split())), c[11]))
    return out


@lru_cache(maxsize=1)
def _settled():
    from . import grow

    slice_ = rows(HERE / "buildings.tbl")
    by = {b.id: b for b in slice_}
    for line in (HERE / "parts.tbl").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            i, rect, k, what = (c.strip() for c in line.split("|"))
            by[i].parts.append(Part(box(*map(float, rect.split())), int(k), what))
    town, yards = grow.settle(rows(HERE / "district.tbl"), slice_, Building, Part, ground)
    out = slice_ + town
    ids = [b.id for b in out]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate building ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    tree = shapely.STRtree([b.poly for b in out])
    for a in out:
        a.neighbours = [out[i].id for i in sorted(tree.query(a.poly, predicate="dwithin", distance=7.0)) if out[i] is not a]
    return out, yards


def load() -> list[Building]:
    """Every building of the district, with the ids of the buildings within 7 m of it."""
    return _settled()[0]


def yards() -> list[Polygon]:
    """Unbuilt ground inside the blocks."""
    return _settled()[1]


def in_slice(b: Building) -> bool:
    x0, y0, x1, y1 = b.rect
    return x0 < SLICE[2] and x1 > SLICE[0] and y0 < SLICE[3] and y1 > SLICE[1] + 10
