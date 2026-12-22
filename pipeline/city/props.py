"""Library props, each modelled once at the origin and placed as instances. Base at z = 0; wall props face -Y with their back at y = 0."""
from __future__ import annotations

import functools

import numpy as np

from geo import shapes as g
from geo.mesh import MAT, Builder

from .kit import ALU, BARK, BRICK, CLAY, CLEAR, COLOUR, DARK, DECK, ENAMEL, FABRIC, GALV, GLASS, LEAF, OAK, PLASTIC, PRECAST, RAW, RUBBER, RUST, SOIL, WHITE, unit

LIB: dict = {}
SOLAR = MAT["solar_glass"]


def prop(f):
    LIB[f.__name__] = f
    return f


def build_props(used=()) -> dict[str, Builder]:
    """The library, and every joinery unit among the names in `used`."""
    out = {}
    units = {n: functools.partial(unit, name=n) for n in sorted(used) if n.startswith(("unit-", "guard-"))}
    for name, f in (LIB | units).items():
        b = Builder(name, kind="prop")
        b.density = 0
        f(b)
        out[name] = b
    from . import objects
    return out | objects.library()


def sheet(b, P, mat, uv=None, lods=(0, 1, 2), el=None, col=False):
    """Two-sided grid surface, P is (rows, columns, 3)."""
    P = np.asarray(P, float)
    m, n = P.shape[:2]
    du, dv = np.gradient(P, axis=1), np.gradient(P, axis=0)
    N = g.unit(np.cross(du, dv)).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n - 1), indexing="ij")
    k = (i * n + j).ravel()
    F = np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)])
    if uv is None:
        u = np.concatenate([np.zeros((m, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1)
        v = np.concatenate([np.zeros((1, n)), np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2), 0)], 0)
        uv = np.stack([u, v], -1)
    el = b.rng.random() if el is None else el
    for s in (1, -1):
        b.put(P.reshape(-1, 3) + s * N * 0.0012, s * N, uv.reshape(-1, 2), F, mat, lods, el=el)
    if col:
        b.hit(P.reshape(-1, 3), F, mat)


# --- machines ----------------------------------------------------------------------------------------------------------------
def fan(b, x, z, r, y, blades=3, lods=(0,)):
    """Condenser fan behind a wire guard on a face at y, facing -Y."""
    ring = np.linspace(0, 2 * np.pi, 21)
    disc = np.column_stack([x + r * np.cos(ring), np.full(21, y + 0.03), z + r * np.sin(ring)])
    b.put(np.vstack([[x, y + 0.03, z], disc]), (0, -1, 0), np.zeros((22, 2)), [(0, i, i + 1) for i in range(1, 21)], DARK, (0, 1))
    for q in np.linspace(0.22, 1, 5):
        c = np.column_stack([x + r * q * np.cos(ring), np.full(21, y - 0.008), z + r * q * np.sin(ring)])
        g.tube(b, c, 0.0028, DARK, caps=False, lods=lods, col=False, sides=3)
    for a in np.linspace(0, np.pi, 5)[:-1]:
        d = np.array([np.cos(a), 0, np.sin(a)]) * r
        g.tube(b, [(x - d[0], y - 0.009, z - d[2]), (x + d[0], y - 0.009, z + d[2])], 0.003, DARK, caps=False, lods=lods, col=False, sides=3)
    for a in np.arange(blades) * 2 * np.pi / blades + 0.4:
        e, f = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        q = [e * r * 0.2 - f * 0.04, e * r * 0.92 - f * 0.05 * r / 0.2, e * r * 0.92 + f * 0.05 * r / 0.2, e * r * 0.2 + f * 0.04]
        P = [(x + v[0], y + 0.02 + 0.012 * (1 if i < 2 else -1), z + v[1]) for i, v in enumerate(q)]
        g.quad(b, P[::-1], PLASTIC, (0,), col=False, chart=False)


def condenser(b, w, h, d, fans):
    with b.element():
        for q in (-w / 2 + 0.1, w / 2 - 0.1):
            g.box(b, q - 0.025, -d - 0.02, 0, q + 0.025, 0.02, 0.03, DARK, 0.003)
        g.box(b, -w / 2, -d, 0.03, w / 2, 0, h, PLASTIC, 0.012)
        k = np.arange(int(d / 0.022) - 2)
        g.boxes(b, np.stack([0 * k + w / 2 + 0.001, -0.04 - k * 0.022, 0 * k + h / 2], 1), (0.004, 0.004, h * 0.4), DARK, 0, lods=(0,), col=False)
        k = np.arange(int(w / 0.03) - 3)
        g.boxes(b, np.stack([-w / 2 + 0.06 + k * 0.03, 0 * k + 0.001, 0 * k + h / 2], 1), (0.006, 0.003, h * 0.42), DARK, 0, lods=(0,), col=False)
        g.box(b, w / 2 - 0.002, -d * 0.45, 0.08, w / 2 + 0.05, -d * 0.12, h * 0.45, PLASTIC, 0.01, "l", lods=(0, 1))
    r = min(w * 0.31, h / fans * 0.42)
    for i in range(fans):
        fan(b, -w * 0.12, h * (i + 0.5) / fans + 0.015, r, -d - 0.002)
    g.box(b, w * 0.28, -d - 0.003, h * 0.72, w * 0.42, -d, h * 0.8, ALU, 0, "k", lods=(0,), col=False)


@prop
def ac_small(b):
    condenser(b, 0.765, 0.55, 0.285, 1)


@prop
def ac_old(b):
    condenser(b, 0.82, 0.62, 0.31, 1)
    g.box(b, -0.41, -0.311, 0.03, 0.41, 0.001, 0.06, RUST, 0.004, lods=(0,), col=False)


@prop
def ac_twin(b):
    condenser(b, 0.95, 1.35, 0.35, 2)


@prop
def roof_fan(b):
    """Extract fan with a spun cowl on a curb."""
    g.box(b, -0.36, -0.36, 0, 0.36, 0.36, 0.3, GALV, 0.012, "b")
    g.lathe(b, [(0.30, 0.3), (0.30, 0.42), (0.44, 0.46), (0.46, 0.50), (0.44, 0.56), (0.34, 0.68), (0.14, 0.75), (0.0, 0.76)], ALU)
    g.tube(b, [(0.36, 0.1, 0.2), (0.55, 0.1, 0.2), (0.55, 0.1, 0.0)], 0.012, PLASTIC, bend=0.04, lods=(0,), col=False)


@prop
def cowl(b):
    g.lathe(b, [(0.16, 0), (0.15, 0.01), (0.09, 0.05), (0.08, 0.06), (0.08, 0.55)], GALV)
    g.lathe(b, [(0.0, 0.58), (0.15, 0.58), (0.155, 0.6), (0.10, 0.66), (0.0, 0.7)], GALV)
    for a in (0.3, 2.4, 4.5):
        g.box(b, 0.08 * np.cos(a) - 0.008, 0.08 * np.sin(a) - 0.008, 0.5, 0.08 * np.cos(a) + 0.008, 0.08 * np.sin(a) + 0.008, 0.6, GALV, 0, lods=(0,), col=False)


@prop
def vent_pipe(b):
    """Soil vent through a tar collar, cut off by eye."""
    g.lathe(b, [(0.17, 0), (0.15, 0.015), (0.075, 0.09), (0.056, 0.1)], MAT["bitumen_mineral"], lods=(0, 1), col=False)
    g.tube(b, [(0, 0, 0), (0.01, 0, 0.62)], 0.054, PLASTIC)
    g.tube(b, [(0.0095, 0, 0.55), (0.01, 0, 0.66)], 0.061, PLASTIC, lods=(0, 1), col=False)


@prop
def turbine_vent(b):
    g.lathe(b, [(0.22, 0), (0.2, 0.02), (0.16, 0.08), (0.155, 0.3)], GALV)
    a = np.linspace(0, 2 * np.pi, 19)[:-1]
    t = np.linspace(0, np.pi, 5)
    for q in a:
        rr = 0.13 + 0.1 * np.sin(t)
        P = np.stack([np.stack([rr * np.cos(q + dq + 0.25 * t / np.pi), rr * np.sin(q + dq + 0.25 * t / np.pi), 0.31 + 0.3 * t / np.pi], -1) for dq in (0, 0.24)], 1)
        sheet(b, P, ALU, lods=(0, 1), el=0.5)
    g.lathe(b, [(0.14, 0.6), (0.13, 0.62), (0, 0.64)], ALU)


@prop
def roof_drain(b):
    g.lathe(b, [(0.21, 0.004), (0.19, 0.012), (0.12, 0.012), (0.10, 0.006)], MAT["bitumen_mineral"], lods=(0, 1), col=False)
    for a in np.linspace(0, 2 * np.pi, 11)[:-1]:
        g.tube(b, [(0.105 * np.cos(a), 0.105 * np.sin(a), 0.004), (0.095 * np.cos(a), 0.095 * np.sin(a), 0.07), (0.02 * np.cos(a), 0.02 * np.sin(a), 0.11)], 0.005, RUST, lods=(0,), col=False, sides=4)


@prop
def chimney_pot(b):
    g.lathe(b, [(0.13, 0), (0.12, 0.03), (0.10, 0.05), (0.095, 0.32), (0.12, 0.34), (0.12, 0.38), (0.09, 0.38), (0.085, 0.2)], CLAY)


@prop
def chimney_cowl(b):
    g.lathe(b, [(0.10, 0), (0.095, 0.4)], GALV)
    g.lathe(b, [(0, 0.47), (0.17, 0.47), (0.17, 0.5), (0.03, 0.6), (0, 0.6)], GALV)
    for a in (0, 2.1, 4.2):
        g.box(b, 0.1 * np.cos(a) - 0.012, 0.1 * np.sin(a) - 0.006, 0.35, 0.1 * np.cos(a) + 0.012, 0.1 * np.sin(a) + 0.006, 0.48, GALV, 0, lods=(0,), col=False)


@prop
def tank_round(b):
    """Fibre-cement water tank on a block plinth, with lid, float valve pipe and overflow."""
    for x in (-0.42, 0.42):
        g.box(b, x - 0.1, -0.6, 0, x + 0.1, 0.6, 0.4, BRICK, 0.01, "b")
    g.lathe(b, [(0, 0.4), (0.58, 0.4), (0.60, 0.43), (0.64, 1.45), (0.67, 1.46), (0.67, 1.52), (0.62, 1.55), (0.2, 1.62), (0.0, 1.62)], RAW)
    g.tube(b, [(0.63, 0, 1.35), (0.78, 0, 1.35), (0.78, 0, 0.05), (1.1, 0, 0.05)], 0.017, GALV, bend=0.05, lods=(0, 1))
    g.tube(b, [(-0.6, 0.1, 0.5), (-0.78, 0.1, 0.5), (-0.78, 0.1, 0.0)], 0.022, PLASTIC, bend=0.05, lods=(0, 1))


@prop
def tank_steel(b):
    """Stainless tank on an angle frame."""
    for x in (-0.45, 0.45):
        for y in (-0.45, 0.45):
            g.box(b, x - 0.025, y - 0.025, 0, x + 0.025, y + 0.025, 0.9, GALV, 0.002, "b", lods=(0, 1, 2))
        g.beam(b, (x, -0.47, 0.88), (x, 0.47, 0.88), 0.05, 0.05, GALV, 0.002, lods=(0, 1))
        g.beam(b, (x, -0.45, 0.1), (x, 0.45, 0.8), 0.03, 0.006, GALV, 0, lods=(0, 1), col=False)
    prof = [(0, 0.92), (0.52, 0.92), (0.55, 0.96)]
    for i in range(5):
        z = 1.1 + i * 0.24
        prof += [(0.55, z), (0.57, z + 0.03), (0.55, z + 0.06)]
    g.lathe(b, prof + [(0.55, 2.3), (0.5, 2.36), (0.2, 2.44), (0.2, 2.48), (0, 2.5)], ALU, flat=0.05)
    g.tube(b, [(0.3, 0, 0.92), (0.3, 0, 0.5), (0.7, 0, 0.5), (0.7, 0, 0.03), (1.0, 0, 0.03)], 0.017, GALV, bend=0.05, lods=(0, 1))


@prop
def solar_heater(b):
    """Thermosiphon collector: two flat plates under a lying tank, on a steel frame with concrete feet. Faces -Y."""
    R = np.array([[1, 0, 0], [0, 0.72, -0.69], [0, 0.69, 0.72]])
    for x in (-0.53, 0.53):
        g.boxes(b, [(x, 0, 0.92)], (0.5, 1.0, 0.045), ALU, 0.006, R=R[None])
        c = np.array([x, 0, 0.92]) + R @ np.array([0, 0, 0.047])
        P = [c + R @ np.array(q) for q in ((-0.46, -0.96, 0), (0.46, -0.96, 0), (0.46, 0.96, 0), (-0.46, 0.96, 0))]
        g.quad(b, P, SOLAR, chart=False)
    g.tube(b, [(-0.95, 0.86, 1.86), (0.95, 0.86, 1.86)], 0.27, ENAMEL)
    for x in (-0.75, 0.75):
        g.beam(b, (x, 0.86, 0), (x, 0.86, 1.6), 0.04, 0.04, GALV, 0.002, lods=(0, 1))
        g.beam(b, (x, -0.72, 0.03), (x, 0.9, 0.03), 0.04, 0.04, GALV, 0.002, lods=(0, 1))
        g.beam(b, (x, -0.72, 0.03), (x, 0.8, 1.52), 0.04, 0.03, GALV, 0.002, lods=(0, 1))
        for y in (-0.72, 0.86):
            g.box(b, x - 0.15, y - 0.15, 0, x + 0.15, y + 0.15, 0.12, RAW, 0.015, "b", lods=(0, 1))
    g.tube(b, [(0.95, 0.8, 1.7), (1.1, 0.8, 1.6), (1.1, -0.65, 0.24), (1.0, -0.7, 0.24)], 0.02, RUBBER, bend=0.08, lods=(0, 1))
    g.tube(b, [(-0.9, 0.86, 1.6), (-1.05, 0.86, 1.5), (-1.05, 0.86, 0.03), (-1.5, 0.86, 0.03)], 0.018, RUBBER, bend=0.08, lods=(0, 1))


@prop
def pv_panel(b):
    """One module on a ballasted tray, tilted 12 degrees to the south."""
    a = np.radians(12)
    R = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    g.boxes(b, [(0, 0, 0.32)], (0.86, 0.56, 0.018), ALU, 0.003, R=R[None])
    c = np.array([0, 0, 0.32]) + R @ np.array([0, 0, 0.0195])
    g.quad(b, [c + R @ np.array(q) for q in ((-0.845, -0.545, 0), (0.845, -0.545, 0), (0.845, 0.545, 0), (-0.845, 0.545, 0))], SOLAR, chart=False)
    for x in (-0.6, 0.6):
        g.box(b, x - 0.03, -0.6, 0, x + 0.03, 0.62, 0.03, ALU, 0.003, "b", lods=(0, 1))
        g.box(b, x - 0.02, 0.5, 0.03, x + 0.02, 0.54, 0.42, ALU, 0, "tb", lods=(0, 1))
    g.box(b, -0.7, 0.2, 0.03, 0.7, 0.4, 0.09, RAW, 0.008, "b", lods=(0, 1))


@prop
def dish(b):
    """0.8 m offset dish on a wall or rail bracket."""
    a = np.linspace(0, 2 * np.pi, 25)
    r = np.linspace(0.02, 1, 6)
    P = np.stack([np.stack([0.4 * q * np.cos(a), -0.30 + 0.10 * q**2 - 0.08 - 0.16 * q * np.sin(a) * 0.55, 0.3 + 0.4 * q * np.sin(a)], -1) for q in r])
    sheet(b, P, ENAMEL, lods=(0, 1, 2))
    b.hit(P[[0, -1]].reshape(-1, 3), [(i, i + 1, i + 26) for i in range(24)] + [(i, i + 26, i + 25) for i in range(24)], ENAMEL)
    g.tube(b, [(0, 0, 0.1), (0, -0.12, 0.1), (0, -0.2, 0.28)], 0.02, GALV, bend=0.04, lods=(0, 1))
    g.tube(b, [(0, -0.3, -0.02), (0, -0.78, 0.05)], 0.012, GALV, lods=(0, 1), col=False)
    g.box(b, -0.03, -0.84, 0.02, 0.03, -0.74, 0.12, PLASTIC, 0.01, lods=(0, 1), col=False)


@prop
def hatch_round(b):
    """Round deck hatch with its lid thrown open. It is met like the prop `dish`, which once stood in its place on the ferry's
    wheelhouse, so the navigation map holds."""
    from . import objects

    shape = Builder("dish", kind="prop")
    objects.LIB["dish"](shape)
    a = np.linspace(0, 2 * np.pi, 25)[:, None]
    c, up, n = np.array([0, -0.30, 0.32]), np.array([0, 0.407, 0.914]), np.array([0, -0.914, 0.407])
    lid = lambda q, out=0.0: c + 0.4 * q * np.cos(a) * (1.0, 0, 0) + 0.432 * q * np.sin(a) * up + (0.12 * q**2 + out) * n
    with b.element():
        sheet(b, np.stack([lid(q) for q in np.linspace(0.02, 1, 5)]), WHITE, lods=(0, 1, 2))
        g.tube(b, lid(1.0), 0.022, WHITE, lods=(0, 1), caps=False)
        g.tube(b, lid(0.42, 0.1), 0.013, GALV, lods=(0, 1), caps=False)  # handwheel
        for i in (2, 10, 18):
            g.beam(b, lid(0.02, 0.12)[i], lid(0.42, 0.1)[i], 0.016, 0.016, GALV, 0, lods=(0,), chart=False)
        g.tube(b, [c, c + 0.13 * n], 0.022, GALV, lods=(0, 1))
        g.lathe(b, [(0.47, 0), (0.47, 0.06), (0.41, 0.06), (0.41, 0)], WHITE, y=-0.95, flat=0.004)
        g.lathe(b, [(0.41, 0.012), (0, 0.012)], RUBBER, y=-0.95)
        g.tube(b, [(0.44, -0.95, 0.05), lid(0.98)[1]], 0.012, GALV, lods=(0, 1))  # the stay that holds it
        for x in (-0.12, 0.12):
            g.box(b, x - 0.025, -0.52, 0, x + 0.025, -0.42, 0.09, GALV, 0.004, "b", lods=(0, 1), chart=False)
    b.col = shape.col


@prop
def yagi(b):
    """Old television aerial on a guyed pole in a concrete-filled bucket."""
    g.tube(b, [(0, 0, 0), (0.02, 0.01, 3.4)], 0.019, GALV)
    g.lathe(b, [(0.0, 0.0), (0.17, 0.0), (0.2, 0.24), (0.19, 0.25), (0, 0.24)], RAW)
    for z, n, L in ((3.2, 9, 1.4), (2.7, 5, 0.9)):
        g.tube(b, [(-L / 2, 0, z), (L / 2, 0, z)], 0.009, ALU, lods=(0, 1), col=False)
        for i in range(n):
            x = -L / 2 + L * i / (n - 1)
            w = 0.16 + 0.12 * (n - i) / n
            g.tube(b, [(x, -w, z + 0.012), (x + b.rng.normal() * 0.01, w, z + 0.012 + b.rng.normal() * 0.02)], 0.004, ALU, lods=(0, 1), col=False, sides=4)
    for a in (0.4, 2.5, 4.6):
        g.tube(b, [(0, 0, 2.3), (1.3 * np.cos(a), 1.3 * np.sin(a), 0.03)], 0.0018, GALV, lods=(0,), col=False, sides=3)
    g.tube(b, [(0.02, 0.02, 2.65), (0.03, 0.03, 1.2), (0.06, 0.12, 0.05), (0.3, 0.4, 0.01)], 0.004, RUBBER, lods=(0,), col=False, sides=4)


@prop
def lamp_bulkhead(b):
    g.box(b, -0.09, -0.02, 0, 0.09, 0, 0.18, DARK, 0.004, "k", lods=(0, 1))
    g.box(b, -0.07, -0.075, 0.02, 0.07, -0.02, 0.16, PLASTIC, 0.02, "k", lods=(0, 1))


@prop
def meter_box(b):
    g.box(b, -0.25, -0.17, 0, 0.25, 0, 0.62, PLASTIC, 0.01, "k")
    g.box(b, -0.22, -0.175, 0.03, 0.22, -0.17, 0.59, PLASTIC, 0.003, "k", lods=(0,), col=False)
    g.box(b, 0.15, -0.182, 0.3, 0.19, -0.175, 0.36, DARK, 0.002, "k", lods=(0,), col=False)


@prop
def switch_box(b):
    """Isolator on a strut post beside a machine."""
    g.box(b, -0.02, -0.02, 0, 0.02, 0.02, 1.0, GALV, 0.002, "b")
    g.box(b, -0.1, -0.12, 0.6, 0.1, -0.02, 0.88, PLASTIC, 0.008)
    g.box(b, -0.02, -0.14, 0.7, 0.02, -0.12, 0.78, COLOUR, 0.004, lods=(0,), col=False)
    g.tube(b, [(0, -0.07, 0.6), (0, -0.07, 0.08), (0.4, -0.07, 0.02)], 0.01, RUBBER, bend=0.05, lods=(0,), col=False)


@prop
def ahu(b):
    """Air handler of three sections on a frame: panels, doors, louvred intake. 4.2 x 1.6 x 1.7 m."""
    with b.element():
        for y in (-0.72, 0.72):
            g.beam(b, (-2.1, y, 0.12), (2.1, y, 0.12), 0.1, 0.16, GALV, 0.004)
        for x in np.linspace(-1.9, 1.9, 4):
            g.box(b, x - 0.1, -0.8, 0, x + 0.1, 0.8, 0.045, RUBBER, 0.008, "b", lods=(0, 1))
        for x0, x1 in ((-2.1, -0.85), (-0.83, 0.55), (0.57, 2.1)):
            g.box(b, x0, -0.8, 0.2, x1, 0.8, 1.72, ENAMEL, 0.02)
            for x in (x0, x1):
                g.box(b, x - 0.025 if x == x1 else x, -0.81, 0.19, x if x == x1 else x + 0.025, 0.81, 1.73, ALU, 0.004, lods=(0,), col=False)
            for s in (-1, 1):
                g.box(b, x0 + 0.14, s * 0.8, 0.32, x1 - 0.14, s * 0.822, 1.6, ENAMEL, 0.006, lods=(0, 1), col=False)
                for z in (0.55, 1.35):
                    g.box(b, x0 + 0.1, s * 0.8, z, x0 + 0.17, s * 0.84, z + 0.09, DARK, 0.004, lods=(0,), col=False)
                    g.box(b, x1 - 0.2, s * 0.82, z, x1 - 0.12, s * 0.86, z + 0.05, DARK, 0.006, lods=(0,), col=False)
    k = np.arange(14)
    R = np.array([[0.75, 0, 0.66], [0, 1, 0], [-0.66, 0, 0.75]])
    g.boxes(b, np.stack([0 * k - 2.13, 0 * k, 0.32 + k * 0.095], 1), (0.05, 0.7, 0.003), ALU, 0, R=np.repeat(R[None], 14, 0), lods=(0, 1), col=False)
    g.box(b, -2.12, -0.72, 0.26, -2.1, 0.72, 1.64, DARK, 0, lods=(0, 1), col=False)


@prop
def chiller(b):
    """Air-cooled chiller, 4.8 x 2.2 x 2.3 m: V coils, six fans, compressor deck."""
    with b.element():
        for y in (-1.0, 1.0):
            g.beam(b, (-2.4, y, 0.1), (2.4, y, 0.1), 0.12, 0.18, GALV, 0.004)
            g.beam(b, (-2.4, y, 0.95), (2.4, y, 0.95), 0.08, 0.1, ENAMEL, 0.004)
        for x in (-2.35, -0.8, 0.8, 2.35):
            for y in (-1.0, 1.0):
                g.box(b, x - 0.04, y - 0.04, 0.18, x + 0.04, y + 0.04, 2.1, ENAMEL, 0.004, "tb")
        for x in (-1.6, 0.0, 1.6):
            for s in (-1, 1):
                P = [(x - 0.72, s * 0.98, 2.08), (x + 0.72, s * 0.98, 2.08), (x + 0.72, s * 0.25, 1.0), (x - 0.72, s * 0.25, 1.0)]
                P = P if s > 0 else P[::-1]
                g.quad(b, P, DARK, chart=False, two_sided=True)
                for q in np.linspace(0.06, 0.94, 16):
                    a, c = np.array(P[0 if s > 0 else 3]), np.array(P[3 if s > 0 else 0])
                    m = a + (c - a) * q
                    g.beam(b, (x - 0.72, m[1], m[2]), (x + 0.72, m[1], m[2]), 0.012, 0.004, ALU, 0, lods=(0,), col=False)
        g.box(b, -2.4, -1.05, 2.08, 2.4, 1.05, 2.2, ENAMEL, 0.01)
        for x in (-1.6, 0.0, 1.6):
            for y in (-0.5, 0.5):
                g.lathe(b, [(0.44, 2.2), (0.42, 2.34), (0.40, 2.34), (0.41, 2.22)], GALV, x=x, y=y)
                a = np.linspace(0, 2 * np.pi, 17)
                b.put(np.vstack([[x, y, 2.24], np.column_stack([x + 0.41 * np.cos(a), y + 0.41 * np.sin(a), 0 * a + 2.24])]), (0, 0, 1), np.zeros((18, 2)), [(0, i, i + 1) for i in range(1, 17)], DARK, (0, 1))
                for q in (0.12, 0.22, 0.32, 0.4):
                    g.tube(b, np.column_stack([x + q * np.cos(a), y + q * np.sin(a), 0 * a + 2.345]), 0.003, DARK, caps=False, lods=(0,), col=False, sides=3)
        for x in (-1.5, 0.6):
            g.tube(b, [(x, 0, 0.55), (x + 0.9, 0, 0.55)], 0.22, COLOUR if x > 0 else DARK, lods=(0, 1))
        g.box(b, 2.0, -0.95, 0.2, 2.4, 0.95, 2.05, ENAMEL, 0.01)
        for y in (-0.45, 0.45):
            g.tube(b, [(-2.0, y, 0.4), (-2.75, y, 0.4), (-2.75, y, 0.05)], 0.07, RUBBER, bend=0.14)


# --- cloth -------------------------------------------------------------------------------------------------------------------
def hang(b, width, drop, seed, shape=None, folds=5, amp=0.035, rows=9, cols=17, wrap=0.12):
    """Cloth pegged at the top edge: folds deepen toward the hem, and a little of it wraps over the line."""
    rng = np.random.default_rng(seed)
    u, v = np.meshgrid(np.linspace(-0.5, 0.5, cols), np.linspace(0, 1, rows))
    ph = rng.random(3) * 7
    w = width * (1 if shape is None else np.interp(v, *shape))
    x = u * w * (1 - 0.04 * v)
    z = -v * drop - 0.02 * np.abs(np.sin(u * np.pi * 3)) * (1 - v)
    y = amp * (0.25 + v) * (np.sin(u * folds * 2 * np.pi + ph[0]) + 0.5 * np.sin(u * folds * 4.3 + ph[1] + v * 2)) + 0.05 * v * np.sin(ph[2])
    P = np.stack([x, y, z], -1)
    sheet(b, P, FABRIC, lods=(0, 1))
    c = P[[0, -1]][:, [0, -1]]
    g.quad(b, [c[1, 0], c[1, 1], c[0, 1], c[0, 0]], FABRIC, (2,), col=False, two_sided=True, chart=False)
    if wrap:
        k = np.array([np.interp(v_, np.linspace(0, drop, rows), P[:, c, 1]) for v_ in (0, wrap / 2, wrap) for c in range(cols)]).reshape(3, cols)
        back = np.stack([np.stack([P[0, :, 0], k[i] + 0.012, P[0, :, 2] - wrap * i / 2 + 0.006 * (i == 0)], -1) for i in range(3)])
        sheet(b, back, FABRIC, lods=(0,))
    for q in (-0.44, 0.0, 0.44) if width > 0.5 else (-0.4, 0.4):
        g.box(b, q * width - 0.005, -0.008, -0.03, q * width + 0.005, 0.008, 0.035, OAK, 0.002, lods=(0,), col=False)


@prop
def cloth_sheet(b):
    hang(b, 1.5, 1.15, 1, folds=4, amp=0.05, cols=25, wrap=0.35)


@prop
def cloth_towel(b):
    hang(b, 0.55, 0.85, 2, folds=1.5, amp=0.02)


@prop
def cloth_small(b):
    hang(b, 0.28, 0.32, 3, folds=1, amp=0.015, rows=5, cols=7, wrap=0)


@prop
def cloth_shirt(b):
    """Shirt hung by the hem, arms falling."""
    hang(b, 0.58, 0.66, 4, folds=2.2, amp=0.022, wrap=0)
    for s in (-1, 1):
        t = np.linspace(0, 1, 6)
        a = np.stack([s * (0.27 + 0.10 * np.sin(t * 2)), 0.012 * np.sin(t * 9), -0.42 - 0.02 - 0.52 * t], -1)
        P = np.stack([a + np.outer(1 - 0.3 * t, (o, 0.01 * o, 0)) for o in (-0.07, 0.0, 0.07)], 1)
        P[:, 1, 1] += 0.025
        sheet(b, P, FABRIC, lods=(0, 1), el=0.5)


@prop
def cloth_trousers(b):
    for s in (-1, 1):
        t, u = np.meshgrid(np.linspace(0, 1, 9), np.linspace(-0.5, 0.5, 7), indexing="ij")
        P = np.stack([s * (0.1 + 0.02 * t) + u * 0.2 * (1 - 0.22 * t), 0.022 * np.sin(u * 7 + t * 3 + s) * (0.4 + t), -1.0 * t], -1)
        sheet(b, P, FABRIC, lods=(0, 1, 2), el=0.35)


# --- people's things ---------------------------------------------------------------------------------------------------------
@prop
def chair_plastic(b):
    """The white monobloc."""
    with b.element():
        t, u = np.meshgrid(np.linspace(0, 1, 5), np.linspace(-1, 1, 7), indexing="ij")
        sheet(b, np.stack([u * (0.21 - 0.01 * t), -0.2 + 0.42 * t, 0.42 + 0.018 * u**2 - 0.02 * t], -1), PLASTIC, col=True)
        sheet(b, np.stack([u * (0.2 + 0.02 * np.sin(t * 3)), 0.22 + 0.12 * t + 0.03 * (1 - u**2), 0.42 + 0.42 * t - 0.05 * u**2 * t], -1), PLASTIC, col=True)
        for sx in (-1, 1):
            g.tube(b, [(sx * 0.24, -0.24, 0), (sx * 0.22, -0.2, 0.42), (sx * 0.25, -0.17, 0.62), (sx * 0.25, 0.2, 0.64), (sx * 0.2, 0.3, 0.7)], 0.016, PLASTIC, bend=0.05, lods=(0, 1))
            g.tube(b, [(sx * 0.23, 0.32, 0), (sx * 0.2, 0.22, 0.42)], 0.018, PLASTIC, lods=(0, 1))


@prop
def chair_wood(b):
    with b.element():
        for x in (-0.19, 0.19):
            g.beam(b, (x, -0.2, 0), (x, -0.18, 0.44), 0.035, 0.03, OAK, 0.004)
            g.beam(b, (x, 0.24, 0), (x, 0.19, 0.45), 0.035, 0.03, OAK, 0.004)
            g.beam(b, (x, 0.19, 0.45), (x, 0.27, 0.88), 0.035, 0.03, OAK, 0.004)
        for i in range(5):
            g.box(b, -0.21, -0.2 + i * 0.082, 0.44, 0.21, -0.13 + i * 0.082, 0.458, OAK, 0.004)
        for z in (0.6, 0.72, 0.84):
            g.box(b, -0.19, 0.2 + (z - 0.45) * 0.18, z, 0.19, 0.215 + (z - 0.45) * 0.18, z + 0.06, OAK, 0.004)


@prop
def table_round(b):
    g.lathe(b, [(0, 0.70), (0.34, 0.70), (0.35, 0.71), (0.35, 0.725), (0.34, 0.73), (0, 0.73)], ALU, sides=24)
    g.tube(b, [(0, 0, 0.03), (0, 0, 0.7)], 0.025, DARK)
    g.lathe(b, [(0, 0), (0.2, 0), (0.2, 0.015), (0.04, 0.04), (0, 0.04)], DARK)


@prop
def lounger(b):
    with b.element():
        for x in (-0.3, 0.3):
            g.beam(b, (x, -0.95, 0.3), (x, 0.35, 0.3), 0.03, 0.05, OAK, 0.004)
            for y in (-0.85, 0.3):
                g.box(b, x - 0.02, y - 0.02, 0, x + 0.02, y + 0.02, 0.28, OAK, 0.003, "tb", lods=(0, 1))
        for i in range(14):
            g.box(b, -0.3, -0.93 + i * 0.093, 0.325, 0.3, -0.86 + i * 0.093, 0.34, OAK, 0.003, lods=(0, 1))
        for i in range(8):
            y, z = 0.4 + i * 0.065, 0.36 + i * 0.068
            g.beam(b, (-0.3, y, z), (0.3, y, z), 0.07, 0.015, OAK, 0.003, lods=(0, 1))


@prop
def parasol(b):
    """Closed parasol in a concrete foot."""
    g.lathe(b, [(0, 0), (0.24, 0), (0.24, 0.06), (0.05, 0.1), (0.035, 0.32), (0, 0.32)], RAW)
    g.tube(b, [(0, 0, 0.1), (0, 0, 2.4)], 0.019, OAK)
    a = np.linspace(0, 2 * np.pi, 25)
    v = np.linspace(0, 1, 7)
    r = np.interp(v, [0, 0.1, 0.5, 1], [0.02, 0.07, 0.085, 0.14])
    sheet(b, np.stack([np.stack([q * (1 + 0.28 * np.cos(8 * a)) * np.cos(a), q * (1 + 0.28 * np.cos(8 * a)) * np.sin(a), 0 * a + 2.38 - 1.35 * t], -1) for q, t in zip(r, v)]), FABRIC)


@prop
def gas_bottle(b):
    g.lathe(b, [(0, 0.02), (0.14, 0.0), (0.15, 0.04), (0.15, 0.42), (0.13, 0.49), (0.05, 0.53), (0.04, 0.58), (0, 0.58)], COLOUR)
    g.tube(b, np.column_stack([0.09 * np.cos(np.linspace(0, 5, 12)), 0.09 * np.sin(np.linspace(0, 5, 12)), np.full(12, 0.62)]), 0.008, COLOUR, lods=(0, 1), col=False)


@prop
def bucket(b):
    g.lathe(b, [(0, 0.005), (0.11, 0.0), (0.145, 0.27), (0.155, 0.275), (0.155, 0.285), (0.14, 0.28), (0.105, 0.02), (0, 0.02)], COLOUR)
    a = np.linspace(0, np.pi, 9)
    g.tube(b, np.column_stack([0.15 * np.cos(a), 0.06 * np.sin(a) + 0.02, 0.26 + 0.03 * np.sin(a)]), 0.003, GALV, lods=(0,), col=False, sides=4)


@prop
def broom(b):
    """Leaning broom, foot out by 0.35 m; wall behind at y = 0."""
    g.tube(b, [(0, -0.35, 0.12), (0.03, -0.02, 1.45)], 0.012, OAK, lods=(0, 1), col=False)
    g.box(b, -0.15, -0.4, 0.07, 0.15, -0.33, 0.12, OAK, 0.006, lods=(0, 1), col=False)
    g.box(b, -0.14, -0.41, 0.0, 0.14, -0.33, 0.07, COLOUR, 0.004, lods=(0,), col=False)


@prop
def crate(b):
    with b.element():
        for z in (0.0, 0.1, 0.2):
            for a in ((-0.25, -0.17, 0.25, -0.155), (-0.25, 0.155, 0.25, 0.17), (-0.25, -0.155, -0.235, 0.155), (0.235, -0.155, 0.25, 0.155)):
                g.box(b, a[0], a[1], z + 0.005, a[2], a[3], z + 0.085, COLOUR, 0.003, lods=(0, 1))
        g.box(b, -0.24, -0.16, 0, 0.24, 0.16, 0.012, COLOUR, 0.002, lods=(0, 1))


@prop
def pigeon_loft(b):
    with b.element():
        g.box(b, -1.1, -0.6, 0.45, 1.1, 0.6, 1.9, DECK, 0.01)
        for x in (-1.0, 1.0):
            for y in (-0.5, 0.5):
                g.box(b, x - 0.05, y - 0.05, 0, x + 0.05, y + 0.05, 0.45, DECK, 0.005, "tb")
        g.box(b, -1.25, -0.8, 1.9, 1.25, 0.75, 1.94, GALV, 0.004)
        g.box(b, -0.9, -0.85, 0.95, 0.9, -0.6, 0.98, DECK, 0.004)
    for i in range(6):
        g.box(b, -0.85 + i * 0.3, -0.605, 1.05, -0.65 + i * 0.3, -0.6, 1.3, DARK, 0, lods=(0, 1), col=False)


@prop
def bike(b):
    """City bicycle leaning on its stand; wheels in the XZ plane."""
    a = np.linspace(0, 2 * np.pi, 25)
    for x in (-0.52, 0.52):
        g.tube(b, np.column_stack([x + 0.33 * np.cos(a), 0 * a, 0.345 + 0.33 * np.sin(a)]), 0.017, RUBBER, caps=False, lods=(0, 1, 2), sides=6)
        g.tube(b, np.column_stack([x + 0.305 * np.cos(a), 0 * a, 0.345 + 0.305 * np.sin(a)]), 0.009, ALU, caps=False, lods=(0,), col=False, sides=4)
        for q in a[:-1:2]:
            g.tube(b, [(x, 0.02 * np.sign(np.sin(q * 5)), 0.345), (x + 0.3 * np.cos(q), 0, 0.345 + 0.3 * np.sin(q))], 0.0011, ALU, caps=False, lods=(0,), col=False, sides=3)
    with b.element():
        bb, seat, head, rear, front = (-0.08, 0, 0.3), (-0.24, 0, 0.78), (0.36, 0, 0.8), (-0.52, 0, 0.345), (0.52, 0, 0.345)
        for p, q in ((bb, seat), (bb, (0.38, 0, 0.68)), (seat, head), (rear, bb), (rear, seat), (front, (0.38, 0, 0.68)), ((0.38, 0, 0.68), (0.33, 0, 0.95))):
            g.tube(b, [p, q], 0.015, COLOUR, lods=(0, 1, 2), sides=8)
    g.tube(b, [seat, (-0.27, 0, 0.9)], 0.012, ALU, lods=(0, 1))
    g.box(b, -0.4, -0.07, 0.9, -0.14, 0.07, 0.95, DARK, 0.02, lods=(0, 1))
    g.tube(b, [(0.24, -0.28, 0.98), (0.32, -0.12, 0.96), (0.33, 0, 0.95), (0.32, 0.12, 0.96), (0.24, 0.28, 0.98)], 0.011, ALU, bend=0.05, lods=(0, 1))
    g.tube(b, [(-0.08, -0.06, 0.3), (-0.08, 0.06, 0.3)], 0.055, DARK, lods=(0, 1))
    for s in (-1, 1):
        g.beam(b, (-0.08, s * 0.07, 0.3), (-0.08 + s * 0.15, s * 0.08, 0.3 - s * 0.06), 0.012, 0.02, ALU, 0.002, lods=(0,), col=False)


@prop
def scooter(b):
    """Small motor scooter."""
    a = np.linspace(0, 2 * np.pi, 21)
    for x in (-0.6, 0.62):
        g.tube(b, np.column_stack([x + 0.17 * np.cos(a), 0 * a, 0.23 + 0.17 * np.sin(a)]), 0.055, RUBBER, caps=False, sides=8)
        g.tube(b, [(x, -0.04, 0.23), (x, 0.04, 0.23)], 0.11, ALU, lods=(0, 1))
    with b.element():
        g.box(b, -0.25, -0.17, 0.25, 0.35, 0.17, 0.33, COLOUR, 0.02)
        g.box(b, -0.85, -0.16, 0.36, -0.2, 0.16, 0.7, COLOUR, 0.06)
        g.beam(b, (0.42, 0, 0.3), (0.3, 0, 0.95), 0.36, 0.06, COLOUR, 0.02)
        g.box(b, 0.48, -0.1, 0.36, 0.78, 0.1, 0.44, COLOUR, 0.03)
    g.box(b, -0.86, -0.14, 0.7, -0.15, 0.14, 0.79, DARK, 0.03)
    g.tube(b, [(0.6, 0, 0.23), (0.36, 0, 0.92), (0.33, 0, 1.0)], 0.025, DARK, lods=(0, 1))
    g.tube(b, [(0.26, -0.33, 1.02), (0.33, -0.1, 1.0), (0.33, 0.1, 1.0), (0.26, 0.33, 1.02)], 0.014, DARK, bend=0.05, lods=(0, 1))
    for s in (-1, 1):
        g.tube(b, [(0.31, s * 0.2, 1.01), (0.32, s * 0.27, 1.18)], 0.005, DARK, lods=(0,), col=False)
        g.box(b, 0.3, s * 0.27 - 0.06, 1.16, 0.32, s * 0.27 + 0.06, 1.25, DARK, 0.01, lods=(0, 1), col=False)


@prop
def bin_wheelie(b):
    with b.element():
        P = [(-0.24, -0.26), (0.24, -0.26), (0.24, 0.24), (-0.24, 0.24)]
        lo = [(x * 0.86, y * 0.8, 0.08) for x, y in P]
        hi = [(x, y, 0.98) for x, y in P]
        for i in range(4):
            j = (i + 1) % 4
            g.quad(b, [lo[i], lo[j], hi[j], hi[i]], COLOUR, chart=False)
        g.box(b, -0.27, -0.31, 0.98, 0.27, 0.27, 1.04, COLOUR, 0.02)
        g.tube(b, [(-0.2, 0.33, 0.95), (0.2, 0.33, 0.95)], 0.014, COLOUR, lods=(0, 1))
    for x in (-0.22, 0.22):
        g.tube(b, [(x - 0.02, 0.23, 0.1), (x + 0.02, 0.23, 0.1)], 0.1, RUBBER, lods=(0, 1))


@prop
def bollard(b):
    g.lathe(b, [(0.08, 0), (0.075, 0.05), (0.055, 0.08), (0.05, 0.75), (0.062, 0.78), (0.062, 0.82), (0.045, 0.88), (0.0, 0.9)], DARK)


@prop
def streetlamp(b):
    """Municipal column, 7 m, with one arm toward -Y."""
    g.lathe(b, [(0.11, 0), (0.11, 0.9), (0.075, 0.95), (0.055, 6.9), (0.0, 6.95)], WHITE)
    g.tube(b, [(0, 0, 6.6), (0, -0.4, 6.95), (0, -1.5, 7.05)], 0.03, WHITE, bend=0.3)
    g.box(b, -0.13, -2.05, 7.0, 0.13, -1.45, 7.09, ALU, 0.02)
    g.box(b, -0.1, -2.0, 6.99, 0.1, -1.5, 7.0, PLASTIC, 0, lods=(0, 1), col=False)
    g.box(b, -0.045, -0.114, 0.35, 0.045, -0.105, 0.75, GALV, 0.003, lods=(0,), col=False)


@prop
def bench(b):
    for x in (-0.7, 0.7):
        g.box(b, x - 0.05, -0.22, 0, x + 0.05, 0.22, 0.42, PRECAST, 0.015, "b")
    for i in range(5):
        g.box(b, -0.95, -0.23 + i * 0.096, 0.42, 0.95, -0.15 + i * 0.096, 0.455, DECK, 0.006)


# --- plants ------------------------------------------------------------------------------------------------------------------
def leaves(b, C, L, W, seed, up=0.4, mat=LEAF, el=None, spread=1.0, lod1=0.35):
    """Folded leaf blades at centres C pointing away from the axis they belong to; `D` directions are random around `up`."""
    rng = np.random.default_rng(seed)
    n = len(C)
    D = rng.normal(size=(n, 3)) * spread
    D[:, 2] = np.abs(D[:, 2]) * up + up * 0.4
    D += C * (1, 1, 0) / np.maximum(np.linalg.norm(C[:, :2], axis=1, keepdims=True), 0.05) * 0.9
    D = g.unit(D)
    S = g.unit(np.cross(D, rng.normal(size=(n, 3)) * 0.4 + (0, 0, 1)))
    N = np.cross(S, D)
    l, w = L * rng.uniform(0.7, 1.2, (n, 1)), W * rng.uniform(0.8, 1.2, (n, 1))
    droop = np.array([0, 0, -0.18]) * l
    P = np.stack([C, C + D * l * 0.5 + S * w / 2 + N * w * 0.12, C + D * l + droop, C + D * l * 0.5 - S * w / 2 + N * w * 0.12], 1)
    for lods, keep, s in (((0,), n, 1.0), ((1,), int(n * lod1), 1.6), ((2,), int(n * lod1 * 0.4), 2.5)):
        Q = C[:keep, None] + (P[:keep] - C[:keep, None]) * s
        F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(keep)[:, None, None]).reshape(-1, 3)
        T = np.tile([(0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5)], (keep, 1)) * 0.1
        r = np.repeat(rng.random(keep), 4)
        for sg in (1, -1):
            b.put(Q.reshape(-1, 3), np.repeat(sg * g.unit(N[:keep] * 0.7 + (0, 0, 0.5 * sg)), 4, 0), T, F, mat, lods, el=r)


