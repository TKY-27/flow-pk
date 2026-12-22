/** Cuts loose clothes out of a mesh and prepares what cloth.wgsl reads. No three.js here: cloth.worker.ts runs it. */
import skeleton from './skeleton.json';

/** Neighbours along edges, further away, and triangles around a vertex, as laid out in cloth.wgsl. */
const NEAR = 8;
const FAR = 8;
const FAN = 8;
export const STRIDE = NEAR + FAR + FAN;
const NONE = 0xffff;
const LENGTH = 0.00002;
/** Fewer rigid triangles than this ride along with the loose ones. */
const SMALL = 1500;
/** Joints that carry most of a thigh. */
export const THIGHS = [skeleton.joints.indexOf('leftThigh'), skeleton.joints.indexOf('rightThigh')];
/** Position quantisation box, as in pipeline/characters/glb.py. */
export const SPAN = 1.15;
export const CENTRE_Y = 0.95;
/** Room between cloth and body that a full byte stands for, metres, as in `play` of pipeline/characters/build.py. */
const ROOM = 0.08;

export interface ClothData {
  /** Vertices of the loose part, as indices into the mesh it was cut from. */
  from: Uint32Array;
  index: Uint32Array;
  /** Triangles that stay skinned. */
  rigid: Uint32Array;
  /** 32 bytes per vertex, `Still` in cloth.wgsl. */
  still: ArrayBuffer;
  links: Uint32Array;
  /** Trousers around each thigh at rest: upper and lower middle with radius, left then right. Radius 0 without trousers. */
  thighs: Float32Array;
}

export interface ClothSource {
  position: ArrayLike<number>;
  normal: ArrayLike<number>;
  /** Normalised as three.js reads them: 0..1. */
  uv: ArrayLike<number>;
  joints: ArrayLike<number>;
  weights: ArrayLike<number>;
  /** Second channel: number of the garment, over 15. The first garment is the trousers. */
  color: ArrayLike<number>;
  index: ArrayLike<number>;
}

const snorm = (x: number): number => Math.round(Math.min(1, Math.max(-1, x)) * 127) & 255;

/**
 * Splits a mesh into loose cloth and the rest, and prepares what the solver reads. Attributes have stride 3, 3, 2, 4, 4, 4.
 * `ease`: spare fabric per garment, 1.05 for 5 %. It is what folds are made of.
 */
