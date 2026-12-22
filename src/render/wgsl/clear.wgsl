// See-through parts of moving objects: scratched acrylic, turning rotors, laser beams. Appended to forward.wgsl.
struct Clear { model: mat4x4f, a: vec4f, b: vec4f, c: vec4f, d: vec4f }
@group(1) @binding(0) var<uniform> O: Clear;
@group(1) @binding(1) var marks: texture_2d<f32>;  // R scratches, G their direction / pi, B wiped dust, A finger grease
@group(1) @binding(2) var movingMap: texture_depth_2d_array;

struct ClearIn { @location(0) pos: vec3f, @location(1) normal: vec3f, @location(2) uv: vec2f }
struct ClearOut { @builtin(position) clip: vec4f, @location(0) pos: vec3f, @location(1) normal: vec3f, @location(2) uv: vec2f, @location(3) local: vec3f }
@vertex fn vsClear(v: ClearIn) -> ClearOut {
  let p = (O.model * vec4f(v.pos, 1.)).xyz;
  return ClearOut(F.rasterProj * vec4f(p, 1.), p, (O.model * vec4f(v.normal, 0.)).xyz, v.uv, v.pos);
}

fn sunOn(p: vec3f, fallback: f32) -> f32 {
  var lit = sunAt(p, fallback);
  let q = lightSpace(&S, p, F.sunDir);
  for (var i = 0; i < 2; i++) {
    let slot = STATIC_CASCADES + i;
    if (!covers(&S, slot, q)) { continue; }
    let c = S.cascades[slot];
    let uv = (q.xy - c.center) / (2. * c.half) * vec2f(1., -1.) + .5;
    var sum = 0.;
    for (var k = 0; k < 4; k++) { sum += textureSampleCompareLevel(movingMap, cmp, uv + (vec2f(f32(k & 1), f32(k >> 1)) - .5) * .0014, i, (q.z - c.zMin) / c.zRange + .03 / c.zRange); }
    return min(lit, sum * .25);
  }
  return lit;
}

// Acrylic. a: tint rgb, thickness of tint. b: scratches, dust, grease, tile in metres. c.x: share of the outer world it can mirror.
@fragment fn fsPane(v: ClearOut, @builtin(front_facing) front: bool) -> @location(0) vec4f {
  let V = normalize(F.cam - v.pos);
  var n = normalize(v.normal);
  if (dot(n, V) < 0.) { n = -n; }
  let nv = max(dot(n, V), .001);
  let one = .039 + .961 * pow(1. - nv, 5.);
  let f = 2. * one / (1. + one);
  let r = reflect(-V, n);
  let m = textureSample(marks, smp, v.uv / O.b.w);
  let amb = ambientAt(v.pos, n);
  let sun = sunOn(v.pos + n * .02, amb.a);
  var c = probeLight(v.pos, r, .06) * f * O.c.x;
  let h = normalize(V + F.sunDir);
  c += F.sunE * sun * f * min(distributionGGX(saturate(dot(n, h)), .006), 3000.) * .25 * saturate(dot(n, F.sunDir));

  // Each hairline is a tiny cylinder: it throws light only across its own direction, so around the sun they form arcs.
  let dx = dpdx(v.pos); let dy = dpdy(v.pos);
  let ux = dpdx(v.uv); let uy = dpdy(v.uv);
  let k = ux.x * uy.y - ux.y * uy.x;
  let T = normalize((dx * uy.y - dy * ux.y) * sign(k) + vec3f(1e-9, 0., 0.));
  let B = normalize(cross(n, T)) * sign(dot(cross(n, T), (dy * ux.x - dx * uy.x) * sign(k)) + 1e-9);
  let ang = m.g * PI;
  let along = T * cos(ang) + B * sin(ang);
  let through = -V;                                 // the way light travels to reach the lens is V; the sun's way in is -sunDir
  let bend = V + F.sunDir - n * dot(V + F.sunDir, n);
  let across = exp(-sq(dot(normalize(bend + n * 1e-4), along) / .16));
  let off = length(bend);
  let arc = m.r * O.b.x * across / (.05 + 5. * off * off);
  let forward = pow(saturate(dot(through, F.sunDir)), 6.);
  let veil = (m.b * O.b.y * (.05 + 1.1 * forward + 5. * pow(saturate(dot(through, F.sunDir)), 60.)) + m.a * O.b.z * (.03 + 1.6 * forward));
  c += F.sunE / PI * sun * (arc * .35 + veil) + amb.rgb * (m.b * O.b.y * .5 + m.r * O.b.x * .05 + m.a * O.b.z * .12);
  // What is behind keeps the colour of the sheet; one blend factor has to stand for three.
  let keep = pow(luma(O.a.rgb), O.a.w / max(nv, .3));
  let cover = saturate(1. - (1. - f) * keep * (1. - m.b * O.b.y * .6 - m.a * O.b.z * .15 - m.r * O.b.x * .05));
  return vec4f(c, cover);
}

