"""Triangles, charts and build errors per chunk. From pipeline/: uv run python -m city.count [chunk ...]"""
import sys
import time
import traceback

from . import build, plan

everyone = {b.id: b for b in plan.load()}
total = [0, 0, 0]
bad = 0
for name, (_, f) in build.recipes(everyone).items():
    if len(sys.argv) > 1 and name not in sys.argv[1:]:
        continue
    t = time.time()
    try:
        b = f()
    except Exception as e:  # a list of all broken chunks is more useful here than the first one
        where = [(x.filename.split("/")[-1], x.lineno) for x in traceback.extract_tb(e.__traceback__)[-4:]]
        print(f"{name}: {type(e).__name__}: {str(e)[:200]} {where}")
        bad += 1
        continue
    n = [b.tris(k) for k in range(3)]
    total = [a + c for a, c in zip(total, n)]
    print(f"{name:14}{n[0]:8}{n[1]:8}{n[2]:7}  collision {sum(len(p[0]) for p in b.col.parts):6}  props {len(b.instances):4}  charts {len(b.charts):5}  {time.time() - t:.2f} s")
print("total", total)
sys.exit(bad > 0)
