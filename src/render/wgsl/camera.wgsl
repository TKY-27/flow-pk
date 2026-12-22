// The action camera: metering, shutter, glare, tone curve, sharpening, noise. Works on the resolved image in output space.
struct Camera {
  shutter: f32,      // exposure time divided by frame time
  glare: f32,
  noise: f32,
  sharpen: f32,
  balance: vec3f,    // white balance gains
  bias: f32,         // exposure compensation, stops
  minExposure: f32,
  maxExposure: f32,
  adaptUp: f32,      // speed towards brighter scenes, 1/s
  adaptDown: f32,
  vignette: f32,
  fringe: f32,       // lateral colour at the corners, output pixels
  reset: f32,
  raw: f32,          // 1: skip the tone curve (debug views)
  local: f32,        // local tone mapping: 0 none, 1 flattens large light differences completely
  fade: f32,         // to black, after everything
  pad1: f32, pad2: f32,
}
struct Meter { exposure: f32, average: f32, warm: vec2f }  // warm: gains on red and blue that follow the light of the scene

@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var<uniform> C: Camera;
@group(0) @binding(2) var smp: sampler;

@group(1) @binding(0) var image: texture_2d<f32>;
@group(1) @binding(1) var second: texture_2d<f32>;
@group(1) @binding(2) var<storage, read_write> meter: Meter;
@group(1) @binding(3) var target_: texture_storage_2d<rgba16float, write>;

// --- Metering: centre-weighted average of log luminance, bright sky discounted like a camera's matrix mode; and the colour of the light
var<workgroup> sums: array<vec4f, 256>;
@compute @workgroup_size(16, 16) fn expose(@builtin(local_invocation_index) i: u32, @builtin(local_invocation_id) id: vec3u) {
  let uv = (vec2f(id.xy) + .5) / 16.;
  var l = 0.;
  var hue = vec2f(0.);
  for (var k = 0; k < 4; k++) {
    let o = (vec2f(f32(k & 1), f32(k >> 1u)) - .5) / 32.;
    let c = textureSampleLevel(image, smp, uv + o, 0.).rgb * C.balance;
    l += log2(clamp(luma(c), 1e-5, 6.)) * .25;
    // The sky says nothing about the colour of the light down here.
    let sky = textureSampleLevel(second, smp, uv + o, 0.).z > 5e4;
    hue += select(log2(max(c.rb, vec2f(1e-6)) / max(c.g, 1e-6)), vec2f(0.), sky) * .25;
  }
  let q = (uv - vec2f(.5, .54)) * vec2f(1.5, 1.8);
  let w = exp(-2.2 * dot(q, q)) + .12;
  sums[i] = vec4f(l * w, w, hue * w);
  workgroupBarrier();
  for (var step_ = 128u; step_ > 0u; step_ >>= 1u) {
    if (i < step_) { sums[i] += sums[i + step_]; }
    workgroupBarrier();
  }
  if (i == 0u) {
    let average = exp2(sums[0].x / sums[0].y);
    // A meter pulls only part of the way to middle grey: a white city should look white.
    // Shade is opened further than sun is held back, which is how these cameras behave. In a room, a hundred times darker than the
    // street, the camera opens until the walls are bright, and lets the windows go.
    let pull = select(.5, mix(.8, .92, smoothstep(-3., -7., log2(average))), average < .30);
    let target_ev = clamp(1.12 * pow(average / .30, -pull), C.minExposure, C.maxExposure) * exp2(C.bias);
    let was = meter.exposure;
    let rate = select(C.adaptUp, C.adaptDown, target_ev < was);
    let next = was * pow(target_ev / max(was, 1e-4), 1. - exp(-F.mist.z * rate));
    meter.exposure = select(next, target_ev, C.reset > .5 || !(was > 0.));
    meter.average = average;
    // White balance follows a cool light half of the way, more slowly. Sun and shade together, the usual view, stay as they are.
    let blue = sums[0].zw / sums[0].y;
    let excess = clamp(blue.y - blue.x - .1, 0., 1.5) * .6;
    let gains = exp2(vec2f(excess, -excess) * .5);
    let calm = 1. - exp(-F.mist.z * 1.2);
    meter.warm = select(mix(meter.warm, gains, calm), gains, C.reset > .5 || !(meter.warm.x > 0.));
  }
}

