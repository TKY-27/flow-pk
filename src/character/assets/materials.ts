/**
 * Character materials: skin, cloth, shoes, hair and eyes, as three.js node materials the deferred renderer can draw.
 * Only albedo, normal, roughness and metalness reach that renderer, so every effect here ends in one of those.
 */
import * as THREE from 'three/webgpu';
import {
  Fn, atan, attribute, bitangentWorld, bumpMap, cameraPosition, float, luminance, mix, mx_noise_float, normalGeometry, normalMap, normalViewGeometry, normalWorldGeometry, parallaxDirection, positionGeometry, positionLocal, positionPrevious, positionWorld, property, screenCoordinate, select, sin, texture, uniform, uniformArray, uv, vec2, vec3, vec4,
} from 'three/tsl';
import skeleton from './skeleton.json';

export type TextureSource = (file: string) => Promise<THREE.Texture>;

/** Per-character data written into the GLB by pipeline/characters/build.py. */
export interface Look {
  textures: Record<string, string>;
  /** Linear hair colour. */
  hair: [number, number, number];
  iris: [number, number, number];
  /** Height of the upper and the lower lid over the middle of the eye, as a + b x², in radii of the eyeball. */
  lids: [number, number, number, number];
  cloths: { kind: keyof typeof CLOTH; colour: [number, number, number] }[];
}

/**
 * Fabric kinds: which channel of cloth.ktx2 holds the weave, how big its 1024 px tile is on the body (m), relief depth,
 * roughness, how much fuzz lightens the silhouette, how much light one layer lets through, and how much longer the fabric is than the shape it was modelled in.
 */
export const CLOTH = {
  jersey: { channel: 0, tile: 0.05, depth: 0.00022, roughness: 0.88, fuzz: 0.35, thin: 0.1, ease: 1.05 },
  knit: { channel: 0, tile: 0.13, depth: 0.0006, roughness: 0.92, fuzz: 0.5, thin: 0.08, ease: 1.03 },
  twill: { channel: 1, tile: 0.055, depth: 0.00022, roughness: 0.82, fuzz: 0.12, thin: 0.05, ease: 1.05 },
  denim: { channel: 1, tile: 0.075, depth: 0.0003, roughness: 0.86, fuzz: 0.15, thin: 0.02, ease: 1.05 },
  nylon: { channel: 2, tile: 0.045, depth: 0.00012, roughness: 0.52, fuzz: 0.05, thin: 0.06, ease: 1.065 },
  leather: { channel: 3, tile: 0.03, depth: 0.00012, roughness: 0.5, fuzz: 0, thin: 0, ease: 1 },
  plastic: { channel: 3, tile: 0.02, depth: 0.00004, roughness: 0.46, fuzz: 0, thin: 0, ease: 1 },
  fleece: { channel: 3, tile: 0.06, depth: 0.0007, roughness: 0.96, fuzz: 0.7, thin: 0.03, ease: 1.03 },
} as const;

/** Half extent and centre of the position quantisation box, as in pipeline/characters/glb.py. */
const SPAN = 1.15;
const REST_CENTRE = vec3(0, 0.95, 0);

/** The type of a uniform array element is lost in the three.js typings. */
const row = (a: ReturnType<typeof uniformArray>, i: Parameters<typeof a.element>[0]): ReturnType<typeof vec4> => a.element(i) as unknown as ReturnType<typeof vec4>;

const vertexColour = attribute<'vec4'>('color', 'vec4');

/** Unpacks a tangent normal stored in red and green. */
const unpackNormal = (map: THREE.Texture, strength: number, more: THREE.Node<'vec2'> = vec2(0)): ReturnType<typeof normalMap> => {
  const xy = texture(map, uv()).xy.mul(2).sub(1).add(more);
  const z = float(1).sub(xy.dot(xy)).max(0).sqrt();
  return normalMap(vec3(xy, z).mul(0.5).add(0.5), vec2(strength, strength));
};

/** 0 facing the camera, 1 at the silhouette. */
const rim = float(1).sub(cameraPosition.sub(positionWorld).normalize().dot(normalWorldGeometry).abs());

/** What a run has done to somebody. `Character` keeps it, every mesh of that person points to it. */
export interface Wear {
  /** 0 to 1 each: sweat; dust on clothes; chalk and lime on the hands; scraped skin. */
  marks: THREE.Vector4;
  /** Own shade of the clothes, around 1. */
  shade: number;
}
const CLEAN: Wear = { marks: new THREE.Vector4(), shade: 1 };
const marks = uniform(new THREE.Vector4()).onObjectUpdate(({ object }) => ((object?.userData.wear as Wear | undefined) ?? CLEAN).marks);
const shadeOf = uniform(1).onObjectUpdate(({ object }) => ((object?.userData.wear as Wear | undefined) ?? CLEAN).shade);

