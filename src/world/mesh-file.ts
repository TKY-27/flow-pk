/**
 * How a release stores one detail level of the city: whole numbers on a grid, each predicted from the triangles before it, one byte
 * plane after another, for gzip to finish. A third smaller than the GLB of the export, which stays the source and what development loads.
 * tools/release/assets.mjs encodes, pack.worker.ts decodes. Both follow `walk`, so change them together.
 */
export interface Level {
  /** Per vertex: x y z, u v, lightmap u v, octahedral normal, colour r g b a, material. */
  values: Int32Array;
  index: Uint32Array;
  /** Metres per whole number for positions and texture coordinates. */
  step: number;
  uvStep: number;
  /** Full scale of normals and colours. */
  normal: number;
  colour: number;
}

export const WIDTH = 14;
const MAGIC = 0x314d5046; // FPM1
const HEAD = 7;
/** Triangles looked back at for a shared edge. */
const BACK = 4;

/**
 * Calls `visit` for every vertex in the order of its first use, which has to be the order of its number, with the vertices it is
 * predicted from: a + b − c across a shared edge, or only `a`, or nothing for the very first.
 */
function walk(index: Uint32Array, visit: (vertex: number, a: number, b: number, c: number) => void): void {
  let next = 0;
  for (let t = 0; t < index.length; t += 3) {
    for (let k = 0; k < 3; k++) {
      if (index[t + k] !== next) continue;
      let a = -1;
      let b = -1;
      for (let j = 0; j < 3; j++) {
        const x = index[t + j]!;
        if (x < next) [a, b] = a < 0 ? [x, -1] : [a, x];
      }
      let c = -1;
      if (b >= 0) {
        for (let h = t - 3; h >= 0 && h >= t - 3 * BACK && c < 0; h -= 3) {
          const [x, y, z] = [index[h]!, index[h + 1]!, index[h + 2]!];
          if ((x === a || y === a || z === a) && (x === b || y === b || z === b)) c = x !== a && x !== b ? x : y !== a && y !== b ? y : z;
        }
        if (c === a || c === b) c = -1;
        if (c < 0) [a, b] = [b, -1];
      }
      visit(next, a >= 0 ? a : next - 1, b, c);
      next++;
    }
  }
}

/** Numbers of vertices in the order of their first use, and the triangles that go with it. Vertices nobody uses are dropped. */
function byUse({ values, index }: Level): { values: Int32Array; index: Uint32Array } {
  const to = new Int32Array(values.length / WIDTH).fill(-1);
  const out = new Int32Array(values.length);
  let next = 0;
  const renamed = index.map((v) => {
    if (to[v]! < 0) {
      out.set(values.subarray(v * WIDTH, (v + 1) * WIDTH), next * WIDTH);
      to[v] = next++;
    }
    return to[v]!;
  });
  return { values: out.subarray(0, next * WIDTH), index: renamed };
}

export function encodeLevel(level: Level): Uint8Array {
  const { values, index } = byUse(level);
  const count = values.length / WIDTH;
  const parts: Uint8Array[] = [];
  /** Numbers without a sign, lowest bytes first, and only as many planes as are needed. */
  const planes = (of: Uint32Array): void => {
    const most = of.reduce((m, v) => Math.max(m, v), 0);
    const n = most < 1 << 8 ? 1 : most < 1 << 16 ? 2 : most < 1 << 24 ? 3 : 4;
    parts.push(Uint8Array.of(n));
    for (let k = 0; k < n; k++) parts.push(Uint8Array.from(of, (v) => (v >>> (8 * k)) & 255));
  };
  let next = 0;
  planes(index.map((v) => {
    const code = next - v;
    if (code === 0) next++;
    return code;
  }));
  const rest = new Int32Array(values.length);
  walk(index, (v, a, b, c) => {
    for (let k = 0; k < WIDTH; k++) {
      const at = (x: number): number => (x < 0 ? 0 : values[x * WIDTH + k]!);
      // Lengths and places continue across an edge; what belongs to a face stays as it is.
      const guess = c >= 0 && k < 7 ? at(a) + at(b) - at(c) : at(a);
      rest[v * WIDTH + k] = values[v * WIDTH + k]! - guess;
    }
  });
  for (let k = 0; k < WIDTH; k++) planes(Uint32Array.from({ length: count }, (_, v) => (rest[v * WIDTH + k]! << 1) ^ (rest[v * WIDTH + k]! >> 31)));
  const head = new DataView(new ArrayBuffer(HEAD * 4));
  [MAGIC, count, index.length].forEach((v, i) => head.setUint32(i * 4, v, true));
  [level.step, level.uvStep, level.normal, level.colour].forEach((v, i) => head.setFloat32(12 + i * 4, v, true));
  const all = [new Uint8Array(head.buffer), ...parts];
  const out = new Uint8Array(all.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of all) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}

export const isLevel = (bytes: ArrayBuffer): boolean => bytes.byteLength > HEAD * 4 && new DataView(bytes).getUint32(0, true) === MAGIC;

export function decodeLevel(bytes: ArrayBuffer): Level {
  if (!isLevel(bytes)) throw new Error('Not a level of the city');
  const head = new DataView(bytes);
  const [count, corners] = [head.getUint32(4, true), head.getUint32(8, true)];
  const [step, uvStep, normal, colour] = [12, 16, 20, 24].map((o) => head.getFloat32(o, true)) as [number, number, number, number];
  const data = new Uint8Array(bytes);
  let at = HEAD * 4;
  const planes = (n: number, put: (i: number, v: number) => void): void => {
    const many = data[at++]!;
    if (at + many * n > data.length) throw new Error('A level of the city is cut short');
    for (let i = 0; i < n; i++) {
      let v = 0;
      for (let k = 0; k < many; k++) v |= data[at + k * n + i]! << (8 * k);
      put(i, v >>> 0);
    }
    at += many * n;
  };
  const index = new Uint32Array(corners);
  let next = 0;
  planes(corners, (i, code) => {
    index[i] = next - code;
    if (code === 0) next++;
  });
  const values = new Int32Array(count * WIDTH);
  for (let k = 0; k < WIDTH; k++) planes(count, (v, z) => (values[v * WIDTH + k] = (z >>> 1) ^ -(z & 1)));
  walk(index, (v, a, b, c) => {
    const [o, oa, ob, oc] = [v * WIDTH, a * WIDTH, b * WIDTH, c * WIDTH];
    if (a < 0) return;
    for (let k = 0; k < WIDTH; k++) values[o + k]! += c >= 0 && k < 7 ? values[oa + k]! + values[ob + k]! - values[oc + k]! : values[oa + k]!;
  });
  return { values, index, step, uvStep, normal, colour };
}