def pot(b, r, h, mat=CLAY):
    g.lathe(b, [(0, 0.0), (r * 0.72, 0.0), (r * 0.95, h * 0.86), (r * 1.06, h * 0.87), (r * 1.06, h), (r * 0.92, h), (r * 0.9, h * 0.9)], mat, flat=0.02)
    g.lathe(b, [(r * 0.92, h * 0.9), (0.0, h * 0.93)], SOIL, lods=(0, 1), col=False)


@prop
def pot_geranium(b):
    pot(b, 0.13, 0.24)
    rng = np.random.default_rng(5)
    c = np.column_stack([rng.normal(size=(120, 2)) * 0.10, 0.27 + rng.random(120) * 0.2])
    leaves(b, c, 0.07, 0.07, 1, 0.5)
    q = c[c[:, 2] > 0.4][:10]
    leaves(b, np.repeat(q, 4, 0) + rng.normal(size=(len(q) * 4, 3)) * 0.015 + (0, 0, 0.06), 0.035, 0.035, 2, 0.8, mat=COLOUR)


@prop
def pot_agave(b):
    pot(b, 0.2, 0.3)
    rng = np.random.default_rng(6)
    for i in range(22):
        a, t = i * 2.4, 0.25 + 1.1 * (i / 22)
        L = 0.42 - 0.12 * i / 22
        s = np.linspace(0, 1, 5)
        d = np.array([np.cos(a) * np.cos(t), np.sin(a) * np.cos(t), np.sin(t)])
        side = np.array([-np.sin(a), np.cos(a), 0])
        mid = np.array([0, 0, 0.29]) + s[:, None] * L * d + np.outer(s**2 * 0.05, (0, 0, 1))
        w = 0.035 * (1 - s) ** 0.6 * (0.7 + 0.6 * np.sin(np.pi * np.clip(s + 0.2, 0, 1)))
        P = np.stack([mid - w[:, None] * side, mid - (0, 0, 0.012), mid + w[:, None] * side], 1)
        sheet(b, P, LEAF, el=0.3 + 0.2 * rng.random())


