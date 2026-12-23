// Static world: one vertex layout, one uber-material, G-buffer output.
struct Material {
  tile: f32,       // repeats per metre
  layer: f32,      // index inside its array
  family: f32,     // 0: 2048 array, 1: 1024 array
  flags: f32,      // 1 stochastic tiling, 2 metal mask in alpha, 4 tinted, 8 thin: light passes through
  metal: f32,
  streak: f32,     // how strongly dirt shows
  detail: f32,     // layer of the close-range array, -1 none
  relief: f32,     // layer of the relief array, -1 none
  depth: f32,      // relief depth in metres
  detailScale: f32,  // repeats per metre of the close-range layer
  tintFirst: f32,
  tintCount: f32,
}

@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var aniso: sampler;
@group(0) @binding(2) var smooth_: sampler;
@group(0) @binding(3) var<storage, read> materials: array<Material>;
@group(0) @binding(4) var albedoA: texture_2d_array<f32>;
@group(0) @binding(5) var normalA: texture_2d_array<f32>;
@group(0) @binding(6) var surfaceA: texture_2d_array<f32>;
@group(0) @binding(7) var albedoB: texture_2d_array<f32>;
@group(0) @binding(8) var normalB: texture_2d_array<f32>;
@group(0) @binding(9) var surfaceB: texture_2d_array<f32>;
@group(0) @binding(10) var noise: texture_2d<f32>;
@group(0) @binding(11) var lightmaps: texture_2d_array<f32>;
@group(0) @binding(12) var lightDirs: texture_2d_array<f32>;
@group(0) @binding(13) var<storage, read> lightScale: array<vec4f>;
@group(0) @binding(14) var<uniform> zones: ProbeZones;
@group(0) @binding(15) var probes: texture_3d<f32>;
@group(0) @binding(16) var details: texture_2d_array<f32>;
@group(0) @binding(17) var detailTones: texture_2d_array<f32>;
@group(0) @binding(18) var reliefs: texture_2d_array<f32>;
@group(0) @binding(19) var decalColor: texture_2d_array<f32>;
@group(0) @binding(20) var decalSurface: texture_2d_array<f32>;
@group(0) @binding(21) var<storage, read> decals: array<Decal>;
@group(0) @binding(22) var<storage, read> tints: array<vec4f>;
@group(0) @binding(23) var lightPeak: texture_2d_array<f32>;
@group(0) @binding(24) var leafColor: texture_2d_array<f32>;
@group(0) @binding(25) var leafNormal: texture_2d_array<f32>;
@group(0) @binding(26) var leafSurface: texture_2d_array<f32>;
@group(0) @binding(28) var zoneCells: texture_3d<u32>;
@group(0) @binding(27) var<storage, read> cards: array<Decal>;  // pos: stem; up.w: random, or -1 for a stretched panel such as netting, which neither thins out nor sways
struct Decal { pos: vec4f, right: vec4f, up: vec4f, rect: vec4f }  // w: width, height, opacity + 2 x atlas page

struct VOut {
  @builtin(position) clip: vec4f,
  @location(0) pos: vec3f,
  @location(1) normal: vec3f,
  @location(2) uv: vec2f,
  @location(3) uv1: vec2f,
  @location(4) color: vec4f,
  @location(5) @interpolate(flat, either) ids: vec4u,  // material, light page, part, instance
}
struct GBuffer {
  @location(0) albedo: vec4f,    // sqrt(albedo or F0), a: metalness
  @location(1) normal: vec4f,    // octahedral normal, roughness, class (0 lightmapped, 1 emissive glass, 2 dynamic, 3 dynamic skin or cloth)
  @location(2) light: vec4f,     // irradiance / pi, or emitted radiance for glass
  @location(3) extra: vec4f,     // baked sun visibility, micro occlusion, micro sun visibility inside relief, light passed through thin sheets
}

const GLASS_FACADE = 28u;  // its colour channels hold room data
const SHEET_CLOTH = 44u;   // hangs on a line: red is how far it swings, 0 at the line, 1 at 1.2 m below it

