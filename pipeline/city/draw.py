"""Drawings of the master plan into docs/city/. From pipeline/: uv run python -m city.draw"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection
from shapely.geometry import LineString, box

from . import fabric, plan, traverse

OUT = Path(__file__).resolve().parents[2] / "docs/city"
HEIGHT = plt.get_cmap("YlGnBu")
SHADE = lambda z: HEIGHT(np.clip((z - 8) / 34, 0, 1) * 0.85 + 0.05)
LINES = ("#d1495b", "#e08e2b", "#5b3fa0")


def nice(x):
    return x[0].upper() + x[1:]


def site(ax):
    ax.add_patch(plt.Rectangle((-140, -260), 1300, 260, fc="#cfe0e8", ec="none"))
    ax.add_patch(plt.Rectangle((-45, -20), 45, 760, fc="#cfe0e8", ec="#7a98a5", lw=0.6))
    ax.add_patch(plt.Rectangle((1000, -20), 70, 760, fc="#e4e0d8", ec="#a09a8c", lw=0.6, hatch="//"))
    ax.add_patch(plt.Rectangle((-140, 700), 1300, 45, fc="#dcd9cf", ec="#a09a8c", lw=0.6, hatch=".."))
    for t, x, y, r in (("Canal da Alfândega", -22, 330, 90), ("motorway cutting", 1035, 330, 90), ("escarpment", 500, 720, 0), ("harbour", 330, -120, 0)):
        ax.text(x, y, t, rotation=r, ha="center", va="center", fontsize=9, color="#4b5d66", style="italic")


def draw_plan(path: Path):
    ns = traverse.nodes()
    es = traverse.edges(ns)
    at = {n.id: n for n in ns}
    houses = {m.id for m in ns} - {m.id for m in traverse.structures()}
    fig, ax = plt.subplots(figsize=(22, 18))
    site(ax)
    for b in plan.load():
        for poly, z, _ in b.regions():
            for g in getattr(poly, "geoms", [poly]):
                ax.fill(*g.exterior.xy, fc=SHADE(z), ec="#30383c", lw=0.35)
                for h in g.interiors:
                    ax.fill(*h.xy, fc="white", ec="#30383c", lw=0.35)
        ax.plot(*b.poly.exterior.xy, color="#1d2326", lw=0.9)
        spot = b.main.representative_point()
        big = b.id in fabric.ANCHORS or plan.in_slice(b)
        ax.text(spot.x, spot.y, f"{b.id[1:]}\n{b.top:.0f}" if big else f"{b.top:.0f}", ha="center", va="center", fontsize=6.4 if big else 4.4, color="white" if b.top > 27 else "#1d2326", linespacing=0.95)
    for y in plan.yards():
        ax.fill(*y.exterior.xy, fc="#d9e4c8", ec="none")
    for name, (line, width) in fabric.LANES.items():  # the old water lines, dotted where later streets cut them
        ax.plot(*zip(*line), color="#5a8ca8", lw=0.8, ls=(0, (1, 2)))
        p = LineString(line)
        q, ahead = p.interpolate(0.5, normalized=True), p.interpolate(0.53, normalized=True)
        turn = np.degrees(np.arctan2(ahead.y - q.y, ahead.x - q.x))
        ax.text(q.x, q.y, name.split(",")[0], fontsize=4.2, color="#2f5d78", ha="center", va="center", rotation=(turn + 90) % 180 - 90)
    for n in ns:
        if n.id not in houses:
            deck = n.id.startswith("V1")
            ax.fill(*n.poly.exterior.xy, fc="#f4f1ea" if deck else "#b9c9b0", ec="#3d4a3a", lw=0.7, alpha=0.85 if n.id not in ("F10", "F13", "D1", "H1") else 0.35)
            if not deck:
                c = n.poly.centroid
                ax.text(c.x + 3, c.y + 3, n.id, fontsize=5.6, color="#2d4427", weight="bold")
    for (s, t, _), style in zip(traverse.LEGS[:2], ("-", (0, (4, 2)))):
        used: set[str] = set()
        for color in LINES:
            r, _ = traverse.route(ns, es, s, t, used)
            if r is None:
                break
            used |= {n for n, *_ in r[1:-1]}
            pts = np.array([at[n].poly.centroid.coords[0] for n, *_ in r])
            ax.plot(pts[:, 0], pts[:, 1], color=color, lw=1.8, ls=style, alpha=0.9, solid_joinstyle="round")
    x0, y0, x1, y1 = plan.SLICE
    ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#111", lw=1.6, ls=":"))
    ax.text(x0 + 2, y1 + 2, "slice", fontsize=9)
    for name, (line, *_) in fabric.STREETS.items():
        p = LineString(line)
        q, ahead = p.interpolate(0.36, normalized=True), p.interpolate(0.4, normalized=True)
        turn = np.degrees(np.arctan2(ahead.y - q.y, ahead.x - q.x))
        ax.text(q.x, q.y + (8 if name == "Avenida da Linha" else 0), name, fontsize=7.5, color="#333", style="italic", ha="center", va="center", rotation=(turn + 90) % 180 - 90)
    ax.set(xlim=(-60, 1080), ylim=(-245, 750), aspect="equal", xlabel="x east, m", ylabel="y north, m")
    ax.set_title("Alvar, playable district. Number: building and roof level above the sea. Dotted: old water lines. Green: structures that carry runners.\n"
                 "Lines share no roof: solid from the Records Annex (1.1) to the hospital (25.1), dashed from the hospital to the mole.", fontsize=11, loc="left")
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)


def draw_axonometric(path: Path, region=None, size=(24, 15), labels=True):
    """Plan-true axonometric from the south-west, turned 30 degrees, heights to scale."""
    a = np.radians(30)
    f = lambda x, y, z: (x * np.cos(a) - y * np.sin(a), (x * np.sin(a) + y * np.cos(a)) * 0.62 + z * 0.95)
    faces = []

    def solid(poly, z0, z1, top, left, right):
        for g in getattr(poly, "geoms", [poly]):
            c = np.array(g.exterior.coords)
            if not g.exterior.is_ccw:
                c = c[::-1]
            far = max(x * np.sin(a) + y * np.cos(a) for x, y in c)
            near = min(x * np.sin(a) + y * np.cos(a) for x, y in c)
            for p, q in zip(c[:-1], c[1:]):
                d = q - p
                n = np.array([d[1], -d[0]])
                if n[0] * np.sin(a) + n[1] * np.cos(a) < 0:
                    shade = left if abs(n[0]) > abs(n[1]) else right
                    faces.append((far + near, z0, [f(*p, z0), f(*q, z0), f(*q, z1), f(*p, z1)], shade))
            faces.append((far + near, z1, [f(x, y, z1) for x, y in c], top))
            for h in g.interiors:
                faces.append((far + near, z1 + 0.01, [f(x, y, z1) for x, y in h.coords], "#6f7a80"))

    inside = (lambda p: True) if region is None else (lambda p: p.intersects(box(*region)))
    for b in plan.load():
        if inside(b.poly):
            for poly, z, _ in b.regions():
                solid(poly, b.low, z, SHADE(z), "#8f9ba0", "#e9e5da")
    for n in traverse.structures():
        if inside(n.poly) and n.id not in ("F10", "F13", "D1", "F7", "F9"):
            z0 = n.lo if n.hi - n.lo > 1.5 else n.hi - 1.5
            solid(n.poly, z0, n.hi, "#cfe3bf", "#7f9673", "#b4cba4")
    faces.sort(key=lambda t: (-t[0], t[1]))
    fig, ax = plt.subplots(figsize=size)
    ax.add_collection(PolyCollection([t[2] for t in faces], facecolors=[t[3] for t in faces], edgecolors="#2a3236", linewidths=0.35))
    if labels:
        for b in plan.load():
            if inside(b.poly):
                c = b.poly.centroid
                if b.id in fabric.ANCHORS or plan.in_slice(b):
                    ax.text(*f(c.x, c.y, b.top), b.id[1:], fontsize=6.5, ha="center", color="white" if b.top > 27 else "#1d2326")
    ax.autoscale()
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)


def block_crossings(polys_tops):
    """Share of neighbouring roof pairs in different blocks that a runner can cross without any structure."""
    ok = total = 0
    for i, (a, za, ka) in enumerate(polys_tops):
        for b, zb, kb in polys_tops[i + 1:]:
            if ka != kb and a.distance(b) < 20:
                total += 1
                g = a.distance(b)
                ok += bool(traverse.move(g, zb - za) or traverse.move(g, za - zb))
    return ok, total


def idea_grid():
    """Idea A: the engineers' grid. Square blocks of 70 m, streets of 14 m, one cornice line."""
    out = []
    for i in range(12):
        for j in range(8):
            x, y = 10 + i * 84, 10 + j * 84
            for a in range(2):
                for c in range(2):
                    p = box(x + a * 35, y + c * 35, x + a * 35 + 35, y + c * 35 + 35)
                    out.append((p, float(plan.ground(0, y + 35)) + 18, (i, j)))
    return out


