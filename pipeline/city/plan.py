"""The master plan as data: terrain, streets, parcels and buildings. Everything else reads geometry from here."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon, box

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
    def top(self) -> float:
        return self.level(self.floors)

    @property
    def slug(self) -> str:
        return self.id.replace(".", "_").lower()

    @property
    def soil(self) -> float:
        """Dirt multiplier from upkeep and age."""
        return float(np.clip(1.45 - self.upkeep + min(2026 - self.year, 100) / 400, 0.3, 1.5))


def load(path: Path = HERE / "buildings.tbl") -> list[Building]:
    out = []
    for no, line in enumerate(path.read_text().splitlines(), 1):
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
    return out


def in_slice(b: Building) -> bool:
    x0, y0, x1, y1 = b.rect
    return x0 < SLICE[2] and x1 > SLICE[0] and y0 < SLICE[3] and y1 > SLICE[1]
