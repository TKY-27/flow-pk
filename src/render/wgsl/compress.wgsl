// Mip maps and block compression at load time. Images arrive small (AVIF) and live small on the GPU (BC7, BC5).
struct Params { size: vec2u, stride: u32, kind: u32, row: u32 }  // stride: blocks per row of the output buffer; row: first row of blocks of this pass
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var src: texture_2d<f32>;
@group(0) @binding(2) var other: texture_2d<f32>;
@group(0) @binding(3) var dst: texture_storage_2d<rgba8unorm, write>;
@group(0) @binding(4) var<storage, read_write> blocks: array<vec4u>;

fn texel(t: texture_2d<f32>, p: vec2u) -> vec4f { return textureLoad(t, min(p, textureDimensions(t) - 1u), 0); }

// Colour is stored as a square root, so average its square.
@compute @workgroup_size(8, 8) fn mipColor(@builtin(global_invocation_id) id: vec3u) {
  if (any(id.xy >= P.size)) { return; }
  var c = vec3f(0.);
  var a = 0.;
  for (var i = 0u; i < 4u; i++) { let t = texel(src, id.xy * 2u + vec2u(i & 1u, i >> 1u)); c += t.rgb * t.rgb; a += t.a; }
  textureStore(dst, id.xy, vec4f(sqrt(c * .25), a * .25));
}

// Averaged normals get shorter as detail disappears. That lost detail becomes roughness, so distant surfaces keep their sheen.
@compute @workgroup_size(8, 8) fn mipSurface(@builtin(global_invocation_id) id: vec3u) {
  if (any(id.xy >= P.size)) { return; }
  var n = vec3f(0.);
  var a2 = 0.;
  for (var i = 0u; i < 4u; i++) {
    let t = texel(src, id.xy * 2u + vec2u(i & 1u, i >> 1u));
    let xy = t.xy * 2. - 1.;
    n += vec3f(xy, sqrt(saturate(1. - dot(xy, xy))));
    a2 += pow(t.z, 4.);
  }
  n *= .25;
  let len = clamp(length(n), .05, 1.);
  let variance = (1. - len * len) / (len * (3. - len * len));  // inverse von Mises-Fisher concentration
  n /= len;
  let rough = pow(saturate(a2 * .25 + min(variance, .5)), .25);
  textureStore(dst, id.xy, vec4f(n.xy * .5 + .5, rough, 1.));
}

fn put(b: ptr<function, vec4u>, at_: u32, bits: u32, value: u32) {
  let w = at_ >> 5u;
  let s = at_ & 31u;
  (*b)[w] |= value << s;
  if (s + bits > 32u) { (*b)[w + 1u] |= value >> (32u - s); }
}

const WEIGHTS = array<f32, 16>(0., 4., 9., 13., 17., 21., 26., 30., 34., 38., 43., 47., 51., 55., 60., 64.);