@vertex fn vs(@builtin(vertex_index) index: u32) -> VOut {
  let c = corner(index);
  var o: VOut;
  o.pos = c.pos;
  o.normal = cornerNormal(c);
  o.uv = cornerUv(c);
  o.uv1 = cornerLightUv(c);
  o.color = cornerColor(c);
  o.ids = vec4u(cornerMaterial(c), gInstances[c.instance].layer, c.part, c.instance);
  if (o.ids.x == SHEET_CLOTH) {
    // At most 7 cm; pack.ts gives the culling bounds of this material that much room.
    let gust = .5 + .5 * sin(F.time * .37 + c.pos.x * .11 + c.pos.z * .07);
    let a = F.time * 1.9 + c.pos.x * 1.3 + c.pos.z * 1.7;
    o.pos += vec3f(sin(a), .12 * sin(a * 1.7), cos(a * .83)) * o.color.r * o.color.r * (.012 + .05 * gust);
    o.color.r = 0.;
  }
  o.clip = F.rasterProj * vec4f(o.pos, 1.);
  // Houses that share a wall and windows painted on one lie in the same plane, sixty thousand square metres of them. By material, then by
  // element, always the same one is a hair nearer, so the two do not take turns. At most 0.05 %, which `hidden` and the decals allow for.
  o.clip.z *= 1. + (f32(cornerMaterial(c)) + cornerColor(c).z) * 1.2e-5;
  if ((gInstances[c.instance].flags & 1u) != 0u && o.ids.x != GLASS_FACADE) {
    let r = f32(gInstances[c.instance].look >> 24u) / 255.;
    o.color.b = r;
    o.color.g = saturate(o.color.g + (fract(r * 7.31) - .5) * .2);  // no two copies are equally dirty
  }
  return o;
}

struct Texels { albedo: vec3f, mask: f32, normal: vec2f, rough: f32, sun: f32 }

fn fetch(m: Material, uv: vec2f, dx: vec2f, dy: vec2f) -> Texels {
  var t: Texels;
  let l = u32(m.layer);
  var a: vec4f; var n: vec4f; var s: vec4f;
  if (m.family < .5) {
    a = textureSampleGrad(albedoA, aniso, uv, l, dx, dy);
    n = textureSampleGrad(normalA, aniso, uv, l, dx, dy);
    s = textureSampleGrad(surfaceA, aniso, uv, l, dx, dy);
  } else {
    a = textureSampleGrad(albedoB, aniso, uv, l, dx, dy);
    n = textureSampleGrad(normalB, aniso, uv, l, dx, dy);
    s = textureSampleGrad(surfaceB, aniso, uv, l, dx, dy);
  }
  t.albedo = a.rgb * a.rgb;
  t.normal = n.xy * 2. - 1.;
  t.rough = s.x;
  t.mask = s.y;
  t.sun = 1.;
  return t;
}

// Parallax: marches the view ray, then the sun ray, through the height map. Directions are in texture units per unit of depth.
struct Rays { view: vec2f, sun: vec2f, strength: f32, turn: f32 }
fn height(m: Material, uv: vec2f, lod: f32) -> f32 { return textureSampleLevel(reliefs, aniso, uv, u32(m.relief), lod).x; }
fn fetchRelief(m: Material, uv: vec2f, dx: vec2f, dy: vec2f, r: Rays) -> Texels {
  if (r.strength <= 0.) { return fetch(m, uv, dx, dy); }
  let lod = max(0., .5 * log2(max(dot(dx, dx), dot(dy, dy)) * 2048. * 2048.));
  let steps = 14.;
  let step_ = 1. / steps;
  var depth = 0.;
  var last = 0.;
  var gap = 0.;
  for (var i = 0.; i <= steps; i += 1.) {
    depth = (i + r.turn * .6) * step_;
    let h = 1. - height(m, uv + r.view * depth, lod);
    if (h <= depth) {
      let now = depth - h;
      depth = mix(depth, last, now / max(now + gap, 1e-4));
      break;
    }
    gap = h - depth;
    last = depth;
  }
  depth = min(depth, 1.);
  let q = uv + r.view * depth * r.strength;
  var t = fetch(m, q, dx, dy);
  var lit = 1.;
  for (var i = 1.; i <= 6.; i += 1.) {
    let up = depth * (i - .4 + r.turn * .5) / 6.;
    lit = min(lit, 1. - saturate((height(m, q + r.sun * up, lod) - (1. - depth + up)) * 9.));
  }
  t.sun = mix(1., lit, r.strength);
  // Light reaches the gaps between stones from a narrower part of the sky.
  t.mask *= mix(1., 1. - .6 * depth * depth, r.strength);
  return t;
}

