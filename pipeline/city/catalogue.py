"""Every prop on a grid, for a look. From pipeline/: uv run python -m city.catalogue"""
import json
import subprocess
from pathlib import Path

from geo import shapes as g
from geo.mesh import MAT, Builder

from . import preview, props, views


def main():
    lib = props.build_props()
    b = Builder("catalogue")
    order = sorted((n for n in lib if not n.startswith("tree")), key=lambda n: max(p[1][:, 2].max() for p in lib[n].lods[0].parts))
    cols = 13
    for i, n in enumerate(order):
        x, y = (i % cols) * 1.75, (i // cols) * 2.6
        z = 1.3 if n.startswith(("cloth", "vine")) else 0
        b.prop(n, x, y, z, yaw=-20 if n not in ("ahu", "chiller", "rebar_bundle") else 80)
    g.box(b, -3, -3, -0.1, 26, 16, 0, MAT["concrete_screed"], 0.01)
    out = preview.ROOT / "build/catalogue"
    out.mkdir(parents=True, exist_ok=True)
    preview.dump([b], lib, {}, out / "c.npz", False)
    todo = [views.look("front", (5, -3.4, 3.1), (5, 5, 0.2), 78), views.look("back", (16.5, -3.4, 3.1), (16.5, 5, 0.2), 78)]
    (out / "views.json").write_text(json.dumps(todo))
    subprocess.run([str(preview.ROOT / "tools/gpu-lock.sh"), preview.BLENDER, "-b", "--factory-startup", "-P", str(Path(__file__).with_name("preview_blender.py")), "--",
                    str(out / "c.npz"), str(out / "views.json"), str(out), "1400x800", "32"], check=True, stdout=open(out / "log", "w"))
    print(order)


if __name__ == "__main__":
    main()
