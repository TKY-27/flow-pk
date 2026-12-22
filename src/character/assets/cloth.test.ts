import { describe, expect, it } from 'vitest';
import { prepareCloth, type ClothSource } from './cloth-data';

const SPAN = 1.15;
/** A sleeve: rings of 12 around a vertical axis, held along its top ring, 2 cm of room at the bottom. */
function sleeve(rings = 10, around = 12, radius = 0.06, pitch = 0.02): ClothSource {
  const s = { position: [] as number[], normal: [] as number[], uv: [] as number[], joints: [] as number[], weights: [] as number[], color: [] as number[], index: [] as number[] };
  for (let r = 0; r < rings; r++) {
    for (let a = 0; a < around; a++) {
      const [x, z] = [Math.cos((a / around) * 2 * Math.PI), Math.sin((a / around) * 2 * Math.PI)];
      s.position.push((x * radius) / SPAN, (-r * pitch) / SPAN, (z * radius) / SPAN);
      s.normal.push(x, 0, z);
      const l1 = Math.abs(x) + Math.abs(z);
      const oct = (v: number): number => Math.round(((v / l1) * 0.5 + 0.5) * 255);
      s.uv.push((oct(x) * 256 + 64) / 65535, (oct(z) * 256 + (r === 0 ? 0 : 255)) / 65535);
      s.joints.push(12, 0, 0, 0);
      s.weights.push(1, 0, 0, 0);
      s.color.push(1, 1 / 15, 0, 1);
      if (r + 1 < rings) {
        const [i, j] = [r * around + a, r * around + ((a + 1) % around)];
        s.index.push(i, j, i + around, j, j + around, i + around);
      }
    }
  }
  return s;
}

describe('prepareCloth', () => {
  const source = sleeve();
  const data = prepareCloth(source, [1, 1.1])!;
  const floats = new Float32Array(data.still);
  const words = new Uint32Array(data.still);
  const at = (i: number): number[] => [...floats.subarray(i * 8, i * 8 + 3)];
  /** Loose vertices come in the order the triangles use them. */
  const place = (v: number): number => data.from.indexOf(v);
  const gap = (a: number[], b: number[]): number => Math.hypot(...a.map((x, k) => x - b[k]!));

  it('keeps every triangle, loose or rigid, and turns held cloth away from the solver', () => {
    expect(data.index.length + data.rigid.length).toBe(source.index.length);
    expect(data.from.length).toBe(120);
    const held = prepareCloth({ ...source, uv: Array.from(source.uv, (v, k) => (k % 2 ? (Math.round(v * 65535) & 0xff00) / 65535 : v)) });
    expect(held).toBeNull();
  });

  it('measures links in metres and adds the spare fabric along edges only', () => {
    for (let i = 0; i < data.from.length; i++) {
      for (let k = 0; k < 16; k++) {
        const link = data.links[i * 24 + k]!;
        if ((link & 0xffff) === 0xffff) continue;
        const real = gap(at(i), at(link & 0xffff));
        expect((link >>> 16) * 0.00002).toBeCloseTo(real * (k < 8 ? 1.1 : 1), 4);
      }
    }
  });

  it('spreads the far links around a point, so that cloth resists folding in every direction', () => {
    const middle = place(5 * 12);
    const far = Array.from({ length: 8 }, (_, k) => data.links[middle * 24 + 8 + k]! & 0xffff).filter((j) => j !== 0xffff);
    expect(far.length).toBeGreaterThanOrEqual(5);
    const heights = far.map((j) => at(j)[1]! - at(middle)[1]!);
    expect(Math.min(...heights)).toBeLessThan(-0.01);
    expect(Math.max(...heights)).toBeGreaterThan(0.01);
  });

  it('knows room, freedom, garment and the way out of the body', () => {
    const i = place(5 * 12 + 3);
    expect(floats[i * 8 + 3]).toBeCloseTo((64 / 255) * 0.08, 5);
    expect(words[i * 8 + 4]! >>> 31).toBe(1);
    const body = words[i * 8 + 6]!;
    const s8 = (v: number): number => ((v << 24) >> 24) / 127;
    expect([s8(body), s8(body >> 8), s8(body >> 16), s8(body >> 24)].map((v) => Math.round(v * 20) / 20)).toEqual([0, 0, 1, 1]);
    expect(s8(words[place(7) * 8 + 6]! >> 24)).toBe(0);
  });
});
