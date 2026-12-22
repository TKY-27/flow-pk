"""Path-traced light for the blocks that plan.py lists. Runs inside Blender, from world.sh:

blender -b --factory-startup --python-exit-code 1 -P pipeline/bake/bake.py -- <frozen world dir> <job dir> <raw dir> [seconds]

Takes one block after the other until its turn is over; a block that is done is skipped, so the next turn goes on where this one
stopped. Writes linear float32 .npy files that finish.py denoises, repairs and encodes. Irradiance is stored divided by pi, so it is
the radiance of a white Lambertian surface. The sun reaches a texel only after at least one bounce; its direct light is a separate
visibility pass.
"""
import json
import pathlib
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
# Blender brings its own numpy; only the meshopt decoder comes from the project environment, so that goes last.
sys.path += [str(p) for p in pathlib.Path(__file__).resolve().parents[1].glob(f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages")]
from matlib import ROOT, lightmap_frame, table, tint_numbers
from meshkit import read_glb

argv = sys.argv[sys.argv.index("--") + 1:]
WORLD, JOBS, OUT = (pathlib.Path(a) for a in argv[:3])
TURN, START = float(argv[3]) if len(argv) > 3 else 480.0, time.time()
DRAFT = False  # each job says
OUT.mkdir(parents=True, exist_ok=True)
world = json.loads((WORLD / "world.json").read_text())
sky = json.loads((ROOT / "public/assets/sky/sky.json").read_text())
mats = table()
to_rt = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)
to_bl = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)
SUN = to_bl(np.array([sky["sunDirection"]]))[0]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.refresh_devices()
for d in prefs.devices:
    d.use = d.type == "METAL"
cy = scene.cycles
cy.device = "GPU"
cy.use_adaptive_sampling = False
cy.use_denoising = False
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces = 8, 8, 3, 2
cy.caustics_reflective = cy.caustics_refractive = False
cy.sample_clamp_indirect = 0
cy.seed = 1755
scene.render.bake.use_clear = False
scene.render.bake.margin = 0


def node(tree, kind, **props):
    n = tree.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


# --- Light -------------------------------------------------------------------------------------
w = bpy.data.worlds.new("sky")
scene.world = w
if not w.node_tree:
    w.use_nodes = True
env = np.load(ROOT / "build/sky/equirect.npy")
img = bpy.data.images.new("sky", env.shape[1], env.shape[0], float_buffer=True, is_data=True)
img.pixels.foreach_set(np.concatenate([env, np.ones((*env.shape[:2], 1), "f4")], -1).ravel())
img.update()
t = w.node_tree
t.nodes.clear()
tex, bg = node(t, "ShaderNodeTexEnvironment", image=img), node(t, "ShaderNodeBackground")
t.links.new(tex.outputs[0], bg.inputs["Color"])
t.links.new(bg.outputs[0], node(t, "ShaderNodeOutputWorld").inputs[0])
w.cycles.sampling_method = "MANUAL"
w.cycles.sample_map_resolution = 1024

lamp = bpy.data.lights.new("sun", "SUN")
lamp.angle = 2 * sky["sunAngularRadius"]
lamp.energy = 1.0
lamp.use_nodes = True
sun = bpy.data.objects.new("sun", lamp)
scene.collection.objects.link(sun)
from mathutils import Vector
sun.rotation_mode = "QUATERNION"
sun.rotation_quaternion = Vector(SUN).to_track_quat("Z", "Y")
t = lamp.node_tree
em = next(n for n in t.nodes if n.type == "EMISSION")
e = sky["sunIrradiance"]
em.inputs["Color"].default_value = (e[0] / max(e), e[1] / max(e), e[2] / max(e), 1)
# Ray depth is 1 for light that arrives at the baked texel and 2 or more after a bounce.
gate = node(t, "ShaderNodeMath", operation="GREATER_THAN")
gate.inputs[1].default_value = 1.5
gain = node(t, "ShaderNodeMath", operation="MULTIPLY")
gain.inputs[1].default_value = max(e)
t.links.new(node(t, "ShaderNodeLightPath").outputs["Ray Depth"], gate.inputs[0])
t.links.new(gate.outputs[0], gain.inputs[0])
indirect_sun = t.links.new(gain.outputs[0], em.inputs["Strength"])


