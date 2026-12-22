// How skin and hair answer to light. Class 3 of the G-buffer; g3.r (flowKind) below .5 is skin, above it hair, whose strand
// direction it then holds. g3.a (flowThin) is how wet the skin is. Included by lighting.wgsl.

// Mean distances that light travels sideways in skin, metres: red goes far, blue hardly leaves the spot it entered.
const SPREAD = vec3f(.0021, .00080, .00042);
const SKIN_TAPS = 9;

struct Flesh { direct: vec3f, soft: vec3f }  // soft: the normal that the ambient light sees

// Whether other moving things, or the body itself, stand between the sun and a point. One tap, for averaging.
fn movingTap(p: vec3f, n: vec3f) -> f32 {
  for (var i = STATIC_CASCADES; i < STATIC_CASCADES + 2; i++) {
    let c = S.cascades[i];
    let q = lightSpace(&S, p + n * c.texel * 1.2, F.sunDir);
    if (!covers(&S, i, q)) { continue; }
    let uv = (q.xy - c.center) / (2. * c.half) * vec2f(1., -1.) + .5;
    return textureSampleCompareLevel(movingMap, cmp, uv, i - STATIC_CASCADES, (q.z - c.zMin) / c.zRange + c.texel * .8 / c.zRange);
  }
  return 1.;
}

// What comes through from behind: ears, nostrils and the edges of fingers glow red. The shadow map knows where the light went in.
fn through(p: vec3f, n: vec3f, turn: f32) -> vec3f {
  for (var i = STATIC_CASCADES; i < STATIC_CASCADES + 2; i++) {
    let c = S.cascades[i];
    let q = lightSpace(&S, p - n * .0006, F.sunDir);
    if (!covers(&S, i, q)) { continue; }
    let dims = vec2f(textureDimensions(movingMap));
    // The deepest of five: one texel at the rim of a shadow must not make thick flesh look thin.
    var deep = 0.;
    for (var k = 0; k < 5; k++) {
      let o = vogel(f32(k), 5., turn) * max(.002, c.texel * .7);
      let uv = (q.xy + o - c.center) / (2. * c.half) * vec2f(1., -1.) + .5;
      deep = max(deep, textureLoad(movingMap, vec2i(uv * dims), i - STATIC_CASCADES, 0) * c.zRange + c.zMin - q.z);
    }
    return vec3f(.34, .055, .025) * exp(-deep / vec3f(.0042, .0013, .0009)) + vec3f(.07, .004, .001) * exp(-deep / .0095);
  }
  return vec3f(0.);
}

// `lit`: sun that reaches this pixel. `world`: the same without moving things.
fn skinLight(px: vec2i, p: vec3f, n: vec3f, V: vec3f, albedo: vec3f, rough: f32, wet: f32, lit: f32, world: f32, dist: f32, turn: f32) -> Flesh {
  let L = F.sunDir;
  let nl = dot(n, L);
  let perMetre = F.size.y * .5 / F.tanHalf.y / dist;
  let D = SPREAD.r;
  var light = vec3f(0.);
  var weight = vec3f(0.);
  var soft = n;
  if (D * 3. * perMetre > .7) {
    // Gather what entered nearby. Radii follow the red profile, so every tap counts (Burley 2015).
    var normals = vec3f(0.);
    for (var k = 0; k < SKIN_TAPS; k++) {
      let u = (f32(k) + fract(turn * 3.7 + .5)) / f32(SKIN_TAPS) * .97;
      let r = -3. * D * log(1. - u);
      let a = f32(k) * 2.39996323 + turn;
      let at = px + vec2i(round(vec2f(cos(a), sin(a)) * r * perMetre));
      let d = textureLoad(depthTex, at, 0);
      let g = textureLoad(gNormal, at, 0);
      if (d <= 0. || u32(g.w * 3. + .5) != 3u) { continue; }
      let pj = worldAt(&F, (vec2f(at) + .5) * F.invSize, d);
      let nj = octDecode(g.xy * 2. - 1.);
      let far = max(length(pj - p), r);
      let w = (exp(-far / SPREAD) + exp(-far / (3. * SPREAD))) * (.75 * D / SPREAD) / exp(-r / (3. * D));
      let e = saturate(dot(nj, L));
      light += w * select(0., e * movingTap(pj, nj), e > 0.);
      weight += w;
      normals += nj * w.r;
    }
    light = light / max(weight, vec3f(1e-4)) * world;
    // The sharp part of the profile is this pixel itself, with its proper shadow.
    let own = vec3f(.0, .22, .42);
    light = mix(light, vec3f(saturate(nl) * lit), own);
    soft = normalize(normals + n * .3);
  } else {
    // Too far away to resolve: wrap the terminator instead.
    let w = vec3f(.16, .06, .03);
    light = saturate((nl + w) / (1. + w)) * mix(lit, world, step(nl, 0.) * .5);
  }
  var out = albedo * light * .97 / PI;
  let behind = smoothstep(.12, .85, -nl);
  if (behind > 0. && world > 0.) { out += sqrt(albedo) * through(p, n, turn) * behind * world / PI; }
  if (nl > 0. && lit > 0.) {
    // Skin shines at two scales: a broad sheen of dry cells and a tighter one of oil, and sweat lies on top like water.
    let h = normalize(V + L);
    let nh = saturate(dot(n, h));
    let nv = max(dot(n, V), 1e-3);
    let f = .028 + .972 * pow(1. - saturate(dot(V, h)), 5.);
    let broad = min(rough * rough * 1.6 + .0024, 1.);
    let tight = min(rough * rough * .45 + .0024, 1.);
    var spec = distributionGGX(nh, broad) * visibilityGGX(nl, nv, broad) * .72 + distributionGGX(nh, tight) * visibilityGGX(nl, nv, tight) * .28;
    spec = spec * f + wet * distributionGGX(nh, .022) * visibilityGGX(nl, nv, .022) * f * .35;
    out += vec3f(min(spec, 60.) * nl * lit);
  }
  return Flesh(out * F.sunE, soft);
}

