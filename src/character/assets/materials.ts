/**
 * Character materials: skin, cloth, shoes, hair and eyes, as three.js node materials the deferred renderer can draw.
 * Only albedo, normal, roughness and metalness reach that renderer, so every effect here ends in one of those.
 */
import * as THREE from 'three/webgpu';
import {
  Fn, attribute, bumpMap, cameraPosition, float, normalGeometry, normalMap, normalWorldGeometry, positionGeometry, positionLocal, positionPrevious, positionWorld, property, select, texture, uniformArray, uv, vec2, vec3, vec4,
} from 'three/tsl';

export type TextureSource = (file: string) => Promise<THREE.Texture>;

/** Per-character data written into the GLB by pipeline/characters/build.py. */
export interface Look {
  textures: Record<string, string>;
  /** Linear hair colour. */
  hair: [number, number, number];
  cloths: { kind: keyof typeof CLOTH; colour: [number, number, number] }[];
}

/**
 * Fabric kinds: which channel of cloth.ktx2 holds the weave, how big its 1024 px tile is on the body (m), relief depth,
 * roughness, how much fuzz lightens the silhouette, and how much longer the fabric is than the shape it was modelled in.
 */
export const CLOTH = {
  jersey: { channel: 0, tile: 0.05, depth: 0.00022, roughness: 0.88, fuzz: 0.35, ease: 1.05 },
  knit: { channel: 0, tile: 0.13, depth: 0.0006, roughness: 0.92, fuzz: 0.5, ease: 1.03 },
  twill: { channel: 1, tile: 0.055, depth: 0.00022, roughness: 0.82, fuzz: 0.12, ease: 1.05 },
  denim: { channel: 1, tile: 0.075, depth: 0.0003, roughness: 0.86, fuzz: 0.15, ease: 1.05 },
  nylon: { channel: 2, tile: 0.045, depth: 0.00012, roughness: 0.52, fuzz: 0.05, ease: 1.065 },
  leather: { channel: 3, tile: 0.03, depth: 0.00012, roughness: 0.5, fuzz: 0, ease: 1 },
  plastic: { channel: 3, tile: 0.02, depth: 0.00004, roughness: 0.46, fuzz: 0, ease: 1 },
  fleece: { channel: 3, tile: 0.06, depth: 0.0007, roughness: 0.96, fuzz: 0.7, ease: 1.03 },
} as const;

/** Half extent and centre of the position quantisation box, as in pipeline/characters/glb.py. */
const SPAN = 1.15;
const REST_CENTRE = vec3(0, 0.95, 0);

/** The type of a uniform array element is lost in the three.js typings. */
const row = (a: ReturnType<typeof uniformArray>, i: Parameters<typeof a.element>[0]): ReturnType<typeof vec4> => a.element(i) as unknown as ReturnType<typeof vec4>;

const vertexColour = attribute<'vec4'>('color', 'vec4');

/** Unpacks a tangent normal stored in red and green. */
const unpackNormal = (map: THREE.Texture, strength: number): ReturnType<typeof normalMap> => {
  const xy = texture(map, uv()).xy.mul(2).sub(1);
  const z = float(1).sub(xy.dot(xy)).max(0).sqrt();
  return normalMap(vec3(xy, z).mul(0.5).add(0.5), vec2(strength, strength));
};

/** 0 facing the camera, 1 at the silhouette. */
const rim = float(1).sub(cameraPosition.sub(positionWorld).normalize().dot(normalWorldGeometry).abs());

/** Hands a value to the lighting pass, see the outputs in src/render/dynamic.ts. */
const tell = (name: 'flowLayered' | 'flowKind' | 'flowThin' | 'flowShut', value: Parameters<ReturnType<typeof property<'float'>>['assign']>[0]): void => void property('float', name).assign(value);

async function skin(look: Look, load: TextureSource): Promise<THREE.Material> {
  const [colour, detail] = await Promise.all([load(look.textures.skin!), load('skin-detail.ktx2')]);
  colour.colorSpace = THREE.SRGBColorSpace;
  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0 });
  const open = vertexColour.y;
  // The lighting pass colours shade; only the closest folds are redder in themselves.
  const tint = vec3(1, open.mul(0.12).add(0.88), open.mul(0.15).add(0.85));
  const mouth = vertexColour.z.mul(0.96).add(0.04);
  m.colorNode = Fn(() => {
    tell('flowLayered', float(1));
    tell('flowShut', open.oneMinus().mul(0.8));
    return vec4(texture(colour, uv()).rgb.mul(tint).mul(mouth), 1);
  })();
  m.normalNode = unpackNormal(detail, 1);
  m.roughnessNode = texture(detail, uv()).z.max(vertexColour.z.oneMinus());
  return m;
}

