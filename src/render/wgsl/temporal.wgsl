// Temporal anti-aliasing, upscaling and lens projection in one resolve.
// The scene is rendered rectilinear at a lower resolution. History lives in output space, after the lens, so the bent
// image is reconstructed directly from jittered samples and is never resampled a second time.
@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var color: texture_2d<f32>;       // rgb radiance, a distance, negative in the shadow of a moving object
@group(0) @binding(3) var depthTex: texture_depth_2d;
@group(0) @binding(4) var motion: texture_2d<f32>;      // moving objects: uv delta in render space; x > 4 means "static, use depth"
@group(0) @binding(5) var history: texture_2d<f32>;     // rgb, a: accumulated sample count
@group(0) @binding(6) var output: texture_storage_2d<rgba16float, write>;
@group(0) @binding(7) var velocityOut: texture_storage_2d<rgba16float, write>;  // xy: output-space uv delta, z: view distance
// What the neighbourhood of a pixel has looked like lately: darkest and brightest luma, the view distance they belong to, and
// how lately the shadow of a moving object lay here.
@group(0) @binding(8) var seen: texture_2d<f32>;
@group(0) @binding(9) var seenOut: texture_storage_2d<rgba16float, write>;
@group(0) @binding(10) var<storage, read> meter: vec4f;  // x: exposure of the last frame

// lens: x k, y tan(half fov) at the centre, z aspect, w tan(half fov) of the rendered rectangle.
// Division model: r_scene = r_image / (1 - k r_image^2).
fn outputToRender(uv: vec2f) -> vec2f {
  let q = (uv * 2. - 1.) * vec2f(F.lens.z, 1.);
  return q * F.lens.y / (1. - F.lens.x * dot(q, q)) / F.tanHalf * .5 + .5;
}
fn renderToOutput(uv: vec2f, lens: vec4f) -> vec2f {
  let q = (uv * 2. - 1.) * vec2f(lens.z, 1.) * lens.w / lens.y;
  let r2 = dot(q, q);
  let k = lens.x;
  let s = select((sqrt(1. + 4. * k * r2) - 1.) / (2. * k * max(r2, 1e-8)), 1., k * r2 < 1e-6);
  return q * s / vec2f(lens.z, 1.) * .5 + .5;
}

// Range compression keeps single bright samples from flickering; all blending happens in this space.
// Relative to what the camera shows, so that a dark room is judged as strictly as a sunlit roof.
var<private> gain: f32;
fn squash(c: vec3f) -> vec3f { let e = c * gain; return e / (1. + luma(e)); }
fn unsquash(c: vec3f) -> vec3f { return c / max(1. - luma(c), 1e-3) / gain; }
fn toYcc(c: vec3f) -> vec3f { return vec3f(dot(c, vec3f(.25, .5, .25)), dot(c, vec3f(.5, 0., -.5)), dot(c, vec3f(-.25, .5, -.25))); }
fn fromYcc(c: vec3f) -> vec3f { return vec3f(c.x + c.y - c.z, c.x + c.z, c.x - c.y - c.z); }

fn sharpHistory(uv: vec2f) -> vec4f {  // Catmull-Rom in five bilinear taps
  let size = F.outSize;
  let p = uv * size - .5;
  let f = fract(p);
  let c = floor(p) + .5;
  let w0 = f * (-.5 + f * (1. - .5 * f));
  let w1 = 1. + f * f * (-2.5 + 1.5 * f);
  let w2 = f * (.5 + f * (2. - 1.5 * f));
  let w3 = f * f * (-.5 + .5 * f);
  let w12 = w1 + w2;
  let t0 = (c - 1.) / size;
  let t3 = (c + 2.) / size;
  let t12 = (c + w2 / w12) / size;
  let a = textureSampleLevel(history, smp, vec2f(t12.x, t0.y), 0.) * w12.x * w0.y;
  let b = textureSampleLevel(history, smp, vec2f(t0.x, t12.y), 0.) * w0.x * w12.y;
  let d = textureSampleLevel(history, smp, t12, 0.) * w12.x * w12.y;
  let e = textureSampleLevel(history, smp, vec2f(t3.x, t12.y), 0.) * w3.x * w12.y;
  let g = textureSampleLevel(history, smp, vec2f(t12.x, t3.y), 0.) * w12.x * w3.y;
  let w = w12.x * w0.y + w0.x * w12.y + w12.x * w12.y + w3.x * w12.y + w12.x * w3.y;
  return max((a + b + d + e + g) / w, vec4f(0.));
}