// BC7 mode 6: one line through colour space, 7-bit endpoints with a parity bit each, 16 steps.
@compute @workgroup_size(8, 8) fn bc7(@builtin(global_invocation_id) at: vec3u) {
  let id = at + vec3u(0u, P.row, 0u);
  if (any(id.xy >= (P.size + 3u) / 4u)) { return; }
  var c: array<vec3f, 16>;
  var mean = vec3f(0.);
  for (var i = 0u; i < 16u; i++) { c[i] = texel(src, min(id.xy * 4u + vec2u(i & 3u, i >> 2u), P.size - 1u)).rgb * 255.; mean += c[i]; }
  mean /= 16.;
  var xx = vec3f(0.); var yy = vec3f(0.);
  for (var i = 0u; i < 16u; i++) { let d = c[i] - mean; xx += d * d.x; yy += vec3f(d.y * d.y, d.y * d.z, d.z * d.z); }
  let cov = mat3x3f(xx, vec3f(xx.y, yy.x, yy.y), vec3f(xx.z, yy.y, yy.z));
  var axis = vec3f(.58, .6, .55);
  for (var i = 0; i < 6; i++) { let v = cov * axis; let l = length(v); if (l < 1e-5) { break; } axis = v / l; }
  var lo = 1e9; var hi = -1e9;
  for (var i = 0u; i < 16u; i++) { let t = dot(c[i] - mean, axis); lo = min(lo, t); hi = max(hi, t); }
  var e0 = mean + axis * lo;
  var e1 = mean + axis * hi;

  var q0: vec4u; var q1: vec4u;  // xyz: 7-bit endpoint, w: parity
  var index: array<u32, 16>;
  for (var round_ = 0; round_ < 2; round_++) {
    q0 = quantise(e0);
    q1 = quantise(e1);
    let a = vec3f(q0.xyz * 2u + q0.w);
    let d = vec3f(q1.xyz * 2u + q1.w) - a;
    let l2 = max(dot(d, d), 1e-6);
    var s00 = 0.; var s01 = 0.; var s11 = 0.; var r0 = vec3f(0.); var r1 = vec3f(0.);
    for (var i = 0u; i < 16u; i++) {
      let t = saturate(dot(c[i] - a, d) / l2) * 64.;
      var best = u32(t / 64. * 15. + .5);
      if (best > 0u && abs(WEIGHTS[best - 1u] - t) < abs(WEIGHTS[best] - t)) { best--; }
      if (best < 15u && abs(WEIGHTS[best + 1u] - t) < abs(WEIGHTS[best] - t)) { best++; }
      index[i] = best;
      let w = WEIGHTS[best] / 64.;
      s00 += (1. - w) * (1. - w); s01 += w * (1. - w); s11 += w * w;
      r0 += c[i] * (1. - w); r1 += c[i] * w;
    }
    let det = s00 * s11 - s01 * s01;  // least-squares endpoints for the chosen steps
    if (round_ == 1 || abs(det) < 1e-4) { break; }
    e0 = clamp((r0 * s11 - r1 * s01) / det, vec3f(0.), vec3f(255.));
    e1 = clamp((r1 * s00 - r0 * s01) / det, vec3f(0.), vec3f(255.));
  }
  if (index[0] > 7u) {  // the first index has an implied zero top bit
    let t = q0; q0 = q1; q1 = t;
    for (var i = 0u; i < 16u; i++) { index[i] = 15u - index[i]; }
  }
  var b = vec4u(0u);
  put(&b, 6u, 1u, 1u);
  for (var k = 0u; k < 3u; k++) { put(&b, 7u + k * 14u, 7u, q0[k]); put(&b, 14u + k * 14u, 7u, q1[k]); }
  put(&b, 49u, 7u, 127u);
  put(&b, 56u, 7u, 127u);
  put(&b, 63u, 1u, q0.w);
  put(&b, 64u, 1u, q1.w);
  put(&b, 65u, 3u, index[0]);
  for (var i = 1u; i < 16u; i++) { put(&b, 64u + i * 4u, 4u, index[i]); }
  blocks[id.y * P.stride + id.x] = b;
}

fn quantise(e: vec3f) -> vec4u {
  let q0 = clamp(floor(e / 2. + .5), vec3f(0.), vec3f(127.));
  let q1 = clamp(floor((e - 1.) / 2. + .5), vec3f(0.), vec3f(127.));
  let d0 = e - q0 * 2.;
  let d1 = e - q1 * 2. - 1.;
  if (dot(d0, d0) <= dot(d1, d1)) { return vec4u(vec3u(q0), 0u); }
  return vec4u(vec3u(q1), 1u);
}

fn bc4(v: ptr<function, array<f32, 16>>) -> vec2u {
  var lo = 1.; var hi = 0.;
  for (var i = 0u; i < 16u; i++) { lo = min(lo, (*v)[i]); hi = max(hi, (*v)[i]); }
  let r0 = u32(hi * 255. + .5);
  let r1 = u32(lo * 255. + .5);
  if (r0 == r1) { return vec2u(r0 | (r1 << 8u), 0u); }
  var b = vec4u(r0 | (r1 << 8u), 0u, 0u, 0u);
  let a = f32(r0) / 255.;
  let k = 7. / (f32(r0) / 255. - f32(r1) / 255.);
  for (var i = 0u; i < 16u; i++) {
    let q = u32(clamp((a - (*v)[i]) * k + .5, 0., 7.));
    put(&b, 16u + i * 3u, 3u, select(select(q + 1u, 1u, q == 7u), 0u, q == 0u));
  }
  return b.xy;
}

// kind 0: red and green of src. kind 1: blue of src and alpha of other.
@compute @workgroup_size(8, 8) fn bc5(@builtin(global_invocation_id) at: vec3u) {
  let id = at + vec3u(0u, P.row, 0u);
  if (any(id.xy >= (P.size + 3u) / 4u)) { return; }
  var a: array<f32, 16>;
  var b: array<f32, 16>;
  for (var i = 0u; i < 16u; i++) {
    let p = min(id.xy * 4u + vec2u(i & 3u, i >> 2u), P.size - 1u);
    let s = texel(src, p);
    if (P.kind == 0u) { a[i] = s.r; b[i] = s.g; } else { a[i] = s.b; b[i] = texel(other, p).a; }
  }
  blocks[id.y * P.stride + id.x] = vec4u(bc4(&a), bc4(&b));
}
