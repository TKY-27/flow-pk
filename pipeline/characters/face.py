"""Eyes and mouth. The body model closes both with a skin stretched over the opening; this cuts it out, turns lids and lips
inwards, and builds what lies behind: eyeballs that turn, lashes, teeth and a tongue.

Runtime space: metres, Y up, the face looks along -Z.
"""
import collections

import numpy as np

import glb
import rig
from mhr import ROOT

EYE = 0.0121  # radius of the white, metres
LIMBUS = np.radians(29.2)  # where cornea meets white, from the axis
CORNEA = 0.0078
BLINK = {"leftEye": "blinkLeft", "rightEye": "blinkRight"}


def _shared_edges(f):
    """Pairs of faces that share an edge, and that edge."""
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
    own = np.tile(np.arange(len(f)), 3)
    o = np.lexsort((e[:, 1], e[:, 0]))
    same = (e[o][1:] == e[o][:-1]).all(1)
    return own[o][:-1][same], own[o][1:][same], e[o][1:][same]


def lens_faces(b):
    """The triangles over each eye opening. They fill a hole, so all their corners lie on its rim: n triangles, n + 2 corners.
    Found by flooding from the middle over long, flat edges. All faces share their topology, so the largest patch without a
    corner inside, over a dozen different faces, serves everybody."""
    cache = ROOT / "build/characters/wraps/openings.npz"
    if cache.exists():
        z = np.load(cache)
        return {side: z[side] for side in BLINK}
    f, best = b.m.faces, {side: set() for side in BLINK}
    a, c, e = _shared_edges(f)
    shapes = b.m.shapes[:45].numpy()
    rng = np.random.default_rng(5)
    for k in range(12):
        v = rig.to_runtime(b.m.base.numpy() + np.einsum("k,kvc->vc", rng.normal(0, 1.0 if k else 0, 45), shapes))
        length = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        flat, mid = (n[a] * n[c]).sum(1), v[f].mean(1)
        for side in BLINK:
            j = rig.to_runtime(b.rest_joints[rig.INDEX[side]])
            near = np.linalg.norm(mid - j, axis=1) < 0.03
            front = np.where((np.linalg.norm((mid - j)[:, :2], axis=1) < 0.005) & (mid[:, 2] < j[2]))[0]
            seed = front[np.argmax(np.linalg.norm(v[f[front]] - v[f[front][:, [1, 2, 0]]], axis=2).max(1))]
            for angle in range(8, 26, 2):
                ok = (length > 0.0005) & (flat > np.cos(np.radians(angle))) & near[a] & near[c]
                next_to = collections.defaultdict(list)
                for x, y in zip(a[ok], c[ok]):
                    next_to[x].append(y)
                    next_to[y].append(x)
                seen, queue = {seed}, [seed]
                while queue and len(seen) < 120:
                    for u in next_to[queue.pop()]:
                        if u not in seen:
                            seen.add(u)
                            queue.append(u)
                if len(best[side]) < len(seen) < 90 and len(np.unique(f[list(seen)])) == len(seen) + 2:
                    best[side] = seen
    print("  lens triangles", {side: len(s) for side, s in best.items()})
    assert all(len(s) > 65 for s in best.values())
    np.savez(cache, **{side: np.array(sorted(s)) for side, s in best.items()})
    return {side: np.array(sorted(s)) for side, s in best.items()}


def mouth_faces(b):
    """The tiny triangles between the closed lips: the ones that opening the jaw stretches beyond measure."""
    f, v, d = b.m.faces, b.v, b.expression("jawOpen")

    def area(x):
        return np.linalg.norm(np.cross(x[f[:, 1]] - x[f[:, 0]], x[f[:, 2]] - x[f[:, 0]]), axis=1)

    grown = np.where(area(v + d) / np.maximum(area(v), 1e-9) > 7)[0]
    # Keep the one connected patch in the middle.
    a, c, _ = _shared_edges(f[grown])
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    lab = connected_components(sp.coo_matrix((np.ones(len(a)), (a, c)), (len(grown),) * 2), directed=False)[1]
    return grown[lab == np.bincount(lab).argmax()]


