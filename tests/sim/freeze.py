"""Copies one part of the exported city to build/slice, so that measurements stay comparable while the city changes.

python3 -I tests/sim/freeze.py            the block of the vertical slice, runtime x 380..550, z -345..-190
"""
import json, math, os, shutil, struct

SRC, OUT = 'public/assets/world', 'build/slice'
X, Z = (380, 550), (-345, -190)


def clean(path: str, out: str) -> tuple[list[float], list[float]]:
    """Copies a collision file without triangles that have broken vertices. Returns its extents."""
    data = bytearray(open(path, 'rb').read())
    _, _, v, t = struct.unpack('<4sIII', data[:16])
    pos = list(struct.unpack(f'<{v * 3}f', data[16:16 + v * 12]))
    bad = {i // 3 for i, p in enumerate(pos) if not math.isfinite(p)}
    if bad:
        print(f'{path}: {len(bad)} broken vertices')
        start = 16 + v * 12
        tris = struct.unpack(f'<{t * 3}I', data[start:start + t * 12])
        ids = data[start + t * 12:start + t * 13]
        keep = [i for i in range(t) if not bad & set(tris[i * 3:i * 3 + 3])]
        whole = next(i for i in range(v) if i not in bad)
        for i in bad:
            pos[i * 3:i * 3 + 3] = pos[whole * 3:whole * 3 + 3]
        data = struct.pack('<4sIII', b'FCOL', 1, v, len(keep)) + struct.pack(f'<{v * 3}f', *pos)
        data += b''.join(struct.pack('<3I', *tris[i * 3:i * 3 + 3]) for i in keep) + bytes(ids[i] for i in keep)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'wb').write(data)
    return [min(pos[k::3]) for k in range(3)], [max(pos[k::3]) for k in range(3)]


def inside(lo, hi) -> bool:
    return hi[0] > X[0] and lo[0] < X[1] and hi[2] > Z[0] and lo[2] < Z[1]


w = json.load(open(f'{SRC}/world.json'))
shutil.rmtree(OUT, ignore_errors=True)
chunks = []
for c in w['chunks']:
    if not c.get('collision') or c['kind'] == 'backdrop' or not (any(map(math.isnan, c['min'])) or inside(c['min'], c['max'])):
        continue
    lo, hi = clean(f"{SRC}/{c['collision']}", f"{OUT}/{c['collision']}")
    chunks.append({'id': c['id'], 'kind': c['kind'], 'min': lo, 'max': hi, 'collision': c['collision']})
instances = [i for i in w['instances'] if inside(i['pos'], i['pos']) and w['props'][i['prop']].get('collision')]
props = {n: {'collision': w['props'][n]['collision']} for n in {i['prop'] for i in instances}}
for p in props.values():
    clean(f"{SRC}/{p['collision']}", f"{OUT}/{p['collision']}")
rods = [r for r in json.load(open(f'{SRC}/rods.json')) if inside(r['a'], r['a']) or inside(r['b'], r['b'])]
json.dump({k: w[k] for k in ('version', 'spawn', 'sliceSpawn')} | {'chunks': chunks, 'props': props, 'instances': instances}, open(f'{OUT}/world.json', 'w'), allow_nan=False)
json.dump(rods, open(f'{OUT}/rods.json', 'w'))
print(len(chunks), 'chunks', len(instances), 'props', len(rods), 'rods')
