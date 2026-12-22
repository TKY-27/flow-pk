// The static world's meshes for vertex shaders. The index buffer holds, for every corner that survived culling, its cluster's
// place in the list of visible clusters (upper 23 bits) and the first corner of the cluster that uses the same vertex (lower 9),
// so one draw covers all chunks and all copies of all props, and equal corners still share one vertex shader run.
// A vertex is six words, written by pack.ts:
//   0-1 position on the part's grid, 21 bits per axis    2 octahedral normal, 12 bits each, then the material
//   3   texture coordinate on the part's grid            4 lightmap coordinate        5 colour
@group(1) @binding(0) var<storage, read> gVertices: array<u32>;
@group(1) @binding(1) var<storage, read> gSource: array<u32>;
@group(1) @binding(2) var<storage, read> gClusters: array<Cluster>;
@group(1) @binding(3) var<storage, read> gVisible: array<vec4u>;
@group(1) @binding(4) var<storage, read> gInstances: array<Instance>;
@group(1) @binding(5) var<storage, read> gParts: array<Part>;

struct Corner { at: u32, part: u32, instance: u32, pos: vec3f }

fn corner(index: u32) -> Corner {
  let seen = gVisible[index >> 9u].xy;
  let p = gClusters[seen.x].info >> 16u;
  let i = seen.y;
  let at = (gParts[p].firstVertex + (gSource[gClusters[seen.x].first + (index & 511u)] & 0x7fffffu)) * 6u;
  let a = gVertices[at];
  let b = gVertices[at + 1u];
  let q = vec3u(a & 0x1fffffu, (a >> 21u) | ((b & 0x3ffu) << 11u), (b >> 10u) & 0x1fffffu);
  let local = gParts[p].origin + vec3f(q) * gParts[p].step_;
  // Chunks stand where they were built: skipping the turn keeps their coordinates exact, and with them their shared edges.
  let turned = select(turn(gInstances[i].turn, local), local, gInstances[i].turn.w == 1.) * gInstances[i].scale;
  return Corner(at, p, i, gInstances[i].pos + turned);
}
fn cornerNormal(c: Corner) -> vec3f {
  let w = gVertices[c.at + 2u];
  return turn(gInstances[c.instance].turn, octDecode(vec2f(f32(w & 0xfffu), f32((w >> 12u) & 0xfffu)) / 4095. * 2. - 1.));
}
fn cornerMaterial(c: Corner) -> u32 { return gVertices[c.at + 2u] >> 24u; }
fn cornerUv(c: Corner) -> vec2f {
  let w = gVertices[c.at + 3u];
  return gParts[c.part].uvOrigin + vec2f(f32(w & 0xffffu), f32(w >> 16u)) * gParts[c.part].uvStep;
}
// Lightmap coordinate in the atlas. Exactly (0, 0) in the mesh means there is no lightmap, and stays (0, 0).
fn cornerLightUv(c: Corner) -> vec2f {
  let w = gVertices[c.at + 4u];
  if (w == 0u || gInstances[c.instance].light.x == 0.) { return vec2f(0.); }  // or the light has not arrived
  return unpack2x16unorm(w) * gInstances[c.instance].light.xy + gInstances[c.instance].light.zw;
}
fn cornerColor(c: Corner) -> vec4f { return unpack4x8unorm(gVertices[c.at + 5u]); }