/** `loose`: the part that cloth.ts moves. It comes with its rest shape, last frame's place, and fold depth in the normal's w. */
async function cloth(look: Look, load: TextureSource, loose = false): Promise<THREE.Material> {
  const weave = await load('cloth.ktx2');
  weave.wrapS = weave.wrapT = THREE.RepeatWrapping;
  const kinds = look.cloths.map((c) => CLOTH[c.kind]);
  const colours = uniformArray(look.cloths.map((c) => new THREE.Vector4(...c.colour, 0)), 'vec4');
  const shape = uniformArray(kinds.map((k) => new THREE.Vector4(k.channel, 1 / k.tile, k.depth, k.roughness)), 'vec4');
  const fuzz = uniformArray(kinds.map((k) => new THREE.Vector4(k.fuzz, 0, 0, 0)), 'vec4');
  const id = vertexColour.y.mul(15).round().toInt().toVarying('v_cloth');
  id.setInterpolation?.(THREE.InterpolationSamplingType.FLAT);
  const s = row(shape, id);
  const rest = (loose ? attribute<'vec3'>('rest', 'vec3') : positionGeometry).mul(SPAN).add(REST_CENTRE).toVarying('v_rest');
  const facing = (loose ? attribute<'vec3'>('restNormal', 'vec3') : normalGeometry).abs().toVarying('v_restNormal');

  /** Weave height in metres, projected along the dominant rest axis so it stays stuck to the moving cloth. */
  const height = Fn(() => {
    const p = rest.mul(s.y);
    const w = facing.pow(vec3(6)).toVar();
    w.divAssign(w.x.add(w.y).add(w.z));
    const h = texture(weave, p.zy).mul(w.x).add(texture(weave, p.xz).mul(w.y)).add(texture(weave, p.xy).mul(w.z)).toVar();
    const c = s.x;
    return select(c.lessThan(0.5), h.x, select(c.lessThan(1.5), h.y, select(c.lessThan(2.5), h.z, h.w)));
  })();

  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0, side: THREE.DoubleSide });
  const bowl = loose ? attribute<'vec4'>('normal', 'vec4').w : float(0);
  const open = vertexColour.x.mul(bowl.max(0).mul(0.9).oneMinus());
  const ridge = vertexColour.z;
  const base = row(colours, id).rgb;
  const worn = base.mul(ridge.mul(0.5).add(0.88)).mul(height.sub(0.5).mul(0.5).add(1));
  m.colorNode = vec4(worn.mul(open.mul(0.55).add(0.45)).mul(rim.pow(3).mul(row(fuzz, id).x).add(1)), 1);
  m.roughnessNode = s.w;
  m.normalNode = bumpMap(height, s.z.mul(1000));
  if (loose) {
    m.positionNode = Fn(() => {
      positionPrevious.assign(attribute<'vec3'>('was', 'vec3'));
      return positionLocal;
    })();
  }
  return m;
}

async function shoes(look: Look, load: TextureSource): Promise<THREE.Material> {
  const colour = await load(look.textures.shoes!);
  colour.colorSpace = THREE.SRGBColorSpace;
  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0 });
  const c = texture(colour, uv()).rgb;
  m.colorNode = c.mul(vertexColour.x.mul(0.5).add(0.5));
  m.roughnessNode = float(0.85).sub(c.g.smoothstep(0.35, 0.6).mul(0.2));
  return m;
}

async function hair(look: Look, load: TextureSource): Promise<THREE.Material> {
  const strands = await load(look.textures.hair!);
  const t = texture(strands, uv());
  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0, side: THREE.DoubleSide });
  const root = vertexColour.x;
  m.colorNode = vec4(vec3(...look.hair).mul(t.r.mul(2)).mul(root.mul(0.7).add(0.3)), 1);
  m.opacityNode = t.a;
  m.alphaTest = 0.42;
  m.roughnessNode = float(0.42).add(t.r.oneMinus().mul(0.25));
  return m;
}

const MAKERS: Record<string, (look: Look, load: TextureSource) => Promise<THREE.Material>> = { skin, cloth, loose: (look, load) => cloth(look, load, true), shoes, hair };

/** `name` is the material name in the GLB. */
export async function characterMaterial(name: string, look: Look, load: TextureSource): Promise<THREE.Material> {
  const make = MAKERS[name];
  if (!make) throw new Error(`Unknown character material "${name}"`);
  const m = await make(look, load);
  m.name = name;
  return m;
}
