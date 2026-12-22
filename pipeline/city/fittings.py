"""The small honest things: what a pipe ends in, and what hangs on the walls and ceilings of a room people used.

`close_ends` runs over every chunk after it is built. A service that meets a roof gets a collared curb, one that meets a wall
a rose, one that ends in the open a junction box or a blank flange. `fit_out` puts switches where the doors are, sockets where
the walls are, and signs over the way out.
"""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g
from geo.mesh import MAT, Builder
from geo.weather import Rays

from .kit import ALU, COLOUR, DARK, ENAMEL, GALV, MEMBRANE, PLASTIC, UP
from .props import prop


# --- library ---------------------------------------------------------------------------------------------------------------
@prop
def switch(b):
    """Rocker switch in a square frame. Centre of the plate at the origin."""
    g.box(b, -0.043, -0.009, -0.043, 0.043, 0, 0.043, PLASTIC, 0.002, "k", lods=(0, 1), col=False, chart=False)
    g.box(b, -0.028, -0.014, -0.028, 0.028, -0.009, 0.028, PLASTIC, 0.002, "k", lods=(0,), col=False, chart=False)


@prop
def socket(b):
    """Double socket, two dark wells in a white plate."""
    g.box(b, -0.076, -0.01, -0.043, 0.076, 0, 0.043, PLASTIC, 0.002, "k", lods=(0, 1), col=False, chart=False)
    for x in (-0.036, 0.036):
        a = np.linspace(0, 2 * np.pi, 13)[:-1]
        ring = np.column_stack([x + 0.021 * np.cos(a), np.full(12, -0.0102), 0.021 * np.sin(a)])
        b.put(ring, (0, -1, 0), ring[:, ::2], [(0, i, i + 1) for i in range(1, 11)], DARK, (0,))


@prop
def call_point(b):
    """Fire alarm button: the second honest red."""
    g.box(b, -0.045, -0.045, -0.045, 0.045, 0, 0.045, COLOUR, 0.004, "k", lods=(0, 1), col=False, chart=False)
    g.box(b, -0.026, -0.047, -0.026, 0.026, -0.045, 0.026, ENAMEL, 0, "k", lods=(0,), col=False, chart=False)


@prop
def exit_box(b):
    """Lit sign housing over a door, 0.42 x 0.22 m. The legend is a sign placed on its face."""
    g.box(b, -0.21, -0.07, -0.11, 0.21, 0, 0.11, ENAMEL, 0.006, "k", lods=(0, 1, 2), col=False, chart=False)


@prop
def floor_box(b):
    """Lid of the floor sockets between desks."""
    g.box(b, -0.13, -0.13, 0, 0.13, 0.13, 0.006, GALV, 0.002, "b", lods=(0, 1), col=False, chart=False)
    g.box(b, -0.1, -0.1, 0.006, 0.1, 0.1, 0.008, DARK, 0, "b", lods=(0,), col=False, chart=False)


@prop
def air_diffuser(b):
    """Square ceiling diffuser of nested blades, face down, ceiling at z = 0."""
    for k, r in enumerate((0.29, 0.21, 0.13)):
        for i in range(4):
            a = i * np.pi / 2
            R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
            P = np.array([(-r, -r, -0.004 - 0.004 * k), (r, -r, -0.004 - 0.004 * k), (r - 0.06, -r + 0.06, -0.03), (-r + 0.06, -r + 0.06, -0.03)]) @ R.T
            g.quad(b, P[::-1], ENAMEL, (0, 1) if k == 0 else (0,), col=False, two_sided=True, chart=False)
    g.quad(b, [(-0.07, -0.07, -0.03), (-0.07, 0.07, -0.03), (0.07, 0.07, -0.03), (0.07, -0.07, -0.03)], ENAMEL, (0, 1), col=False, chart=False)


@prop
def sprinkler(b):
    g.lathe(b, [(0, -0.052), (0.014, -0.05), (0.014, -0.047), (0.005, -0.045), (0.005, -0.012), (0.03, -0.006), (0.032, 0.0)][::-1], ALU, sides=10, flat=0.02, lods=(0, 1))


@prop
def smoke_detector(b):
    g.lathe(b, [(0, -0.05), (0.03, -0.048), (0.036, -0.03), (0.05, -0.026), (0.052, 0.0)][::-1], PLASTIC, sides=14, flat=0.02, lods=(0, 1))


