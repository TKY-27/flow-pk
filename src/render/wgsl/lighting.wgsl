// Deferred lighting for everything opaque, plus sky, sea and aerial perspective.
@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var skySmp: sampler;
@group(0) @binding(3) var sky: texture_2d<f32>;
@group(0) @binding(4) var air: texture_3d<f32>;
@group(0) @binding(5) var noise: texture_2d<f32>;
@group(0) @binding(6) var<uniform> zones: ProbeZones;
@group(0) @binding(7) var probes: texture_3d<f32>;
@group(0) @binding(9) var zoneCells: texture_3d<u32>;
@group(0) @binding(8) var<storage, read> ambient: array<vec4f>;  // 1: sky irradiance / pi, 2: ground irradiance / pi

@group(1) @binding(0) var gAlbedo: texture_2d<f32>;
@group(1) @binding(1) var gNormal: texture_2d<f32>;
@group(1) @binding(2) var gLight: texture_2d<f32>;
@group(1) @binding(3) var gExtra: texture_2d<f32>;
@group(1) @binding(4) var depthTex: texture_depth_2d;
@group(1) @binding(5) var aoTex: texture_2d<f32>;
@group(1) @binding(6) var reflection: texture_2d<f32>;
@group(1) @binding(7) var staticMap: texture_depth_2d_array;
@group(1) @binding(8) var movingMap: texture_depth_2d_array;
@group(1) @binding(9) var cmp: sampler_comparison;
@group(1) @binding(10) var<uniform> S: Shadows;
@group(1) @binding(11) var output: texture_storage_2d<rgba16float, write>;

// Set where a moving object holds off the sun. The resolve must not trust history there.
var<private> movingShade = false;
var<private> worldLit = 1.;  // sun past the static world alone, set by sunLight
fn sunLight(p: vec3f, n: vec3f, bakedSun: f32, turn: f32, dither: f32) -> f32 {
  let q = lightSpace(&S, p, F.sunDir);
  var lit = bakedSun;
  let last = STATIC_CASCADES - 1;
  for (var i = 0; i <= last; i++) {
    if (!covers(&S, i, q)) { continue; }
    // Fade into the next cascade over the outer tenth, dithered.
    let c = S.cascades[i];
    let edge = (c.half - max(abs(q.x - c.center.x), abs(q.y - c.center.y))) / (c.half * .1);
    if (edge < dither && i < last) { continue; }
    lit = cascadeLight(&S, staticMap, cmp, i, i, p, n, F.sunDir, turn, select(8, 14, i < 3));
    if (i == last) { lit = mix(bakedSun, lit, saturate(edge)); }
    break;
  }
  worldLit = lit;
  for (var i = STATIC_CASCADES; i < STATIC_CASCADES + 2; i++) {
    if (covers(&S, i, q)) {
      let moving = cascadeLight(&S, movingMap, cmp, i - STATIC_CASCADES, i, p, n, F.sunDir, turn, 12);
      movingShade = movingShade || moving < min(lit, .97);
      return min(lit, moving);
    }
  }
  return lit;
}

fn sea(d: vec3f) -> vec3f {
  let t = -F.cam.y / d.y;
  let p = F.cam.xz + d.xz * t;
  let w = F.time;
  // Slopes of four wave bands from the noise texture, 0.029 mean square in total: Cox and Munk's sea in a 5 m/s wind.
  // Whatever is too fine for the pixel turns into roughness.
  let foot = t * F.invOutSize.y * 1.6 / max(-d.y, .02);
  var slope = vec2f(0.);
  var lost = 0.;
  let bands = array<vec4f, 4>(vec4f(.0061, .065, .9, .21), vec4f(.021, .083, -.7, .43), vec4f(.083, .1, .5, 1.1), vec4f(.31, .089, -1.2, 2.));
  for (var i = 0; i < 4; i++) {
    let b = bands[i];
    let flow = vec2f(cos(b.z), sin(b.z)) * w * b.w * .02;
    let wave = 1. / (b.x * 32.);
    let keep = saturate(1. - foot / wave);
    let s = (textureSampleLevel(noise, skySmp, p * b.x + flow, 0.).zw - .5) * 2.;
    slope += s * b.y * keep * 3.;
    lost += sq(b.y) * (1. - keep * keep);
  }
  let n = normalize(vec3f(-slope.x, 1., -slope.y));
  let v = -d;
  let nv = max(dot(n, v), .03);
  let rough = sqrt(sqrt(.0009 + 2. * lost));
  var r = reflect(d, n);
  r.y = abs(r.y) + sqrt(lost) * .7;
  let f = .02 + .98 * pow(1. - nv, 5.) / (1. + 22. * lost);
  let h = normalize(v + F.sunDir);
  let a = rough * rough;
  let glint = distributionGGX(saturate(dot(n, h)), a) * visibilityGGX(max(F.sunDir.y, .1), nv, a) * (.02 + .98 * pow(1. - saturate(dot(v, h)), 5.));
  let body = vec3f(.006, .024, .034) * (F.sunE * F.sunDir.y / PI + ambient[1].rgb);
  let c = sampleSky(sky, skySmp, r) * f + body * (1. - f) + F.sunE * F.sunDir.y * min(glint, 60.);
  let fog = aerial(&F, air, smp, d, t);
  return c * fog.a + fog.rgb;
}