/** Hands a value to the lighting pass, see the outputs in src/render/dynamic.ts. */
const tell = (name: 'flowLayered' | 'flowKind' | 'flowThin' | 'flowShut', value: Parameters<ReturnType<typeof property<'float'>>['assign']>[0]): void => void property('float', name).assign(value);

async function skin(look: Look, load: TextureSource): Promise<THREE.Material> {
  const [colour, detail] = await Promise.all([load(look.textures.skin!), load('skin-detail.avif')]);
  colour.colorSpace = THREE.SRGBColorSpace;
  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0 });
  const open = vertexColour.y;
  // The lighting pass colours shade; only the closest folds are redder in themselves.
  const tint = vec3(1, open.mul(0.12).add(0.88), open.mul(0.15).add(0.85));
  // Blue 0 marks hairs, alpha 0 the wet inside of lids and lips.
  const mouth = vertexColour.z.mul(0.96).add(0.04);
  const dry = vertexColour.a;
  // Red is 0.5 on plain skin, towards 1 on the palm, towards 0 on the knuckles.
  const palm = vertexColour.x.sub(0.5).mul(2).max(0);
  const knuckle = vertexColour.x.sub(0.5).mul(-2).max(0);
  const spot = uv().mul(vec2(400, 250));
  const slow = mx_noise_float(vec3(spot.mul(0.09), 1)).mul(0.5).add(0.5);
  const quick = mx_noise_float(vec3(spot.mul(1.7), 2)).mul(0.5).add(0.5);
  const wet = marks.x.mul(slow.smoothstep(0.15, 0.75)).mul(quick.smoothstep(0.4, 0.75).mul(0.85).add(0.15)).mul(palm.mul(0.6).oneMinus());
  const chalk = marks.z.mul(palm.mul(0.85).add(knuckle.mul(0.35)).add(0.05)).mul(slow.mul(0.7).add(quick.mul(0.6)).smoothstep(0.35, 0.95)).mul(0.8);
  const streak = mx_noise_float(vec3(spot.mul(vec2(2.6, 0.42)), 5)).smoothstep(0.12, 0.42);
  const scraped = marks.w.mul(knuckle.add(palm.mul(0.45))).mul(streak).mul(slow.smoothstep(0.45, 0.7)).mul(0.85);
  m.colorNode = Fn(() => {
    tell('flowLayered', float(1));
    tell('flowShut', open.oneMinus().mul(0.8));
    tell('flowThin', wet);
    const painted = mix(vec3(0.50, 0.28, 0.235), texture(colour, uv()).rgb, dry).mul(tint).mul(mouth);
    // Forearms in footage from action cameras have red to green at 1.25 to 1.45; without this ours had 1.65 to 1.85.
    const c = mix(vec3(luminance(painted)), painted, 0.76).toVar();
    c.mulAssign(wet.mul(0.12).oneMinus());
    // Lime and chalk sit on the ridges of the palm; abrasions run along the fingers, over the knuckles and the heel of the hand.
    c.assign(mix(c, vec3(0.62, 0.60, 0.565), chalk));
    c.assign(mix(c, vec3(0.34, 0.052, 0.040), scraped));
    return vec4(c, 1);
  })();
  // Pores and dry cells, finer than the atlas can hold: the leather relief at 2 cm a tile. They break the shine up.
  const grain = await load('cloth.ktx2');
  const at = uv().mul(vec2(43, 27));
  const h = (x: number, y: number): THREE.Node<'float'> => texture(grain, at.add(vec2(x, y).mul(1 / 512))).w;
  const pores = vec2(h(-1, 0).sub(h(1, 0)), h(0, -1).sub(h(0, 1)));
  m.normalNode = unpackNormal(detail, 1, pores.mul(0.55));
  m.roughnessNode = mix(mix(float(0.12), texture(detail, uv()).z, dry).sub(wet.mul(0.09)).max(vertexColour.z.oneMinus()), float(0.92), chalk);
  return m;
}

/** Motion vectors of what cloth.ts moves: it hands over where each vertex was a frame ago. */
function remember(m: THREE.MeshStandardNodeMaterial): void {
  m.positionNode = Fn(() => {
    positionPrevious.assign(attribute<'vec3'>('was', 'vec3'));
    return positionLocal;
  })();
}