// Two virtual copies of the texture, shifted by a random offset per region of a slow noise, crossfaded where regions meet.
fn fetchStochastic(m: Material, uv: vec2f, dx: vec2f, dy: vec2f, seed: f32, r: Rays) -> Texels {
  let k = textureSampleLevel(noise, aniso, uv * .19 + seed, 0.).x * 11.;
  let i = floor(k);
  let f = smoothstep(.25, .75, fract(k));
  let ua = uv + hash22(vec2f(i, 3.7));
  let ub = uv + hash22(vec2f(i + 1., 3.7));
  if (f <= 0.) { return fetchRelief(m, ua, dx, dy, r); }
  if (f >= 1.) { return fetchRelief(m, ub, dx, dy, r); }
  let a = fetchRelief(m, ua, dx, dy, r);
  let b = fetchRelief(m, ub, dx, dy, r);
  let w = smoothstep(.0, 1., f + .35 * (luma(b.albedo) - luma(a.albedo)) * f * (1. - f) * 4.);
  return Texels(mix(a.albedo, b.albedo, w), mix(a.mask, b.mask, w), mix(a.normal, b.normal, w), mix(a.rough, b.rough, w), mix(a.sun, b.sun, w));
}

// Tokuyoshi and Kaplanyan 2019: widen the lobe by the normal's change across the pixel.
fn filterRoughness(rough: f32, n: vec3f, dnx: vec3f, dny: vec3f) -> f32 {
  let variance = .25 * (dot(dnx, dnx) + dot(dny, dny));
  let a = rough * rough;
  return sqrt(sqrt(saturate(a * a + min(2. * variance, .18))));
}

fn encode(albedo: vec3f, metal: f32, n: vec3f, rough: f32, class_: f32, light: vec3f, sun: f32, ao: f32, micro: f32, thin: f32) -> GBuffer {
  var g: GBuffer;
  g.albedo = vec4f(sqrt(saturate(albedo)), metal);
  g.normal = vec4f(octEncode(n) * .5 + .5, rough, class_ / 3.);
  g.light = vec4f(light, 1.);
  g.extra = vec4f(sun, ao, micro, thin);
  return g;
}

fn rgb9e5(w: u32) -> vec3f { return vec3f(f32(w & 511u), f32((w >> 9u) & 511u), f32((w >> 18u) & 511u)) * exp2(f32(w >> 27u) - 24.); }

// Whether a point lies in a room or a stair, by the probe zones. Their boxes end at the probes, some way before the walls.
fn indoors(p: vec3f) -> f32 {
  let cell = vec3i(floor((p - zones.origin.xyz) / zones.origin.w));
  if (any(cell < vec3i(0)) || any(cell >= vec3i(zones.cells.xyz))) { return 0.; }
  let ids = textureLoad(zoneCells, cell, 0);
  var w = 0.;
  for (var i = 0; i < 4 && ids[i] != 0xffffu; i++) {
    let zone = &zones.list[ids[i]];
    let d = min(p - (*zone).lo.xyz, (*zone).hi.xyz - p);
    w = max(w, (*zone).slot.w * saturate(min(d.x, min(d.y, d.z)) * 4. + 3.));
  }
  return w;
}