# --- Surfaces ----------------------------------------------------------------------------------
def material(row):
    m = bpy.data.materials.new(row["name"])
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out = node(t, "ShaderNodeOutputMaterial")
    col = (*row["albedo"], 1)
    normal = node(t, "ShaderNodeAttribute", attribute_name="bn")
    dif = node(t, "ShaderNodeBsdfDiffuse")
    if row["tints"]:
        paint = node(t, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        paint.inputs["Factor"].default_value = 1
        a, b = (s for s in paint.inputs if s.type == "RGBA")
        a.default_value = col
        t.links.new(node(t, "ShaderNodeAttribute", attribute_name="tint").outputs["Color"], b)
        t.links.new(next(s for s in paint.outputs if s.type == "RGBA"), dif.inputs["Color"])
    else:
        dif.inputs["Color"].default_value = col
    t.links.new(normal.outputs["Vector"], dif.inputs["Normal"])
    shader = dif
    glass = row["surface"] == "glass"
    if row["metalness"] > .5 or glass:
        glo = node(t, "ShaderNodeBsdfAnisotropic")
        glo.inputs["Roughness"].default_value = max(.03, row["roughness"])
        glo.inputs["Color"].default_value = (.75, .88, 1, 1) if glass else col
        mix = node(t, "ShaderNodeMixShader")
        if glass:
            lw = node(t, "ShaderNodeFresnel")
            lw.inputs["IOR"].default_value = 2.1 if row["name"] == "glass_facade" else 1.5
            t.links.new(lw.outputs[0], mix.inputs[0])
        else:
            mix.inputs[0].default_value = .85
        if row["name"] == "glass_clear":  # daylight has to reach the rooms behind it; two faces per pane
            clear = node(t, "ShaderNodeBsdfTransparent")
            clear.inputs["Color"].default_value = (.90, .94, .93, 1)
            t.links.new(clear.outputs[0], mix.inputs[1])
        else:
            t.links.new(dif.outputs[0], mix.inputs[1])
        t.links.new(glo.outputs[0], mix.inputs[2])
        shader = mix
    t.links.new(shader.outputs[0], out.inputs[0])
    # Second look for the leak test: black, glowing where a ray meets the back of a surface.
    back, leak = node(t, "ShaderNodeEmission", name="leak"), node(t, "ShaderNodeMixShader", name="leakmix")
    geo = node(t, "ShaderNodeNewGeometry")
    white = node(t, "ShaderNodeBsdfDiffuse", name="white")
    t.links.new(geo.outputs["Backfacing"], leak.inputs[0])
    t.links.new(white.outputs[0], leak.inputs[1])
    t.links.new(back.outputs[0], leak.inputs[2])
    target = node(t, "ShaderNodeTexImage", name="target")
    t.nodes.active = target
    m["real"], m["probe"] = shader.name, "leakmix"
    return m


materials = [material(r) for r in mats]
PAINT = np.ones((len(mats), max(1, *(len(r["tints"]) for r in mats)), 4), "f4")
for i, r in enumerate(mats):
    if r["tints"]:
        PAINT[i, :len(r["tints"]), :3] = r["tints"]


def build(name, g):
    me = bpy.data.meshes.new(name)
    nv, nt = len(g["position"]), len(g["index"])
    me.vertices.add(nv)
    me.vertices.foreach_set("co", g["position"].ravel())
    me.loops.add(nt * 3)
    me.loops.foreach_set("vertex_index", g["index"].ravel().astype("i4"))
    me.polygons.add(nt)
    me.polygons.foreach_set("loop_start", np.arange(0, nt * 3, 3, dtype="i4"))
    me.polygons.foreach_set("material_index", g["mat"][g["index"][:, 0]].astype("i4"))
    for m in materials:
        me.materials.append(m)
    uv = me.uv_layers.new(name="lm")
    uv.uv.foreach_set("vector", g["uv1"][g["index"].ravel()].ravel())
    me.update(calc_edges=True)
    me.polygons.foreach_set("use_smooth", np.ones(nt, bool))
    me.normals_split_custom_set_from_vertices(g["normal"])
    # Always there: a missing attribute reads as black, and a black surface bakes no light.
    k = tint_numbers(mats, g["mat"], g["color"][:, 2]) if "color" in g else 0
    me.attributes.new("tint", "FLOAT_COLOR", "POINT").data.foreach_set("color", PAINT[g["mat"], k].ravel())
    bn = me.attributes.new("bn", "FLOAT_VECTOR", "POINT")
    bn.data.foreach_set("vector", g["normal"].ravel())
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def set_normals(ob, n):
    ob.data.attributes["bn"].data.foreach_set("vector", n.astype("f4").ravel())
    ob.data.update_tag()


def bake(obs, w, h, samples, label):
    """Bakes white diffuse radiance of some objects into one image. Untouched texels stay at -1."""
    t0 = time.time()
    img = bpy.data.images.new("bake", w, h, alpha=True, float_buffer=True, is_data=True)
    img.pixels.foreach_set(np.full(w * h * 4, -1, "f4"))
    for m in materials:
        m.node_tree.nodes["target"].image = img
        m.node_tree.nodes.active = m.node_tree.nodes["target"]
    for o in scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]
    cy.samples = samples
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, margin=0, use_clear=False, uv_layer="lm")
    px = np.empty(w * h * 4, "f4")
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    print(f"  {label}: {w}x{h} at {samples} spp in {time.time() - t0:.1f} s", flush=True)
    return px.reshape(h, w, 4)[..., :3].copy()