export function prepareCloth(source: ClothSource, ease: readonly number[] = []): ClothData | null {
  const { index, uv } = source;
  const total = uv.length / 2;
  const packed = (i: number, k: number): number => Math.round(uv[i * 2 + k]! * 65535);
  const free = new Float32Array(total);
  for (let i = 0; i < total; i++) free[i] = (packed(i, 1) & 255) / 255;

  const loose: number[] = [];
  const rigid: number[] = [];
  for (let t = 0; t < index.length; t += 3) {
    const [a, b, c] = [index[t]!, index[t + 1]!, index[t + 2]!];
    (free[a]! + free[b]! + free[c]! > 0 ? loose : rigid).push(a, b, c);
  }
  // A pair of socks is not worth a draw of its own.
  if (loose.length > 0 && rigid.length < 3 * SMALL) loose.push(...rigid.splice(0));
  if (loose.length === 0) return null;
  const to = new Int32Array(total).fill(-1);
  const from: number[] = [];
  const mine = Uint32Array.from(loose, (v) => (to[v]! < 0 && (to[v] = from.push(v) - 1), to[v]!));
  const count = from.length;
  if (count >= NONE) throw new Error(`${count} loose vertices do not fit 16-bit links`);

  const p = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) for (let k = 0; k < 3; k++) p[i * 3 + k] = source.position[from[i]! * 3 + k]! * SPAN + (k === 1 ? CENTRE_Y : 0);
  const distance = (a: number, b: number): number => Math.hypot(p[a * 3]! - p[b * 3]!, p[a * 3 + 1]! - p[b * 3 + 1]!, p[a * 3 + 2]! - p[b * 3 + 2]!);

  const links = new Uint32Array(count * STRIDE).fill(NONE | (NONE << 16));
  const ring: number[][] = Array.from({ length: count }, () => []);
  const fans = new Uint8Array(count);
  let edges = 0;
  for (let t = 0; t < mine.length; t += 3) {
    for (let k = 0; k < 3; k++) {
      const [a, b, c] = [mine[t + k]!, mine[t + ((k + 1) % 3)]!, mine[t + ((k + 2) % 3)]!];
      if (fans[a]! < FAN) links[a * STRIDE + NEAR + FAR + fans[a]!++] = b | (c << 16);
      for (const q of [b, c]) if (!ring[a]!.includes(q)) ring[a]!.push(q);
      edges += distance(a, b);
    }
  }
  const mean = edges / mine.length;
  const garment = (i: number): number => Math.round(source.color[from[i]! * 4 + 1]! * 15);
  const link = (a: number, b: number, longer = 1): number => b | (Math.min(NONE, Math.round((distance(a, b) * longer) / LENGTH)) << 16);

  // The far links set the size of a fold: about 3 cm of cloth that would rather not bend.
  const reach = Math.max(0.028, mean * 2.4);
  const seen = new Int32Array(count).fill(-1);
  const u = [0, 0, 0];
  for (let i = 0; i < count; i++) {
    ring[i]!.sort((a, b) => distance(i, a) - distance(i, b)).slice(0, NEAR).forEach((q, k) => (links[i * STRIDE + k] = link(i, q, ease[garment(i)])));
    const best: number[] = new Array<number>(FAR).fill(-1);
    const score: number[] = new Array<number>(FAR).fill(Infinity);
    const queue = [i];
    seen[i] = i;
    // Two directions across the surface, to spread the links around the point.
    const n = [0, 1, 2].map((k) => source.normal[from[i]! * 3 + k]!) as [number, number, number];
    const side = Math.abs(n[1]) < 0.8 ? [n[2], 0, -n[0]] : [0, -n[2], n[1]];
    const sl = Math.hypot(...side) || 1;
    const e = side.map((x) => x / sl) as [number, number, number];
    const f = [n[1] * e[2] - n[2] * e[1], n[2] * e[0] - n[0] * e[2], n[0] * e[1] - n[1] * e[0]] as [number, number, number];
    for (let head = 0; head < queue.length; head++) {
      for (const q of ring[queue[head]!]!) {
        if (seen[q] === i) continue;
        seen[q] = i;
        const d = distance(i, q);
        if (d > reach * 1.3) continue;
        queue.push(q);
        if (d < reach * 0.6) continue;
        for (let k = 0; k < 3; k++) u[k] = p[q * 3 + k]! - p[i * 3 + k]!;
        const angle = Math.atan2(u[0]! * f[0] + u[1]! * f[1] + u[2]! * f[2], u[0]! * e[0] + u[1]! * e[1] + u[2]! * e[2]);
        const slot = Math.min(FAR - 1, Math.floor((angle / (2 * Math.PI) + 0.5) * FAR));
        const off = Math.abs(d - reach);
        if (off < score[slot]!) {
          score[slot] = off;
          best[slot] = q;
        }
      }
    }
    best.forEach((q, k) => q >= 0 && (links[i * STRIDE + NEAR + k] = link(i, q)));
  }

  const thighs = new Float32Array(16);
  THIGHS.forEach((joint, side) => {
    const mine: number[] = [];
    for (let i = 0; i < count; i++) if (garment(i) === 0) for (let k = 0; k < 4; k++) if (source.joints[from[i]! * 4 + k] === joint && source.weights[from[i]! * 4 + k]! > 0.6) mine.push(i);
    if (mine.length < 60) return;
    const heights = mine.map((i) => p[i * 3 + 1]!).sort((a, b) => b - a);
    // A slice near the top and one near the knee.
    [0.12, 0.88].forEach((share, end) => {
      const y = heights[Math.floor(share * heights.length)]!;
      const slice = mine.filter((i) => Math.abs(p[i * 3 + 1]! - y) < 0.04);
      const mid = [0, 1, 2].map((k) => slice.reduce((s, i) => s + p[i * 3 + k]!, 0) / slice.length) as [number, number, number];
      const radius = slice.reduce((s, i) => s + Math.hypot(p[i * 3]! - mid[0], p[i * 3 + 2]! - mid[2]), 0) / slice.length;
      thighs.set([...mid, radius + 0.004], side * 8 + end * 4);
    });
  });

  const still = new ArrayBuffer(count * 32);
  const floats = new Float32Array(still);
  const words = new Uint32Array(still);
  const g = [0, 0, 0];
  for (let i = 0; i < count; i++) {
    const v = from[i]!;
    floats.set(p.subarray(i * 3, i * 3 + 3), i * 8);
    const [x, y] = [packed(v, 0), packed(v, 1)];
    floats[i * 8 + 3] = ((x & 255) / 255) * ROOM;
    const four = (a: ArrayLike<number>, scale: number): number =>
      [0, 1, 2, 3].reduce((w, k) => w | (Math.round(a[v * 4 + k]! * scale) << (8 * k)), 0) >>> 0;
    words[i * 8 + 4] = (four(source.joints, 1) | (garment(i) > 0 ? 0x80000000 : 0)) >>> 0;
    words[i * 8 + 5] = four(source.weights, 255);
    // Octahedral, y up in the middle.
    const [ox, oz] = [(x >> 8) / 255 * 2 - 1, (y >> 8) / 255 * 2 - 1];
    const oy = 1 - Math.abs(ox) - Math.abs(oz);
    const fold = Math.max(-oy, 0);
    const b = [ox - Math.sign(ox) * fold, oy, oz - Math.sign(oz) * fold] as const;
    const bl = Math.hypot(...b);
    words[i * 8 + 6] = (snorm(b[0] / bl) | (snorm(b[1] / bl) << 8) | (snorm(b[2] / bl) << 16) | (snorm(free[v]!) << 24)) >>> 0;
    // The mesh's own normal, by the same rule as in the shader.
    g.fill(0);
    for (let k = NEAR + FAR; k < STRIDE; k++) {
      const pair = links[i * STRIDE + k]!;
      const [a, c] = [pair & NONE, pair >>> 16];
      if (a === NONE) continue;
      const [ax, ay, az] = [0, 1, 2].map((m) => p[a * 3 + m]! - p[i * 3 + m]!) as [number, number, number];
      const [cx, cy, cz] = [0, 1, 2].map((m) => p[c * 3 + m]! - p[i * 3 + m]!) as [number, number, number];
      const area = Math.max((ax * ax + ay * ay + az * az) * (cx * cx + cy * cy + cz * cz), 1e-14);
      g[0]! += (ay * cz - az * cy) / area;
      g[1]! += (az * cx - ax * cz) / area;
      g[2]! += (ax * cy - ay * cx) / area;
    }
    const gl = Math.hypot(...g) || 1;
    words[i * 8 + 7] = [0, 1, 2].reduce((w, k) => w | (snorm((source.normal[v * 3 + k]! - g[k]! / gl) / 2) << (8 * k)), 0) >>> 0;
  }
  return { from: Uint32Array.from(from), index: mine, rigid: Uint32Array.from(rigid), still, links, thighs };
}