struct Baked { e: vec3f, dir: vec2f, sun: f32 }
fn baked(p: vec3f, n: vec3f, uv1: vec2f, layer: u32, instance: u32) -> Baked {
  if (uv1.x + uv1.y <= 0.) {
    let q = p + n * .25;
    let v = sampleProbes(&zones, zoneCells, probes, smooth_, q, n);
    var far = vec4f(lightScale[1].rgb * (.62 + .38 * n.y) + lightScale[2].rgb * (.5 - .5 * n.y), 1.);
    if ((gInstances[instance].flags & 2u) != 0u) {
      let side = select(vec3u(0u), vec3u(1u), n < vec3f(0.));
      far = vec4f(rgb9e5(gInstances[instance].cube[side.x]) * n.x * n.x + rgb9e5(gInstances[instance].cube[2u + side.y]) * n.y * n.y
                + rgb9e5(gInstances[instance].cube[4u + side.z]) * n.z * n.z, bitcast<f32>(gInstances[instance].cube[6]));
    }
    let all = mix(far, vec4f(v.light, v.sun), v.inside);
    return Baked(all.rgb, vec2f(0.), all.a);
  }
  let l = textureSampleLevel(lightmaps, smooth_, uv1, layer, 0.).rgb;
  let d = textureSampleLevel(lightDirs, smooth_, uv1, layer, 0.).rgb;
  // The scale belongs to this tile alone: keep between the centres of its outer cells, as finish.py does.
  let t = gInstances[instance].cube[7];
  let q = clamp(uv1 * 128., vec2f(f32(t & 255u), f32((t >> 8u) & 255u)) + .5, vec2f(f32((t >> 16u) & 255u), f32(t >> 24u)) - .5) / 128.;
  // Lamps are on indoors at two in the afternoon. The bake knows only the sun and the sky; see LAMPS in light.ts.
  let lamps = vec3f(.0125, .0115, .0098) * max(indoors(p + n * .25), select(0., 1., (gInstances[instance].flags & 4u) != 0u));
  var e = l * l * textureSampleLevel(lightPeak, smooth_, q, layer, 0.).x + lamps;
  // Faces that touch their neighbour got no light in the bake, and the texels beside them a share of that. What the air in front of
  // them holds is known from the probes: a wall is a third as bright at least.
  let sky = lightScale[1].rgb * (.62 + .38 * n.y) + lightScale[2].rgb * (.5 - .5 * n.y);
  if (luma(e) < .3 * luma(sky)) {
    let q = p + n * .6;
    let v = sampleProbes(&zones, zoneCells, probes, smooth_, q, n);
    e = max(e, mix(sky * .1, v.light * .4, v.inside));
  }
  return Baked(e, (d.xy - .5) * 3., d.z);
}

@fragment fn fs(v: VOut) -> GBuffer { return surface(v); }

// Between two levels: both are drawn, and one dither pattern gives each pixel to exactly one of them.
fn gone(v: VOut) -> bool {
  let it = &gInstances[v.ids.w];
  let d = distance(F.cam, (*it).pos + turn((*it).turn, gParts[v.ids.z].anchor) * (*it).scale) * F.flags.z;
  let near = gParts[v.ids.z].near;
  let pattern = ign(v.clip.xy, F.index);
  let coming = select(1., saturate((d / max(near, 1.) - 1. + LOD_BAND) / (2. * LOD_BAND)), near > 0.);
  return pattern >= coming || pattern < saturate((d / max(gParts[v.ids.z].far, 1.) - 1. + LOD_BAND) / (2. * LOD_BAND));
}
@fragment fn fsDissolve(v: VOut) -> GBuffer {
  let g = surface(v);
  if (gone(v)) { discard; }
  return g;
}
@fragment fn fsGlassDissolve(v: VOut) -> GBuffer {
  let g = coated(v);
  if (gone(v)) { discard; }
  return g;
}

