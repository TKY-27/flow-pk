/** Character materials: skin, cloth, hair and eyes, as three.js node materials the deferred renderer can draw. */
import * as THREE from 'three/webgpu';
import { float, normalMap, texture, uv, vec2, vec3 } from 'three/tsl';

export type TextureSource = (file: string) => Promise<THREE.Texture>;

/** Unpacks a tangent normal stored in red and green. */
const unpackNormal = (map: THREE.Texture, strength: number): ReturnType<typeof normalMap> => {
  const xy = texture(map, uv()).xy.mul(2).sub(1);
  const z = float(1).sub(xy.dot(xy)).max(0).sqrt();
  return normalMap(vec3(xy, z).mul(0.5).add(0.5), vec2(strength, strength));
};

async function skin(files: Record<string, string>, load: TextureSource): Promise<THREE.Material> {
  const [colour, detail] = await Promise.all([load(files.skin!), load('skin-detail.ktx2')]);
  colour.colorSpace = THREE.SRGBColorSpace;
  const m = new THREE.MeshPhysicalNodeMaterial({ metalness: 0 });
  m.colorNode = texture(colour, uv());
  m.normalNode = unpackNormal(detail, 1);
  m.roughnessNode = texture(detail, uv()).z;
  m.ior = 1.4;
  return m;
}

/** `name` is the material name in the GLB: `skin`, `cloth`, `hair` or `eyes`. */
export async function characterMaterial(name: string, files: Record<string, string>, load: TextureSource): Promise<THREE.Material> {
  if (name === 'skin') {
    const m = await skin(files, load);
    m.name = name;
    return m;
  }
  throw new Error(`Unknown character material "${name}"`);
}
