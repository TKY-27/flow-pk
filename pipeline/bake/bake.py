"""Path-traced light for one world folder. Runs inside Blender:

blender -b --factory-startup --python-exit-code 1 -P pipeline/bake/bake.py -- <world dir> <out dir> [--quality draft|final] [--only lightmaps,probes,reflections | none] [--pages lm0,lm1] [--spp N]

Writes linear float32 .npy files that finish.py denoises, repairs and encodes. Irradiance is stored divided by pi, so it is
the radiance of a white Lambertian surface. The sun reaches a texel only after at least one bounce; its direct light is a
separate visibility pass.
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
from matlib import ROOT, lightmap_frame, table
from meshkit import read_glb

argv = sys.argv[sys.argv.index("--") + 1:]
WORLD, OUT = pathlib.Path(argv[0]), pathlib.Path(argv[1])
DRAFT = "draft" in argv
ONLY = argv[argv.index("--only") + 1].split(",") if "--only" in argv else ["lightmaps", "probes", "reflections"]
PAGES = argv[argv.index("--pages") + 1].split(",") if "--pages" in argv else None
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
cy.sample_clamp_indirect = 0 if not DRAFT else 20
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


t0 = time.time()
world["chunks"] = [c for c in world["chunks"] if c.get("kind") != "water"]  # the sea is drawn by the renderer
chunks = {c["id"]: read_glb(WORLD / c["lods"][0]["file"]) for c in world["chunks"]}


def merged(parts):
    """One mesh per lightmap page: Blender syncs the whole scene once per baked object, which costs more than the light."""
    base = np.cumsum([0] + [len(g["position"]) for g in parts[:-1]])
    out = {k: np.concatenate([g[k] for g in parts]) for k in ("position", "normal", "uv1", "mat")}
    return out | dict(index=np.concatenate([g["index"] + b for g, b in zip(parts, base)]).astype("u4"))


pages = {}
for c in world["chunks"]:
    pages.setdefault(c["lightmap"], []).append(chunks[c["id"]])
pages = {k: merged(v) for k, v in pages.items()}
objects = {k: build(k, g) for k, g in pages.items()}
props = {k: build(f"prop {k}", read_glb(WORLD / v["lods"][0]["file"])) for k, v in world.get("props", {}).items()}
for i in world.get("instances", []):
    o = bpy.data.objects.new(i["prop"], props[i["prop"]].data)
    o.matrix_world = prop_matrix(i)
    scene.collection.objects.link(o)
for o in props.values():
    bpy.data.objects.remove(o)
print(f"scene built in {time.time() - t0:.1f} s: {len(chunks)} chunks, {len(world.get('instances', []))} prop instances", flush=True)
TILT = np.radians(40)

if "lightmaps" in ONLY:
    for page, info in world["lightmaps"].items():
        if page not in pages or not pages[page]["uv1"].any() or (PAGES and page not in PAGES):
            continue
        near = any(c.get("kind") != "backdrop" for c in world["chunks"] if c["lightmap"] == page)
        ob, size, normal = objects[page], info["size"], pages[page]["normal"]
        obs, aim = [ob], lambda f: set_normals(ob, f(normal))
        spp = int(argv[argv.index("--spp") + 1]) if "--spp" in argv else (64 if DRAFT else 1024) if near else (32 if DRAFT else 128)
        res = {"irradiance": bake(obs, size, size, spp, f"{page} irradiance")}
        if near:
            for k in range(3):
                a = k * 2 * np.pi / 3

                def tilted(n):
                    T, B = (to_bl(v) for v in lightmap_frame(to_rt(n)))
                    return n * np.cos(TILT) + (T * np.cos(a) + B * np.sin(a)) * np.sin(TILT)
                aim(tilted)
                res[f"tilt{k}"] = bake(obs, size, size, spp // 4, f"{page} tilt {k}").mean(-1)
        # Visibility of the sun disc: the receiver's shading normal points at the sun, everything else is off.
        t = lamp.node_tree
        t.links.remove(next(l for l in t.links if l.to_socket == em.inputs["Strength"]))
        em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (1, 1, 1, 1), np.pi
        bg.inputs["Strength"].default_value, cy.max_bounces = 0, 0
        aim(lambda n: np.tile(SUN, (len(n), 1)))
        res["sun"] = bake(obs, size, size, 64, f"{page} sun visibility").mean(-1)
        lamp.energy, cy.max_bounces = 0, 1
        aim(lambda n: n)
        set_look(False)
        res["inside"] = bake(obs, size, size, 24, f"{page} leak test").mean(-1)
        set_look(True)
        cy.max_bounces, lamp.energy, bg.inputs["Strength"].default_value = 8, 1, 1
        em.inputs["Color"].default_value = (e[0] / max(e), e[1] / max(e), e[2] / max(e), 1)
        t.links.new(gain.outputs[0], em.inputs["Strength"])
        for k, v in res.items():
            np.save(OUT / f"{page}-{k}.npy", v.astype("f4"))

if "probes" in ONLY:
    # Each probe is six millimetre-sized quads, invisible to rays, whose texels receive light along the six axes.
    axes = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)  # runtime axes
    for v in world["probeVolumes"]:
        lo, hi, s = np.array(v["min"], float), np.array(v["max"], float), v["spacing"]
        dims = np.maximum(2, np.round((hi - lo) / s).astype(int) + 1)
        zz, yy, xx = np.meshgrid(*[np.linspace(lo[a], hi[a], dims[a]) for a in (2, 1, 0)], indexing="ij")
        pts = np.stack([xx, yy, zz], -1).reshape(-1, 3)
        k = len(pts)
        W_, H_ = 6 * dims[0], dims[1] * dims[2]
        P, N, UV = [], [], []
        ix, iy, iz = np.tile(np.arange(dims[0]), dims[1] * dims[2]), np.tile(np.repeat(np.arange(dims[1]), dims[0]), dims[2]), np.repeat(np.arange(dims[2]), dims[0] * dims[1])
        for a, n in enumerate(axes):
            u = np.roll(n, 1)
            b = np.cross(n, u)
            for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                P.append(pts + (u * x + b * y) * .0005)
                N.append(np.tile(n, (k, 1)))
                UV.append(np.stack([(ix + a * dims[0] + .5 + x * .5) / W_, (iz * dims[1] + iy + .5 + y * .5) / H_], 1))
        P, N, UV = np.stack(P, 1).reshape(-1, 3), np.stack(N, 1).reshape(-1, 3), np.stack(UV, 1).reshape(-1, 2)
        q = np.arange(k * 6)[:, None] * 4
        idx = np.concatenate([q + (0, 1, 2), q + (0, 2, 3)]).astype("u4")
        ob = build("probes", dict(position=to_bl(P).astype("f4"), normal=to_bl(N).astype("f4"), uv1=UV.astype("f4"), mat=np.zeros(len(P), "u1"), index=idx))
        for f in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
            setattr(ob, f"visible_{f}", False)
        out = {"irradiance": bake([ob], W_, H_, 128 if DRAFT else 1024, f"probe volume {v['id']} {dims.tolist()}")}
        t = lamp.node_tree
        t.links.remove(next(l for l in t.links if l.to_socket == em.inputs["Strength"]))
        em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (1, 1, 1, 1), np.pi
        bg.inputs["Strength"].default_value, cy.max_bounces = 0, 0
        set_normals(ob, np.tile(SUN, (len(P), 1)))
        out["sun"] = bake([ob], W_, H_, 64, "probe sun visibility").mean(-1)
        lamp.energy, cy.max_bounces = 0, 1
        set_normals(ob, to_bl(N))
        set_look(False)
        out["inside"] = bake([ob], W_, H_, 64, "probe leak test").mean(-1)
        set_look(True)
        cy.max_bounces, lamp.energy, bg.inputs["Strength"].default_value = 8, 1, 1
        em.inputs["Color"].default_value = (e[0] / max(e), e[1] / max(e), e[2] / max(e), 1)
        t.links.new(gain.outputs[0], em.inputs["Strength"])
        for key, a in out.items():
            np.save(OUT / f"probes-{v['id']}-{key}.npy", a.astype("f4"))
        bpy.data.objects.remove(ob)

if "reflections" in ONLY:
    cam = bpy.data.cameras.new("probe")
    cam.type = "PANO"
    cam.panorama_type = "EQUIRECTANGULAR" if hasattr(cam, "panorama_type") else None
    cam.clip_start, cam.clip_end = .01, 30000
    co = bpy.data.objects.new("probe", cam)
    scene.collection.objects.link(co)
    scene.camera = co
    co.rotation_euler = (np.pi / 2, 0, -np.pi / 2)  # centre of the image looks along +X, like the sky map
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1024, 512, 100
    r.image_settings.file_format, r.image_settings.color_depth, r.image_settings.color_mode = "OPEN_EXR", "32", "RGB"
    scene.view_settings.view_transform = "Raw"
    cy.samples, cy.use_denoising = 32 if DRAFT else 192, True
    # Camera rays have depth 0, so sunlit walls would lose the sun: open the gate while rendering.
    gate.inputs[1].default_value = -1
    for p in world["reflectionProbes"]:
        x, y, z = p["pos"]
        co.location = (x, -z, y)
        r.filepath = str(OUT / f"reflection-{p['id']}.exr")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(r.filepath)
        a = np.empty(1024 * 512 * 4, "f4")
        im.pixels.foreach_get(a)
        np.save(OUT / f"reflection-{p['id']}.npy", a.reshape(512, 1024, 4)[..., :3])
        print(f"  reflection {p['id']} in {time.time() - t0:.1f} s", flush=True)
print("bake finished", flush=True)