def set_look(real):
    for m in materials:
        t = m.node_tree
        t.links.new(t.nodes[m["real"] if real else "leakmix"].outputs[0], next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL").inputs[0])


def prop_matrix(i):
    """Placement of a prop instance in Blender axes, from the runtime convention in docs/city/export-format.md."""
    from mathutils import Euler, Matrix
    to = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # runtime to Blender
    pitch, roll = i.get("tilt", (0, 0))
    m = Matrix.Translation(i["pos"]) @ Matrix.Rotation(i.get("yaw", 0), 4, "Y") @ Matrix.Rotation(-roll, 4, "Z") @ Matrix.Rotation(pitch, 4, "X") @ Matrix.Scale(i.get("scale", 1), 4)
    return to @ m @ to.inverted()

# --- The world ---------------------------------------------------------------------------------
FULL = 90.0  # metres around a block in which chunks are there in full; beyond it they are coarse
NEAR = 50.0  # the same for props, which light nothing farther away (plan.py counts on 40 m)
THIN = ("unit-", "guard-")  # window frames, shutters and rails: 40,000 objects that lie flat on a wall and light nothing
t0 = time.time()
page_of = {c["id"]: world["lightmaps"][c["lightmap"]]["size"] for c in world["chunks"]}
chunks = {}
for c in world["chunks"]:
    if c.get("kind") == "water":  # the sea is drawn by the renderer
        continue
    g = read_glb(WORLD / c["lods"][0]["file"])
    full = build(c["id"], g)
    coarse = build(f"{c['id']} coarse", read_glb(WORLD / c["lods"][-1]["file"])) if len(c["lods"]) > 1 else full
    chunks[c["id"]] = dict(g=g, full=full, coarse=coarse, lo=np.array(c["min"]), hi=np.array(c["max"]))
props, extent = {}, {}
for k, v in world.get("props", {}).items():
    g = read_glb(WORLD / v["lods"][0]["file"])
    # Copies share one mesh here, so a prop whose hue its copies choose wears the middle one.
    g["color"] = g["color"] * (1, 1, 0, 1) + (0, 0, .5, 0)
    props[k] = build(f"prop {k}", g)
    lo, hi = g["position"].min(0), g["position"].max(0)
    extent[k] = np.array([[x, y, z, 1] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
placed = world.get("instances", [])
copies = []
for i in placed:
    if i["prop"].startswith(THIN):
        continue
    o = bpy.data.objects.new(i["prop"], props[i["prop"]].data)
    o.matrix_world = prop_matrix(i)
    scene.collection.objects.link(o)
    copies.append(o)
at = np.array([i["pos"] for i in placed if not i["prop"].startswith(THIN)], float).reshape(-1, 3)
for o in props.values():
    bpy.data.objects.remove(o)
print(f"scene built in {time.time() - t0:.1f} s: {len(chunks)} chunks, {len(placed)} prop instances", flush=True)
TILT = np.radians(40)
AXES = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)  # runtime axes


def show(lo, hi, hide=()):
    """Leaves in the scene what lights a box: full detail within FULL, coarse chunks beyond."""
    for name, c in chunks.items():
        gap = np.maximum(np.maximum(c["lo"] - hi, lo - c["hi"]), 0)
        near = np.hypot(gap[0], gap[2]) < FULL
        for o in {c["full"], c["coarse"]}:
            o.hide_render = name in hide or o is not (c["full"] if near else c["coarse"])
            o.hide_viewport = o.hide_render
    if len(at):
        far = np.maximum(np.maximum(at - hi, lo - at), 0)
        for o, d in zip(copies, np.hypot(far[:, 0], far[:, 2])):
            o.hide_render = o.hide_viewport = bool(d >= NEAR)


class only_sun:
    """The sun disc alone, seen without bounces: what a surface that faces the sun receives is its visibility."""

    def __enter__(self):
        t = lamp.node_tree
        t.links.remove(next(l for l in t.links if l.to_socket == em.inputs["Strength"]))
        em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (1, 1, 1, 1), np.pi
        bg.inputs["Strength"].default_value, cy.max_bounces = 0, 0

    def __exit__(self, *_):
        cy.max_bounces, bg.inputs["Strength"].default_value = 8, 1
        em.inputs["Color"].default_value = (e[0] / max(e), e[1] / max(e), e[2] / max(e), 1)
        lamp.node_tree.links.new(gain.outputs[0], em.inputs["Strength"])


class only_backs:
    """Everything black, backs of surfaces glowing: a texel that sees them lies inside geometry."""

    def __enter__(self):
        lamp.energy, cy.max_bounces, bg.inputs["Strength"].default_value = 0, 1, 0
        set_look(False)

    def __exit__(self, *_):
        set_look(True)
        lamp.energy, cy.max_bounces, bg.inputs["Strength"].default_value = 1, 8, 1


def sheet_light(sheet, tiles):
    """All passes for the chunks of one sheet, merged into one object: Blender syncs the scene once per baked object, which costs more than the light."""
    w, h = sheet["width"], sheet["height"]
    parts = []
    for t in sheet["tiles"]:
        g, own = chunks[t["id"]]["g"], tiles[t["id"]]
        uv = g["uv1"] * own["page"] + (np.array([t["x"], t["y"]]) - own["rect"])
        parts.append(g | dict(uv1=np.where(g["uv1"].any(1, keepdims=True), uv / (w, h), 0).astype("f4")))
    base = np.cumsum([0] + [len(g["position"]) for g in parts[:-1]])
    g = {k: np.concatenate([p[k] for p in parts]) for k in ("position", "normal", "uv1", "mat", "color")}
    ob = build("sheet", g | dict(index=np.concatenate([p["index"] + b for p, b in zip(parts, base)]).astype("u4")))
    normal, fine = g["normal"], sheet["fine"]
    spp = (64 if DRAFT else 1024) if fine else (32 if DRAFT else 256)
    res = {"irradiance": bake([ob], w, h, spp, "irradiance")}
    for k in range(3):
        a = k * 2 * np.pi / 3
        T, B = (to_bl(v) for v in lightmap_frame(to_rt(normal)))
        set_normals(ob, normal * np.cos(TILT) + (T * np.cos(a) + B * np.sin(a)) * np.sin(TILT))
        res[f"tilt{k}"] = bake([ob], w, h, spp // 4, f"tilt {k}").mean(-1)
    with only_sun():  # the receiver's shading normal points at the sun
        set_normals(ob, np.tile(SUN, (len(normal), 1)))
        res["sun"] = bake([ob], w, h, 64, "sun visibility").mean(-1)
    with only_backs():
        set_normals(ob, normal)
        res["inside"] = bake([ob], w, h, 24, "leak test").mean(-1)
    mesh = ob.data
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(mesh)
    return res


def point_light(P, N):
    """Light arriving at points in space from the side they face, runtime axes. Each point is a millimetre-sized quad, invisible to rays, that owns one texel."""
    n, w = len(P), 1024
    h = -(-n // w)
    u = np.where(np.abs(N[:, :1]) > .7, [[0., 1, 0]], [[1., 0, 0]])
    b = np.cross(N, u)
    x, y = np.arange(n) % w, np.arange(n) // w
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    pos = np.stack([P + (u * i + b * j) * .0005 for i, j in corners], 1).reshape(-1, 3)
    uv = np.stack([np.stack([(x + .5 + i * .5) / w, (y + .5 + j * .5) / h], 1) for i, j in corners], 1).reshape(-1, 2)
    q = np.arange(n)[:, None] * 4
    nn = np.repeat(N, 4, 0)
    turned = np.sign(np.einsum("ij,ij->i", np.cross(u, b), N))[0]
    order = ((0, 1, 2), (0, 2, 3)) if turned > 0 else ((0, 2, 1), (0, 3, 2))
    idx = np.concatenate([q + o for o in order]).astype("u4")
    ob = build("points", dict(position=to_bl(pos).astype("f4"), normal=to_bl(nn).astype("f4"), uv1=uv.astype("f4"), mat=np.zeros(len(pos), "u1"), index=idx))
    for f in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
        setattr(ob, f"visible_{f}", False)
    out = {"irradiance": bake([ob], w, h, 128 if DRAFT else 1024, f"{n} points")}
    with only_sun():
        set_normals(ob, np.tile(SUN, (len(pos), 1)))
        out["sun"] = bake([ob], w, h, 64, "points, sun visibility").mean(-1)
    with only_backs():
        set_normals(ob, to_bl(nn))
        out["inside"] = bake([ob], w, h, 64, "points, leak test").mean(-1)
    mesh = ob.data
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(mesh)
    return {k: v.reshape(w * h, -1)[:n] for k, v in out.items()}


def reflection(p):
    """The whole view from one place, as an equirectangular image whose centre looks along +X, like the sky map."""
    if "probe" not in bpy.data.objects:
        cam = bpy.data.cameras.new("probe")
        cam.type = "PANO"
        cam.panorama_type = "EQUIRECTANGULAR"
        cam.clip_start, cam.clip_end = .01, 30000
        co = bpy.data.objects.new("probe", cam)
        scene.collection.objects.link(co)
        scene.camera = co
        co.rotation_euler = (np.pi / 2, 0, -np.pi / 2)
        r = scene.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = 1024, 512, 100
        r.image_settings.file_format, r.image_settings.color_depth, r.image_settings.color_mode = "OPEN_EXR", "32", "RGB"
        scene.view_settings.view_transform = "Raw"
    x, y, z = p["pos"]
    bpy.data.objects["probe"].location = (x, -z, y)
    path = str(OUT / "reflection.exr")
    scene.render.filepath = path
    # Camera rays have depth 0, so sunlit walls would lose the sun: open the gate while rendering.
    gate.inputs[1].default_value = -1
    cy.samples, cy.use_denoising = 32 if DRAFT else 192, True
    bpy.ops.render.render(write_still=True)
    gate.inputs[1].default_value, cy.use_denoising = 1.5, False
    im = bpy.data.images.load(path)
    a = np.empty(1024 * 512 * 4, "f4")
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(512, 1024, 4)[..., :3].copy()


def zone_points(z):
    """Every probe of a zone looking six ways, in the order axis, z, y, x."""
    lo, hi, d = np.array(z["min"], float), np.array(z["max"], float), z["dims"]
    zz, yy, xx = np.meshgrid(*[np.linspace(lo[a], hi[a], d[a]) for a in (2, 1, 0)], indexing="ij")
    p = np.stack([xx, yy, zz], -1).reshape(-1, 3)
    return np.tile(p, (6, 1)), np.repeat(AXES, len(p), 0)


def copy_points(n):
    """The six sides of the box around one copy of a prop, 5 cm outside."""
    i = placed[n]
    q = (np.array(prop_matrix(i)) @ extent[i["prop"]].T).T[:, :3]
    q = to_rt(q)
    lo, hi = q.min(0), q.max(0)
    return (lo + hi) / 2 + AXES * ((hi - lo) / 2 + .05), AXES


baked = 0
for path in sorted(JOBS.glob("*.json")):
    if baked and time.time() - START > TURN:
        break
    job = json.loads(path.read_text())
    out = OUT / path.stem
    if (out / "done").exists():
        continue
    DRAFT = job["draft"]
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    print(f"block {path.stem}", flush=True)
    tiles = {t["id"]: t for t in job["tiles"]}
    inside = [t["id"] for t in job["tiles"]]
    boxes = [(chunks[n]["lo"], chunks[n]["hi"]) for n in inside] + [(np.array(z["min"]), np.array(z["max"])) for z in job["zones"]] + [(np.array(p["pos"]),) * 2 for p in job["reflections"]]
    lo, hi = np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)
    for k, sheet in enumerate(job["sheets"]):
        t1 = time.time()
        show(lo, hi, {t["id"] for t in sheet["tiles"]})
        print(f"  scene shown in {time.time() - t1:.1f} s", flush=True)
        for key, a in sheet_light(sheet, tiles).items():
            np.save(out / f"sheet{k}-{key}.npy", a.astype("f4"))
    t1 = time.time()
    show(lo, hi)
    points = [zone_points(z) for z in job["zones"]] + [copy_points(n) for t in job["tiles"] for n in t["instances"]]
    print(f"  points gathered in {time.time() - t1:.1f} s", flush=True)
    if points:
        for key, a in point_light(np.concatenate([p for p, _ in points]), np.concatenate([n for _, n in points])).items():
            np.save(out / f"points-{key}.npy", a.astype("f4"))
    for p in job["reflections"]:
        t1 = time.time()
        np.save(out / f"reflection-{p['id']}.npy", reflection(p))
        print(f"  reflection in {time.time() - t1:.1f} s", flush=True)
    (out / "done").write_text(f"{time.time() - t0:.1f}")
    baked += 1
    print(f"block {path.stem} baked in {time.time() - t0:.1f} s", flush=True)
print("turn finished", flush=True)