@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) id: vec3u) {
  if (any(id.xy >= vec2u(F.outSize))) { return; }
  gain = select(F.exposure, meter.x, meter.x > 0.);
  let uvOut = (vec2f(id.xy) + .5) * F.invOutSize;
  let uv = clamp(outputToRender(uvOut), F.invSize, 1. - F.invSize);
  // The rasteriser moved the scene by the jitter, so the sample for scene point uv sits at uv + jitter.
  let at_ = (uv + F.jitter) * F.size - .5;
  let base = vec2i(round(at_));
  // Render pixels per output pixel here: under 1 at the centre of a wide lens.
  let scale = length(outputToRender(uvOut + vec2f(F.invOutSize.x, 0.)) - outputToRender(uvOut)) * F.size.x;
  let kernel = 1. / clamp(scale * .82, .42, .75);

  var sum = vec3f(0.);
  var weight = 0.;
  var m1 = vec3f(0.);
  var m2 = vec3f(0.);
  var lo = vec3f(1e9);
  var hi = vec3f(-1e9);
  var nearest = -1.;
  var nearestAt = base;
  var confidence = 0.;
  var shaded = 0.;
  let limit = vec2i(F.size) - 1;
  for (var y = -1; y <= 1; y++) {
    for (var x = -1; x <= 1; x++) {
      let q = clamp(base + vec2i(x, y), vec2i(0), limit);
      let sample_ = textureLoad(color, q, 0);
      let c = toYcc(squash(sample_.rgb));
      shaded = max(shaded, f32(sample_.a < 0.));
      let d = (vec2f(q) - at_) * kernel;
      let w = exp(-1.9 * dot(d, d));
      sum += c * w;
      weight += w;
      confidence = max(confidence, w);
      m1 += c;
      m2 += c * c;
      if (abs(x) + abs(y) < 2) { lo = min(lo, c); hi = max(hi, c); }
      let z = textureLoad(depthTex, q, 0);
      if (z > nearest) { nearest = z; nearestAt = q; }
    }
  }
  let now = sum / weight;
  m1 /= 9.;
  let sigma = sqrt(max(m2 / 9. - m1 * m1, vec3f(0.)));

  // Reproject with the nearest surface in the neighbourhood, so silhouettes carry their own motion.
  let nearUv = (vec2f(nearestAt) + .5) * F.invSize;
  var was: vec2f;
  var wasFar = -1.;  // distance the point had in the last frame, for what does not move by itself
  let object = textureLoad(motion, nearestAt, 0).xy;
  if (object.x < 4.) {
    was = uv - object;
  } else {
    let z = max(nearest, 1e-6);
    let p = worldAt(&F, uv + F.jitter, z);
    let before = projectUv(F.prevViewProj, p);
    was = before.xy;
    wasFar = select(-1., before.z, nearest > 0.);
  }
  let uvWas = renderToOutput(was, F.prevLens);
  let delta = uvOut - uvWas;
  let speed = length(delta * F.outSize);
  let onScreen = all(uvWas > vec2f(0.)) && all(uvWas < vec2f(1.));

  var result = now;
  var count = 1.;
  var range = vec2f(lo.x, hi.x);
  var hold = 0.;
  if (onScreen && F.index > 0.) {
    let past = sharpHistory(uvWas);
    var h = toYcc(squash(past.rgb));
    // Clip towards the mean of the neighbourhood. A static view earns a loose box, a moving one a tight one.
    // Detail finer than a pixel comes and goes with the jitter, so a still view must not judge history by one frame.
    let moving = saturate(speed / 1.5);
    // Unless the light changed: jitter moves single pixels, a passing shadow moves the average of the neighbourhood.
    var pastMean = 0.;
    for (var i = 0; i < 4; i++) {
      let o = (vec2f(f32(i & 1), f32(i >> 1u)) - .5) * 2.2 * F.invOutSize;
      pastMean += toYcc(squash(textureSampleLevel(history, smp, uvWas + o, 0.).rgb)).x * .25;
    }
    let recent = textureSampleLevel(seen, smp, uvWas, 0.);
    // Where the shadow of a moving object lies or lay a moment ago, history is not to be trusted.
    hold = max(shaded, recent.w * .85);
    // Elsewhere, on the same surface, what comes and goes is geometry thinner than a pixel, and history knows its average.
    let same = select(0., 1. - hold, wasFar > 0. && abs(recent.z - wasFar) < .03 * wasFar);
    let usual = max(sigma.x, .3 * (recent.y - recent.x) * same);
    let changed = smoothstep(2., 3., abs(pastMean - m1.x) / (usual + .004));
    let strict = max(moving, max(changed, hold));
    let gamma = mix(3.6, mix(1.6, .9, saturate(max(speed / 6., max(changed, hold)))), strict);
    let slack = mix(2.4, .2, strict);
    var a = max(m1 - sigma * gamma, lo - sigma * slack);
    var b = min(m1 + sigma * gamma, hi + sigma * slack);
    // A wire thinner than a pixel is missing from most frames. The average that history holds is right all the same, so the box
    // stays open to what was seen here in the last few frames, as long as it is the same surface under the same light.
    if (same > 0.) {
      range = vec2f(min(lo.x, mix(recent.x, lo.x, .1)), max(hi.x, mix(recent.y, hi.x, .1)));
      let open = (1. - changed) * same * vec2f(max(a.x - range.x, 0.), max(range.y - b.x, 0.));
      let tint = .4 * max(open.x, open.y);
      a -= vec3f(open.x, tint, tint);
      b += vec3f(open.y, tint, tint);
    }
    let center = (a + b) * .5;
    let extent = max((b - a) * .5, vec3f(.0015));
    let v = (h - center) / extent;
    let over = max(max(abs(v.x), abs(v.y)), abs(v.z));
    if (over > 1.) { h = center + (h - center) / over; }
    let keep = select(past.a, min(past.a, 6.), over > 1.8);
    // A gentle step: pixels that jump judge their neighbours by it, and rows of them would lock into a pattern.
    count = min(mix(keep, min(keep, 3.), changed) + confidence, mix(28., 9., saturate(speed / 24.)));
    let alpha = max(confidence / count, .03);
    // Ground uncovered a moment ago has no history to smooth its jitter, so it borrows from its neighbours at first.
    result = mix(h, mix(now, m1, .6 * saturate(1.5 - count * .5)), saturate(alpha));
  } else {
    result = mix(now, m1, .6);
  }
  textureStore(output, id.xy, vec4f(max(unsquash(fromYcc(result)), vec3f(0.)), count));
  let far = select(F.mist.w / max(nearest, 1e-9), 1e5, nearest <= 0.);
  textureStore(velocityOut, id.xy, vec4f(delta, far, 0.));
  textureStore(seenOut, id.xy, vec4f(range, far, hold));
}