fn surface(v: VOut) -> GBuffer {
  let m = materials[v.ids.x];
  let N = normalize(v.normal);
  let flags = u32(m.flags);
  let uv = v.uv * m.tile;
  let dx = dpdx(uv);
  let dy = dpdy(uv);
  let dpx = dpdx(v.pos);
  let dpy = dpdy(v.pos);

  // Tangent frame from the UV gradient. T and B are unit vectors along increasing u and v.
  let r1 = cross(dpy, N);
  let r2 = cross(N, dpx);
  let duv1 = dpdx(v.uv);
  let duv2 = dpdy(v.uv);
  var T = r1 * duv1.x + r2 * duv2.x;
  var B = r1 * duv1.y + r2 * duv2.y;
  let inv = inverseSqrt(max(max(dot(T, T), dot(B, B)), 1e-24));
  T *= inv;
  B *= inv;

  let toCam = F.cam - v.pos;
  let dist = length(toCam);
  let V = toCam / dist;
  var rays: Rays;
  if (m.relief >= 0.) {
    let k = m.depth * m.tile;
    rays.view = -vec2f(dot(V, T), dot(V, B)) / max(dot(V, N), .12) * k;
    rays.sun = vec2f(dot(F.sunDir, T), dot(F.sunDir, B)) / max(dot(F.sunDir, N), .15) * k;
    rays.strength = saturate(2. - dist / 9.);
    rays.turn = ign(v.clip.xy, F.index);
  }
  var t: Texels;
  if ((flags & 1u) != 0u) { t = fetchStochastic(m, uv, dx, dy, v.color.b * 7., rays); } else { t = fetchRelief(m, uv, dx, dy, rays); }

  // Large slow variation breaks up what tiling is left; nothing in a city is one flat colour for ten metres.
  let wide = textureSampleLevel(noise, aniso, v.uv * .021 + v.color.b * 3., 0.).x + textureSampleLevel(noise, aniso, v.uv.yx * .073, 0.).y - 1.;
  var albedo = t.albedo * (1. + .10 * wide);
  if ((gInstances[v.ids.w].flags & 1u) != 0u) {
    let look = unpack4x8unorm(gInstances[v.ids.w].look);
    albedo *= look.rgb * (255. / 128.) * (.95 + .1 * fract(look.a * 3.7));
  }
  if (m.tintCount > 0.) { albedo *= tints[u32(m.tintFirst + min(floor(v.color.b * m.tintCount), m.tintCount - 1.))].rgb; }
  var rough = t.rough + .05 * wide;
  var nxy = t.normal;
  let close = saturate(2.2 - dist / 1.8);
  if (m.detail >= 0. && close > 0.) {
    let k = m.detailScale;
    let q = v.uv * k;
    let n2 = textureSampleGrad(details, aniso, q, u32(m.detail), duv1 * k, duv2 * k).xy * 2. - 1.;
    let tone = textureSampleGrad(detailTones, aniso, q, u32(m.detail), duv1 * k, duv2 * k).xy * 2. - 1.;
    nxy += n2 * close;
    albedo *= 1. + tone.x * close * .8;
    rough += tone.y * close * .5;
  }

  // Dirt: thin vertical runs on walls, blotches and ponding on flat surfaces, amount from the vertex channel.
  let wall = saturate(1. - abs(N.y) * 1.4) * f32((gInstances[v.ids.w].flags & 4u) == 0u);  // no rain runs down a wall indoors
  let run = textureSampleLevel(noise, aniso, vec2f(v.uv.x * .83, v.uv.y * .017) + v.color.b, 0.).x * .45 + textureSampleLevel(noise, aniso, vec2f(v.uv.x * 3.7, v.uv.y * .031), 0.).y * .35
          + textureSampleLevel(noise, aniso, v.uv * vec2f(1.3, .9), 0.).x * .2;
  let blot = textureSampleLevel(noise, aniso, v.uv * .11, 0.).x * .5 + textureSampleLevel(noise, aniso, v.uv * .53, 0.).y * .3 + textureSampleLevel(noise, aniso, v.uv * 2.1, 0.).x * .2;
  let pattern = mix(blot, run, wall);
  let dirt = smoothstep(.72 - v.color.g * .42, 1.08 - v.color.g * .42, pattern + .12 * (1. - t.mask)) * saturate(v.color.g * 1.3) * m.streak * select(1., .3, (gInstances[v.ids.w].flags & 4u) != 0u);
  albedo *= mix(vec3f(1.), vec3f(.55, .51, .455), dirt * .62);
  rough = mix(rough, .93, dirt * .5);
  // Edges: worn and chalky where the bevel catches hands and weather.
  let wear = saturate(v.color.r * 1.4 - .9 * textureSampleLevel(noise, aniso, v.uv * 1.7, 0.).x);
  albedo = mix(albedo, albedo * vec3f(.86, .83, .79), wear * .5);

  let nz = sqrt(saturate(1. - dot(nxy, nxy)));
  let n = normalize(T * nxy.x + B * nxy.y + N * nz);
  // The mapped normal, not the geometric one: spangle and grain that change within a pixel must widen the highlight.
  rough = filterRoughness(clamp(rough, .04, 1.), n, dpdx(n), dpdy(n));

  let metal = select(m.metal, m.metal * t.mask, (flags & 2u) != 0u);
  let micro = select(t.mask, 1., (flags & 2u) != 0u) * mix(1., v.color.a, select(.6, 1., v.uv1.x + v.uv1.y <= 0.));  // a lightmap holds most of the occlusion already
  let b = baked(v.pos, N, v.uv1, v.ids.y, v.ids.w);
  let tb = lightmapFrame(N);
  let shape = clamp(dot(N, n) + dot(b.dir, vec2f(dot(tb[0], n), dot(tb[1], n))), .08, 2.2);
  var light = b.e * shape;
  // The target keeps five to six bits of mantissa. A step of noise hides that, and temporal accumulation averages it away.
  light *= 1. + (vec3f(ign(v.clip.xy, F.index), ign(v.clip.yx + 17., F.index), ign(v.clip.xy + 41., F.index)) - .5) * vec3f(.016, .016, .032);
  // Debug views that separate the terms of indirect light, so a blotch can be traced to one of them.
  let view = u32(F.flags.w);
  if (view == 8u) { light = b.e; } else if (view == 9u) { light = vec3f(shape * .5); } else if (view == 10u) { light = albedo / max(t.albedo, vec3f(.01)) * .7; }
  return encode(albedo, metal, n, rough, 0., light, b.sun, micro, t.sun, select(0., .45, (flags & 8u) != 0u));
}

