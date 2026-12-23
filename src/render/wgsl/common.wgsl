const PI = 3.14159265359;

struct Frame {
  viewProj: mat4x4f,        // no jitter, for reprojection
  rasterProj: mat4x4f,      // jittered, what the rasteriser used
  invRasterProj: mat4x4f,
  prevViewProj: mat4x4f,
  view: mat4x4f,
  cam: vec3f, time: f32,
  prevCam: vec3f, index: f32,
  sunDir: vec3f, sunCosRadius: f32,
  sunE: vec3f, exposure: f32,
  size: vec2f, invSize: vec2f,
  outSize: vec2f, invOutSize: vec2f,
  jitter: vec2f, tanHalf: vec2f,  // jitter in uv units; tangent of half the rectilinear field of view
  lens: vec4f,                    // see temporal.wgsl
  prevLens: vec4f,
  flags: vec4f,                   // x: ambient occlusion, y: screen-space reflections, z: LOD distance scale of the lens, w: debug view
  mist: vec4f,                    // aerial distance scale, sun azimuth, dt, near plane
}

fn sq(x: f32) -> f32 { return x * x; }
fn luma(c: vec3f) -> f32 { return dot(c, vec3f(.2126, .7152, .0722)); }

fn octEncode(n: vec3f) -> vec2f {
  let p = n.xy / (abs(n.x) + abs(n.y) + abs(n.z));
  let s = select(vec2f(-1.), vec2f(1.), p >= vec2f(0.));
  return select(p, (1. - abs(p.yx)) * s, n.z < 0.);
}
fn octDecode(e: vec2f) -> vec3f {
  var n = vec3f(e, 1. - abs(e.x) - abs(e.y));
  let t = max(-n.z, 0.);
  n = vec3f(n.xy + select(vec2f(t), vec2f(-t), n.xy >= vec2f(0.)), n.z);
  return normalize(n);
}
// Octahedral map with +Y in the middle, matching finish.py.
fn octMapUv(d: vec3f) -> vec2f {
  let p = d.xz / (abs(d.x) + abs(d.y) + abs(d.z));
  let s = select(vec2f(-1.), vec2f(1.), p >= vec2f(0.));
  return select(p, (1. - abs(p.yx)) * s, d.y < 0.) * .5 + .5;
}