@prop
def pot_lemon(b):
    """Lemon tree in a half barrel."""
    pot(b, 0.28, 0.42)
    g.tube(b, [(0, 0, 0.38), (0.02, 0.01, 0.8), (0.0, 0.03, 1.15)], 0.02, BARK)
    rng = np.random.default_rng(7)
    v = g.unit(rng.normal(size=(620, 3)))
    c = v * (0.42 * rng.random((620, 1)) ** 0.33) * (1, 1, 0.9) + (0, 0, 1.5)
    leaves(b, c, 0.09, 0.045, 3, 0.4)
    for p in c[::62]:
        g.lathe(b, [(0, -0.035), (0.024, -0.02), (0.028, 0.0), (0.022, 0.022), (0, 0.035)], COLOUR, x=p[0], y=p[1], z=p[2], lods=(0,), col=False, sides=7, flat=0.2)


@prop
def shrub(b):
    """Loose olive-green bush for planters, 0.9 m."""
    rng = np.random.default_rng(8)
    for i in range(7):
        a = i * 0.9
        g.tube(b, [(0, 0, 0), (0.12 * np.cos(a), 0.12 * np.sin(a), 0.35), (0.25 * np.cos(a), 0.25 * np.sin(a), 0.7)], 0.007, BARK, lods=(0,), col=False, sides=4)
    v = g.unit(rng.normal(size=(520, 3)))
    leaves(b, v * (0.42 * rng.random((520, 1)) ** 0.4) * (1, 1, 1.05) + (0, 0, 0.5), 0.08, 0.022, 4, 0.7)