// --- Coated curtain-wall and window glass --------------------------------------------------------
fn boxRoom(p: vec3f, d: vec3f, size: vec3f) -> vec4f {  // distance and which face: 0 x, 1 floor, 2 ceiling, 3 back
  let inv = 1. / select(d, vec3f(1e-5), abs(d) < vec3f(1e-5));
  let t = max((vec3f(0.) - p) * inv, (size - p) * inv);
  let near = min(t.x, min(t.y, t.z));
  var face = 0.;
  if (near == t.y) { face = select(2., 1., d.y < 0.); } else if (near == t.z) { face = 3.; }
  return vec4f(near, face, 0., 0.);
}

fn interior(uv: vec2f, V: vec3f, T: vec3f, B: vec3f, N: vec3f, storey: f32, width: f32, id: f32, daylight: vec3f, sunlit: f32, px: f32) -> vec3f {
  let cell = vec2f(floor(uv.x / width), floor(uv.y / storey));
  let r = hash22(cell + id * 57.3 + vec2f(3.1, 7.7));
  let r2 = hash22(cell * 1.7 + id * 91.1);
  let size = vec3f(width, storey - .35, width * (1. + 1.3 * r.x));
  let p = vec3f(uv.x - cell.x * width, min(uv.y - cell.y * storey, size.y - .02), 0.);
  let d = vec3f(-dot(V, T), -dot(V, B), max(dot(V, N), .02));
  let hit = boxRoom(p, d, size);
  let q = p + d * hit.x;
  let L = vec3f(dot(F.sunDir, T), dot(F.sunDir, B), dot(F.sunDir, N));  // sun in facade space, z outwards

  // Blind or curtain just behind the glass on some windows.
  let drop = select(0., size.y * (.15 + .8 * r2.x), r2.y < .38);
  let sheet = p + d * (.12 / d.z);
  if (size.y - sheet.y < drop && sheet.x > 0. && sheet.x < width) {
    let fold = .82 + .18 * sin(sheet.x * 38. + 3. * sin(sheet.x * 5. + id * 9.)) * saturate(1. - px * 30.);
    let slat = .9 + .1 * smoothstep(.2, .5, abs(fract(sheet.y * 20.) - .5)) * saturate(1. - px * 40.);
    let cloth = mix(vec3f(.62, .60, .55), vec3f(.50, .52, .53), r.y) * select(slat, fold, r.x > .5);
    return cloth * (daylight * .55 + F.sunE / PI * max(L.z, 0.) * sunlit * .45);
  }

  let tone = mix(vec3f(.56, .54, .50), vec3f(.44, .47, .50), r.x);
  var surface = tone;
  if (hit.y == 1.) { surface = mix(vec3f(.23, .15, .09), vec3f(.13, .14, .16), step(.5, r.y)); }
  if (hit.y == 2.) { surface = vec3f(.62); }
  if (hit.y == 3.) {  // door, shelves or a picture on the back wall
    let g = q.xy / vec2f(width, size.y);
    if (abs(g.x - .25 - .5 * r2.x) < .13 && g.y < .78) { surface *= mix(vec3f(.35, .25, .18), vec3f(.5), r2.y); }
    if (abs(g.x - .8 + .55 * r2.y) < .12 && abs(g.y - .6) < .12) { surface *= .45; }
  }
  // Daylight falls off with depth; the sky side of the room is brighter.
  let depth = q.z;
  var light = daylight * (.55 / (1. + sq(depth / 1.5)) + .05) * (.75 + .25 * step(hit.y, 1.5));
  // A sun patch: does the ray from this point back to the sun leave through the window opening?
  if (L.z > .02 && sunlit > 0.) {
    let w = q + L * vec3f(1., 1., 1.) * (depth / L.z);
    let head = size.y * .92 - drop;
    let open = smoothstep(-.02, .03, w.x - .05) * smoothstep(-.02, .03, width - .05 - w.x) * smoothstep(-.02, .03, w.y - .9) * smoothstep(-.02, .03, head - w.y);
    let nl = select(select(select(L.z, 0., hit.y == 3.), L.y, hit.y == 1.), abs(L.x), hit.y == 0.);
    light += F.sunE / PI * open * max(nl, 0.) * .55 * sunlit;
  }
  var c = surface * light;
  // A desk or sofa line: one dark card part of the way in.
  let card = size.z * (.3 + .4 * r2.x);
  let k = p + d * (card / d.z);
  let top = .62 + .5 * hash21(vec2f(floor(k.x * 1.7), id * 31. + cell.x));
  if (card / d.z < hit.x && k.y < top && k.y > .0 && k.x > 0. && k.x < width) {
    c = mix(vec3f(.10, .08, .065), vec3f(.20, .21, .22), hash21(vec2f(floor(k.x * 1.7), 4.))) * daylight * (.5 / (1. + sq(card / 1.5)) + .04);
  }
  if (hit.y == 2. && r.y > .72) {  // some offices have the lights on
    let g = abs(fract(q.xz / vec2f(1.5, 1.8)) - .5);
    c += vec3f(1., .93, .82) * .35 * step(g.x, .1) * step(g.y, .32);
  }
  return c;
}

