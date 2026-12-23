// GPU-driven visibility of the static world. Per view: (place) picks the levels of every chunk and prop copy that may be seen and
// lists their clusters, (cull) tests each cluster, (finish) gives every draw its share of the index buffer, (copy) writes the indices.
struct View {
  viewProj: mat4x4f,   // of the frame the depth pyramid was built from
  planes: array<vec4f, 6>,
  eye: vec4f,          // xyz: position for a perspective view or direction to the light, w: 1 perspective, 0 parallel
  pyramid: vec4f,      // size of its first mip (half the render size), its last mip, 1 if it may be used
  lodEye: vec4f,       // position levels are chosen from, w: pixels per unit tangent
  lod: vec4f,          // distance scale of the lens, distance that replaces the real one if not negative, smallest radius drawn in a parallel view
  size: vec4u,         // instances, room in the pair list, room in the index buffer
}
struct Draw { indexCount: atomic<u32>, instances: u32, firstIndex: u32, baseVertex: i32, firstInstance: u32 }
struct State {
  draws: array<Draw, 5>,  // 0 opaque, 1 coated glass, 2 clear glass, 3 and 4 the first two between levels
  listed: atomic<u32>,    // pairs from (place)
  late: atomic<u32>,      // pairs the old pyramid hides
  kept: atomic<u32>,      // visible clusters
  start: u32,             // first visible cluster of this phase
  lost: atomic<u32>,      // clusters or triangles that found no room
}
const ROW = 32768u;  // one dispatch dimension stops at 65535 groups
const DISSOLVES = 0x80000000u;
const OWNS = 0x40000000u;  // this level is the one its distance belongs to when nothing dissolves

@group(0) @binding(0) var<uniform> V: View;
@group(0) @binding(1) var<storage, read> instances: array<Instance>;
@group(0) @binding(2) var<storage, read> parts: array<Part>;
@group(0) @binding(3) var<storage, read> clusters: array<Cluster>;
@group(0) @binding(4) var<storage, read> source: array<u32>;
@group(0) @binding(5) var<storage, read_write> output: array<u32>;
@group(0) @binding(6) var<storage, read_write> S: State;
@group(0) @binding(7) var<storage, read_write> visible: array<vec4u>;  // cluster, instance, first index inside its draw, draw
@group(0) @binding(8) var<storage, read_write> pairs: array<vec2u>;    // cluster, instance + flags; the hidden ones from V.size.y on
@group(0) @binding(9) var pyramid: texture_2d<f32>;
// Dispatch sizes: 0-2 copy, 4-6 cullLate, 8-10 cull. Apart from the rest, because a buffer cannot be written while it drives a dispatch.
@group(1) @binding(0) var<storage, read_write> sizes: array<u32, 12>;

fn emptyDraw(i: u32) {
  atomicStore(&S.draws[i].indexCount, 0u);
  S.draws[i].instances = 1u;
  S.draws[i].firstIndex = 0u;
  S.draws[i].baseVertex = 0;
  S.draws[i].firstInstance = 0u;
}
fn dispatch(at: u32, groups: u32) {
  sizes[at] = min(groups, ROW);
  sizes[at + 1u] = (groups + ROW - 1u) / ROW;
  sizes[at + 2u] = 1u;
}

@compute @workgroup_size(1) fn reset() {
  for (var i = 0u; i < 5u; i++) { emptyDraw(i); }
  atomicStore(&S.listed, 0u);
  atomicStore(&S.late, 0u);
  atomicStore(&S.kept, 0u);
  atomicStore(&S.lost, 0u);
  S.start = 0u;
}

fn inPlanes(c: vec3f, r: f32) -> bool {
  for (var i = 0; i < 6; i++) { if (dot(V.planes[i].xyz, c) + V.planes[i].w < -r) { return false; } }
  return true;
}

@compute @workgroup_size(64) fn place(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= V.size.x) { return; }
  let it = &instances[id.x];
  let first = (*it).parts & 0xffffffu;
  for (var p = first; p < first + ((*it).parts >> 24u); p++) {
    let n = parts[p].clusters;
    if (n == 0u) { continue; }
    let c = (*it).pos + turn((*it).turn, parts[p].anchor) * (*it).scale;
    let r = parts[p].radius * (*it).scale;
    let d = select(distance(V.lodEye.xyz, c) * V.lod.x, V.lod.y, V.lod.y >= 0.);
    let near = parts[p].near;
    let far = parts[p].far;
    var flags = select(0u, OWNS, d >= near && d < far);
    if (V.eye.w > .5) {
      if (d < near * (1. - LOD_BAND) || d >= far * (1. + LOD_BAND)) { continue; }
      if ((near > 0. && d < near * (1. + LOD_BAND)) || d > far * (1. - LOD_BAND)) { flags |= DISSOLVES; }
    } else if (flags == 0u || r < V.lod.z) { continue; }
    if (!inPlanes(c, r)) { continue; }
    let at = atomicAdd(&S.listed, n);
    for (var k = 0u; k < n; k++) {
      if (at + k < V.size.y) { pairs[at + k] = vec2u(parts[p].firstCluster + k, id.x | flags); }
    }
  }
}

@compute @workgroup_size(1) fn placed() {
  let n = atomicLoad(&S.listed);
  if (n > V.size.y) { atomicAdd(&S.lost, n - V.size.y); }
  dispatch(8u, (min(n, V.size.y) + 63u) / 64u);
}