def loop_of(f):
    """The outline of a patch of triangles, as an ordered list of vertices, walking with the triangles' own direction."""
    d = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    _, inv, count = np.unique(np.sort(d, 1), axis=0, return_inverse=True, return_counts=True)
    after = {int(x): int(y) for x, y in d[count[inv.reshape(-1)] == 1]}
    start = next(iter(after))
    loop, at = [start], after[start]
    while at != start and at in after and len(loop) <= len(after):
        loop.append(at)
        at = after[at]
    return np.array(loop)


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def ball_centre(rim, joint, radius):
    """Where an eyeball has to sit so that the lids rest on it."""
    x = rim - joint
    inner = np.abs(x[:, 0] - x[:, 0].mean()) < 0.32 * np.ptp(x[:, 0])  # the corners of an eye stand away from the ball
    c = joint.copy()
    for _ in range(200):
        d = rim[inner] - c
        r = np.linalg.norm(d, axis=1, keepdims=True)
        c = c + 0.5 * ((r - radius - 0.0003) * d / r).mean(0) * [0.2, 1, 3] + 0.02 * (joint - c) * [1, 1, 0]
    return c, float(np.abs(np.linalg.norm(rim[inner] - c, axis=1) - radius).max())


class Strip:
    """Rings of vertices hung onto an outline of the head mesh. Every ring vertex copies its root, except place and shade."""

    def __init__(self, head, roots):
        self.head, self.roots, self.v, self.c, self.shapes = head, roots, [], [], {k: [] for k in head.shapes}

    def ring(self, place, shade):
        """`place(p)` maps root positions to the ring, at rest and under every face shape alike."""
        h, r = self.head, self.roots
        v = place(h.v[r])
        c = h.c[r].copy()
        c[:] = shade
        self.v.append(v)
        self.c.append(c)
        for k, d in h.shapes.items():
            self.shapes[k].append(place(h.v[r] + d[r]) - v)

    def attach(self):
        """The head with the strip sewn on, wound like the skin around the opening."""
        h, r, n = self.head, self.roots, len(self.roots)
        base = len(h.v)
        rings = [r] + [base + k * n + np.arange(n) for k in range(len(self.v))]
        f = []
        for p, q in zip(rings[:-1], rings[1:]):
            p1, q1 = np.roll(p, -1), np.roll(q, -1)
            f += [np.stack([p, p1, q], 1), np.stack([p1, q1, q], 1)]
        v = np.concatenate([h.v] + self.v)
        f = np.concatenate([h.f] + f)
        m = len(self.v)
        normal = np.zeros_like(v)
        fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        for k in range(3):
            np.add.at(normal, f[:, k], fn)
        return glb.Mesh(h.name, h.material, v, np.concatenate([h.n, unit(normal[base:])]), f, np.concatenate([h.uv, np.tile(h.uv[r], (m, 1))]),
                        np.concatenate([h.w, np.tile(h.w[r], (m, 1))]), np.concatenate([h.t, np.tile(h.t[r], (m, 1))]),
                        np.concatenate([h.c] + self.c), {k: np.concatenate([d] + self.shapes[k]) for k, d in h.shapes.items()})


def outline(head, points):
    """Vertices of the head mesh at the given places, in order."""
    from scipy.spatial import cKDTree
    d, k = cKDTree(head.v).query(points)
    assert d.max() < 1e-6, f"outline not on the mesh, {d.max():.5f} m off"
    return k