@prop
def grass_tuft(b):
    """Weeds that find an outlet or a joint."""
    rng = np.random.default_rng(9)
    leaves(b, np.column_stack([rng.normal(size=(46, 2)) * 0.05, 0 * rng.random(46)]), 0.16, 0.012, 5, 1.6)


@prop
def vine(b):
    """Two metres of vine along a wire, hanging off X."""
    rng = np.random.default_rng(10)
    x = np.linspace(-1, 1, 15)
    g.tube(b, np.column_stack([x, 0.02 * np.sin(x * 9), 0.02 * np.cos(x * 7)]), 0.012, BARK, lods=(0, 1), col=False, sides=5)
    c = np.column_stack([rng.uniform(-1, 1, 300), rng.normal(size=300) * 0.11, -np.abs(rng.normal(size=300)) * 0.16])
    leaves(b, c, 0.1, 0.09, 6, 0.1)


def tree(b, h, crown, seed, trunk, n, size):
    rng = np.random.default_rng(seed)
    tips = []

    def branch(p, d, L, r, depth):
        q = p + d * L
        m = (p + q) / 2 + rng.normal(size=3) * L * 0.06
        g.tube(b, [p, m, q], r, BARK, caps=False, lods=(0, 1, 2) if depth < 2 else (0, 1) if depth < 3 else (0,), col=depth < 2, sides=max(4, 9 - 2 * depth))
        if depth == 3:
            tips.extend([m, q])
            return
        for i in range(3 if depth else 4):
            a = rng.random() * 0.6 + i * 2 * np.pi / (3 if depth else 4)
            e = g.unit(np.cross(d, (0.3, 0.8, 0.1)))
            f = np.cross(d, e)
            branch(q, g.unit(d * 0.75 + (np.cos(a) * e + np.sin(a) * f) * 0.75 + (0, 0, 0.18)), L * 0.62, r * 0.6, depth + 1)

    branch(np.zeros(3), g.unit(np.array([0.04, 0.03, 1.0])), h * 0.42, trunk, 0)
    tips = np.array(tips)
    c = tips[rng.integers(len(tips), size=n)] + rng.normal(size=(n, 3)) * crown
    leaves(b, c, size, size * 0.42, seed, 0.3, lod1=0.4)