// --- Shutter: per-pixel motion blur along the dominant velocity of the neighbourhood (McGuire 2012) ---------------
@compute @workgroup_size(8, 8) fn tiles(@builtin(global_invocation_id) id: vec3u) {
  let dims = textureDimensions(target_);
  if (any(id.xy >= dims)) { return; }
  var best = vec2f(0.);
  let size = vec2i(textureDimensions(second));
  for (var y = 0; y < 8; y++) {
    for (var x = 0; x < 8; x++) {
      let v = textureLoad(second, min(vec2i(id.xy) * 16 + vec2i(x, y) * 2, size - 1), 0).xy;
      if (dot(v, v) > dot(best, best)) { best = v; }
    }
  }
  textureStore(target_, id.xy, vec4f(best, 0., 0.));
}
@compute @workgroup_size(8, 8) fn spread(@builtin(global_invocation_id) id: vec3u) {
  let dims = vec2i(textureDimensions(target_));
  if (any(vec2i(id.xy) >= dims)) { return; }
  var best = vec2f(0.);
  for (var y = -1; y <= 1; y++) {
    for (var x = -1; x <= 1; x++) {
      let v = textureLoad(second, clamp(vec2i(id.xy) + vec2i(x, y), vec2i(0), dims - 1), 0).xy;
      if (dot(v, v) > dot(best, best)) { best = v; }
    }
  }
  textureStore(target_, id.xy, vec4f(best, 0., 0.));
}
@group(2) @binding(0) var velocity: texture_2d<f32>;
@compute @workgroup_size(8, 8) fn blur(@builtin(global_invocation_id) id: vec3u) {
  if (any(id.xy >= vec2u(F.outSize))) { return; }
  let uv = (vec2f(id.xy) + .5) * F.invOutSize;
  let here = textureLoad(image, id.xy, 0).rgb;
  let turn = ign(vec2f(id.xy), F.index) - .5;
  let tile = textureSampleLevel(second, smp, uv + (vec2f(turn, ign(vec2f(id.yx), F.index) - .5)) * F.invOutSize * 14., 0.).xy;
  let longest = tile * C.shutter * F.outSize;
  let len = length(longest);
  if (len < 1.2) { textureStore(target_, id.xy, vec4f(here, 1.)); return; }
  let cap = min(1., F.outSize.y * .055 / len);
  let along = longest * cap;
  let own = textureLoad(velocity, id.xy, 0);
  let ownLen = max(length(own.xy * C.shutter * F.outSize) * cap, .5);
  let taps = 9;
  var sum = here * (1. / ownLen);
  var weight = 1. / ownLen;
  for (var i = 0; i < taps; i++) {
    let t = (f32(i) + turn + .5) / f32(taps) - .5;
    let q = uv + along * t * F.invOutSize;
    let v = textureSampleLevel(velocity, smp, q, 0.);
    let d = abs(t) * len * cap;
    let vLen = max(length(v.xy * C.shutter * F.outSize) * cap, .5);
    let front = saturate(1. - (v.z - own.z) / (.04 * own.z + .05));
    let behind = saturate(1. - (own.z - v.z) / (.04 * own.z + .05));
    let w = front * saturate(1. - d / vLen) + behind * saturate(1. - d / ownLen) + 2. * (1. - smoothstep(.95 * vLen, 1.05 * vLen, d)) * (1. - smoothstep(.95 * ownLen, 1.05 * ownLen, d));
    sum += textureSampleLevel(image, smp, q, 0.).rgb * w;
    weight += w;
  }
  textureStore(target_, id.xy, vec4f(sum / weight, 1.));
}

// --- Glare: what a real lens scatters. Wide, faint, and only visible around very bright things ---------------------
@compute @workgroup_size(8, 8) fn shrink(@builtin(global_invocation_id) id: vec3u) {
  let dims = textureDimensions(target_);
  if (any(id.xy >= dims)) { return; }
  let uv = (vec2f(id.xy) + .5) / vec2f(dims);
  let t = 1. / vec2f(textureDimensions(image));
  var c = min(textureSampleLevel(image, smp, uv, 0.).rgb, vec3f(500.)) * .25;
  for (var i = 0; i < 4; i++) {
    let s = vec2f(f32(i & 1) * 2. - 1., f32(i >> 1u) * 2. - 1.);
    c += min(textureSampleLevel(image, smp, uv + s * t, 0.).rgb, vec3f(500.)) * .125;
    c += min(textureSampleLevel(image, smp, uv + vec2f(s.x + s.y, s.x - s.y) * t, 0.).rgb, vec3f(500.)) * .0625;
  }
  textureStore(target_, id.xy, vec4f(c, 1.));
}
@compute @workgroup_size(8, 8) fn grow(@builtin(global_invocation_id) id: vec3u) {
  let dims = textureDimensions(target_);
  if (any(id.xy >= dims)) { return; }
  let uv = (vec2f(id.xy) + .5) / vec2f(dims);
  let t = 1. / vec2f(textureDimensions(second));
  var c = textureSampleLevel(second, smp, uv, 0.).rgb * .25;
  for (var i = 0; i < 4; i++) {
    let s = vec2f(f32(i & 1) * 2. - 1., f32(i >> 1u) * 2. - 1.);
    c += textureSampleLevel(second, smp, uv + s * t, 0.).rgb * .0625 + textureSampleLevel(second, smp, uv + vec2f(s.x + s.y, s.x - s.y) * .5 * t * 1.41, 0.).rgb * .125;
  }
  textureStore(target_, id.xy, vec4f(mix(textureSampleLevel(image, smp, uv, 0.).rgb, c, .62), 1.));
}