def idea_ropes():
    """Idea B: ropes and water. Built bands run east, cut by narrow water lanes that fall to the harbour."""
    out = []
    for b in plan.load():
        for poly, z, _ in b.regions():
            out.append((poly, z, b.id))
    return out


def draw_ideas(path: Path):
    fig, axes = plt.subplots(1, 2, figsize=(22, 8.4))
    for ax, name, data, note in ((axes[0], "A. The engineers' grid", idea_grid(), "every street is 14 m wide and every cornice is level"),
                                 (axes[1], "B. Ropes and water (chosen)", idea_ropes(), "lanes follow old streams, plots stand square to their own lane")):
        site(ax)
        for p, z, _ in data:
            for g in getattr(p, "geoms", [p]):
                ax.fill(*g.exterior.xy, fc=SHADE(z), ec="#30383c", lw=0.4)
                for h in g.interiors:
                    ax.fill(*h.xy, fc="white", ec="#30383c", lw=0.4)
        ok, total = block_crossings(data)
        ax.set_title(f"{name}: {note}.\nRoof pairs across a street or lane that a body can cross unaided: {ok} of {total}", fontsize=12, loc="left")
        ax.set(xlim=(-60, 1080), ylim=(-30, 750), aspect="equal")
        ax.axis("off")
    fig.savefig(path, dpi=80, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    draw_ideas(OUT / "ideas.png")
    draw_plan(OUT / "plan.png")
    draw_axonometric(OUT / "axonometric.png")
    draw_axonometric(OUT / "axonometric-slice.png", plan.SLICE, (16, 13))
    with open(OUT / "buildings.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "address", "use", "year", "floors", "roof_m", "plot_m2", "structure", "wall", "roof", "upkeep", "stair_x", "stair_y", "touches", "note"])
        for b in plan.load():
            touch = " ".join(n for n in b.neighbours if next(q for q in plan.load() if q.id == n).poly.distance(b.poly) < 0.1)
            w.writerow([b.id, b.address, b.use, b.year, b.floors, round(b.top, 1), round(b.poly.area), b.structure, b.wall, b.roof, b.upkeep, *b.core, touch, b.note])
