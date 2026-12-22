// Things you can see through, drawn over the lit image: clear glass, dust, chips, sparks, foam and smoke.
@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var cmp: sampler_comparison;
@group(0) @binding(3) var<uniform> P: Probes;
@group(0) @binding(4) var maps: texture_2d_array<f32>;
@group(0) @binding(5) var<uniform> zones: ProbeZones;
@group(0) @binding(6) var probes: texture_3d<f32>;
@group(0) @binding(7) var<uniform> S: Shadows;
@group(0) @binding(8) var staticMap: texture_depth_2d_array;
@group(0) @binding(9) var noise: texture_2d<f32>;
@group(0) @binding(10) var<storage, read> ambient: array<vec4f>;
@group(0) @binding(11) var depthTex: texture_depth_2d;
@group(0) @binding(12) var air: texture_3d<f32>;
@group(0) @binding(13) var<storage, read> particles: array<Particle>;
@group(0) @binding(14) var zoneCells: texture_3d<u32>;
@group(0) @binding(15) var mapCells: texture_3d<u32>;

struct Particle {
  pos: vec3f, size: f32,
  axis: vec3f, stretch: f32,   // motion direction and how far the sprite is drawn out along it
  color: vec3f, alpha: f32,
  seed: f32, turn: f32, kind: f32, glow: f32,  // kind 0 soft puff, 1 hard chip, 2 spark
}

fn ambientAt(p: vec3f, n: vec3f) -> vec4f {
  let v = sampleProbes(&zones, zoneCells, probes, smp, p, n);
  return vec4f(mix(ambient[1].rgb * (.62 + .38 * n.y) + ambient[2].rgb * (.5 - .5 * n.y), v.light, v.inside), mix(1., v.sun, v.inside));
}
fn sunAt(p: vec3f, fallback: f32) -> f32 {
  let q = lightSpace(&S, p, F.sunDir);
  for (var i = 0; i < STATIC_CASCADES; i++) {
    if (!covers(&S, i, q)) { continue; }
    let c = S.cascades[i];
    let uv = (q.xy - c.center) / (2. * c.half) * vec2f(1., -1.) + .5;
    return textureSampleCompareLevel(staticMap, cmp, uv, i, (q.z - c.zMin) / c.zRange + .05 / c.zRange);
  }
  return fallback;
}

// --- Clear glass --------------------------------------------------------------------------------------------------
struct GlassOut { @builtin(position) clip: vec4f, @location(0) pos: vec3f, @location(1) normal: vec3f, @location(2) uv: vec2f, @location(3) color: vec4f }
@vertex fn vsGlass(@builtin(vertex_index) index: u32) -> GlassOut {
  let c = corner(index);
  return GlassOut(F.rasterProj * vec4f(c.pos, 1.), c.pos, cornerNormal(c), cornerUv(c), cornerColor(c));
}
@fragment fn fsGlass(v: GlassOut) -> @location(0) vec4f {
  let V = normalize(F.cam - v.pos);
  var n = normalize(v.normal);
  if (dot(n, V) < 0.) { n = -n; }
  let nv = max(dot(n, V), .001);
  // Two faces of ordinary float glass.
  let one = .042 + .958 * pow(1. - nv, 5.);
  let f = 2. * one / (1. + one);
  let r = reflect(-V, n);
  var c = probeLight(v.pos, r, .05) * f;
  let a = ambientAt(v.pos, n);
  let sun = sunAt(v.pos + n * .02, a.a);
  let h = normalize(V + F.sunDir);
  c += F.sunE * sun * f * min(distributionGGX(saturate(dot(n, h)), .0045), 4000.) * .25 * saturate(dot(n, F.sunDir));
  // Dust, thicker towards the bottom edge, catches the light and hides a little of what is behind.
  let specks = smoothstep(.55, 1., textureSample(noise, smp, v.uv * vec2f(5.3, 2.1)).x * .55 + textureSample(noise, smp, v.uv * vec2f(17., 9.)).y * .45);
  let runs = smoothstep(.6, 1., textureSample(noise, smp, v.uv * vec2f(3.1, .13)).y);
  let grime = (.012 + .05 * specks + .035 * runs) * (.6 + v.color.g);
  c += grime * .5 * (a.rgb + F.sunE / PI * sun * (.3 + .7 * abs(dot(n, F.sunDir))));
  let edge = vec3f(.80, .90, .87);  // iron tint
  return vec4f(c, saturate(f + grime * .6 + (1. - luma(edge)) * .35 / max(nv, .35)));
}

