// GPU-driven visibility: tests clusters of the static world and copies the indices of the survivors into one buffer per view.
struct Cluster {
  sphere: vec4f,
  cone: vec4f,        // axis, cosine cutoff (above 1: never cull)
  lod: vec4f,         // LOD anchor, unused w
  first: u32,         // first index in the source buffer
  count: u32,         // number of indices, at most 384
  bin: u32,           // 0 opaque, 1 coated glass, 2 clear glass; opaque clusters between two LODs go to 3, which dissolves
  range: u32,         // min and max distance in metres from the anchor, 16 bits each; max 65535 means no limit
}
struct View {
  viewProj: mat4x4f,   // of the frame the depth pyramid was built from
  planes: array<vec4f, 6>,
  eye: vec4f,          // xyz: position for a perspective view or direction to the light, w: 1 perspective, 0 parallel
  pyramid: vec4f,      // size of its first mip (half the render size), its last mip, mode: 0 frustum and facing, 1 also occlusion, 2 frustum per 64 m chunk (for comparison)
  lodEye: vec4f,       // position LODs are chosen from, w: pixels per unit tangent
  offsets: vec4u,      // first output index of each bin
  size: vec4u,         // cluster count, LOD distance scale of the lens as float bits
}
struct Draw { indexCount: atomic<u32>, instances: u32, firstIndex: u32, baseVertex: i32, firstInstance: u32 }
struct Survivor { cluster: u32, target_: u32 }  // target_ is an absolute index into the output
const BAND = .07;  // LODs dissolve over this share of their switch distance, on both sides; also in world.wgsl
struct Counters { late: atomic<u32>, kept: atomic<u32> }
const ROW = 32768u;  // one dispatch dimension stops at 65535 groups

@group(0) @binding(0) var<uniform> V: View;
@group(0) @binding(1) var<storage, read> clusters: array<Cluster>;
@group(0) @binding(2) var<storage, read> source: array<u32>;
@group(0) @binding(3) var<storage, read_write> output: array<u32>;
@group(0) @binding(4) var<storage, read_write> draws: array<Draw, 4>;
@group(0) @binding(5) var<storage, read_write> survivors: array<Survivor>;
@group(0) @binding(6) var<storage, read_write> counters: Counters;
@group(0) @binding(7) var<storage, read_write> rejected: array<u32>;
@group(0) @binding(8) var pyramid: texture_2d<f32>;
// Dispatch sizes: 0-2 for copy, 4-6 for cullLate. Apart from the rest, because a buffer cannot be written while it drives a dispatch.
@group(1) @binding(0) var<storage, read_write> sizes: array<u32, 8>;

@compute @workgroup_size(1) fn reset() {
  for (var i = 0; i < 4; i++) {
    atomicStore(&draws[i].indexCount, 0u);
    draws[i].instances = 1u;
    draws[i].firstIndex = V.offsets[i];
    draws[i].baseVertex = 0;
    draws[i].firstInstance = 0u;
  }
  atomicStore(&counters.kept, 0u);
  atomicStore(&counters.late, 0u);
}

// Before the second phase: turn the number of rejected clusters into a dispatch, and empty the draws.
@compute @workgroup_size(1) fn resetLate() {
  let n = atomicLoad(&counters.late);
  sizes[4] = (n + 63u) / 64u;
  sizes[5] = 1u;
  sizes[6] = 1u;
  // Clear glass is drawn after both phases and never waits for the second, so its draw stays as the first phase left it.
  atomicStore(&draws[0].indexCount, 0u);
  atomicStore(&draws[1].indexCount, 0u);
  atomicStore(&draws[3].indexCount, 0u);
  atomicStore(&counters.kept, 0u);
}

@compute @workgroup_size(1) fn finish() {
  let n = atomicLoad(&counters.kept);
  sizes[0] = min(n, ROW);
  sizes[1] = (n + ROW - 1u) / ROW;
  sizes[2] = 1u;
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
  return nearest.z / nearest.w < far;
}

// Which draw a cluster belongs to at this distance, or -1 if another LOD stands in for it.
fn binOf(c: Cluster) -> i32 {
  let d = distance(V.lodEye.xyz, c.lod.xyz) * bitcast<f32>(V.size.y);
  let near = f32(c.range & 0xffffu);
  let far = select(f32(c.range >> 16u), 1e9, (c.range >> 16u) == 0xffffu);
  if (c.bin == 0u && V.eye.w > .5) {
    if (d < near * (1. - BAND) || d >= far * (1. + BAND)) { return -1; }
    return select(0, 3, (near > 0. && d < near * (1. + BAND)) || d > far * (1. - BAND));
  }
  return select(-1, i32(c.bin), d >= near && d < far);  // glass and shadows switch at once
}

fn inView(c: Cluster) -> bool {
  if (binOf(c) < 0) { return false; }
  let whole = V.pyramid.w > 1.5;
  let radius = select(c.sphere.w, 45., whole);
  for (var i = 0; i < 6; i++) { if (dot(V.planes[i].xyz, c.sphere.xyz) + V.planes[i].w < -radius) { return false; } }
  if (whole) { return true; }
  if (V.eye.w > .5) {
    let d = c.sphere.xyz - V.eye.xyz;
    let l = length(d);
    if (dot(d, c.cone.xyz) >= c.cone.w * l + c.sphere.w) { return false; }
    if (c.sphere.w * V.lodEye.w < .35 * l) { return false; }  // under about two thirds of a pixel across
  } else if (dot(-V.eye.xyz, c.cone.xyz) >= c.cone.w) { return false; }
  return true;
}

fn keep(id: u32) {
  let bin = binOf(clusters[id]);
  let slot = atomicAdd(&counters.kept, 1u);
  survivors[slot] = Survivor(id, V.offsets[bin] + atomicAdd(&draws[bin].indexCount, clusters[id].count));
}

@compute @workgroup_size(64) fn cull(@builtin(global_invocation_id) id: vec3u) {
  let k = id.x + id.y * 64u * 1024u;
  if (k >= V.size.x) { return; }
  if (!inView(clusters[k])) { return; }
  if (V.pyramid.w == 1. && clusters[k].bin != 2u && hidden(clusters[k].sphere)) {
    rejected[atomicAdd(&counters.late, 1u)] = k;
    return;
  }
  keep(k);
}

// Second phase: clusters the old pyramid hid, tested against the pyramid of what has just been drawn.
@compute @workgroup_size(64) fn cullLate(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= atomicLoad(&counters.late)) { return; }
  let k = rejected[id.x];
  if (!hidden(clusters[k].sphere)) { keep(k); }
}

@compute @workgroup_size(128) fn copy(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) l: u32) {
  let slot = group.x + group.y * ROW;
  if (slot >= atomicLoad(&counters.kept)) { return; }
  let s = survivors[slot];
  let c = clusters[s.cluster];
  let t = l * 3u;
  if (t >= c.count) { return; }
  let to = s.target_ + t;
  output[to] = source[c.first + t];
  output[to + 1u] = source[c.first + t + 1u];
  output[to + 2u] = source[c.first + t + 2u];
}