// Is the sphere entirely behind the farthest depth stored over its screen rectangle? Reversed depth: nearer is larger.
fn hidden(s: vec4f) -> bool {
  let c = V.viewProj * vec4f(s.xyz, 1.);
  if (c.w < s.w + .1) { return false; }
  let nearest = V.viewProj * vec4f(s.xyz + normalize(V.eye.xyz - s.xyz) * s.w, 1.);
  let uv = c.xy / c.w * vec2f(.5, -.5) + .5;
  let r = s.w * V.lodEye.w / (c.w - s.w) / (V.pyramid.xy * 2.);  // radius in uv, slightly generous
  let lo = saturate(uv - r);
  let hi = saturate(uv + r);
  let extent = (hi - lo) * V.pyramid.xy;
  let mip = clamp(ceil(log2(max(max(extent.x, extent.y), 1.))), 0., V.pyramid.z);
  let dims = vec2f(textureDimensions(pyramid, i32(mip)));
  let a = vec2i(min(lo * dims, dims - 1.));
  let b = vec2i(min(hi * dims, dims - 1.));
  let far = min(min(textureLoad(pyramid, a, i32(mip)).r, textureLoad(pyramid, b, i32(mip)).r),
                min(textureLoad(pyramid, vec2i(a.x, b.y), i32(mip)).r, textureLoad(pyramid, vec2i(b.x, a.y), i32(mip)).r));
  return nearest.z / nearest.w * 1.0006 < far;  // depths are written up to 0.05 % nearer, see vs in world.wgsl
}

fn sphereOf(pair: vec2u) -> vec4f {
  let s = clusters[pair.x].sphere;
  let i = pair.y & 0xffffffu;
  return vec4f(instances[i].pos + turn(instances[i].turn, s.xyz) * instances[i].scale, s.w * instances[i].scale);
}

fn keep(pair: vec2u) {
  let info = clusters[pair.x].info;
  let kind = (info >> 8u) & 3u;
  if (kind == 2u && (pair.y & OWNS) == 0u) { return; }  // clear glass switches at once
  let draw = select(kind, kind + 3u, (pair.y & DISSOLVES) != 0u && kind != 2u);
  let at = atomicAdd(&S.draws[draw].indexCount, (info & 0xffu) * 3u);
  visible[atomicAdd(&S.kept, 1u)] = vec4u(pair.x, pair.y & 0xffffffu, at, draw);
}

@compute @workgroup_size(64) fn cull(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) l: u32) {
  let k = (group.x + group.y * ROW) * 64u + l;
  if (k >= min(atomicLoad(&S.listed), V.size.y)) { return; }
  let pair = pairs[k];
  let s = sphereOf(pair);
  if (!inPlanes(s.xyz, s.w)) { return; }
  let c = clusters[pair.x];
  let axis = turn(instances[pair.y & 0xffffffu].turn, octDecode(unpack2x16snorm(c.axis)));
  if (V.eye.w > .5) {
    let d = s.xyz - V.eye.xyz;
    let far = length(d);
    if (dot(d, axis) >= c.cut * far + s.w) { return; }
    if (s.w * V.lodEye.w < .35 * far) { return; }  // under about two thirds of a pixel across
  } else if (dot(-V.eye.xyz, axis) >= c.cut) { return; }
  if (V.pyramid.w > .5 && ((c.info >> 8u) & 3u) != 2u && hidden(s)) {
    pairs[V.size.y + atomicAdd(&S.late, 1u)] = pair;
    return;
  }
  keep(pair);
}

// Before the second phase. Clear glass is drawn after both phases and never waits for the second, so its draw and the visible
// clusters of the first phase stay.
@compute @workgroup_size(1) fn resetLate() {
  dispatch(4u, (atomicLoad(&S.late) + 63u) / 64u);
  S.start = atomicLoad(&S.kept);
  for (var i = 0u; i < 5u; i++) { if (i != 2u) { emptyDraw(i); } }
}

// Second phase: clusters the old pyramid hid, tested against the pyramid of what has just been drawn.
@compute @workgroup_size(64) fn cullLate(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) l: u32) {
  let k = (group.x + group.y * ROW) * 64u + l;
  if (k >= atomicLoad(&S.late)) { return; }
  let pair = pairs[V.size.y + k];
  if (!hidden(sphereOf(pair))) { keep(pair); }
}

@compute @workgroup_size(1) fn finish() {
  var order = array<u32, 5>(2u, 0u, 1u, 3u, 4u);  // clear glass first, where the second phase leaves it alone
  var at = 0u;
  for (var i = 0; i < 5; i++) {
    let n = atomicLoad(&S.draws[order[i]].indexCount);
    let room = min(n, V.size.z - at);
    if (room < n) {
      atomicAdd(&S.lost, (n - room) / 3u);
      atomicStore(&S.draws[order[i]].indexCount, room);
    }
    S.draws[order[i]].firstIndex = at;
    at += room;
  }
  dispatch(0u, atomicLoad(&S.kept) - S.start);
}

@compute @workgroup_size(128) fn copy(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) l: u32) {
  let slot = S.start + group.x + group.y * ROW;
  if (slot >= atomicLoad(&S.kept)) { return; }
  let v = visible[slot];
  let first = clusters[v.x].first;
  if (l >= (clusters[v.x].info & 0xffu) || v.z + l * 3u + 3u > atomicLoad(&S.draws[v.w].indexCount)) { return; }
  let to = S.draws[v.w].firstIndex + v.z + l * 3u;
  for (var k = 0u; k < 3u; k++) { output[to + k] = (slot << 9u) | (source[first + l * 3u + k] >> 23u); }
}
