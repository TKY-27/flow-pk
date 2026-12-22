// Octahedral reflection probes: mips and GGX convolution at load time.
struct Params { rough: f32, size: f32, a: f32, b: f32 }
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var src: texture_2d_array<f32>;
@group(0) @binding(3) var dst: texture_storage_2d_array<rgba16float, write>;

fn octMapDir(uv: vec2f) -> vec3f {
  let e = uv * 2. - 1.;
  var d = vec3f(e.x, 1. - abs(e.x) - abs(e.y), e.y);
  if (d.y < 0.) { d = vec3f((1. - abs(e.y)) * select(-1., 1., e.x >= 0.), d.y, (1. - abs(e.x)) * select(-1., 1., e.y >= 0.)); }
  return normalize(d);
}
@compute @workgroup_size(8, 8) fn shrink(@builtin(global_invocation_id) id: vec3u) {
  let dims = textureDimensions(dst);
  if (any(id.xy >= dims)) { return; }
  textureStore(dst, id.xy, id.z, vec4f(textureSampleLevel(src, smp, (vec2f(id.xy) + .5) / vec2f(dims), id.z, 0.).rgb, 1.));
}
@compute @workgroup_size(8, 8) fn convolve(@builtin(global_invocation_id) id: vec3u) {
  let dims = textureDimensions(dst);
  if (any(id.xy >= dims)) { return; }
  let n = octMapDir((vec2f(id.xy) + .5) / vec2f(dims));
  let tb = lightmapFrame(n);
  let a = P.rough * P.rough;
  var sum = vec3f(0.);
  var weight = 0.;
  for (var i = 0; i < 128; i++) {
    let u = (f32(i) + .5) / 128.;
    let phi = f32(i) * 2.39996323 + hash21(vec2f(id.xy)) * 6.28;
    let ct = sqrt((1. - u) / (1. + (a * a - 1.) * u));
    let st = sqrt(1. - ct * ct);
    let h = tb * vec2f(cos(phi), sin(phi)) * st + n * ct;
    let l = reflect(-n, h);
    let nl = dot(n, l);
    if (nl <= 0.) { continue; }
    let pdf = distributionGGX(ct, a) * .25;
    let lod = .5 * log2(4. * PI / (128. * pdf) / (4. * PI / (P.size * P.size))) + .6;
    sum += min(textureSampleLevel(src, smp, octMapUv(l), id.z, max(lod, 0.)).rgb, vec3f(30.)) * nl;
    weight += nl;
  }
  textureStore(dst, id.xy, id.z, vec4f(sum / max(weight, 1e-4), 1.));
}