@prop
def junction_box(b):
    """Weatherproof box on a wall or a tray, back at y = 0, with two glands below."""
    g.box(b, -0.055, -0.05, -0.055, 0.055, 0, 0.055, PLASTIC, 0.004, "k", lods=(0, 1), col=False, chart=False)
    for x in (-0.025, 0.025):
        g.tube(b, [(x, -0.025, -0.055), (x, -0.025, -0.075)], 0.011, DARK, lods=(0,), col=False, sides=6)


# --- ends of services --------------------------------------------------------------------------------------------------------
def collar(b: Builder, p, r):
    """Curb of a pipe through a roof: upstand dressed in membrane, a flashing cone and a clamp."""
    x, y, z = p
    with b.element():
        if r >= 0.03:
            w = r + 0.09
            g.box(b, x - w, y - w, z, x + w, y + w, z + 0.15, MEMBRANE, 0.012, "b", lods=(0, 1, 2), chart=False)
            z += 0.15
        g.lathe(b, [(r + 0.055, 0.0), (r + 0.05, 0.012), (r + 0.012, 0.06), (r + 0.012, 0.12), (r, 0.12)], MAT["rubber_floor"], sides=16, x=x, y=y, z=z, flat=0.02, lods=(0, 1))
        g.lathe(b, [(r + 0.012, 0.088), (r + 0.018, 0.088), (r + 0.018, 0.1), (r + 0.012, 0.1)], ALU, sides=16, x=x, y=y, z=z, flat=0.02, lods=(0,))


def rose(b: Builder, p, n, r):
    """Plate where a pipe goes into a wall."""
    t = g.unit(np.cross(UP, n))
    a = np.linspace(0, 2 * np.pi, 15)[:-1]
    w = r + 0.022
    rim = np.asarray(p) + w * (np.cos(a)[:, None] * t + np.sin(a)[:, None] * UP)
    P = np.concatenate([rim + n * 0.008, rim])
    k = np.arange(14)
    with b.element():
        b.put(rim + n * 0.008, n, np.column_stack([w * np.cos(a), w * np.sin(a)]), [(0, i, i + 1) for i in range(1, 13)], ENAMEL, (0, 1))
        b.put(P, np.concatenate([rim - p, rim - p]) / w, np.column_stack([np.tile(a, 2), np.repeat([0.0, 0.008], 14)]), np.concatenate([np.stack([k, (k + 1) % 14, (k + 1) % 14 + 14], 1), np.stack([k, (k + 1) % 14 + 14, k + 14], 1)]), ENAMEL, (0,))


def close_ends(b: Builder) -> dict[str, int]:
    """Finish every recorded service end. Returns how many ended in what."""
    out = dict(roof=0, wall=0, unit=0, open=0)
    a = b.finest().arrays()
    if not b.ends or not a:
        return out
    P, F = a[1].astype(float), a[0]
    T = P[F]
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    rays = Rays(T)
    done: list = []
    for p, d, r in b.ends:
        p, d = np.array(p), np.array(d)
        if any(np.linalg.norm(p - q) < r + 0.02 for q in done):
            continue  # two lengths that meet
        done.append(p)
        side = g.unit(np.cross(d, UP if abs(d[2]) < 0.9 else (1.0, 0, 0)))
        up = np.cross(side, d)
        # Look along the pipe from just outside its skin, from 0.45 m before the end to 0.12 m past it.
        A = np.arange(8) * np.pi / 4
        O = p - d * 0.45 + (np.cos(A)[:, None] * side + np.sin(A)[:, None] * up) * (r * 1.25 + 0.012)
        D = np.tile(d, (8, 1))
        t = rays.distance(O, D, 0.57)
        k = rays.first(O, D).astype(np.int64)
        met = [(t[i], N[k[i]]) for i in range(8) if t[i] < 0.565 and k[i] >= 0 and N[k[i]] @ d < -0.6]
        if len(met) >= 3:
            depth = float(np.median([m[0] for m in met]))
            n = met[0][1]
            at = p + d * (depth - 0.45)
            if n[2] > 0.7:
                collar(b, at, r)
                out["roof"] += 1
            elif abs(n[2]) < 0.3:
                rose(b, at, n, r)
                out["wall"] += 1
            else:
                out["unit"] += 1
            continue
        around = np.concatenate([np.cos(A)[:, None] * side + np.sin(A)[:, None] * up, [d]])
        if (rays.distance(p + around * (r * 1.05 + 0.004), around, 0.12) < 0.115).any() or any(np.linalg.norm(np.subtract(i["pos"][:2], p[:2])) < 1.6 and -0.3 < p[2] - i["pos"][2] < 3.0 for i in b.instances if i["prop"] in UNITS):
            out["unit"] += 1
            continue
        out["open"] += 1
        if r < 0.03 and b.units:
            continue  # thin tails of the town's machines: nobody gets close enough to follow one
        if r < 0.03:
            b.prop("junction_box", *(p + d * 0.02), yaw=float(np.degrees(np.arctan2(d[1], d[0]))) + 90 if abs(d[2]) < 0.9 else 0.0)
        else:  # blanked off, waiting for a unit that never came
            g.tube(b, [p - d * 0.01, p + d * 0.02], r + 0.035, GALV, lods=(0, 1), col=False)
    b.ends = []
    return out