/** `loose`: the part that cloth.ts moves. It comes with its rest shape, last frame's place, and fold depth in the normal's w. */
async function cloth(look: Look, load: TextureSource, loose = false): Promise<THREE.Material> {
  const weave = await load('cloth.ktx2');
  const kinds = look.cloths.map((c) => CLOTH[c.kind]);
  const colours = uniformArray(look.cloths.map((c) => new THREE.Vector4(...c.colour, 0)), 'vec4');
  const shape = uniformArray(kinds.map((k) => new THREE.Vector4(k.channel, 1 / k.tile, k.depth, k.roughness)), 'vec4');
  const fuzz = uniformArray(kinds.map((k) => new THREE.Vector4(k.fuzz, k.thin, 0, 0)), 'vec4');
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
  // Dust gathers where people kneel, roll and lean: knees, hips, elbows, shoulders. Sweat comes through at the back, chest and armpits.
  const near = (x: number, y: number, z: number, r: number): THREE.Node<'float'> => vec3(rest.x.abs().sub(x), rest.y.sub(y), rest.z.sub(z)).length().smoothstep(r, r * 0.25);
  const patch = mx_noise_float(rest.mul(19)).mul(0.6).add(mx_noise_float(rest.mul(63)).mul(0.4)).mul(0.5).add(0.5);
  const dust = marks.y.mul(near(0.11, 0.5, -0.07, 0.2).add(near(0.14, 0.92, 0.08, 0.26)).add(near(0.42, 1.14, 0.02, 0.17)).add(near(0.17, 1.42, 0.08, 0.17)).mul(0.8).add(0.18))
    .mul(patch.smoothstep(0.3, 0.72)).mul(ridge.mul(0.5).add(0.75)).min(0.75);
  const top = id.greaterThan(0).select(float(1), float(0));
  const damp = marks.x.mul(top).mul(near(0, 1.27, 0.12, 0.22).add(near(0, 1.3, -0.12, 0.16).mul(0.8)).add(near(0.17, 1.3, 0, 0.12)).add(patch.sub(0.5).mul(0.7))).smoothstep(0.25, 0.45);
  const dressed = worn.mul(shadeOf).mul(damp.mul(0.42).oneMinus());
  m.colorNode = Fn(() => {
    tell('flowShut', open.oneMinus().mul(0.75));
    tell('flowThin', row(fuzz, id).y);
    return vec4(mix(dressed, vec3(0.50, 0.475, 0.44), dust).mul(rim.pow(3).mul(row(fuzz, id).x).add(1)), 1);
  })();
  m.roughnessNode = mix(s.w, float(0.95), dust).sub(damp.mul(0.12));
  m.normalNode = bumpMap(height, s.z.mul(1000));
  if (loose) remember(m);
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

/** Changes with every render, so that dithered edges average out in the temporal resolve. */
const shuffle = uniform(0).onRenderUpdate(({ frameId }) => (frameId! % 61) * 5.588238);

/** Ribbons of strands from hair.py: red how light a strand is, blue its cover. Vertex red is shade, green the tone of the lock. */
async function hair(look: Look, load: TextureSource, loose = false): Promise<THREE.Material> {
  const t = texture(await load(look.textures.hair!), uv());
  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0, side: THREE.DoubleSide });
  const shade = vertexColour.x;
  m.colorNode = Fn(() => {
    // The lighting pass wants the direction of the strand as an angle around the normal, see strandOf in flesh.wgsl.
    const n = normalWorldGeometry;
    const along = vec3(bitangentWorld as unknown as ReturnType<typeof vec3>);
    const s = select(n.z.greaterThanEqual(0), float(1), float(-1));
    const a = float(-1).div(s.add(n.z));
    const b = n.x.mul(n.y).mul(a);
    const x = along.dot(vec3(s.mul(n.x).mul(n.x).mul(a).add(1), s.mul(b), s.mul(n.x).negate()));
    const y = along.dot(vec3(b, n.y.mul(n.y).mul(a).add(s), n.y.negate()));
    tell('flowLayered', float(1));
    tell('flowKind', atan(y, x).div(2 * Math.PI).fract().mul(0.494).add(0.504));
    tell('flowShut', shade.oneMinus().mul(0.9));
    return vec4(vec3(...look.hair).mul(t.x.mul(1.1).add(0.45)).mul(vertexColour.y.mul(0.5).add(0.75)), 1);
  })();
  m.opacityNode = t.z;
  const q = screenCoordinate.xy.add(shuffle);
  m.alphaTestNode = q.dot(vec2(0.06711056, 0.00583715)).fract().mul(52.9829189).fract().mul(0.6).add(0.2);
  m.alphaTest = 0.5;
  m.roughnessNode = float(0.34);
  m.normalNode = normalViewGeometry;
  if (loose) remember(m);
  return m;
}