# Vertex colours of skin: red thin flesh, green openness, blue 0 for the dark of hairs, alpha 0 for wet.
def open_eyes(head, b, loops):
    """Lids that end on an eyeball, with a wet edge. Returns the head, the centres of both eyeballs, and the lashes, which are
    to be sewn on after simplification: it would take them for noise."""
    centres, hairs = {}, []
    for side, loop in loops.items():
        rim = b.v[loop]
        size = EYE * b.head_scale
        c, off = ball_centre(rim, b.joints[rig.INDEX[side]], size)
        centres[side] = c
        # Lids slide over the ball, never through it, whatever the face does.
        near = np.where((np.linalg.norm(head.v - c, axis=1) < size + 0.006) & (head.v[:, 2] < c[2] + 0.004))[0]
        for k, d in head.shapes.items():
            p = head.v[near] + d[near]
            r = np.linalg.norm(p - c, axis=1, keepdims=True)
            d[near] += np.where(r < size + 0.0005, (p - c) / r * (size + 0.0005 - r), 0)
        roots = outline(head, rim)
        mid = rim.mean(0)
        strip = Strip(head, roots)

        def on_ball(turn, lift):
            def place(p):
                away = unit(p - c)
                out = unit((p - mid) * [1, 1, 0.2])
                return c + unit(away + out * turn) * (size + lift)
            return place

        shade = np.array([0.6, 0.75, 1.0, 0.0])
        strip.ring(on_ball(0.0, 0.00012), shade)
        strip.ring(on_ball(0.12, -0.0002), shade * [1, 0.4, 1, 1])
        strip.ring(on_ball(0.35, -0.0014), shade * [1, 0.1, 1, 1])
        head = strip.attach()
        hairs.append(lashes(head, roots, c, mid, b, side))
        print(f"  {side}: lids within {off * 1000:.1f} mm of the ball, centre moved {np.linalg.norm(c - b.joints[rig.INDEX[side]]) * 1000:.1f} mm")
    return head, centres, hairs


def lid_lines(b, lens, centres):
    """Upper and lower lid as heights a + b x² over the middle of the eye, in radii of the ball, for shading the eye."""
    out = []
    for sign in (1, -1):
        rows = []
        for side, t in lens.items():
            q = (b.v[loop_of(b.m.faces[t])] - centres[side]) / (EYE * b.head_scale)
            q = q[np.abs(q[:, 0] - q[:, 0].mean()) < 0.75]
            mid = q[:, 1].mean()
            rows.append(q[(q[:, 1] - mid) * sign > 0])
        q = np.concatenate(rows)
        out += np.linalg.lstsq(np.stack([np.ones(len(q)), q[:, 0] ** 2], 1), q[:, 1], rcond=None)[0].tolist()
    return [round(x, 4) for x in out]


def lashes(head, roots, c, mid, b, side):
    """Single hairs along both lids. They turn with the lid they grow from."""
    rng = np.random.default_rng(3 if side == "leftEye" else 4)
    p, thick = head.v[roots], 0.00011 * b.lash
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.concatenate([p, p[:1]]), axis=0), axis=1))])
    width = np.ptp(p[:, 0])
    vs, fs, roots_of, shades, n0 = [], [], [], [], 0
    count = 210
    for s in (np.arange(count) + rng.uniform(-0.4, 0.4, count)) / count * along[-1]:
        i = min(int(np.searchsorted(along, s % along[-1], side="right")) - 1, len(p) - 1)
        q = p[i] + (p[(i + 1) % len(p)] - p[i]) * ((s % along[-1]) - along[i]) / max(along[i + 1] - along[i], 1e-9)
        x = (q[0] - mid[0]) / (width / 2)
        upper = q[1] > mid[1] + 0.0004
        if abs(x) > 0.93 or (not upper and rng.uniform() < 0.6):
            continue
        out = np.sign(b.joints[rig.INDEX[side]][0]) * x  # 1 at the outer corner
        length = (0.0088 if upper else 0.0050) * (0.62 + 0.38 * np.clip(out + 0.6, 0, 1)) * (1 - 0.6 * abs(x) ** 4) * rng.uniform(0.75, 1.1) * b.lash
        up = 1 if upper else -1
        fan = np.array([0.55 * x + rng.normal(0, 0.09), 0, 0])
        ahead = np.array([0, 0.04 if upper else -0.75, -1.0]) + fan
        curl = np.array([0, up * (1.0 if upper else 0.7), 0.15])
        start = q + unit(q - c) * 0.0007 + np.array([0, up * 0.0005, 0])  # hairs stand on the outer edge of the lid
        pts, d, at = [start], unit(ahead + [0, -0.35 if upper else 0, 0]), start
        for _ in range(4):
            at = at + d * length / 4
            d = unit(d + curl * (0.42 if upper else 0.18))
            pts.append(at)
        pts = np.array(pts)
        side_ = unit(np.cross(unit(pts[-1] - pts[0]), [0, 1, 0.3]))
        w = thick * np.array([1.0, 0.95, 0.75, 0.45, 0.0])[:, None] * side_
        base = n0 + sum(len(x) for x in vs)
        vs.append(np.concatenate([pts - w, pts + w]))
        for k in range(4):
            a0, a1, b0, b1 = base + k, base + k + 1, base + k + 5, base + k + 6
            fs += [(a0, b0, a1), (b0, b1, a1)] if np.dot(np.cross(2 * w[0], pts[1] - pts[0]), start - c) > 0 else [(a0, a1, b0), (b0, a1, b1)]
        roots_of.append(np.full(10, roots[i]))
        shades.append(np.tile([0, 0.9, 0, 1.0], (10, 1)))
    v, r = np.concatenate(vs), np.concatenate(roots_of)
    shapes = {}
    for k, d in head.shapes.items():
        # The turn of the lid around the ball carries the whole hair.
        a, z = unit(head.v[r] - c), unit(head.v[r] + d[r] - c)
        axis = np.cross(a, z)
        cos = (a * z).sum(1, keepdims=True)
        x = v - c
        shapes[k] = x * cos + np.cross(axis, x) + axis * (axis * x).sum(1, keepdims=True) / (1 + cos) - x
    n = unit(v - c)
    return glb.Mesh(head.name, head.material, v, n, np.array(fs), head.uv[r], head.w[r], head.t[r], np.concatenate(shades), shapes)


