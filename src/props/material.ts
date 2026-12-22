/** The surface of a painted object: one image pair per atlas, read into the renderer's G-buffer. */
import * as THREE from 'three/webgpu';
import { Fn, cross, dot, float, max, normalViewGeometry, positionView, property, select, sign, smoothstep, texture, uniform, uv, vec4 } from 'three/tsl';

export interface Maps {
  color: GPUTexture;
  normal: GPUTexture;
  mask: GPUTexture;
}

/** A light that belongs to an object. `color` is linear, `strength` in units of a sunlit white wall. */
export interface Lamp {
  color: THREE.Color;
  strength: { value: number };
}

function adopt(map: GPUTexture): THREE.Texture {
  const t = new THREE.ExternalTexture(map);
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.magFilter = THREE.LinearFilter;
  t.anisotropy = 8;
  t.generateMipmaps = false;
  t.colorSpace = THREE.NoColorSpace;
  t.needsUpdate = true;
  return t;
}

export function heroMaterial(maps: Maps, lamp?: Lamp): THREE.MeshStandardNodeMaterial {
  const [color, normal, mask] = [adopt(maps.color), adopt(maps.normal), adopt(maps.mask)];
  const m = new THREE.MeshStandardNodeMaterial();
  const at = uv();
  const code = texture(mask, at).g;
  // Alpha holds two things: below one half a dielectric, above it a metal, each running down to 0 occlusion at its far end.
  m.colorNode = Fn(() => {
    const open = select(code.greaterThan(0.5), code.oneMinus(), code).div(0.47).saturate();
    property('float', 'flowShut').assign(open.oneMinus());
    const c = texture(color, at).rgb;
    return vec4(c.mul(c), 1);
  })();
  m.metalnessNode = smoothstep(0.47, 0.53, code);
  m.roughnessNode = max(texture(mask, at).r, float(0.05));
  // Same frame as `frame_at` in pipeline/props/kit/atlas.py, so the baked normals come out exactly.
  m.normalNode = Fn(() => {
    const xy = texture(normal, at).rg.mul(2).sub(1).toVar();
    const n = normalViewGeometry.normalize().toVar();
    const q0 = positionView.dFdx().toVar();
    const q1 = positionView.dFdy().toVar();
    const s0 = at.dFdx().toVar();
    const s1 = at.dFdy().toVar();
    const hand = sign(dot(n, cross(q0, q1)));
    const a = cross(q1, n).mul(hand).toVar();
    const b = cross(n, q0).mul(hand).toVar();
    const t = a.mul(s0.x).add(b.mul(s1.x)).toVar();
    const w = a.mul(s0.y).add(b.mul(s1.y)).toVar();
    const k = max(max(dot(t, t), dot(w, w)), 1e-20).inverseSqrt();
    const z = max(float(1).sub(dot(xy, xy)), 0.02).sqrt();
    return t.mul(k.mul(xy.x)).add(w.mul(k.mul(xy.y))).add(n.mul(z)).normalize();
  })();
  if (lamp) {
    const c = uniform(lamp.color);
    const e = uniform(0).onObjectUpdate(() => lamp.strength.value);
    // Print on a screen or a lens stays visible when it shines.
    const face = texture(color, at).rgb;
    m.emissiveNode = c.mul(e).mul(face.mul(face).add(0.02));
  }
  return m;
}
