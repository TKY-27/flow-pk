// Box-projected reflection probes. The including shader declares P (Probes), mapCells, maps and smp. Written by light.ts.
struct Probe { pos: vec4f, lo: vec4f, hi: vec4f }
struct Probes { origin: vec4f, cells: vec4f, far: vec4f, list: array<Probe, 300> }  // origin and side of a cell, cells per axis, layer used outside all boxes

// A texel of a probe covers several pixels of a mirror. Bilinear filtering would show slanted edges as teeth, so smooth surfaces take
// a cubic B-spline, in four bilinear samples.
fn mapAt(uv: vec2f, layer: i32, lod: f32) -> vec3f {
  if (lod > 1.) { return textureSampleLevel(maps, smp, uv, layer, lod).rgb; }
  let size = vec2f(textureDimensions(maps));
  let q = uv * size - .5;
  let f = fract(q);
  let c = floor(q) + .5;
  let w0 = (1. - f) * (1. - f) * (1. - f) / 6.;
  let w1 = (4. - 6. * f * f + 3. * f * f * f) / 6.;
  let w3 = f * f * f / 6.;
  let g = w0 + w1;
  let a = (c - 1. + w1 / g) / size;
  let b = (c + 1. + w3 / (1. - g)) / size;
  return (textureSampleLevel(maps, smp, a, layer, lod).rgb * g.x + textureSampleLevel(maps, smp, vec2f(b.x, a.y), layer, lod).rgb * (1. - g.x)) * g.y
       + (textureSampleLevel(maps, smp, vec2f(a.x, b.y), layer, lod).rgb * g.x + textureSampleLevel(maps, smp, b, layer, lod).rgb * (1. - g.x)) * (1. - g.y);
}

fn probeLight(p: vec3f, r: vec3f, rough: f32) -> vec3f {
  let lod = rough * 6.;
  var sum = vec3f(0.);
  var left = 1.;
  let cell = vec3i(floor((p - P.origin.xyz) / P.origin.w));
  var ids = vec4u(0xffffu);
  if (all(cell >= vec3i(0)) && all(cell < vec3i(P.cells.xyz))) { ids = textureLoad(mapCells, cell, 0); }
  // Smallest first, so a tight one wins and larger ones fill in towards its edge.
  for (var k = 0; k < 4; k++) {
    let i = ids[k];
    if (i == 0xffffu) { break; }
    let b = P.list[i];
    let inset = min(p - b.lo.xyz, b.hi.xyz - p);
    let w = saturate(1. + min(inset.x, min(inset.y, inset.z)) / .8) * left;  // full inside the box, gone 0.8 m outside it
    if (w <= 0.) { continue; }
    let t = max((b.lo.xyz - p) / r, (b.hi.xyz - p) / r);
    let hit = p + r * min(t.x, min(t.y, t.z)) - b.pos.xyz;
    let d = normalize(mix(hit, r, saturate(rough * 1.4 - .4)));
    sum += mapAt(octMapUv(d), i32(i), lod) * w;
    left -= w;
    if (left <= .01) { return sum; }
  }
  return sum + left * mapAt(octMapUv(r), i32(P.far.x), lod);
}