fn background(d: vec3f) -> vec3f {
  if (d.y < -.0008) { return sea(d); }
  var c = sampleSky(sky, skySmp, d);
  let s = dot(d, F.sunDir);
  let edge = sqrt(1. - F.sunCosRadius * F.sunCosRadius);
  if (s > .999) {
    let r = length(cross(d, F.sunDir)) / edge;
    let limb = 1. - .6 * (1. - sqrt(saturate(1. - r * r)));
    c += F.sunE / (PI * sq(edge)) * limb * smoothstep(1.03, .97, r);
  }
  return c;
}

@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) id: vec3u) {
  let px = vec2i(id.xy);
  if (any(id.xy >= vec2u(F.size))) { return; }
  let uv = (vec2f(id.xy) + .5) * F.invSize;
  let depth = textureLoad(depthTex, px, 0);
  let turnNoise = ign(vec2f(id.xy), F.index);
  if (depth <= 0.) {
    let d = normalize(worldAt(&F, uv, 1e-4) - F.cam);
    textureStore(output, px, vec4f(min(background(d), vec3f(900.)), 1e5));
    return;
  }
  let p = worldAt(&F, uv, depth);
  let toCam = F.cam - p;
  let dist = length(toCam);
  let V = toCam / dist;
  let g0 = textureLoad(gAlbedo, px, 0);
  let g1 = textureLoad(gNormal, px, 0);
  let g2 = textureLoad(gLight, px, 0);
  let g3 = textureLoad(gExtra, px, 0);
  let n = octDecode(g1.xy * 2. - 1.);
  let rough = max(g1.z, .04);
  // 0 the static world, 1 glass with a room behind it, 2 moving objects, 3 skin and hair: see flesh.wgsl.
  let class_ = u32(g1.w * 3. + .5);
  let base = g0.rgb * g0.rgb;
  let metal = g0.a;
  let f0 = select(mix(vec3f(.04), base, metal), vec3f(.028), class_ == 3u);
  let albedo = base * (1. - metal);
  let ao = textureLoad(aoTex, px, 0).r;

  var irradiance = g2.rgb;
  var bakedSun = g3.r;
  var emission = vec3f(0.);
  if (class_ == 1u) { emission = g2.rgb; irradiance = vec3f(0.); }
  if (class_ >= 2u) {
    emission = g2.rgb;
    let q = p + n * .12;
    let v = sampleProbes(&zones, zoneCells, probes, smp, q, n);
    irradiance = mix(ambient[1].rgb * (.62 + .38 * n.y) + ambient[2].rgb * (.5 - .5 * n.y), v.light, v.inside);
    bakedSun = mix(1., v.sun, v.inside);
  }

  // Direct sun.
  let nl = saturate(dot(n, F.sunDir));
  let nv = max(dot(n, V), 1e-3);
  var direct = vec3f(0.);
  if (class_ == 3u) {
    let lit = sunLight(p, select(n, F.sunDir, nl <= 0.), bakedSun, turnNoise * 2. * PI, fract(turnNoise * 7.13));
    if (g3.r < .5) {
      let flesh = skinLight(px, p, n, V, albedo, rough, g3.a, select(lit, 0., nl <= 0.), worldLit, dist, turnNoise * 2. * PI);
      direct = flesh.direct;
      // Ambient light spreads in the skin like sunlight does, so it sees a smoother surface.
      let v = sampleProbes(&zones, zoneCells, probes, smp, p + n * .12, flesh.soft);
      let around = mix(ambient[1].rgb * (.62 + .38 * flesh.soft.y) + ambient[2].rgb * (.5 - .5 * flesh.soft.y), v.light, v.inside);
      irradiance = mix(irradiance, around, vec3f(.9, .6, .4));
    } else { direct = hairLight(n, strandOf(n, g3.r), V, albedo, rough, lit); }
  } else if (nl > 0.) {
    let lit = g3.b * sunLight(p, n, bakedSun, turnNoise * 2. * PI, fract(turnNoise * 7.13));
    if (lit > 0.) {
      let h = normalize(V + F.sunDir);
      let vh = saturate(dot(V, h));
      let nh = saturate(dot(n, h));
      let fr = fresnel(f0, vh);
      // Fujii's qualitative Oren-Nayar: rough mineral surfaces stay flat and bright towards the edge.
      let sigma = select(rough * .45, 0., metal > .5);
      let s = dot(F.sunDir, V) - nl * nv;
      let t = select(1., max(nl, nv), s > 0.);
      let ab = 1. / (1. + (.5 - 2. / (3. * PI)) * sigma);
      let diffuse = albedo * ab * (1. + sigma * s / t) * (1. - luma(fr));
      // The disc is not a point: widen mirror-like lobes by its radius and keep their energy.
      let wide = min(rough * rough + .0024, 1.);
      let spec = distributionGGX(nh, wide) * visibilityGGX(nl, nv, wide) * fr;
      direct = (diffuse / PI + min(spec, vec3f(400.))) * nl * F.sunE * lit;
    }
  }

  // Cloth and leaves lit from behind. The sheet itself sits in the shadow map, so step out on the sunny side first.
  let behind = -dot(n, F.sunDir);
  if (class_ != 3u && g3.a > .05 && behind > 0.) {
    let lit = sunLight(p + F.sunDir * .07, -n, bakedSun, turnNoise * 2. * PI, fract(turnNoise * 7.13));
    direct += albedo * g3.a / PI * behind * F.sunE * lit;
  }

  // Multiple bounces inside a crevice brighten and tint its occlusion (Jimenez 2016).
  let visible = ao * g3.g;
  let ka = 2.0404 * albedo - .3324;
  let kb = -4.7951 * albedo + .6417;
  let kc = 2.7552 * albedo + .6903;
  let colored = max(vec3f(visible), ((visible * ka + kb) * visible + kc) * visible);
  let ambientDiffuse = irradiance * albedo * colored;

  let brdf = envBrdf(rough, nv);
  let specVisible = saturate(pow(nv + visible, exp2(-16. * rough - 1.)) - 1. + visible);
  // Most places have no reflection probe of their own and mirror the open roofs. Where little light arrives, little can be mirrored.
  let open = select(saturate(luma(irradiance) / luma(ambient[1].rgb) * 2.5), 1., class_ == 1u);
  let specular = textureLoad(reflection, px, 0).rgb * (f0 * brdf.x + brdf.y) * specVisible * open;

  var c = direct + ambientDiffuse + specular + emission;
  // Raw skylight on white is far bluer than any finished photograph shows. Shaded surfaces lose part of that cast here,
  // in white-balanced colour, so the sky itself keeps its blue.
  let balance = vec3f(.905, 1., 1.145);
  let seen = c * balance;
  let level = luma(seen);
  let cool = saturate((seen.b - seen.r) / max(level, 1e-3) * 1.5);
  c = mix(vec3f(level), seen, mix(1. - .7 * cool, 1., smoothstep(.02, .36, level))) / balance;
  let fog = aerial(&F, air, smp, -V, dist * F.mist.x);
  c = c * fog.a + fog.rgb;
  let view = u32(F.flags.w);
  if (view == 1u) { c = base; } else if (view == 2u) { c = n * .5 + .5; } else if (view == 3u || view >= 8u) { c = irradiance; } else if (view == 4u) { c = vec3f(visible); }
  else if (view == 5u) { c = vec3f(rough); } else if (view == 6u) { c = textureLoad(reflection, px, 0).rgb; } else if (view == 7u) { c = vec3f(bakedSun); }
  textureStore(output, px, vec4f(max(c, vec3f(0.)), select(dist, -dist, movingShade)));
}
