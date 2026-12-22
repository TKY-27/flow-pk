// Environment light arriving along the mirror direction: last frame's image where the ray hits something on screen,
// then the box-projected probe around the point, then the sky.
struct Probe { pos: vec4f, lo: vec4f, hi: vec4f }
struct Probes { count: vec4f, list: array<Probe, 16> }

@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var skySmp: sampler;
@group(0) @binding(3) var sky: texture_2d<f32>;
@group(0) @binding(4) var<uniform> P: Probes;
@group(0) @binding(5) var maps: texture_2d_array<f32>;

@group(1) @binding(0) var gNormal: texture_2d<f32>;
@group(1) @binding(1) var depthTex: texture_depth_2d;
@group(1) @binding(2) var history: texture_2d<f32>;
@group(1) @binding(3) var output: texture_storage_2d<rgba16float, write>;

fn probeLight(p: vec3f, r: vec3f, rough: f32) -> vec3f {
  let lod = rough * 6.;
  var sum = vec3f(0.);
  var left = 1.;
  // Probes are ordered smallest first, so a tight one wins and larger ones fill in towards its edge.
  for (var i = 0; i < i32(P.count.x); i++) {
    let b = P.list[i];
    let inset = min(p - b.lo.xyz, b.hi.xyz - p);
    let w = saturate(min(inset.x, min(inset.y, inset.z)) / 1.5) * left;
    if (w <= 0.) { continue; }
    let t = max((b.lo.xyz - p) / r, (b.hi.xyz - p) / r);
    let hit = p + r * min(t.x, min(t.y, t.z)) - b.pos.xyz;
    let d = normalize(mix(hit, r, saturate(rough * 1.4 - .4)));
    sum += textureSampleLevel(maps, smp, octMapUv(d), i, lod).rgb * w;
    left -= w;
    if (left <= .01) { return sum; }
  }
  return sum + left * textureSampleLevel(maps, smp, octMapUv(r), i32(P.count.x) - 1, lod).rgb;
}

fn lensToOutput(uv: vec2f, lens: vec4f) -> vec2f {
  let q = (uv * 2. - 1.) * vec2f(lens.z, 1.) * lens.w / lens.y;
  let r2 = dot(q, q);
  let k = lens.x;
  let s = select((sqrt(1. + 4. * k * r2) - 1.) / (2. * k * max(r2, 1e-8)), 1., k * r2 < 1e-6);
  return q * s / vec2f(lens.z, 1.) * .5 + .5;
}

@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) id: vec3u) {
  let px = vec2i(id.xy);
  if (any(id.xy >= vec2u(F.size))) { return; }
  let depth = textureLoad(depthTex, px, 0);
  if (depth <= 0.) { textureStore(output, px, vec4f(0.)); return; }
  let uv = (vec2f(id.xy) + .5) * F.invSize;
  let p = worldAt(&F, uv, depth);
  let g = textureLoad(gNormal, px, 0);
  let rough = max(g.z, .03);
  var n = octDecode(g.xy * 2. - 1.);
  let V = normalize(F.cam - p);
  var r = reflect(-V, n);
  // Off-specular peak: rough surfaces reflect closer to their normal.
  r = normalize(mix(r, n, rough * rough * .6));
  var c = probeLight(p, r, rough);

  if (F.flags.y > .5 && rough < .42) {
    let noise = ign(vec2f(id.xy) + 17., F.index);
    // One GGX sample per pixel; temporal accumulation integrates it.
    let a = rough * rough;
    let xi = vec2f(ign(vec2f(id.yx) + 71., F.index), hash21(vec2f(id.xy) + F.index * 1.37)) * vec2f(1., .8);
    let tb = lightmapFrame(n);
    let ct = sqrt((1. - xi.y) / (1. + (a * a - 1.) * xi.y));
    let st = sqrt(max(1. - ct * ct, 0.));
    let h = normalize(tb * vec2f(cos(xi.x * 2. * PI), sin(xi.x * 2. * PI)) * st + n * ct);
    var d = reflect(-V, h);
    if (dot(d, n) < .02) { d = r; }
    let z0 = viewZ(&F, depth);
    let start = p + n * (.004 + z0 * .0012);
    let reach = min(60., 6. + z0 * 3.);
    let steps = 26;
    var before = 0.;
    var found = -1.;
    for (var i = 0; i < steps; i++) {
      let u = (f32(i) + noise) / f32(steps);
      let t = reach * u * u + .02;
      let s = projectUv(F.rasterProj, start + d * t);
      if (s.z <= .05 || any(s.xy <= vec2f(0.)) || any(s.xy >= vec2f(1.))) { break; }
      let sceneZ = viewZ(&F, textureLoad(depthTex, vec2i(s.xy * F.size), 0));
      let behind = s.z - sceneZ;
      if (behind > 0.) {
        if (behind < .12 + (t - before) * 1.3 + sceneZ * .01) { found = t; }
        break;
      }
      before = t;
    }
    if (found > 0.) {
      var lo = before;
      var hi = found;
      for (var i = 0; i < 5; i++) {
        let m = (lo + hi) * .5;
        let s = projectUv(F.rasterProj, start + d * m);
        if (s.z > viewZ(&F, textureLoad(depthTex, vec2i(s.xy * F.size), 0))) { hi = m; } else { lo = m; }
      }
      let hit = start + d * hi;
      let was = projectUv(F.prevViewProj, hit);
      let at_ = lensToOutput(was.xy, F.prevLens);
      let edge = min(min(at_.x, 1. - at_.x), min(at_.y, 1. - at_.y));
      let now = projectUv(F.rasterProj, hit);
      let hitN = octDecode(textureLoad(gNormal, vec2i(now.xy * F.size), 0).xy * 2. - 1.);
      let facing = saturate(-dot(hitN, d) * 8.);
      let w = saturate(edge * 14.) * facing * saturate((.42 - rough) * 8.) * step(.05, was.z);
      let seen = textureSampleLevel(history, smp, at_, 0.).rgb;
      c = mix(c, min(seen, vec3f(8.)), w);
    }
  }
  textureStore(output, px, vec4f(c, 1.));
}
