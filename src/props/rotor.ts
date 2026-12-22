/** The surface on which `fsRotor` in render/wgsl/clear.wgsl draws a turning rotor. */
import * as THREE from 'three/webgpu';

export interface RotorInfo {
  pivot: [number, number, number];
  axis: [number, number, number];
  blades: number;
  radius: number;
  chord: number;
  root: number;
  tip_band: number;
  cone: number;
  droop?: number;
  /** rad/s in flight. */
  speed: number;
}

/** A shallow cone in the rotor's own frame, about +Y, or about +X when it stands `across`. Drawn by `flow.clear` only. */
export function rotorDisc(info: RotorInfo, across: boolean): THREE.Mesh {
  const rings = 10;
  const sides = 48;
  const g = new THREE.BufferGeometry();
  const p: number[] = [];
  const n: number[] = [];
  const uv: number[] = [];
  const idx: number[] = [];
  for (let i = 0; i <= rings; i++) for (let j = 0; j <= sides; j++) {
    const r = info.radius * 1.01 * (0.05 + 0.95 * (i / rings));
    const a = (j / sides) * 2 * Math.PI;
    const h = r * Math.tan(info.cone);
    if (across) p.push(h, r * Math.sin(a), r * Math.cos(a));
    else p.push(r * Math.cos(a), h, -r * Math.sin(a));
    if (across) n.push(-1, 0, 0);
    else n.push(-Math.sin(info.cone) * Math.cos(a), Math.cos(info.cone), Math.sin(info.cone) * Math.sin(a));
    uv.push(j / sides, i / rings);
    if (i < rings && j < sides) {
      const k = i * (sides + 1) + j;
      idx.push(k, k + 1, k + sides + 2, k, k + sides + 2, k + sides + 1);
    }
  }
  g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(n, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial());
  mesh.layers.disableAll();
  return mesh;
}