@prop
def tree_olive(b):
    tree(b, 4.6, 0.3, 11, 0.13, 2600, 0.13)


@prop
def tree_street(b):
    tree(b, 7.5, 0.42, 12, 0.14, 3400, 0.19)


# --- site --------------------------------------------------------------------------------------------------------------------
@prop
def pallet(b):
    with b.element():
        for y in (-0.36, 0, 0.36):
            g.box(b, -0.6, y - 0.05, 0, 0.6, y + 0.05, 0.02, DECK, 0.003, lods=(0, 1))
            for x in (-0.52, 0, 0.52):
                g.box(b, x - 0.07, y - 0.05, 0.02, x + 0.07, y + 0.05, 0.1, DECK, 0.003, "tb", lods=(0, 1))
        for i in range(7):
            g.box(b, -0.6 + i * 0.184, -0.4, 0.1, -0.5 + i * 0.184, 0.4, 0.144, DECK, 0.003)


@prop
def cement_pallet(b):
    pallet(b)
    rng = np.random.default_rng(13)
    for k in range(4):
        for i in range(5):
            x, y = (-0.44 + 0.22 * i, 0) if k % 2 == 0 else (0, 0)
            with b.element():
                if k % 2 == 0:
                    for s in (-1, 1):
                        g.box(b, x - 0.1, s * 0.19 - 0.18, 0.145 + k * 0.11, x + 0.1, s * 0.19 + 0.18, 0.25 + k * 0.11 + rng.normal() * 0.005, MAT["plasterboard"], 0.03, "", lods=(0, 1))
                else:
                    g.box(b, -0.56 + i * 0.226, -0.37, 0.145 + k * 0.11, -0.35 + i * 0.226, 0.37, 0.25 + k * 0.11, MAT["plasterboard"], 0.03, "", lods=(0, 1))