fn hash11(p: f32) -> f32 { var x = fract(p * .1031); x *= x + 33.33; x *= x + x; return fract(x); }
fn hash21(p: vec2f) -> f32 { var q = fract(p.xyx * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
fn hash22(p: vec2f) -> vec2f { var q = fract(p.xyx * vec3f(.1031, .1030, .0973)); q += dot(q, q.yzx + 33.33); return fract((q.xx + q.yz) * q.zy); }
// Interleaved gradient noise, walked through time so temporal accumulation sees a low-discrepancy sequence.
fn ign(p: vec2f, frame: f32) -> f32 {
  let q = p + 5.588238 * (frame % 64.);
  return fract(52.9829189 * fract(dot(q, vec2f(.06711056, .00583715))));
}

// Must match lightmap_frame() in pipeline/bake/matlib.py.
fn lightmapFrame(n: vec3f) -> mat2x3f {
  let a = vec3f(-.36, .80, -.48);
  let t0 = vec3f(.8, .36, 0.) / .877268;
  let t = t0 - (a + n) * (dot(n, t0) / (1. + dot(n, a)));
  return mat2x3f(t, cross(n, t));
}

fn worldAt(f: ptr<uniform, Frame>, uv: vec2f, depth: f32) -> vec3f {
  let p = (*f).invRasterProj * vec4f(uv.x * 2. - 1., 1. - uv.y * 2., depth, 1.);
  return p.xyz / p.w;
}
// Reversed infinite projection: depth = near / view distance.
fn viewZ(f: ptr<uniform, Frame>, depth: f32) -> f32 { return (*f).mist.w / max(depth, 1e-9); }
fn projectUv(m: mat4x4f, p: vec3f) -> vec3f {
  let c = m * vec4f(p, 1.);
  return vec3f(c.xy / c.w * vec2f(.5, -.5) + .5, c.w);
}

fn skyUv(d: vec3f) -> vec2f { return vec2f(fract(atan2(d.x, -d.z) / (2. * PI)), sqrt(max(asin(clamp(d.y, -1., 1.)), 0.) / (PI * .5))); }
fn sampleSky(tex: texture_2d<f32>, smp: sampler, d: vec3f) -> vec3f {
  let uv = skyUv(normalize(d));
  return textureSampleLevel(tex, smp, vec2f(uv.x, max(uv.y, .5 / 512.)), 0.).rgb;
}
fn aerial(f: ptr<uniform, Frame>, tex: texture_3d<f32>, smp: sampler, d: vec3f, dist: f32) -> vec4f {
  let az = atan2(d.x, -d.z) - (*f).mist.y;
  let a = abs(fract(az / (2. * PI) + .5) - .5) * 2.;
  let e = clamp(asin(clamp(d.y, -1., 1.)) / radians(30.), -1., 1.);
  let s = sign(e) * sqrt(abs(e)) * .5 + .5;
  let w = sqrt(min(dist, 24000.) / 24000.);
  return textureSampleLevel(tex, smp, vec3f(a, s, w) * (31. / 32.) + .5 / 32., 0.);
}

fn distributionGGX(nh: f32, a: f32) -> f32 { let a2 = a * a; let d = nh * nh * (a2 - 1.) + 1.; return a2 / (PI * d * d); }
fn visibilityGGX(nl: f32, nv: f32, a: f32) -> f32 {
  let a2 = a * a;
  return .5 / max(nl * sqrt(nv * nv * (1. - a2) + a2) + nv * sqrt(nl * nl * (1. - a2) + a2), 1e-5);
}
fn fresnel(f0: vec3f, vh: f32) -> vec3f { return f0 + (vec3f(1.) - f0) * pow(1. - vh, 5.); }
// Karis' analytic fit of the environment BRDF.
fn envBrdf(rough: f32, nv: f32) -> vec2f {
  let r = rough * vec4f(-1., -.0275, -.572, .022) + vec4f(1., .0425, 1.04, -.04);
  let a = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
  return vec2f(-1.04, 1.04) * a + r.zw;
}

// --- Tables of the static world, written by world.ts ---------------------------------------------------------------
struct Cluster {
  sphere: vec4f,
  axis: u32, cut: f32,  // cone of facings: octahedral axis, cosine cutoff (above 1: never cull)
  first: u32,           // first index in the source pool
  info: u32,            // triangles, at most 128 | kind << 8 (0 opaque, 1 coated glass, 2 clear glass) | part << 16
}
struct Part {  // one level of detail of one chunk or prop
  anchor: vec3f, radius: f32,                             // where its distance is measured from, and a sphere around everything
  origin: vec3f, step_: f32,                              // grid of its positions
  uvOrigin: vec2f, uvStep: f32, firstVertex: u32,
  firstCluster: u32, clusters: u32, near: f32, far: f32,  // drawn between these distances; no clusters while it is not loaded
}
struct Instance {  // a chunk, or one copy of a prop
  pos: vec3f, scale: f32,
  turn: vec4f,         // quaternion
  parts: u32,          // first level | number of levels << 24
  look: u32,           // tint / 2, random
  flags: u32,          // 1: a copy, takes its random value from here and varies a little; 2: has a light cube; 4: indoors, where no rain runs down the walls
  layer: u32,          // page of the light atlas
  light: vec4f,        // lightmap coordinate to atlas: scale, offset
  cube: array<u32, 8>, // of a copy: light at its place, rgb9e5 irradiance / pi along +X -X +Y -Y +Z -Z, then sun visibility as a float
                       // of a chunk: the last word holds the bounds of its light tile in cells of the scale map, a byte each
}
fn turn(q: vec4f, v: vec3f) -> vec3f { return v + 2. * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
const LOD_BAND = .07;  // levels dissolve over this share of their switch distance, on both sides

// Probe zones share one texture. Each holds six slabs along z: irradiance / pi arriving along +X -X +Y -Y +Z -Z; alpha is sun
// visibility. The cell table names up to four zones per cell of space, smallest first; 65535 ends the list. Written by light.ts.
struct ProbeZone { lo: vec4f, hi: vec4f, dims: vec4f, slot: vec4f }  // slot: first texel in the shared texture, w: 1 for a room or a stair
struct ProbeZones { origin: vec4f, cells: vec4f, size: vec4f, list: array<ProbeZone, 1000> }  // origin and side of a cell, cells per axis, size of the texture
struct ProbeLight { light: vec3f, sun: f32, inside: f32 }

fn sampleZone(z: ProbeZone, size: vec3f, tex: texture_3d<f32>, smp: sampler, p: vec3f, n: vec3f) -> vec4f {
  let q = saturate((p - z.lo.xyz) / (z.hi.xyz - z.lo.xyz)) * (z.dims.xyz - 1.) + .5;
  let w = n * n;
  let side = select(vec3f(1.), vec3f(0.), n >= vec3f(0.));
  let slab = vec3f(side.x, 2. + side.y, 4. + side.z) * z.dims.z + z.slot.z;
  let xy = q.xy + z.slot.xy;
  let a = textureSampleLevel(tex, smp, vec3f(xy, q.z + slab.x) / size, 0.);
  let b = textureSampleLevel(tex, smp, vec3f(xy, q.z + slab.y) / size, 0.);
  let c = textureSampleLevel(tex, smp, vec3f(xy, q.z + slab.z) / size, 0.);
  return a * w.x + b * w.y + c * w.z;
}
// Light on a surface at p facing n. inside falls to 0 where no zone reaches.
fn sampleProbes(z: ptr<uniform, ProbeZones>, cells: texture_3d<u32>, tex: texture_3d<f32>, smp: sampler, p: vec3f, n: vec3f) -> ProbeLight {
  var sum = vec4f(0.);
  var left = 1.;
  let cell = vec3i(floor((p - (*z).origin.xyz) / (*z).origin.w));
  if (any(cell < vec3i(0)) || any(cell >= vec3i((*z).cells.xyz))) { return ProbeLight(vec3f(0.), 1., 0.); }
  let ids = textureLoad(cells, cell, 0);
  for (var i = 0; i < 4; i++) {
    if (ids[i] == 0xffffu) { break; }
    let zone = (*z).list[ids[i]];
    let d = min(p - zone.lo.xyz, zone.hi.xyz - p);
    let w = saturate(min(d.x, min(d.y, d.z)) / .7 + 1.) * left;
    if (w <= 0.) { continue; }
    sum += sampleZone(zone, (*z).size.xyz, tex, smp, p, n) * w;
    left -= w;
    if (left < .01) { break; }
  }
  let inside = 1. - left;
  let v = sum / max(inside, 1e-4);
  return ProbeLight(v.rgb, v.a, inside);
}
