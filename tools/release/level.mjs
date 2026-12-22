// Reads one detail level of the city's export (docs/city/export-format.md) and stores it for a release; see src/world/mesh-file.ts.
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { encodeLevel, WIDTH } from '../../src/world/mesh-file.ts';

/**
 * Steps of positions and texture metres, and full scales of normals and colours, by the distance in metres from which a level is
 * shown. The last row is what the renderer keeps anyway. The others are far below a pixel at their distance.
 */
const RULES = [
  { from: 140, step: 2 ** -8, uvStep: 2 ** -6, normal: 127, colour: 31 },
  { from: 45, step: 2 ** -10, uvStep: 2 ** -9, normal: 511, colour: 63 },
  { from: 0, step: 2 ** -13, uvStep: 2 ** -12, normal: 2047, colour: 255 },
];
/** Glass keeps storey, room and element numbers in its colour. */
const GLASS = new Set([28, 29]);
/** Part of the name under which results are kept. Change it with the rules, or with src/world/mesh-file.ts. */
export const VERSION = 'fpm1';

const ARRAY = { 5126: Float32Array, 5122: Int16Array, 5123: Uint16Array, 5121: Uint8Array, 5125: Uint32Array };

export async function storeLevel(file, distance) {
  await MeshoptDecoder.ready;
  const size = file.readUInt32LE(12);
  const doc = JSON.parse(file.subarray(20, 20 + size).toString());
  const data = file.subarray(28 + size);
  const [primitive, ...more] = doc.meshes.flatMap((m) => m.primitives);
  if (more.length || doc.nodes.length !== 1 || ['matrix', 'translation', 'rotation', 'scale'].some((k) => k in doc.nodes[0])) throw new Error('A level of the city is one primitive in its place');
  const read = (n) => {
    const { bufferView, componentType } = doc.accessors[n];
    const { count, byteStride, byteOffset, byteLength, mode } = doc.bufferViews[bufferView].extensions.EXT_meshopt_compression;
    const raw = new Uint8Array(count * byteStride);
    MeshoptDecoder.decodeGltfBuffer(raw, count, byteStride, data.subarray(byteOffset, byteOffset + byteLength), mode, 'NONE');
    const values = new ARRAY[componentType](raw.buffer);
    return { values, stride: values.length / count, count };
  };
  const a = Object.fromEntries(Object.entries(primitive.attributes).map(([name, n]) => [name, read(n)]));
  const { count } = a.POSITION;
  const get = (name, i, k = 0) => a[name].values[i * a[name].stride + k];

  // Glass needs its colours to the bit, so a level that has any keeps all of them.
  let glass = false;
  for (let i = 0; i < count; i++) glass ||= GLASS.has(get('_MAT', i));
  const rule = RULES.find((r) => distance >= r.from);
  const { step, uvStep, normal } = rule;
  const colour = glass ? 255 : rule.colour;

  const values = new Int32Array(count * WIDTH);
  for (let i = 0; i < count; i++) {
    const o = i * WIDTH;
    for (const k of [0, 1, 2]) values[o + k] = Math.round(get('POSITION', i, k) / step);
    for (const k of [0, 1]) values[o + 3 + k] = Math.round(get('TEXCOORD_0', i, k) / uvStep);
    for (const k of [0, 1]) values[o + 5 + k] = get('TEXCOORD_1', i, k);
    const [x, y, z] = [0, 1, 2].map((k) => get('NORMAL', i, k));
    const s = 1 / (Math.abs(x) + Math.abs(y) + Math.abs(z));
    const [u, v] = [x * s, y * s];
    values[o + 7] = Math.round((z < 0 ? (1 - Math.abs(v)) * (u >= 0 ? 1 : -1) : u) * normal);
    values[o + 8] = Math.round((z < 0 ? (1 - Math.abs(u)) * (v >= 0 ? 1 : -1) : v) * normal);
    for (const k of [0, 1, 2, 3]) values[o + 9 + k] = Math.round((get('COLOR_0', i, k) / 255) * colour);
    values[o + 13] = get('_MAT', i);
  }
  return Buffer.from(encodeLevel({ values, index: read(primitive.indices).values, step, uvStep, normal, colour }));
}