// Frame around a normal, the same as in the hair material (Duff et al. 2017).
fn strandOf(n: vec3f, kind: f32) -> vec3f {
  let s = select(-1., 1., n.z >= 0.);
  let a = -1. / (s + n.z);
  let b = n.x * n.y * a;
  let phi = (kind - .504) / .494 * 2. * PI;
  return vec3f(1. + s * n.x * n.x * a, s * b, -s * n.x) * cos(phi) + vec3f(b, s + n.y * n.y * a, -n.y) * sin(phi);
}
fn bell(width: f32, x: f32) -> f32 { return exp(-.5 * x * x / (width * width)) / (sqrt(2. * PI) * width); }

// Light on a strand: a white glint off its surface, a coloured one from inside, and what passes through (Marschner 2003,
// fitted by Karis 2016).
fn hairLight(n: vec3f, strand: vec3f, V: vec3f, albedo: vec3f, rough: f32, lit: f32) -> vec3f {
  let L = F.sunDir;
  let sl = clamp(dot(strand, L), -1., 1.);
  let sv = clamp(dot(strand, V), -1., 1.);
  let half_ = cos(.5 * abs(asin(sv) - asin(sl)));
  let lp = L - sl * strand;
  let vp = V - sv * strand;
  let phi = dot(lp, vp) / sqrt(max(dot(lp, lp) * dot(vp, vp), 1e-5));
  let halfPhi = sqrt(saturate(.5 + .5 * phi));
  let w = rough * rough;
  let vl = dot(V, L);
  var s = vec3f(bell(w, sl + sv + .07) * .25 * halfPhi * (.046 + .954 * pow(1. - sqrt(saturate(.5 + .5 * vl)), 5.)));
  let tint = pow(max(albedo, vec3f(1e-4)), vec3f(.8 / max(half_, .2)));
  let fr = .046 + .954 * pow(1. - half_ * .5, 5.);
  s += bell(w * 2., sl + sv - .14) * exp(17. * phi - 16.78) * (1. - fr) * (1. - fr) * fr * tint;
  s += bell(w * .5, sl + sv - .035) * exp(-3.65 * phi - 3.98) * (1. - fr) * (1. - fr) * sqrt(max(albedo, vec3f(0.)));
  // The rest scatters between the strands.
  let fake = normalize(V - strand * sv);
  let wrap = saturate((dot(normalize(mix(fake, n, .65)), L) + .35) / 1.8);
  let around = sqrt(albedo) * wrap / PI * pow(albedo / max(luma(albedo), 1e-4), vec3f(1. - lit)) * .35;
  return (s + around) * lit * F.sunE * smoothstep(-.35, .15, dot(n, L));
}