@fragment fn fsGlass(v: VOut) -> GBuffer { return coated(v); }

fn coated(v: VOut) -> GBuffer {
  let N = normalize(v.normal);
  let V = normalize(F.cam - v.pos);
  let px = length(fwidth(v.uv));
  let up = select(vec3f(0., 1., 0.), vec3f(0., 0., -1.), abs(N.y) > .9);
  let T = normalize(cross(up, N));
  let B = cross(N, T);
  let storey = v.color.r * 8.;
  let width = max(v.color.g * 16., 1.);

  // Pane waviness: every pane sits a little out of plane and bows, plus the slow ripple of heat-treated glass.
  let pane = floor(v.uv / vec2f(1.5, max(storey, 1.)) + .001);
  let q = fract(v.uv / vec2f(1.5, max(storey, 1.)) + .001) * 2. - 1.;
  let h = hash22(pane + v.color.b * 71.);
  let h2 = hash22(pane * 3.1 + v.color.b * 13.);
  let ripple = textureSampleLevel(noise, aniso, v.uv * vec2f(.05, .08) + h, 4.5).xy - .5;  // a coarse mip: glass bends slowly
  let bend = (h - .5) * .009 + q * (.0035 + .006 * h2.x) * sign(h2.y - .3) + ripple * .012;
  let n = normalize(N + T * bend.x + B * bend.y);
  let rough = filterRoughness(.045, n, dpdx(N), dpdy(N));

  let b = baked(v.pos, N, v.uv1, v.ids.y, v.ids.w);
  let dirt = textureSampleLevel(noise, aniso, v.uv * vec2f(.6, .09), 0.).x;
  let nv = saturate(dot(n, V));
  let spandrel = v.color.r > .99;  // opaque back-painted panel between floors
  var inside = vec3f(.022, .026, .031) * (b.e * 2. + F.sunE / PI * b.sun * saturate(dot(N, F.sunDir)));
  if (!spandrel) {
    let trans = vec3f(.44, .48, .47) * (1. - pow(1. - nv, 4.));
    inside = interior(v.uv, V, T, B, N, storey, width, v.color.b, b.e, b.sun, px) * trans;
  }
  inside += (b.e + F.sunE / PI * b.sun * saturate(dot(N, F.sunDir))) * .02 * dirt;  // film of dust
  return encode(vec3f(.175, .19, .20), 1., n, rough, 1., inside, b.sun, 1., 1., 0.);
}

