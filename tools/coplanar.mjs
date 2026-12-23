#!/usr/bin/env node
// Finds surfaces that fight for one place: triangles of a chunk that lie in one plane (closer than --gap), face the same way, cover the same
// ground and do not look the same. Reports square metres per level, and where.
//   node tools/coplanar.mjs [--only q14_1,bd_] [--gap 0.003] [--top 25] [--part 0/3]
import { readFileSync } from 'node:fs';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
const gap = Number(args.gap ?? 0.003);
const [part, parts] = (args.part ?? '0/1').split('/').map(Number);
const only = args.only?.split(',');
const base = new URL('../public/assets/world/', import.meta.url).pathname;
const ARRAY = { 5126: Float32Array, 5122: Int16Array, 5123: Uint16Array, 5121: Uint8Array, 5125: Uint32Array };
await MeshoptDecoder.ready;
export function readLevel(path) {
  const file = readFileSync(path);
  const size = file.readUInt32LE(12);
  const doc = JSON.parse(file.subarray(20, 20 + size).toString());
  const data = file.subarray(28 + size);
  const read = (n) => {
    const { bufferView, componentType } = doc.accessors[n];
    const { count, byteStride, byteOffset, byteLength, mode } = doc.bufferViews[bufferView].extensions.EXT_meshopt_compression;
    const raw = new Uint8Array(count * byteStride);
    MeshoptDecoder.decodeGltfBuffer(raw, count, byteStride, data.subarray(byteOffset, byteOffset + byteLength), mode, 'NONE');
    const values = new ARRAY[componentType](raw.buffer);
    return { values, stride: values.length / count, count };
  };
  const { attributes, indices } = doc.meshes[0].primitives[0];
  return { p: read(attributes.POSITION), mat: read(attributes._MAT), index: read(indices).values };
}
const CELL = 0.12;
const { chunks } = JSON.parse(readFileSync(`${base}world.json`));
const rows = [];
let i = 0;
for (const c of chunks) {
  if (only && !only.some((o) => c.id.startsWith(o))) continue;
  if (i++ % parts !== part) continue;
  for (const [level, l] of c.lods.entries()) {
    const { p, mat, index } = readLevel(base + l.file);
    const at = (v, k) => p.values[v * p.stride + k];
    const planes = new Map();
    for (let t = 0; t < index.length; t += 3) {
      const [a, b, d] = [index[t], index[t + 1], index[t + 2]];
      const e = [0, 1, 2].map((k) => at(b, k) - at(a, k));
      const f = [0, 1, 2].map((k) => at(d, k) - at(a, k));
      const n = [e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]];
      const area = Math.hypot(...n) / 2;
      if (area < 0.004) continue;
      const u = n.map((x) => x / (2 * area));
      const w = u[0] * at(a, 0) + u[1] * at(a, 1) + u[2] * at(a, 2);
      const key = `${u.map((x) => Math.round(x * 60)).join()},${Math.round(w / 0.02)}`;
      (planes.get(key) ?? planes.set(key, []).get(key)).push({ t, u, w, mat: mat.values[a * mat.stride] });
    }
    let bad = 0;
    const spots = new Map();
    for (const list of planes.values()) {
      if (list.length < 2) continue;
      const axis = list[0].u.map(Math.abs).reduce((m, x, k, all) => (x > all[m] ? k : m), 0);
      const [ku, kv] = [0, 1, 2].filter((k) => k !== axis);
      const tilt = 1 / Math.abs(list[0].u[axis]);
      const seen = new Map();
      for (const { t, w, mat: m, u } of list) {
        const q = [0, 1, 2].map((k) => [at(index[t + k], ku), at(index[t + k], kv)]);
        const [x0, x1, y0, y1] = [Math.min(...q.map((v) => v[0])), Math.max(...q.map((v) => v[0])), Math.min(...q.map((v) => v[1])), Math.max(...q.map((v) => v[1]))];
        if ((x1 - x0) * (y1 - y0) > 60000) continue;
        const side = (r, s, x, y) => (s[0] - r[0]) * (y - r[1]) - (s[1] - r[1]) * (x - r[0]);
        const turn = Math.sign(side(q[0], q[1], ...q[2]));
        for (let i = Math.ceil(x0 / CELL - 0.5); (i + 0.5) * CELL < x1; i++) for (let j = Math.ceil(y0 / CELL - 0.5); (j + 0.5) * CELL < y1; j++) {
          const [x, y] = [(i + 0.5) * CELL + 0.0137, (j + 0.5) * CELL + 0.0071];
          if (side(q[0], q[1], x, y) * turn <= 1e-4 || side(q[1], q[2], x, y) * turn <= 1e-4 || side(q[2], q[0], x, y) * turn <= 1e-4) continue;
          const key = i * 1e6 + j;
          const was = seen.get(key);
          if (was === undefined) seen.set(key, { w, m });
          else if (Math.abs(was.w - w) < gap && was.m !== m) {
            bad += CELL * CELL * tilt;
            const third = (w - u[ku] * x - u[kv] * y) / u[axis];
            const place = [0, 0, 0];
            [place[ku], place[kv], place[axis]] = [x, y, third];
            const name = `${Math.min(m, was.m)}/${Math.max(m, was.m)}`;
            const s = spots.get(name) ?? { area: 0, place, u };
            s.area += CELL * CELL * tilt;
            spots.set(name, s);
          }
        }
      }
    }
    if (bad > 0.3) for (const [name, s] of spots) rows.push({ chunk: c.id, level, from: Math.round(l.distance), materials: name, area: Math.round(s.area * 10) / 10, at: s.place.map((v) => v.toFixed(2)).join(','), facing: s.u.map((v) => v.toFixed(1)).join(',') });
  }
}
rows.sort((a, b) => b.area - a.area);
console.log(`part ${part}: ${i} chunks looked at, ${rows.length} pairs, ${rows.reduce((n, r) => n + r.area, 0).toFixed(0)} m² in all`);
for (const r of rows.slice(0, Number(args.top ?? 25))) console.log(JSON.stringify(r));
