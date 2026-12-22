"""Render a scan from a ring of calibrated cameras so 2D landmark detectors can be triangulated into 3D.

blender -b --factory-startup -P pipeline/characters/scan_views.py -- OUTDIR MESH.obj [MESH.obj ...]
Writes OUTDIR/<pose>/v##.jpg and cams.json (3x4 projection per view, pixels, scan space: metres, Z up).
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
RING = [(a, e) for e in (0.0, 0.45) for a in range(0, 360, 30)]


def projection(cam, scene):
    """Pixel projection matrix, y down."""
    w2c = cam.matrix_world.inverted()
    f = 0.5 * RES / math.tan(cam.data.angle / 2)
    k = Matrix(((f, 0, -RES / 2), (0, -f, -RES / 2), (0, 0, -1)))
    return [list(r) for r in k @ Matrix([w2c[i][:] for i in range(3)])]


def shadeless(mats):
    """Scan textures already carry their capture light, so detectors see them unlit."""
    for m in mats:
        t = m.node_tree
        tex = next(n for n in t.nodes if n.type == "TEX_IMAGE")
        out = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
        e = t.nodes.new("ShaderNodeEmission")
        t.links.new(tex.outputs["Color"], e.inputs["Color"])
        t.links.new(e.outputs["Emission"], out.inputs["Surface"])


def main():
    out, *meshes = sys.argv[sys.argv.index("--") + 1:]
    for mesh in meshes:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        objs = er.load(mesh)
        shadeless({s.material for o in objs for s in o.material_slots})
        lo, hi = er.bounds(objs)
        mid = (lo + hi) / 2
        w = bpy.data.worlds.new("w")
        w.use_nodes = True
        next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.4, 0.4, 0.4, 1)
        scene = bpy.context.scene
        scene.world = w
        er.setup(RES, RES)
        scene.eevee.taa_render_samples = 4
        scene.eevee.use_raytracing = False
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.file_format = "JPEG"
        d = Path(out) / Path(mesh).stem.split("_LOD")[0]
        d.mkdir(parents=True, exist_ok=True)
        span = max(hi - lo)
        cams = []
        for i, (a, e) in enumerate(RING):
            r = math.radians(a)
            eye = mid + Vector((math.sin(r) * math.cos(e), -math.cos(r) * math.cos(e), math.sin(e))) * span * 2.0
            er.camera(eye, mid, 2 * math.degrees(math.atan(0.58 / 2.0)))
            bpy.context.view_layer.update()
            cams.append(projection(scene.camera, scene))
            scene.render.filepath = str(d.resolve() / f"v{i:02d}.jpg")
            bpy.ops.render.render(write_still=True)
        (d / "cams.json").write_text(json.dumps({"mesh": str(Path(mesh).resolve()), "P": cams, "res": RES}))
        print("VIEWS", d, flush=True)


if __name__ == "__main__":
    main()