// --- Local tone mapping: a bilateral grid holds the average log luminance of each region at each brightness level ------
// Screen cells of 1/32 height, 24 levels over 18 stops. Because regions are separated by brightness as well as position,
// lifting a dark lane does not draw a halo around the sunlit wall at its end.
const GRID = vec3i(56, 32, 24);
fn level(l: f32) -> f32 { return saturate((l + 13.) / 18.) * 23.; }
@group(2) @binding(0) var<storage, read_write> bins: array<atomic<u32>>;   // per cell: sum of log luminance, count
@group(2) @binding(1) var gridOut: texture_storage_3d<rgba16float, write>;
@group(2) @binding(2) var gridIn: texture_3d<f32>;

@compute @workgroup_size(8, 8) fn splat(@builtin(global_invocation_id) id: vec3u) {
  let dims = textureDimensions(image);  // the half-size glare level
  if (any(id.xy >= dims)) { return; }
  let l = log2(max(luma(textureLoad(image, id.xy, 0).rgb), 1e-5));
  let cell = vec2i((vec2f(id.xy) + .5) / vec2f(dims) * vec2f(GRID.xy));
  let z = i32(level(l) + .5);
  let k = u32(((z * GRID.y + cell.y) * GRID.x + cell.x) * 2);
  atomicAdd(&bins[k], u32((l + 20.) * 256.));
  atomicAdd(&bins[k + 1u], 1u);
}
@compute @workgroup_size(4, 4, 4) fn gather(@builtin(global_invocation_id) id: vec3u) {
  let c = vec3i(id);
  if (any(c >= GRID)) { return; }
  let k = u32(((c.z * GRID.y + c.y) * GRID.x + c.x) * 2);
  let sum = f32(atomicExchange(&bins[k], 0u)) / 256.;
  let n = f32(atomicExchange(&bins[k + 1u], 0u));
  textureStore(gridOut, c, vec4f(sum - n * 20., n, 0., 0.));
}
@compute @workgroup_size(4, 4, 4) fn soften(@builtin(global_invocation_id) id: vec3u) {
  let c = vec3i(id);
  if (any(c >= GRID)) { return; }
  var sum = vec2f(0.);
  for (var z = -2; z <= 2; z++) { for (var y = -2; y <= 2; y++) { for (var x = -2; x <= 2; x++) {
    let w = exp(-.35 * f32(x * x + y * y) - .45 * f32(z * z));
    sum += textureLoad(gridIn, clamp(c + vec3i(x, y, z), vec3i(0), GRID - 1), 0).xy * w;
  } } }
  // The average of the whole region, whatever its levels, beside it.
  var all = vec2f(0.);
  for (var z = 0; z < GRID.z; z++) { all += textureLoad(gridIn, vec3i(c.xy, z), 0).xy; }
  textureStore(gridOut, c, vec4f(sum, all));
}

// --- Output -------------------------------------------------------------------------------------------------------
@group(2) @binding(0) var<storage, read> metered: Meter;
@group(2) @binding(1) var grid: texture_3d<f32>;
const LIFT = 1.5;
const TOE = 1.62;

fn localGain(c: vec3f, uv: vec2f) -> f32 {
  if (C.local <= 0.) { return 1.; }
  let l = log2(max(luma(c), 1e-5));
  let g = textureSampleLevel(grid, smp, vec3f(uv, (level(l) + .5) / 24.), 0.);
  let own = select(g.x / max(g.y, 1e-3), l, g.y < .02);
  // A gap, an open window or a dark coat inside a bright region is small, not in shade: it follows the region and stays dark.
  let base = max(own, min(g.z / max(g.w, 1e-3) - 1.6, own + 3.));
  let stops = base + log2(metered.exposure) - log2(.42);  // distance of this region from a comfortable mid level
  // Highlights give way first; shade is opened, but never to the brightness of the sun.
  return exp2(-C.local * (LIFT * clamp(stops + 1.2, -6., 0.) + clamp(stops - .75, 0., 4.) * 1.15));
}

