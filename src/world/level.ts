import { BufferAttribute, BufferGeometry, Matrix4 } from 'three';
import { pack, type Packed, type Triple } from '../render/pack';
import { type Level, WIDTH } from './mesh-file';

const HERE = new Matrix4();

/** Packs a level of a release for the renderer, exactly as `packFile` packs the GLB it was made from. */
export function packLevel({ values, index, step, uvStep, normal, colour }: Level, anchor: Triple): Packed {
  const count = values.length / WIDTH;
  const g = new BufferGeometry();
  const add = (name: string, first: number, size: number, scale: number): void => {
    const out = new Float32Array(count * size);
    for (let i = 0; i < count; i++) for (let k = 0; k < size; k++) out[i * size + k] = values[i * WIDTH + first + k]! * scale;
    g.setAttribute(name, new BufferAttribute(out, size));
  };
  add('position', 0, 3, step);
  add('uv', 3, 2, uvStep);
  add('uv1', 5, 2, 1 / 65535);
  add('color', 9, 4, 1 / colour);
  add('_mat', 13, 1, 1);
  const n = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const u = values[i * WIDTH + 7]! / normal;
    const v = values[i * WIDTH + 8]! / normal;
    const z = 1 - Math.abs(u) - Math.abs(v);
    const x = z < 0 ? (1 - Math.abs(v)) * (u >= 0 ? 1 : -1) : u;
    const y = z < 0 ? (1 - Math.abs(u)) * (v >= 0 ? 1 : -1) : v;
    const l = Math.hypot(x, y, z);
    n.set([x / l, y / l, z / l], i * 3);
  }
  g.setAttribute('normal', new BufferAttribute(n, 3));
  g.setIndex(new BufferAttribute(index, 1));
  return pack(g, HERE, anchor);
}