#: Props that services run to.
UNITS = {"ahu", "chiller", "ac_small", "ac_twin", "ac_old", "roof_fan", "switch_box", "meter_box", "tank_round", "tank_steel", "solar_heater", "vent_pipe", "gas_bottle", "generator", "printer", "lamp_bulkhead", "dish", "yagi"}


# --- rooms -------------------------------------------------------------------------------------------------------------------
def fit_out(b: Builder):
    """Switches beside doors, sockets along walls, a sign and a call point at the way out, for every wall of an interior chunk."""
    rng = np.random.default_rng([64, *b.name.encode()])
    for f in b.walls:
        if f.len < 1.5 or f.z1 - f.z0 < 2.0:
            continue
        doors = [q for q in f.holes if q[1] < f.z0 + 0.2 and q[3] > f.z0 + 1.9 and 0.7 < q[2] - q[0] < 1.8]
        free = lambda s, z, m=0.12: m < s < f.len - m and not any(q[0] - m < s < q[2] + m and q[1] - m < z < q[3] + m for q in f.holes)
        for q in doors:
            s = q[2] + 0.2 if free(q[2] + 0.2, f.z0 + 1.1) else q[0] - 0.2
            if free(s, f.z0 + 1.1):
                f.prop("switch", s, f.z0 + 1.1)
            c, z = (q[0] + q[2]) / 2, q[3] + 0.2
            if z + 0.13 < f.z1:
                f.prop("exit_box", c, z)
                b.decal("sign_emergency_exit", f.pt(c, z, 0.0712), f.n, UP, (0.4, 0.2))
            if free(q[0] - 0.55, f.z0 + 1.2):
                f.prop("call_point", q[0] - 0.55, f.z0 + 1.2)
        for s in np.arange(rng.uniform(0.7, 1.6), f.len - 0.4, 3.2):
            if free(s, f.z0 + 0.3):
                f.prop("socket", s, f.z0 + 0.3)
        # The wall behind a cupboard keeps its old white: el 0 is the first entry of plasterboard's tints.
        s = rng.uniform(0.8, 6.0)
        while s < f.len - 1.0:
            w, lo, hi = rng.choice([0.62, 0.92, 1.24]), 0.1, rng.choice([0.78, 1.3, 1.94])
            if rng.random() < 0.5 and all(free(s + e, f.z0 + z, 0.05) for e in (-w / 2, 0, w / 2) for z in (lo + 0.1, hi / 2, hi)):
                g.quad(b, [f.pt(s - w / 2, f.z0 + lo, 0.0012), f.pt(s + w / 2, f.z0 + lo, 0.0012), f.pt(s + w / 2, f.z0 + hi, 0.0012), f.pt(s - w / 2, f.z0 + hi, 0.0012)], f.mat, (0, 1), col=False, el=0.0)
            s += rng.uniform(3.0, 9.0)
    for i in list(b.instances):  # a lid in the carpet by every second desk
        if i["prop"] == "desk" and rng.random() < 0.5:
            a = np.radians(i["yaw"])
            b.prop("floor_box", i["pos"][0] + 1.0 * np.cos(a), i["pos"][1] + 1.0 * np.sin(a), i["pos"][2], yaw=i["yaw"])


def ceiling(b: Builder, area, z, step=3.0, x0=0.0, y0=0.0):
    """Services in a ceiling grid, between lights that stand at x0 + n step, y0 + m step."""
    clear = area.buffer(-0.45)
    X, Y = np.meshgrid(np.arange(x0, area.bounds[2], step), np.arange(y0, area.bounds[3], step))
    for i, (x, y) in enumerate(zip(X.ravel(), Y.ravel())):
        for name, dx, dy, on in (("air_diffuser", step / 2, step / 2, (i // X.shape[1] + i) % 3 == 0), ("sprinkler", step / 2, 0.0, i % 2 == 0), ("smoke_detector", 0.0, step / 2, i % 5 == 0)):
            if on and clear.contains(shapely.Point(x + dx, y + dy)):
                b.prop(name, x + dx, y + dy, z)
