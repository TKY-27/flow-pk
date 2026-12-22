// Depth of field of a real lens: every point spreads into a disc whose size follows from focal length, aperture and focus.
// (setup) halves the picture and stores each point's disc, (reach) finds how far discs spread around a tile, (gather) collects
// at every pixel the discs that cover it, (join) lays the result over the sharp picture.
struct Lens {
  strength: f32,  // radius of the disc of a point at infinity, output pixels
  focus: f32,     // metres
  limit: f32,     // largest radius, output pixels
  pad: f32,
}
@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var<uniform> L: Lens;
@group(0) @binding(2) var smp: sampler;
@group(0) @binding(3) var image: texture_2d<f32>;
@group(0) @binding(4) var second: texture_2d<f32>;
@group(0) @binding(5) var output: texture_storage_2d<rgba16float, write>;

// Radius in output pixels, negative in front of the focus.
fn disc(distance: f32) -> f32 { return clamp(L.strength * (1. - L.focus / max(distance, .05)), -L.limit, L.limit); }

// image: sharp picture, second: velocity with the distance in z. Output: colour, radius in half pixels.
@compute @workgroup_size(8, 8) fn setup(@builtin(global_invocation_id) id: vec3u) {
  let size = textureDimensions(output);
  if (any(id.xy >= size)) { return; }
  let last = textureDimensions(image) - 1u;
  var c: array<vec4f, 4>;
  var front = 1e9;
  for (var i = 0u; i < 4u; i++) {
    let p = min(id.xy * 2u + vec2u(i & 1u, i >> 1u), last);
    c[i] = vec4f(textureLoad(image, p, 0).rgb, disc(textureLoad(second, p, 0).z) * .5);
    front = min(front, c[i].a);
  }
  var sum = vec4f(0.);
  for (var i = 0; i < 4; i++) { sum += vec4f(c[i].rgb, 1.) * exp(-(c[i].a - front)); }
  textureStore(output, id.xy, vec4f(sum.rgb / sum.a, front));
}

// image: from (setup). One texel per 16 half pixels: x the widest disc in front of the focus, y the widest of all.
@compute @workgroup_size(8, 8) fn reach(@builtin(global_invocation_id) id: vec3u) {
  if (any(id.xy >= textureDimensions(output))) { return; }
  let last = textureDimensions(image) - 1u;
  var far = vec2f(0.);
  for (var y = 0u; y < 8u; y++) { for (var x = 0u; x < 8u; x++) {
    let r = textureLoad(image, min(id.xy * 16u + vec2u(x, y) * 2u, last), 0).a;
    far = max(far, vec2f(max(-r, 0.), abs(r)));
  } }
  textureStore(output, id.xy, vec4f(far, 0., 0.));
}

const TAPS = 64;
// image: from (setup), second: from (reach). Output: blurred colour, how much of the pixel lies under discs from in front of it.
@compute @workgroup_size(8, 8) fn gather(@builtin(global_invocation_id) id: vec3u) {
  let size = textureDimensions(output);
  if (any(id.xy >= size)) { return; }
  let own = textureLoad(image, id.xy, 0);
  let tile = vec2i(id.xy / 16u);
  let tiles = vec2i(textureDimensions(second)) - 1;
  var near = 0.;
  for (var y = -2; y <= 2; y++) { for (var x = -2; x <= 2; x++) { near = max(near, textureLoad(second, clamp(tile + vec2i(x, y), vec2i(0), tiles), 0).x); } }
  let radius = max(near, abs(own.a));
  if (radius < .5) { textureStore(output, id.xy, vec4f(own.rgb, 0.)); return; }
  let turn_ = ign(vec2f(id.xy), 0.) * 6.2832;
  var sum = vec4f(own.rgb, 1.) / (1. + own.a * own.a);
  var over = 0.;
  for (var i = 0; i < TAPS; i++) {
    let r = sqrt((f32(i) + .5) / f32(TAPS)) * radius;
    let a = f32(i) * 2.39996323 + turn_;
    let s = textureSampleLevel(image, smp, (vec2f(id.xy) + .5 + vec2f(cos(a), sin(a)) * r) / vec2f(size), 0.);
    // What lies further back cannot spread over what stands in front of it.
    let e = select(abs(s.a), min(abs(s.a), abs(own.a)), s.a > own.a);
    let covers = saturate(e - r + 1.) / (1. + e * e);
    sum += vec4f(s.rgb, 1.) * covers;
    if (s.a < own.a - 1. && s.a < 0.) { over += covers * radius * radius / f32(TAPS); }
  }
  textureStore(output, id.xy, vec4f(sum.rgb / sum.a, saturate(over * 1.3)));
}

// image: sharp picture, second: from (gather); its alpha and the pixel's own disc decide how much of it shows.
@group(1) @binding(0) var velocity: texture_2d<f32>;
@compute @workgroup_size(8, 8) fn join(@builtin(global_invocation_id) id: vec3u) {
  let size = textureDimensions(output);
  if (any(id.xy >= size)) { return; }
  let sharp = textureLoad(image, id.xy, 0).rgb;
  let own = abs(disc(textureLoad(velocity, id.xy, 0).z));
  let uv = (vec2f(id.xy) + .5) / vec2f(size);
  // The samples of a wide disc lie far apart and are turned from pixel to pixel; a small average hides that.
  let spread = clamp(own * .16, 1.2, 5.);
  var soft = textureSampleLevel(second, smp, uv, 0.) * .2;
  for (var i = 0; i < 8; i++) {
    let a = f32(i) * .7854;
    soft += textureSampleLevel(second, smp, uv + vec2f(cos(a), sin(a)) * spread * select(.6, 1.2, (i & 1) == 0) / vec2f(size), 0.) * .1;
  }
  textureStore(output, id.xy, vec4f(mix(sharp, soft.rgb, max(smoothstep(.6, 2.2, own), soft.a)), 1.));
}