// --- Decals: stains, repairs and leaks painted over the surface below, which keeps its own light --------------------
struct DecalOut { @builtin(position) clip: vec4f, @location(0) uv: vec2f, @location(1) @interpolate(flat) look: vec2f }
@vertex fn vsDecal(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> DecalOut {
  let d = decals[k];
  let corner = vec2f(f32(i & 1u), f32((i >> 1u) & 1u));
  let c = corner - .5;
  // Stains fade out early; signs stay until they are a few pixels wide.
  let gone = distance(F.cam, d.pos.xyz) * F.flags.z / (select(22., 110., d.up.w >= 2.) * max(d.pos.w, d.right.w));
  let normal = cross(d.right.xyz, d.up.xyz);
  let p = d.pos.xyz + d.right.xyz * c.x * d.pos.w + d.up.xyz * c.y * d.right.w + normal * .0025;
  var o: DecalOut;
  o.clip = F.rasterProj * vec4f(p, 1.);
  o.clip.z *= 1.0008;  // towards the camera, in proportion to distance
  if (gone > 2.) { o.clip = vec4f(0., 0., -1., 1.); }
  o.uv = d.rect.xy + corner * d.rect.zw;
  let page = floor(d.up.w * .5);
  o.look = vec2f((d.up.w - 2. * page) * saturate(2. - gone), page);
  return o;
}
struct DecalTargets { @location(0) albedo: vec4f, @location(1) normal: vec4f }
@fragment fn fsDecal(v: DecalOut) -> DecalTargets {
  let c = textureSample(decalColor, aniso, v.uv, u32(v.look.y));
  let s = textureSample(decalSurface, aniso, v.uv, u32(v.look.y));
  let a = s.y * v.look.x;
  var o: DecalTargets;
  o.albedo = vec4f(c.rgb, a);
  o.normal = vec4f(0., 0., s.x, a);
  return o;
}

// --- Leaf cards: two-sided, alpha-tested, lit by the probe volume, with light passing through ------------------------
struct CardOut { @builtin(position) clip: vec4f, @location(0) pos: vec3f, @location(1) uv: vec2f, @location(2) @interpolate(flat) normal: vec3f, @location(3) @interpolate(flat) right: vec3f, @location(4) @interpolate(flat) look: vec2f }
@vertex fn vsCard(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> CardOut {
  let d = cards[k];
  let corner = vec2f(f32(i & 1u), f32((i >> 1u) & 1u));
  // Far trees keep fewer, larger cards, so the crown holds its density at a fraction of the cost.
  let far = distance(F.cam, d.pos.xyz) * F.flags.z / 45.;
  let rigid = d.up.w < 0.;
  let kept = select(clamp(1. / max(far, 1.), .12, 1.), 1., rigid);
  var o: CardOut;
  if (d.up.w > kept) { o.clip = vec4f(0., 0., -1., 1.); return o; }
  let grow = inverseSqrt(kept);
  let sway = select(.012, 0., rigid) * corner.y * vec3f(sin(F.time * 1.7 + d.pos.x * 2.1 + d.up.w * 9.), 0., cos(F.time * 1.3 + d.pos.z * 1.9 + d.up.w * 7.));
  let p = d.pos.xyz + d.right.xyz * (corner.x - .5) * d.pos.w * grow + d.up.xyz * corner.y * d.right.w * grow + sway;
  o.clip = F.rasterProj * vec4f(p, 1.);
  o.pos = p;
  o.uv = d.rect.xy + corner * d.rect.zw;
  o.normal = cross(d.right.xyz, d.up.xyz);
  o.right = d.right.xyz;
  o.look = vec2f(select(d.up.w, .5, rigid), f32(rigid));
  return o;
}
@fragment fn fsCard(v: CardOut, @builtin(front_facing) front: bool) -> GBuffer {
  let c = textureSample(leafColor, aniso, v.uv, 0u);
  let s = textureSample(leafSurface, aniso, v.uv, 0u);
  let t = textureSample(leafNormal, aniso, v.uv, 0u).xy * 2. - 1.;
  // Coverage sharpened to about a pixel; the rest dithers and temporal accumulation smooths it.
  let sharp = saturate((s.y - .5) / max(fwidth(s.y), .06) + .5);
  let N = select(-v.normal, v.normal, front);
  let up = cross(N, v.right);
  let n = normalize(v.right * t.x + up * t.y + N * sqrt(saturate(1. - dot(t, t))));
  let b = baked(v.pos, n, vec2f(0.), 0u, 0u);
  // A net that is half open stays half open.
  let turn_ = ign(v.clip.xy, F.index);
  if (select(sharp - .15 - .7 * turn_, s.y - turn_, v.look.y > .5) < 0.) { discard; }
  let albedo = c.rgb * c.rgb * (.82 + .36 * v.look.x);
  return encode(albedo, 0., n, max(s.x, .35), 0., b.e, b.sun, .8, 1., .5);
}
