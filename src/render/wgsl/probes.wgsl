// Box-projected reflection probes. The including shader declares P (Probes), mapCells, maps and smp. Written by light.ts.
struct Probe { pos: vec4f, lo: vec4f, hi: vec4f }
struct Probes { origin: vec4f, cells: vec4f, far: vec4f, list: array<Probe, 300> }  // origin and side of a cell, cells per axis, layer used outside all boxes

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
    sum += textureSampleLevel(maps, smp, octMapUv(d), i, lod).rgb * w;
    left -= w;
    if (left <= .01) { return sum; }
  }
  return sum + left * textureSampleLevel(maps, smp, octMapUv(r), i32(P.far.x), lod).rgb;
}