@prop
def block_stack(b):
    """Pallet of hollow concrete blocks, a corner already taken."""
    pallet(b)
    rng = np.random.default_rng(21)
    for k in range(4):
        for i in range(3):
            for j in range(4):
                if k == 3 and i + j > 3:
                    continue
                x, y = -0.4 + i * 0.4, -0.3 + j * 0.2
                g.box(b, x - 0.195, y - 0.095, 0.146 + k * 0.2, x + 0.195, y + 0.095, 0.341 + k * 0.2, RAW, 0.006, "b", lods=(0, 1), el=float(rng.random()))


@prop
def site_box(b):
    """Lockable tool chest with a dented lid."""
    with b.element():
        g.box(b, -0.9, -0.4, 0.08, 0.9, 0.4, 0.75, COLOUR, 0.015)
        g.box(b, -0.93, -0.43, 0.75, 0.93, 0.43, 0.82, COLOUR, 0.02)
        for x in (-0.7, 0.7):
            g.box(b, x - 0.06, -0.38, 0, x + 0.06, 0.38, 0.08, DECK, 0.004, "bt", lods=(0, 1))
        g.box(b, -0.08, -0.43, 0.58, 0.08, -0.4, 0.72, GALV, 0.004, "k", lods=(0,))


@prop
def saw_bench(b):
    """Site circular saw with offcuts under it."""
    for x in (-0.5, 0.5):
        for y in (-0.32, 0.32):
            g.beam(b, (x * 1.15, y * 1.2, 0), (x, y, 0.8), 0.04, 0.04, COLOUR, 0, lods=(0, 1))
    g.box(b, -0.62, -0.42, 0.8, 0.62, 0.42, 0.83, GALV, 0.004)
    g.box(b, -0.18, -0.02, 0.83, 0.2, 0.02, 0.98, COLOUR, 0.01, lods=(0, 1))
    rng = np.random.default_rng(22)
    for _ in range(14):
        x, y, a = rng.normal() * 0.35, rng.normal() * 0.25, rng.uniform(0, 180)
        with b.at(x, y, 0.01 + rng.random() * 0.06, a):
            g.box(b, -0.2, -0.03, 0, 0.2 * rng.random(), 0.03, 0.04, MAT["plywood_form"] if rng.random() < 0.5 else DECK, 0.002, "", lods=(0,), col=False)