// --- Particles ----------------------------------------------------------------------------------------------------
struct PartOut {
  @builtin(position) clip: vec4f,
  @location(0) q: vec2f,
  @location(1) @interpolate(flat) light: vec3f,
  @location(2) @interpolate(flat) sunLight: vec3f,
  @location(3) @interpolate(flat) id: u32,
}
@vertex fn vsParticle(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> PartOut {
  let p = particles[k];
  let q = vec2f(f32(i & 1u), f32((i >> 1u) & 1u)) * 2. - 1.;
  let toCam = normalize(F.cam - p.pos);
  var right = normalize(cross(vec3f(0., 1., 0.), toCam));
  var up = cross(toCam, right);
  let c = cos(p.turn); let s = sin(p.turn);
  var a = right * c + up * s;
  var b = up * c - right * s;
  if (p.stretch > 1.) {
    let along = p.axis - toCam * dot(p.axis, toCam);
    a = along / max(length(along), 1e-4) * p.stretch;
    b = normalize(cross(toCam, a));
  }
  var o: PartOut;
  o.clip = F.rasterProj * vec4f(p.pos + (a * q.x + b * q.y) * p.size, 1.);
  o.q = q;
  let amb = ambientAt(p.pos, vec3f(0., 1., 0.));
  let below = ambientAt(p.pos, vec3f(0., -1., 0.));
  o.light = (amb.rgb + below.rgb) * .5;
  // Fine dust scatters forward: brighter when you look towards the sun through it.
  let g = .55;
  let nu = -dot(toCam, F.sunDir);
  let phase = (1. - g * g) / pow(1. + g * g - 2. * g * nu, 1.5) * .25 + .55;
  o.sunLight = F.sunE / PI * sunAt(p.pos, amb.a) * phase;
  o.id = k;
  return o;
}
@fragment fn fsParticle(v: PartOut) -> @location(0) vec4f {
  let p = particles[v.id];
  let r2 = dot(v.q, v.q);
  if (p.kind > 1.5) {  // spark: a hot streak
    let core = saturate(1. - abs(v.q.y)) * saturate(1. - v.q.x * v.q.x);
    return vec4f(p.color * p.glow * core * core * p.alpha, 0.);
  }
  if (p.kind > .5) {  // chip: an irregular opaque flake
    let edge = .55 + .4 * textureSampleLevel(noise, smp, vec2f(atan2(v.q.y, v.q.x) * .16, p.seed), 0.).x;
    if (r2 > edge * edge) { discard; }
    let lit = .55 + .45 * saturate(v.q.y * cos(p.turn) + v.q.x * sin(p.turn) + .4);
    return vec4f(p.color * (v.light + v.sunLight * lit * .8), 1.) * p.alpha;
  }
  if (r2 > 1.) { discard; }
  // Puff: a soft ball eaten away by noise as it thins out, faded where it cuts through surfaces and near the lens.
  let n = textureSampleLevel(noise, smp, v.q * .11 + vec2f(p.seed, p.seed * 1.7), 0.).x * .65 + textureSampleLevel(noise, smp, v.q * .31 + p.seed * 2.3, 0.).y * .35;
  let body = (1. - r2) * (1. - r2);
  var a = saturate(body * 1.5 - (1. - n) * (1.1 - .5 * p.alpha)) * p.alpha;
  let scene = viewZ(&F, textureLoad(depthTex, vec2i(v.clip.xy), 0));
  let here = F.mist.w / v.clip.z;
  a *= saturate((scene - here) / (p.size * .7)) * saturate((here - .12) * 3.);
  let shade = .62 + .38 * saturate(v.q.y * .5 + .5 + n * .3);
  return vec4f(p.color * (v.light + v.sunLight * shade), 1.) * a;
}