def sew(head, others):
    """One mesh with face shapes from several."""
    whole = glb.merge([head, *others])
    whole.shapes = {k: np.concatenate([head.shapes[k], *(o.shapes[k] for o in others)]) for k in head.shapes}
    return whole


def open_mouth(head, b, loop):
    """Lips that turn inwards into a dark cavity."""
    roots = outline(head, b.v[loop])
    p = head.v[roots]
    mid = p.mean(0)
    s = b.head_scale
    # Which lip a point belongs to: opening the jaw carries the lower one down.
    drop = -head.shapes["jawOpen"][roots][:, 1]
    lower = (drop > 0.5 * drop.max())[:, None]
    strip = Strip(head, roots)
    for back, part, shade in ((0.0022, 0.0006, 0.55), (0.006, 0.003, 0.25), (0.012, 0.006, 0.1), (0.026, 0.010, 0.03), (0.050, 0.004, 0.0)):
        narrow = 1 - 0.55 * (back / 0.05) ** 1.5

        def place(q, back=back * s, part=part * s, narrow=narrow):
            x = q + np.where(lower, -1.0, 1.0) * [0, part, 0] + [0, 0, back]
            return np.stack([mid[0] + (x[:, 0] - mid[0]) * narrow, x[:, 1], x[:, 2]], 1)
        strip.ring(place, np.array([0.5, shade, 1.0, 0.25]))
    return strip.attach(), mid


# Widths and heights of the crowns from the middle outwards, millimetres.
UPPER = [(8.6, 10.2, 0.0), (6.7, 9.0, 0.5), (7.7, 10.0, 0.1), (7.0, 8.4, 0.6), (6.8, 8.0, 0.8), (10.2, 7.2, 1.1), (9.8, 7.0, 1.3)]
LOWER = [(5.3, 8.8, 0.0), (5.9, 9.0, 0.1), (6.8, 10.2, -0.3), (7.0, 8.6, 0.2), (7.1, 8.2, 0.4), (11.0, 7.4, 0.8), (10.4, 7.2, 1.0)]


def _box(rx, ry, rz, n=6):
    """A rounded crown: a superellipsoid, flatter at the biting edge."""
    u, w = np.meshgrid(np.linspace(-np.pi, np.pi, n * 2 - 1), np.linspace(-np.pi / 2, np.pi / 2, n))

    def p(x, e):
        return np.sign(x) * np.abs(x) ** e
    v = np.stack([rx * p(np.cos(w), 0.45) * p(np.cos(u), 0.55), ry * p(np.sin(w), 0.45), rz * p(np.cos(w), 0.45) * p(np.sin(u), 0.7)], -1).reshape(-1, 3)
    i = np.arange((n - 1) * (2 * n - 1)).reshape(n - 1, -1)[:, :-1].ravel()
    k = 2 * n - 1
    return v, np.concatenate([np.stack([i, i + k, i + 1], 1), np.stack([i + 1, i + k, i + k + 1], 1)])