@prop
def site_lamp(b):
    """Bulkhead lamp in a cage, one of a string. Hangs from z = 0."""
    g.lathe(b, [(0, -0.2), (0.05, -0.18), (0.055, -0.09), (0.03, -0.05), (0, -0.05)], PLASTIC, col=False)
    for a in (0, np.pi / 2):
        t = np.linspace(-np.pi * 0.9, np.pi * 0.9, 9)
        g.tube(b, np.column_stack([0.075 * np.sin(t) * np.cos(a), 0.075 * np.sin(t) * np.sin(a), -0.13 - 0.1 * np.cos(t)]), 0.0025, GALV, caps=False, lods=(0,), col=False, sides=3)
    g.tube(b, [(0, 0, 0), (0, 0, -0.06)], 0.018, RUBBER, lods=(0, 1), col=False)


@prop
def barrow(b):
    with b.element():
        P = np.array([(-0.3, -0.22, 0.55), (0.35, -0.2, 0.62), (0.35, 0.2, 0.62), (-0.3, 0.22, 0.55)])
        Q = P * (0.6, 0.6, 1) - (0, 0, 0.25)
        for i in range(4):
            j = (i + 1) % 4
            g.quad(b, [Q[i], Q[j], P[j], P[i]], COLOUR, chart=False, two_sided=True)
        g.quad(b, Q, COLOUR, chart=False, two_sided=True)
    for s in (-1, 1):
        g.tube(b, [(0.55, s * 0.05, 0.2), (0.1, s * 0.16, 0.32), (-0.75, s * 0.27, 0.6)], 0.016, GALV, bend=0.1, lods=(0, 1))
        g.tube(b, [(-0.1, s * 0.18, 0.34), (-0.22, s * 0.2, 0.0)], 0.014, GALV, lods=(0, 1))
    a = np.linspace(0, 2 * np.pi, 17)
    g.tube(b, np.column_stack([0.55 + 0.15 * np.cos(a), 0 * a, 0.19 + 0.15 * np.sin(a)]), 0.04, RUBBER, caps=False, lods=(0, 1))


@prop
def rebar_bundle(b):
    rng = np.random.default_rng(14)
    for i in range(26):
        y, z = rng.normal() * 0.09, 0.1 + abs(rng.normal()) * 0.05
        x0 = rng.normal() * 0.15
        g.tube(b, [(x0 - 2.9, y, z), (x0, y * 0.8, z - 0.01), (x0 + 2.9, y + rng.normal() * 0.03, z)], 0.008, RUST, lods=(0, 1), col=False, sides=5)
    for x in (-1.8, 0, 1.8):
        g.box(b, x - 0.05, -0.35, 0, x + 0.05, 0.35, 0.07, DECK, 0.004, "b", lods=(0, 1))
    b.hit([(-3, -0.2, 0.07), (3, -0.2, 0.07), (3, 0.2, 0.16), (-3, 0.2, 0.16)], [(0, 1, 2), (0, 2, 3)], RUST)


@prop
def prop_jack(b):
    """Telescopic slab prop, 3.05 m, for the green floors."""
    g.box(b, -0.06, -0.06, 0, 0.06, 0.06, 0.008, RUST, 0, lods=(0, 1))
    g.tube(b, [(0, 0, 0), (0, 0, 1.75)], 0.03, COLOUR)
    g.tube(b, [(0, 0, 1.7), (0, 0, 3.04)], 0.024, GALV)
    g.box(b, -0.06, -0.06, 3.04, 0.06, 0.06, 3.05, RUST, 0, lods=(0, 1))
    g.tube(b, [(-0.09, 0, 1.78), (0.09, 0, 1.78)], 0.008, RUST, lods=(0,), col=False)


@prop
def car_small(b):
    from .infra import car

    car(b)


@prop
def car_van(b):
    from .infra import car

    car(b, ENAMEL, 4.5, 1.82, 1.86, van=True)


@prop
def door_roof_bar(b):
    """Steel roof door, hinge at the origin, leaf along +X, 1.0 x 2.1 m. The push bar is on the -Y side, inside."""
    g.box(b, 0.004, -0.024, 0.008, 0.99, 0.024, 2.09, GALV, 0.004)
    for z in (0.25, 1.05, 1.85):
        g.tube(b, [(0, 0.028, z - 0.06), (0, 0.028, z + 0.06)], 0.011, GALV, lods=(0, 1), col=False)
    for x in (0.12, 0.88):
        g.box(b, x - 0.03, -0.085, 0.98, x + 0.03, -0.024, 1.08, DARK, 0.006, "k", lods=(0, 1), col=False)
    g.tube(b, [(0.12, -0.085, 1.03), (0.88, -0.085, 1.03)], 0.016, ALU, col=False)
    g.box(b, 0.05, -0.027, 0.02, 0.94, -0.024, 0.28, ALU, 0.001, "k", lods=(0,), col=False)


@prop
def door_street(b):
    """Panelled house door, hinge at the origin, leaf along +X, 0.95 x 2.1 m. Letter flap and knob on the +Y side, outside."""
    g.box(b, 0.004, -0.022, 0.008, 0.944, 0.022, 2.09, OAK, 0.004)
    for y, d in ((0.022, (-1.0, 0.0, 0.0)), (-0.022, (1.0, 0.0, 0.0))):
        for z, h in ((0.16, 0.72), (1.06, 0.88)):
            x0 = 0.83 if y > 0 else 0.12
            g.ring_frame(b, (x0, y, z), d, 0.71, h, [(0, 0), (0.012, 0.01), (0.03, 0.01), (0.045, -0.006)], OAK, lods=(0, 1))
    g.box(b, 0.33, 0.022, 0.94, 0.61, 0.028, 1.0, ALU, 0.002, "f", lods=(0, 1), col=False)
    for y in (0.055, -0.055):
        g.lathe(b, [(0, -0.026), (0.022, -0.018), (0.027, 0.0), (0.022, 0.018), (0, 0.026)], ALU, x=0.87, y=y, z=1.0, lods=(0, 1), col=False, flat=0.2)


