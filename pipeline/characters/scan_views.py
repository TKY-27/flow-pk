"""Render a mesh from calibrated cameras so 2D landmark detectors can be triangulated into 3D.

blender -b --factory-startup -P pipeline/characters/scan_views.py -- OUTDIR body|hand|face NAME=MESH [NAME=MESH ...]
Writes OUTDIR/<NAME>/v##.jpg and cams.json (3x4 pixel projections in Blender world space: Z up, file units).
`face` expects a head looking along -Y and uses a frontal arc. `body` and `hand` use rings.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_render as er  # noqa: E402

RES = 1024
VIEWS = {
    "body": [(a, e) for e in (0.0, 0.45) for a in range(0, 360, 30)],
    "hand": [(a, e) for e in (-0.9, -0.3, 0.3, 0.9) for a in range(0, 360, 30)],
    "face": [(a, e) for e in (-0.25, 0.0, 0.3) for a in (-40, -20, 0, 20, 40)],
}


def projection(cam):
    """Pixel projection matrix, y down."""
    w2c = cam.matrix_world.inverted()
    f = 0.5 * RES / math.tan(cam.data.angle / 2)
    k = Matrix(((f, 0, -RES / 2), (0, -f, -RES / 2), (0, 0, -1)))
    return [list(r) for r in k @ Matrix([w2c[i][:] for i in range(3)])]


def simplify_materials(objs):
    """Skin tone where a mesh has no picture, so detectors trained on photographs recognise it."""
    skin = bpy.data.materials.new("skin")
    skin.use_nodes = True
    b = next(n for n in skin.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.55, 0.33, 0.24, 1)
    b.inputs["Roughness"].default_value = 0.6
    for o in objs:
        if o.type != "MESH":
            continue
        textured = any(s.material and s.material.use_nodes and any(n.type == "TEX_IMAGE" for n in s.material.node_tree.nodes)
                       for s in o.material_slots)
        if not textured:
            o.data.materials.clear()
            o.data.materials.append(skin)


def main():
    out, kind, *meshes = sys.argv[sys.argv.index("--") + 1:]
    for item in meshes:
        name, mesh = item.split("=", 1)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        objs = er.load(mesh)
        simplify_materials(objs)
        lo, hi = er.bounds(objs)
        mid, span = (lo + hi) / 2, max(hi - lo)
        scene = bpy.context.scene
        w = bpy.data.worlds.new("w")
        w.use_nodes = True
        next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.55, 0.55, 0.58, 1)
        scene.world = w
        er.setup(RES, RES)
        scene.eevee.taa_render_samples = 4
        scene.eevee.use_raytracing = False
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.file_format = "JPEG"
        light = bpy.data.lights.new("key", "SUN")
        light.energy = 2.2
        key = bpy.data.objects.new("key", light)
        scene.collection.objects.link(key)
        d = Path(out) / name
        d.mkdir(parents=True, exist_ok=True)
        cams = []
        for i, (a, e) in enumerate(VIEWS[kind]):
            r = math.radians(a)
            to = Vector((math.sin(r) * math.cos(e), -math.cos(r) * math.cos(e), math.sin(e)))
            er.camera(mid + to * span * 2.0, mid, 2 * math.degrees(math.atan(0.58 / 2.0)))
            scene.camera.data.clip_start, scene.camera.data.clip_end = span * 0.05, span * 10
            key.rotation_euler = (to + Vector((0, 0, 0.8)) + to.cross(Vector((0, 0, 1))) * 0.7).to_track_quat("Z", "Y").to_euler()
            bpy.context.view_layer.update()
            cams.append(projection(scene.camera))
            scene.render.filepath = str(d.resolve() / f"v{i:02d}.jpg")
            bpy.ops.render.render(write_still=True)
        (d / "cams.json").write_text(json.dumps({"mesh": str(Path(mesh).resolve()), "kind": kind, "P": cams, "res": RES}))
        print("VIEWS", d, flush=True)


if __name__ == "__main__":
    main()