def teeth(b, mid):
    """[(v, f, colour, joint moves with jaw)] behind the lips. `mid`: the middle of the line between them."""
    rng = np.random.default_rng(7)
    out = []
    s = b.head_scale * 0.001

    def arch(t, half, deep):
        """Point and outward direction at arc parameter t, 0 in the middle, on a parabola of half width and depth, mm."""
        x = half * t
        return np.array([x, 0, deep * t * t]), unit(np.array([2 * deep * t / half, 0, -1.0]))
    for sizes, up, half, deep, y0, z0 in ((UPPER, 1, 26.5, 41.0, -1.6, 5.0), (LOWER, -1, 24.0, 38.0, 0.6, 7.4)):
        ts = np.linspace(0, 1.05, 2000)
        pts = np.stack([half * ts, deep * ts * ts], 1)
        run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        for sign in (-1, 1):
            at = 0.05
            for i, (w, h, high) in enumerate(sizes):
                t = np.interp(at + w / 2, run, ts)
                at += w + 0.06
                p, n = arch(t * sign, half, deep)
                x = np.cross([0, 1, 0], n)
                v, f = _box(w / 2 * 1.01, h / 2, (3.4 if i < 3 else 4.8))
                grow = 1 + 0.10 * np.clip(-v[:, 1] * up / (h / 2), -1, 1) * (1 if i < 3 else 0.3)  # wider at the biting edge
                v = v * np.stack([grow, np.ones(len(v)), 1.12 - 0.35 * np.clip(-v[:, 1] * up / (h / 2), -1, 1) * (i < 3)], 1)
                a = rng.normal(0, 0.03)
                v = v @ np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])
                v = np.outer(v[:, 0], x) + np.outer(v[:, 1], [0, 1, 0]) + np.outer(v[:, 2], -n)
                v = v + p + [0, y0 + up * (h / 2 + high) + rng.normal(0, 0.12), z0 + 3.4]
                root = np.clip(((v[:, 1] - y0) * up - 0.45 * h) / (0.5 * h), 0, 1)[:, None]
                enamel = np.array([0.60, 0.54, 0.44]) * (1 - 0.06 * i) * rng.uniform(0.95, 1.03)
                shade = np.clip(1.05 - 0.13 * i, 0.2, 1)
                out.append((v, f, (enamel * (1 - root) + enamel * [0.95, 0.78, 0.55] * root) * shade, up < 0))
        # Gum: a tube along the roots.
        t = np.linspace(-1, 1, 49)
        ring = np.linspace(0, 2 * np.pi, 13)[:-1]
        rows = []
        for q in t:
            p, n = arch(q, half, deep)
            wave = 0.55 * np.cos(q * 44)
            rows.append(p + np.outer(np.cos(ring) * 5.0, -n) + np.outer(np.sin(ring) * 5.4, [0, 1, 0]) + [0, y0 + up * (12.3 + wave), z0 + 3.8])
        v = np.concatenate(rows)
        i, k = np.meshgrid(np.arange(48), np.arange(12), indexing="ij")
        a, bb = (i * 12 + k).ravel(), (i * 12 + (k + 1) % 12).ravel()
        f = np.concatenate([np.stack([a, bb, a + 12], 1), np.stack([bb, bb + 12, a + 12], 1)])
        fade = np.repeat(np.clip(1.0 - 0.75 * np.abs(t), 0.15, 1), 12)[:, None]
        out.append((v, f, np.array([0.40, 0.13, 0.115]) * fade, up < 0))
    # Tongue: a flat ellipsoid that rises towards the back, with a groove.
    v, f = _box(21, 7, 27, 11)
    v = v * [1, 1, 1] + [0, 0, 0]
    v[:, 1] += -1.6 * np.exp(-(v[:, 0] / 3.5) ** 2) * (v[:, 1] > 0) + 0.004 * (v[:, 2] + 20) ** 2 * (v[:, 2] > -20) * 0.5
    tint = np.array([0.36, 0.125, 0.115]) * np.clip(0.95 - (v[:, 2:3] + 27) / 60, 0.1, 1)
    out.append((v + [0, -10.5, 41.0], f, tint, True))
    return [(v * s + mid, f, np.broadcast_to(c, v.shape), low) for v, f, c, low in out]


