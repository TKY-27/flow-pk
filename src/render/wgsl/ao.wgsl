// Ground-truth ambient occlusion at half resolution. The lightmap already holds occlusion between static surfaces down to
// its texel size, so between two static points only the last few centimetres count here. Anything involving a moving
// object, which the bake never saw, counts at full reach.
@group(0) @binding(0) var<uniform> F: Frame;
@group(0) @binding(1) var depthTex: texture_depth_2d;
@group(0) @binding(2) var gNormal: texture_2d<f32>;
@group(0) @binding(3) var halfIn: texture_2d<f32>;
@group(0) @binding(4) var halfOut: texture_storage_2d<rgba16float, write>;
@group(0) @binding(5) var fullOut: texture_storage_2d<rgba16float, write>;

const REACH_STATIC = .22;
const REACH_MOVING = 1.1;

fn moving(px: vec2i) -> bool { return textureLoad(gNormal, px, 0).a > .5; }

@compute @workgroup_size(8, 8) fn trace(@builtin(global_invocation_id) id: vec3u) {
  let size = vec2i(F.size);
  let px = min(vec2i(id.xy) * 2 + vec2i(i32(F.index) & 1, (i32(F.index) >> 1u) & 1), size - 1);
  if (vec2i(id.xy).x * 2 >= size.x || vec2i(id.xy).y * 2 >= size.y) { return; }
  let depth = textureLoad(depthTex, px, 0);
  let z = viewZ(&F, depth);
  if (depth <= 0. || F.flags.x < .5 || z > 90.) { textureStore(halfOut, id.xy, vec4f(1., min(z, 6e4), 0., 0.)); return; }
  let uv = (vec2f(px) + .5) * F.invSize;
  let p = worldAt(&F, uv, depth);
  let g = textureLoad(gNormal, px, 0);
  let n = octDecode(g.xy * 2. - 1.);
  let self_ = g.a > .5;
  let v = normalize(F.cam - p);
  let pxPerMetre = F.size.y / (2. * F.tanHalf.y * z);
  let radius = min(REACH_MOVING * pxPerMetre, F.size.y * .16);
  if (radius < 2.) { textureStore(halfOut, id.xy, vec4f(1., z, 0., 0.)); return; }
  let turn = ign(vec2f(id.xy), F.index);
  let shift = ign(vec2f(id.yx) + 31., F.index);
  var total = 0.;
  let slices = 2;
  let steps = 5;
  for (var s = 0; s < slices; s++) {
    let phi = (f32(s) + turn) * PI / f32(slices);
    let dir = vec2f(cos(phi), sin(phi));
    // Slice plane from the screen direction, in world space.
    let ahead = worldAt(&F, uv + dir * F.invSize * 8., depth) - p;
    let axis = normalize(cross(ahead, v));
    let tangent = cross(v, axis);
    let nProj = n - axis * dot(n, axis);
    let nLen = length(nProj);
    let cosN = clamp(dot(nProj, v) / max(nLen, 1e-4), -1., 1.);
    let gamma = sign(dot(nProj, tangent)) * acos(cosN);
    var h = vec2f(-1.);
    for (var side = 0; side < 2; side++) {
      let sgn = f32(side) * 2. - 1.;
      let floor_ = cos(gamma + sgn * PI * .5);
      var top = floor_;
      for (var i = 0; i < steps; i++) {
        let t = (f32(i) + shift) / f32(steps);
        let q = vec2i(vec2f(px) + .5 + dir * sgn * (1.5 + t * t * radius));
        if (any(q < vec2i(0)) || any(q >= size)) { break; }
        let dq = textureLoad(depthTex, q, 0);
        if (dq <= 0.) { continue; }
        let w = worldAt(&F, (vec2f(q) + .5) * F.invSize, dq) - p;
        let l = length(w);
        let reach = select(REACH_STATIC, REACH_MOVING, self_ || moving(q));
        let fade = saturate(1.6 - 1.6 * l / reach);
        top = max(top, mix(floor_, dot(w / max(l, 1e-4), v), fade));
      }
      h[side] = top;
    }
    let h0 = gamma + max(-acos(clamp(h.x, -1., 1.)) - gamma, -PI * .5);
    let h1 = gamma + min(acos(clamp(h.y, -1., 1.)) - gamma, PI * .5);
    let arc = .25 * (-cos(2. * h0 - gamma) + cosN + 2. * h0 * sin(gamma)) + .25 * (-cos(2. * h1 - gamma) + cosN + 2. * h1 * sin(gamma));
    total += nLen * arc;
  }
  textureStore(halfOut, id.xy, vec4f(saturate(total / f32(slices)), z, 0., 0.));
}

@compute @workgroup_size(8, 8) fn upsample(@builtin(global_invocation_id) id: vec3u) {
  if (any(id.xy >= vec2u(F.size))) { return; }
  let depth = textureLoad(depthTex, id.xy, 0);
  if (depth <= 0.) { textureStore(fullOut, id.xy, vec4f(1.)); return; }
  let z = viewZ(&F, depth);
  let c = vec2f(id.xy) * .5 - .25;
  let base = vec2i(floor(c));
  let limit = vec2i((F.size - 1.) * .5);
  var sum = 0.;
  var weight = 0.;
  for (var y = -1; y <= 2; y++) {
    for (var x = -1; x <= 2; x++) {
      let q = clamp(base + vec2i(x, y), vec2i(0), limit);
      let s = textureLoad(halfIn, q, 0).xy;
      let d = vec2f(base + vec2i(x, y)) - c;
      let w = exp(-.55 * dot(d, d)) / (.02 + abs(s.y - z) / (z * .02 + .01));
      sum += s.x * w;
      weight += w;
    }
  }
  textureStore(fullOut, id.xy, vec4f(sum / weight));
}
