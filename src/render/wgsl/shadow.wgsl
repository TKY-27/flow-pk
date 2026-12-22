// Sun shadows. Light space is metric: x and y across the light, z towards the sun, stored as 0..1 with 1 nearest the sun.
struct Cascade { center: vec2f, half: f32, zMin: f32, zRange: f32, texel: f32, live: f32, pad: f32 }
struct Shadows {
  right: vec4f,
  up: vec4f,
  cascades: array<Cascade, 7>,  // 0-4 static world, cached; 5-6 moving objects, every frame
}
const STATIC_CASCADES = 5;
const SUN_TAN = .00476;  // tangent of the sun's angular radius

fn lightSpace(s: ptr<uniform, Shadows>, p: vec3f, sun: vec3f) -> vec3f { return vec3f(dot((*s).right.xyz, p), dot((*s).up.xyz, p), dot(sun, p)); }

fn vogel(i: f32, n: f32, turn: f32) -> vec2f {
  let r = sqrt((i + .5) / n);
  let a = i * 2.39996323 + turn;
  return vec2f(cos(a), sin(a)) * r;
}

// Percentage-closer soft shadow with a penumbra that follows the sun's real size. Returns 1 when lit.
fn cascadeLight(s: ptr<uniform, Shadows>, map: texture_depth_2d_array, cmp: sampler_comparison, layer: i32, slot: i32, p: vec3f, n: vec3f, sun: vec3f, turn: f32, taps: i32) -> f32 {
  let c = (*s).cascades[slot];
  let slope = saturate(1. - dot(n, sun));
  let q = lightSpace(s, p + n * c.texel * (1. + 1.5 * slope), sun);
  let uv = (q.xy - c.center) / (2. * c.half) * vec2f(1., -1.) + .5;
  let z = (q.z - c.zMin) / c.zRange;
  let dims = vec2f(textureDimensions(map));
  let toUv = 1. / (2. * c.half);
  let search = max(30. * SUN_TAN, c.texel * 1.5);
  let bias = c.texel * (.6 + 1.5 * slope) / c.zRange;
  var sum = 0.;
  var hits = 0.;
  let few = max(6, taps / 2);
  for (var i = 0; i < few; i++) {
    // The first look goes straight to the sun: a hand or a rail is smaller than the distance between the others.
    let o = select(vogel(f32(i), f32(few), turn), vec2f(0.), i == 0);
    let d = textureLoad(map, vec2i((uv + o * search * toUv) * dims), layer, 0);
    if (d > z + bias) { sum += d; hits += 1.; }
  }
  if (hits == 0.) { return 1.; }
  let gap = (sum / hits - z) * c.zRange;
  let radius = max(gap * SUN_TAN, c.texel * .75);
  var lit = 0.;
  for (var i = 0; i < taps; i++) {
    let o = vogel(f32(i), f32(taps), turn) * radius;
    // Tilt the comparison plane with the surface so wide penumbras do not shadow themselves.
    let nl = max(dot(n, sun), .15);
    let tilt = -(dot((*s).right.xyz, n) * o.x + dot((*s).up.xyz, n) * o.y) / nl / c.zRange;
    lit += textureSampleCompareLevel(map, cmp, uv + o * toUv * vec2f(1., -1.), layer, z + bias + clamp(tilt, -radius * 3. / c.zRange, radius * 3. / c.zRange));
  }
  return lit / f32(taps);
}

fn covers(s: ptr<uniform, Shadows>, slot: i32, q: vec3f) -> bool {
  let c = (*s).cascades[slot];
  let d = abs(q.xy - c.center);
  return c.live > 0. && max(d.x, d.y) < c.half - .3 - c.texel * 3.;
}