def hinge(b):
    """How opening the jaw moves bone: the rigid motion nearest to what the chin does."""
    d = b.expression("jawOpen")
    size = np.linalg.norm(d, axis=1)
    k = np.where(size > 0.8 * size.max())[0]
    x, y = b.v[k], b.v[k] + d[k]
    cx, cy = x.mean(0), y.mean(0)
    U, _, Vt = np.linalg.svd((x - cx).T @ (y - cy))
    R = (U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt)
    return lambda p: (p - cx) @ R + cy - p


def eyeball(centre, scale):
    """White and cornea as one surface. Texture coordinates run from the pupil outwards, .5 at 100 degrees."""
    rings, spokes = 26, 44
    a = np.concatenate([np.linspace(0, np.degrees(LIMBUS) + 3, 14)[1:], np.linspace(np.degrees(LIMBUS) + 7, 100, rings - 14)])
    a = np.radians(a)
    limb = EYE * np.cos(LIMBUS) - np.sqrt(CORNEA ** 2 - (EYE * np.sin(LIMBUS)) ** 2)  # centre of the corneal sphere
    # Distance from the centre of the eye to the outer of the two spheres, blended where they meet.
    r_c = limb * np.cos(a) + np.sqrt(np.maximum(CORNEA ** 2 - (limb * np.sin(a)) ** 2, 0))
    r = np.logaddexp(r_c * 9e3, EYE * 9e3) / 9e3 - np.log(2) / 9e3 * np.exp(-((a - LIMBUS) / 0.1) ** 2)
    phi = np.arange(spokes) / spokes * 2 * np.pi
    dirs = np.stack([np.outer(np.sin(a), np.cos(phi)), np.outer(np.sin(a), np.sin(phi)), -np.outer(np.cos(a), np.ones(spokes))], -1)
    v = np.concatenate([[[0, 0, -(limb + CORNEA)]], (dirs * r[:, None, None]).reshape(-1, 3)])
    uv = np.concatenate([[[0.5, 0.5]], (0.5 + (a / np.radians(100) * 0.5)[:, None, None] * np.stack([np.cos(phi), np.sin(phi)], -1)[None]).reshape(-1, 2)])
    f = [(0, 1 + (k + 1) % spokes, 1 + k) for k in range(spokes)]
    for i in range(len(a) - 1):
        for k in range(spokes):
            p, q = 1 + i * spokes + k, 1 + i * spokes + (k + 1) % spokes
            f += [(p, q, p + spokes), (q, q + spokes, p + spokes)]
    return v * scale + centre, np.array(f), uv


def parts(b, centres, mid):
    """Eyeballs, teeth and tongue as one mesh; `mid` None leaves the mouth out. Vertex alpha 1 marks the eyes; elsewhere the colour is in the vertices."""
    meshes = []
    drop = hinge(b)

    def add(v, f, uv, c, joint, jaw):
        n = np.zeros_like(v)
        fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        for k in range(3):
            np.add.at(n, f[:, k], fn)
        n = unit(n)
        if ((v - v.mean(0)) * n).sum() < 0:
            f, n = f[:, ::-1], -n
        w = np.zeros((len(v), len(rig.NAMES)))
        w[:, rig.INDEX[joint]] = 1
        meshes.append(glb.Mesh("headparts", "parts", v, n, f, uv, w, None, c, {"jawOpen": drop(v) if jaw else np.zeros_like(v)}))
    for side, c in centres.items():
        v, f, uv = eyeball(c, b.head_scale)
        add(v, f, uv, np.ones((len(v), 4)), side, False)
    for v, f, c, low in teeth(b, mid) if mid is not None else ():
        add(v, f, np.zeros((len(v), 2)), np.concatenate([c, np.zeros((len(v), 1))], 1), "head", low)
    whole = glb.merge(meshes)
    whole.shapes = {"jawOpen": np.concatenate([m.shapes["jawOpen"] for m in meshes])}
    return whole