@vertex fn screen(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return vec4f(f32(i & 1u) * 4. - 1., f32(i >> 1u) * 4. - 1., 0., 1.); }

// Straight through the mid tones, a soft toe and an exponential shoulder (after Uchimura 2017).
fn toneCurve(x: vec3f) -> vec3f {
  let m = .22;
  let straight = .34;
  let start = m + straight;
  let k = 1. / (1. - start);
  let toe = m * pow(max(x, vec3f(1e-5)) / m, vec3f(TOE));
  let shoulder = 1. - (1. - start) * exp(-k * (x - start));
  let w0 = 1. - smoothstep(vec3f(0.), vec3f(m), x);
  let w2 = step(vec3f(start), x);
  return toe * w0 + x * (1. - w0 - w2) + shoulder * w2;
}
fn develop(c: vec3f) -> vec3f {
  var x = c * metered.exposure * C.balance * vec3f(metered.warm.x, 1., metered.warm.y);
  // Sensor channels overlap: strong light of any colour drifts towards white instead of clipping one channel at a time.
  let l = luma(x);
  x = mix(vec3f(l), x, 1.16 - .45 * smoothstep(.9, 6., l));
  return toneCurve(x);
}
fn toSrgb(c: vec3f) -> vec3f { return select(1.055 * pow(max(c, vec3f(1e-6)), vec3f(1. / 2.4)) - .055, c * 12.92, c <= vec3f(.0031308)); }

@fragment fn present(@builtin(position) at_: vec4f) -> @location(0) vec4f {
  let px = vec2i(at_.xy);
  let uv = at_.xy * F.invOutSize;
  if (C.raw > .5) { return vec4f(toSrgb(saturate(textureLoad(image, px, 0).rgb)), 1.); }
  let q = (uv - .5) * vec2f(F.lens.z, 1.) * 2.;
  let r2 = dot(q, q) / (F.lens.z * F.lens.z + 1.);
  var c = textureLoad(image, px, 0).rgb;
  if (C.fringe > 0.) {
    let o = q * r2 * C.fringe * F.invOutSize;
    c.r = textureSampleLevel(image, smp, uv + o, 0.).r;
    c.b = textureSampleLevel(image, smp, uv - o, 0.).b;
  }
  let veil = textureSampleLevel(second, smp, uv, 0.).rgb;
  let fall = 1. - C.vignette * r2;
  let gain = localGain(c, uv) * fall;
  var out = develop(mix(c, veil, C.glare) * gain);
  if (C.sharpen > 0.) {
    // In-camera sharpening acts on the finished picture. Limited by local contrast, so edges do not ring.
    var lo = out; var hi = out; var around = vec3f(0.);
    for (var i = 0; i < 4; i++) {
      let o = vec2i(select(0, (i & 1) * 2 - 1, i < 2), select((i & 1) * 2 - 1, 0, i < 2));
      let s = develop(mix(textureLoad(image, clamp(px + o, vec2i(0), vec2i(F.outSize) - 1), 0).rgb, veil, C.glare) * gain);
      lo = min(lo, s); hi = max(hi, s); around += s * .25;
    }
    let room = sqrt(saturate(min(lo, 1. - hi) / max(hi, vec3f(1e-3))));
    out = clamp(out + (out - around) * C.sharpen * (.35 + .65 * room), lo * .92, hi * 1.06);
  }
  var s = toSrgb(saturate(out));
  // Photon noise is strongest in the shadows once the curve has lifted them; keep it below what the eye reads as grain.
  let n1 = hash21(at_.xy + fract(F.index * .61803) * 311.);
  let n2 = hash21(at_.yx * 1.31 + fract(F.index * .7548) * 173.);
  let gauss = (n1 + n2 - 1.);
  let chroma = vec3f(hash21(at_.xy * .71 + F.index % 97.), n1, hash21(at_.yx * .83 + F.index % 89.)) - .5;
  s += (gauss + chroma * .35) * C.noise * (.012 + .022 * (1. - luma(s))) ;
  s += (n2 - .5) / 255.;
  return vec4f(saturate(s) * (1. - C.fade), 1.);
}
