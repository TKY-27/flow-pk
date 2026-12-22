"""Picture of a fit: the scan, the fitted MHR body, and both overlaid.

blender -b --factory-startup -P pipeline/characters/fit_look.py -- VIEWDIR [VIEWDIR ...]
Writes VIEWDIR/fit.png.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_render as er  # noqa: E402


def flat(name, rgb, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.6
    b.inputs["Alpha"].default_value = alpha
    return m


def main():
    for d in map(Path, sys.argv[sys.argv.index("--") + 1:]):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scan = er.load(json.loads((d / "cams.json").read_text())["mesh"])[0]
        z = np.load(d / "fit.npz")
        v = z["verts"] / 100
        me = bpy.data.meshes.new("mhr")
        me.from_pydata(np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).tolist(), [], z["faces"].tolist())
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        body = bpy.data.objects.new("mhr", me)
        bpy.context.scene.collection.objects.link(body)
        me.materials.append(flat("mhr", (0.9, 0.35, 0.1)))
        ghost = scan.copy()
        ghost.data = scan.data.copy()
        ghost.data.materials.clear()
        ghost.data.materials.append(flat("ghost", (0.6, 0.65, 0.7), 0.35))
        bpy.context.scene.collection.objects.link(ghost)
        both = body.copy()
        bpy.context.scene.collection.objects.link(both)
        lo, hi = er.bounds([scan])
        mid = (lo + hi) / 2
        for o, x in ((scan, -1.25), (body, 0.0), (ghost, 1.25), (both, 1.25)):
            o.location.x += x
        er.sun_and_sky()
        er.setup(1500, 800)
        shots = []
        for name, side in (("a", -1), ("b", 1)):
            er.camera(mid + Vector((0, side * 6, 0.3)), mid, 34)
            shots.append(str((d / f"fit_{name}.png").resolve()))
            bpy.context.scene.render.filepath = shots[-1]
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