// A turning rotor as the shutter sees it. The mesh is a disc in local coordinates about +Y (or +X when c.w > 0).
// a: blade angle at mid exposure, angle swept while the shutter is open, blade count, chord at 0.7 radius.
// b: radius, root cut-out, tip band width, strength. c: colour of the blade, axis flag. d: tip colour, twist look.
fn chordAt(r: f32) -> f32 {
  let s = r / O.b.x;
  let root = smoothstep(O.b.y, O.b.y + .09, s) * .62 + .38;
  let tip = 1. - .45 * smoothstep(.955, 1., s);
  return O.a.w * root * tip;
}
@fragment fn fsRotor(v: ClearOut) -> @location(0) vec4f {
  let q = select(v.local.xz * vec2f(1., -1.), vec2f(v.local.z, v.local.y), O.c.w > .5);
  let r = length(q);
  if (r > O.b.x || r < O.b.y * O.b.x * .6) { discard; }
  let turn = 2. * PI / O.a.z;
  var th = atan2(q.y, q.x) - O.a.x;
  th -= turn * round(th / turn);
  let V = normalize(F.cam - v.pos);
  let slant = max(abs(dot(normalize(v.normal), V)), .02);
  // A blade is an eighth as thick as it is wide, so a flat ray meets more of it than its chord.
  let half = chordAt(r) * (.5 + .06 * sqrt(1. - slant * slant) / slant) / r;
  let edge = max(fwidth(r) , length(vec2f(dpdx(q.x), dpdy(q.y)))) / r + 1e-4;
  let swept = max(abs(O.a.y), edge);
  // Share of the exposure during which a blade covers this direction, summed over the neighbours it may reach.
  var cover = 0.;
  for (var i = -2; i <= 2; i++) {
    let x = th + f32(i) * turn;
    cover += max(0., min(x + swept * .5, half) - max(x - swept * .5, -half)) / swept;
  }
  cover = saturate(cover) * smoothstep(O.b.x, O.b.x - max(fwidth(r), .004), r) * O.b.w;
  var n = normalize(v.normal);
  let above = dot(n, V) > 0.;
  if (!above) { n = -n; }
  let nv = max(abs(dot(n, V)), .02);
  let band = smoothstep(O.b.x - O.b.z - .02, O.b.x - O.b.z, r) * step(r, O.b.x - O.b.z * .35);
  let base = mix(O.c.rgb, O.d.rgb, band);
  let amb = ambientAt(v.pos, n);
  let sun = sunAt(v.pos, amb.a) * max(dot(n, F.sunDir), 0.);
  let f = .04 + .10 * pow(1. - nv, 5.);  // matt paint, far from a mirror even when seen flat
  let sky = probeLight(v.pos, reflect(-V, n), .55);
  let through = pow(saturate(dot(n, normalize(V + F.sunDir))), 40.) * .10 * sun;
  let c = base * (amb.rgb + F.sunE / PI * sun) + sky * f + F.sunE * through;
  return vec4f(c * cover, cover);
}

// Light seen from the side only because of dust in the air. a: colour rgb, strength.
@fragment fn fsBeam(v: ClearOut) -> @location(0) vec4f {
  let V = normalize(F.cam - v.pos);
  let mote = .35 + 1.3 * textureSample(noise, smp, vec2f(v.uv.y * 1.7 + F.index * .0003, v.uv.y * .23)).x;
  let toward = pow(saturate(1. - abs(dot(normalize(v.normal), V))), 1.);
  return vec4f(O.a.rgb * O.a.w * mote * (1. - toward), 0.);
}
