"""Cut the MakeHuman base mesh (CC0) down to its skin, whole and head only, textured so landmark detectors can read it.

python pipeline/characters/mh_base.py      writes vendor-eval/makehuman/body.obj, head.obj, body.mtl
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gltf_in import read_obj  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "vendor-eval/makehuman"
SKIN = "makehuman_system_assets/skins/young_caucasian_male2/young_lightskinned_male_diffuse2.png"


def main():
    v, vt, f, ft = read_obj(ROOT / "base.obj", "body")
    (ROOT / "body.mtl").write_text(f"newmtl skin\nmap_Kd {SKIN}\n")
    head = (v[f][:, :, 1] > 6.2).all(1)
    for name, keep in (("body", slice(None)), ("head", head)):
        out = ["mtllib body.mtl"]
        out += ["v %f %f %f" % tuple(p) for p in v]
        out += ["vt %f %f" % tuple(p) for p in vt]
        out += ["usemtl skin", "s 1"]
        out += ["f " + " ".join(f"{i}/{j}" for i, j in zip(a, b)) for a, b in zip(f[keep] + 1, ft[keep] + 1)]
        (ROOT / f"{name}.obj").write_text("\n".join(out) + "\n")
    used = v[f].reshape(-1, 3)
    print("body spans", used.min(0), used.max(0), "decimetres,", len(f), "triangles,", int(head.sum()), "in the head")


if __name__ == "__main__":
    main()