/** Angle from the axis of the eye at the edge of its texture, and where the coloured part ends, radians. */
const EYE_EDGE = 1.745;
const LIMBUS = 0.51;
const eyeJoint = skeleton.joints.indexOf('leftEye');

/** Eyeballs, teeth, tongue. Vertex alpha 1 marks the eyes; everything else has its colour in the vertices. */
async function parts(look: Look): Promise<THREE.Material> {
  const m = new THREE.MeshStandardNodeMaterial({ metalness: 0 });
  /** Where the eyes look, sideways and up, and how far the lids are closed. */
  const gaze = uniform(new THREE.Vector3()).onObjectUpdate(({ object }) => {
    const q = (object as THREE.SkinnedMesh).skeleton.bones[eyeJoint]!.quaternion;
    return new THREE.Vector3(-2 * q.y, 2 * q.x, (object!.userData.blink as number | undefined) ?? 0);
  });
  const eye = Fn(() => {
    const at = uv().sub(0.5).mul(2 * EYE_EDGE).toVar(); // angles from the axis
    const out = at.length();
    // The coloured part lies up to 3 mm behind the cornea, which bends the view towards it.
    const view = vec3(parallaxDirection as unknown as ReturnType<typeof vec3>).toVar();
    const deep = out.div(LIMBUS).pow(2).oneMinus().max(0).mul(2.6).add(0.35);
    const shift = view.xy.div(view.z.max(0.35)).mul(deep).mul(0.75 / 13.2);
    const p = select(out.lessThan(LIMBUS), at.sub(shift), at).toVar();
    const r = p.length().div(LIMBUS).toVar();
    const angle = atan(p.y, p.x);
    const fibre = sin(angle.mul(23).add(sin(angle.mul(7)).mul(3))).mul(sin(angle.mul(41).add(1.3))).mul(0.35).add(0.8);
    const crypts = mx_noise_float(vec3(angle.cos().mul(3), angle.sin().mul(3), r.mul(4))).mul(0.25).add(1);
    const iris = vec3(...look.iris).mul(fibre.mul(crypts)).mul(r.oneMinus().max(0).pow(1.4).mul(1.1).add(0.75))
      .mul(r.smoothstep(0.8, 1.02).mul(0.85).oneMinus()).mul(r.smoothstep(0.26, 0.31)).add(0.002);
    const veins = mx_noise_float(vec3(at.mul(9), 1)).abs().smoothstep(0.0, 0.12).oneMinus().mul(out.smoothstep(0.7, 1.3)).mul(0.35);
    const white = vec3(0.60, 0.545, 0.50).mul(vec3(1, veins.oneMinus(), veins.oneMinus())).mul(vec3(1, out.smoothstep(0.7, 1.4).mul(0.3).oneMinus(), out.smoothstep(0.7, 1.4).mul(0.34).oneMinus()));
    const ball = mix(iris, white, r.smoothstep(0.96, 1.1));
    // Lids and lashes shade the eye. Their edge is known in the head, so undo the turn of the eye.
    const place = at.sin().add(gaze.xy);
    const [ua, ub, la, lb] = look.lids;
    const x2 = place.x.mul(place.x);
    const low = x2.mul(lb).add(la);
    const top = mix(x2.mul(ub).add(ua), low, gaze.z);
    const shade = top.sub(place.y).max(0).div(-0.17).exp().mul(0.75).add(place.y.sub(low).max(0).div(-0.08).exp().mul(0.35)).min(0.92);
    tell('flowShut', shade);
    return ball.mul(shade.mul(0.45).oneMinus());
  });
  m.colorNode = Fn(() => vec4(select(vertexColour.a.greaterThan(0.5), eye(), vertexColour.rgb), 1))();
  m.roughnessNode = mix(float(0.24), float(0.05), vertexColour.a);
  return m;
}

const MAKERS: Record<string, (look: Look, load: TextureSource) => Promise<THREE.Material>> = { skin, cloth, loose: (look, load) => cloth(look, load, true), shoes, hair, 'loose hair': (look, load) => hair(look, load, true), parts };

/** `name` is the material name in the GLB. */
export async function characterMaterial(name: string, look: Look, load: TextureSource): Promise<THREE.Material> {
  const make = MAKERS[name];
  if (!make) throw new Error(`Unknown character material "${name}"`);
  const m = await make(look, load);
  m.name = name;
  return m;
}
