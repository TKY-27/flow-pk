"""Render candidate models under the world sun, for judging before conversion.

blender -b --factory-startup -P pipeline/characters/eval_render.py -- OUT.png MODEL [MODEL...] [--view front,back,hand,face,feet] [--res 900]
Models are normalised to stand on the ground; one tile per model, laid side by side.
"""
import math
import sys
import tomllib
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
WORLD = tomllib.loads((ROOT / "pipeline/world.toml").read_text())


def load(path: str):
    before = set(bpy.data.objects)
    p = path.lower()
    if p.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    elif p.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    elif p.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path, forward_axis="Y", up_axis="Z")
        wire_scan_texture(path, [o for o in bpy.data.objects if o not in before])
    elif p.endswith(".blend"):
        with bpy.data.libraries.load(path) as (src, dst):
            dst.objects = src.objects
        for o in dst.objects:
            if o:
                bpy.context.scene.collection.objects.link(o)
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    return new


def wire_scan_texture(path, objs):
    """HSRD scans ship an OBJ without an MTL next to `*diffuse.png`."""
    tex = next(iter(sorted(Path(path).parent.glob("*diffuse.*"))), None)
    if not tex:
        return
    m = bpy.data.materials.new(tex.stem)
    m.use_nodes = True
    t = m.node_tree
    b = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Roughness"].default_value = 0.7
    i = t.nodes.new("ShaderNodeTexImage")
    i.image = bpy.data.images.load(str(tex.resolve()))
    t.links.new(i.outputs["Color"], b.inputs["Base Color"])
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(m)


def bounds(objs):
    pts = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type == "MESH" and not o.hide_render:
            e = o.evaluated_get(dg)
            pts += [e.matrix_world @ Vector(c) for c in e.bound_box]
    lo = Vector(min(p[i] for p in pts) for i in range(3))
    hi = Vector(max(p[i] for p in pts) for i in range(3))
    return lo, hi


def sun_and_sky():
    az, el = (math.radians(WORLD["sun"][k]) for k in ("azimuth_deg", "elevation_deg"))
    to_sun = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    light = bpy.data.lights.new("sun", "SUN")
    light.energy, light.color = 4.2, (1.0, 0.95, 0.88)
    light.angle = math.radians(WORLD["sun"]["angular_diameter_deg"])
    o = bpy.data.objects.new("sun", light)
    o.rotation_euler = to_sun.to_track_quat("Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(o)
    w = bpy.data.worlds.new("sky")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value, bg.inputs[1].default_value = (0.32, 0.5, 0.85, 1), 0.75
    bpy.context.scene.world = w
    return to_sun


def ground(size=60):
    bpy.ops.mesh.primitive_plane_add(size=size)
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (0.5, 0.49, 0.46, 1), 0.9
    bpy.context.object.data.materials.append(m)


def setup(res_x, res_y, engine="eevee", samples=48):
    """EEVEE for quick looks. Cycles must run under tools/gpu-lock.sh."""
    s = bpy.context.scene
    if engine == "cycles":
        s.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == "METAL"
        s.cycles.device, s.cycles.samples, s.cycles.use_denoising = "GPU", samples, True
    else:
        s.render.engine = "BLENDER_EEVEE"
        s.eevee.taa_render_samples = 16
        s.eevee.use_raytracing = True
    s.render.resolution_x, s.render.resolution_y = res_x, res_y
    s.view_settings.view_transform = "AgX"
    s.render.image_settings.file_format = "PNG"


def camera(eye, target, fov_deg):
    c = bpy.data.cameras.new("cam")
    c.angle, c.clip_start = math.radians(fov_deg), 0.01
    o = bpy.data.objects.new("cam", c)
    o.location = eye
    o.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(o)
    bpy.context.scene.camera = o


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    opt = {"view": "front", "res": "900", "yaw": "0"}
    while "--" in " ".join(args):
        i = next(i for i, a in enumerate(args) if a.startswith("--"))
        opt[args[i][2:]] = args[i + 1]
        del args[i:i + 2]
    out, models = args[0], args[1:]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    step = 1.7
    for k, m in enumerate(models):
        objs = load(m)
        lo, hi = bounds(objs)
        size = hi - lo
        root = bpy.data.objects.new(f"root{k}", None)
        bpy.context.scene.collection.objects.link(root)
        for o in objs:
            if o.parent is None:
                mw = o.matrix_world.copy()
                o.parent = root
                o.matrix_world = mw
        up = 1.75 / size.z
        c = (lo + hi) / 2
        root.scale = (up,) * 3
        root.rotation_euler.z = math.radians(float(opt["yaw"]))
        root.location = Vector((k * step, 0, 0)) - root.rotation_euler.to_matrix() @ (Vector((c.x, c.y, lo.z)) * up)
        tris = sum(len(o.data.loop_triangles) or len(o.data.polygons) for o in objs if o.type == "MESH")
        print("MODEL", m, "size", tuple(round(v, 2) for v in size), "polys", tris, "objs", len(objs),
              "bones", [len(o.data.bones) for o in objs if o.type == "ARMATURE"],
              flush=True)
    bpy.context.view_layer.update()
    ground()
    sun_and_sky()
    n, res = len(models), int(opt["res"])
    mid = (n - 1) * step / 2
    wide = n * step
    for v in opt["view"].split(","):
        z, h = {"front": (0.92, 2.0), "back": (0.92, 2.0), "face": (1.58, 0.45), "hand": (0.85, 0.45), "feet": (0.12, 0.5)}[v]
        setup(int(res * min(max(1.0, wide / h), 4)), res, opt.get("engine", "eevee"))
        dist = 6.0
        eye = (mid - 1.2, dist if v == "back" else -dist, z + 0.6)
        camera(eye, (mid, 0, z), 2 * math.degrees(math.atan(max(wide, h) / 2 / dist)))
        bpy.context.scene.render.filepath = str(Path(out.replace(".png", f"_{v}.png")).resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