# --- office ------------------------------------------------------------------------------------------------------------------
@prop
def desk(b):
    g.box(b, -0.8, -0.4, 0.71, 0.8, 0.4, 0.735, OAK, 0.004)
    for x in (-0.74, 0.74):
        g.box(b, x - 0.02, -0.34, 0.0, x + 0.02, 0.34, 0.03, WHITE, 0.003, "b", lods=(0, 1))
        for y in (-0.2, 0.2):
            g.box(b, x - 0.02, y - 0.02, 0.03, x + 0.02, y + 0.02, 0.71, WHITE, 0.003, "tb", lods=(0, 1))
    g.box(b, -0.72, 0.34, 0.45, 0.72, 0.355, 0.7, WHITE, 0.002, lods=(0, 1))
    g.box(b, -0.5, 0.05, 0.62, 0.5, 0.25, 0.68, WHITE, 0.004, lods=(0,), col=False)


@prop
def desk_set(b):
    """Monitor, keyboard, mouse, papers and a mug: one person's desk top at z = 0."""
    g.box(b, -0.31, 0.12, 0.13, 0.31, 0.15, 0.5, DARK, 0.004, lods=(0, 1))
    g.quad(b, [(-0.3, 0.119, 0.14), (0.3, 0.119, 0.14), (0.3, 0.119, 0.49), (-0.3, 0.119, 0.49)], SOLAR, (0, 1), chart=False, col=False)
    g.box(b, -0.02, 0.15, 0.02, 0.02, 0.17, 0.35, DARK, 0.002, lods=(0, 1), col=False)
    g.box(b, -0.12, 0.05, 0, 0.12, 0.25, 0.012, DARK, 0.003, "b", lods=(0, 1), col=False)
    g.box(b, -0.22, -0.2, 0, 0.22, -0.06, 0.018, PLASTIC, 0.004, "b", lods=(0, 1), col=False)
    k = np.stack(np.meshgrid(np.arange(14), np.arange(4)), -1).reshape(-1, 2)
    g.boxes(b, np.column_stack([-0.205 + k[:, 0] * 0.0315, -0.185 + k[:, 1] * 0.032, 0 * k[:, 0] + 0.021]), (0.013, 0.013, 0.004), DARK, 0, "b", lods=(0,), col=False)
    g.box(b, 0.29, -0.17, 0, 0.35, -0.07, 0.03, DARK, 0.012, "b", lods=(0,), col=False)
    for i, (x, y) in enumerate(((-0.55, -0.05), (-0.53, -0.03), (-0.56, -0.06))):
        with b.at(x, y, 0.002 * i, 7 * i - 5):
            g.box(b, -0.105, -0.148, 0, 0.105, 0.148, 0.002 + 0.006 * (i == 0), MAT["plasterboard"], 0, lods=(0,), col=False)
    g.lathe(b, [(0, 0), (0.038, 0), (0.04, 0.09), (0.036, 0.09), (0.034, 0.01)], COLOUR, x=0.5, y=-0.1, lods=(0, 1), col=False, flat=0.02)


@prop
def office_chair(b):
    for a in np.linspace(0, 2 * np.pi, 6)[:-1]:
        g.beam(b, (0, 0, 0.1), (0.28 * np.cos(a), 0.28 * np.sin(a), 0.07), 0.04, 0.025, DARK, 0.004, lods=(0, 1))
        g.tube(b, [(0.28 * np.cos(a), 0.28 * np.sin(a) - 0.02, 0.028), (0.28 * np.cos(a), 0.28 * np.sin(a) + 0.02, 0.028)], 0.028, RUBBER, lods=(0,), col=False)
    g.tube(b, [(0, 0, 0.1), (0, 0, 0.42)], 0.03, DARK, lods=(0, 1))
    g.box(b, -0.24, -0.24, 0.43, 0.24, 0.22, 0.5, MAT["carpet_office"], 0.03)
    t, u = np.meshgrid(np.linspace(0, 1, 7), np.linspace(-1, 1, 7), indexing="ij")
    P = np.stack([u * (0.22 - 0.03 * t), 0.24 + 0.05 * t + 0.05 * u**2 * -1 + 0.03 * np.sin(t * 3), 0.55 + 0.5 * t], -1)
    sheet(b, P, DARK, col=True)
    sheet(b, P + (0, 0.025, 0), DARK)
    for s in (-1, 1):
        g.tube(b, [(s * 0.2, 0.0, 0.47), (s * 0.29, 0.0, 0.5), (s * 0.29, 0.02, 0.68)], 0.012, DARK, bend=0.04, lods=(0, 1), col=False)
        g.box(b, s * 0.29 - 0.03, -0.12, 0.68, s * 0.29 + 0.03, 0.12, 0.7, DARK, 0.008, lods=(0, 1))


@prop
def cabinet(b):
    g.box(b, -0.4, -0.45, 0.04, 0.4, 0, 1.15, ENAMEL, 0.006, "b")
    g.box(b, -0.38, -0.43, 0, 0.38, -0.02, 0.04, DARK, 0, "tb", lods=(0, 1))
    for i in range(3):
        g.box(b, -0.385, -0.462, 0.06 + i * 0.363, 0.385, -0.45, 0.405 + i * 0.363, ENAMEL, 0.004, "k", lods=(0, 1))
        g.box(b, -0.08, -0.475, 0.34 + i * 0.363, 0.08, -0.462, 0.355 + i * 0.363, ALU, 0.002, lods=(0,), col=False)


@prop
def binders(b):
    """A shelf length of lever files, 0.76 m."""
    rng = np.random.default_rng(15)
    x = -0.38
    while x < 0.33:
        w = float(rng.choice([0.05, 0.075]))
        t = 0.0 if rng.random() < 0.85 else 0.04
        with b.element():
            g.beam(b, (x + w / 2, -0.15, 0.0), (x + w / 2 + t, -0.15, 0.315), w - 0.004, 0.28, COLOUR if rng.random() < 0.35 else DARK if rng.random() < 0.4 else MAT["plasterboard"], 0.002, up=(0, 1.0, 0), lods=(0, 1), col=False)
        x += w + t + (0.09 if rng.random() < 0.1 else 0)


@prop
def shelf(b):
    with b.element():
        for x in (-0.4, 0.4):
            g.box(b, x - 0.01, -0.34, 0, x + 0.01, 0, 1.95, ENAMEL, 0.002, "b")
        for z in (0.08, 0.45, 0.82, 1.19, 1.56, 1.93):
            g.box(b, -0.39, -0.34, z, 0.39, 0, z + 0.02, ENAMEL, 0.002, "lr")


@prop
def printer(b):
    g.box(b, -0.3, -0.33, 0, 0.3, 0.3, 0.72, ENAMEL, 0.015, "b")
    g.box(b, -0.32, -0.35, 0.74, 0.32, 0.31, 1.02, DARK, 0.02)
    g.box(b, -0.3, -0.3, 1.03, 0.3, 0.3, 1.13, ENAMEL, 0.015)
    for i in range(3):
        g.box(b, -0.28, -0.34, 0.06 + i * 0.22, 0.28, -0.33, 0.26 + i * 0.22, ENAMEL, 0.004, "k", lods=(0, 1), col=False)
    g.box(b, 0.05, -0.42, 1.04, 0.28, -0.32, 1.08, DARK, 0.008, lods=(0, 1), col=False)


@prop
def ficus(b):
    pot(b, 0.2, 0.38, PLASTIC)
    g.tube(b, [(0, 0, 0.35), (0.03, 0, 0.9), (0, 0.02, 1.3)], 0.018, BARK, lods=(0, 1))
    rng = np.random.default_rng(16)
    v = g.unit(rng.normal(size=(420, 3)))
    leaves(b, v * (0.45 * rng.random((420, 1)) ** 0.4) * (0.8, 0.8, 1.2) + (0, 0, 1.45), 0.11, 0.05, 7, 0.1)


@prop
def ceiling_light(b):
    """600 mm recessed luminaire, face at z = 0."""
    g.box(b, -0.297, -0.297, -0.006, 0.297, 0.297, 0.0, ENAMEL, 0.002, "t", lods=(0, 1), col=False)
    g.quad(b, [(-0.27, 0.27, -0.0065), (0.27, 0.27, -0.0065), (0.27, -0.27, -0.0065), (-0.27, -0.27, -0.0065)], PLASTIC, (0, 1), chart=False, col=False)


@prop
def extinguisher(b):
    """The one honest red. Hangs on the wall, valve at 1.0 m."""
    g.lathe(b, [(0, 0.45), (0.07, 0.45), (0.075, 0.48), (0.075, 0.88), (0.05, 0.95), (0.02, 0.98), (0, 0.98)], COLOUR, y=-0.09, flat=0.05)
    g.box(b, -0.03, -0.13, 0.98, 0.03, -0.05, 1.03, DARK, 0.006, lods=(0, 1), col=False)
    g.tube(b, [(0.03, -0.09, 1.0), (0.09, -0.09, 0.95), (0.09, -0.09, 0.6)], 0.009, RUBBER, bend=0.04, lods=(0,), col=False)
