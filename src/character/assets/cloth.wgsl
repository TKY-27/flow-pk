// Cloth of everybody near the camera. Every vertex is a particle that hangs on its skinned place by a short leash, keeps
// its distance to its neighbours, and never sinks below the skin underneath. Compression by a bent joint therefore buckles
// into folds, and what is loose swings. Space: world axes, origin at the feet of the person.

struct Still {
  rest: vec3f,
  gap: f32,       // room between cloth and body at rest, metres
  joints: u32,    // top bit: worn over the trousers
  weights: u32,
  body: u32,      // direction away from the body, snorm; w: freedom, 0 held by other clothes, 1 loose
  detail: u32,    // modelled normal minus the normal of this mesh, halved, snorm
}
struct Person {
  wind: vec3f, count: u32,      // wind as this person feels it, in still limbs, m/s
  pull: vec3f, time: f32,       // gravity minus the acceleration of the person, m/s²
  h: f32, parity: u32, scale: f32, drag: f32,
  still: u32, state: u32, fresh: u32, pad: u32,  // where the person's vertices start in the shared buffers
  thighs: array<vec4f, 8>,      // upper and lower end with radius, now left and right, then the same a frame ago
}
struct Step { start: f32, end: f32, job: u32, person: u32 }

// Everybody is solved in the same dispatch: a job is 64 vertices of one person.
@group(0) @binding(0) var<uniform> persons: array<Person, 64>;
@group(0) @binding(1) var<storage, read> bones: array<mat4x4f>;
@group(0) @binding(2) var<storage, read> still: array<Still>;
// Per vertex 24 words: 8 neighbours along edges and 8 further away (index, rest length), then 8 triangles (two indices).
@group(0) @binding(3) var<storage, read> links: array<u32>;
@group(0) @binding(4) var<storage, read_write> state: array<vec2u>;
@group(0) @binding(5) var<storage, read> jobs: array<vec2u>;  // person, first vertex
@group(1) @binding(0) var<uniform> S: Step;
@group(2) @binding(0) var<storage, read_write> outPos: array<f32>;
@group(2) @binding(1) var<storage, read_write> outWas: array<f32>;
@group(2) @binding(2) var<storage, read_write> outNormal: array<vec2u>;

const LENGTH = .00002;  // unit of stored lengths, metres
const NONE = 0xffffu;
const BONES = 67u;

// The person this invocation works for; set at the start of every entry point.
struct Me { count: u32, parity: u32, scale: f32, h: f32, still: u32, state: u32 }
var<private> P: Me;
var<private> who: u32;

fn enter(person: u32) {
  who = person;
  P = Me(persons[who].count, persons[who].parity, persons[who].scale, persons[who].h, persons[who].still, persons[who].state);
}
// The vertex of this invocation, or NONE past the end.
fn vertexOf(group: u32, local: u32) -> u32 {
  let job = jobs[S.job + group];
  enter(job.x);
  let i = job.y + local;
  return select(NONE, i, i < P.count);
}
// A person's state, in sections of one word pair per vertex. The solver is bound by memory, so positions take 8 bytes:
// 21 bits per axis, 4 micrometres.
const X = 0u;         // position after the last step
const A = 1u;         // the two that the solver goes back and forth between
const B = 2u;
const SKINNED = 3u;   // skinned place and direction out of the body, this frame and the last: 4 sections
const SPEED = 7u;     // velocity and modelled normal: 2 sections
const AIM = 9u;       // skinned place at the end of this step and direction out of the body: 2 sections
fn at(section: u32, i: u32) -> u32 { return P.state + section * P.count + i; }
fn place(section: u32, i: u32) -> vec3f {
  let w = state[at(section, i)];
  let q = vec3u(w.x & 0x1fffffu, (w.x >> 21u) | ((w.y & 0x3ffu) << 11u), w.y >> 10u);
  return vec3f(q) * (1. / 262144.) - 4.;
}
fn put(section: u32, i: u32, p: vec3f) {
  let q = vec3u(clamp((p + 4.) * 262144. + .5, vec3f(0.), vec3f(2097151.)));
  state[at(section, i)] = vec2u(q.x | (q.y << 21u), (q.y >> 11u) | (q.z << 10u));
}
fn four(section: u32, i: u32) -> vec4f { return vec4f(bitcast<vec2f>(state[at(section, i)]), bitcast<vec2f>(state[at(section + 1u, i)])); }
fn putFour(section: u32, i: u32, v: vec4f) {
  state[at(section, i)] = bitcast<vec2u>(v.xy);
  state[at(section + 1u, i)] = bitcast<vec2u>(v.zw);
}

// Bits kept in floats stay clear of NaN and of denormals, which hardware may rewrite.
fn octPack(n: vec3f) -> f32 {
  let p = n.xy / (abs(n.x) + abs(n.y) + abs(n.z));
  let s = select(vec2f(-1.), vec2f(1.), p >= vec2f(0.));
  let e = select(p, (1. - abs(p.yx)) * s, n.z < 0.) * .5 + .5;
  return bitcast<f32>(u32(e.x * 65535. + .5) | ((256u + u32(e.y * 31000. + .5)) << 16u));
}
fn octOpen(f: f32) -> vec3f {
  let u = bitcast<u32>(f);
  let e = vec2f(f32(u & 0xffffu) / 65535., f32((u >> 16u) - 256u) / 31000.) * 2. - 1.;
  var n = vec3f(e, 1. - abs(e.x) - abs(e.y));
  let t = max(-n.z, 0.);
  n = vec3f(n.xy + select(vec2f(t), vec2f(-t), n.xy >= vec2f(0.)), n.z);
  return normalize(n);
}
fn leash(i: u32) -> f32 { return unpack4x8snorm(still[P.still + i].body).w * (.003 + .8 * still[P.still + i].gap); }
fn now(i: u32) -> vec4f { return four(SKINNED + 2u * P.parity, i); }
fn before(i: u32) -> vec4f { return four(SKINNED + 2u * (P.parity ^ 1u), i); }

fn noise3(p: vec3f) -> f32 {
  let i = floor(p);
  let f = p - i;
  let u = f * f * (3. - 2. * f);
  var r = 0.;
  for (var k = 0u; k < 8u; k++) {
    let o = vec3f(f32(k & 1u), f32((k >> 1u) & 1u), f32(k >> 2u));
    var q = fract((i + o) * .1031);
    q += dot(q, q.yzx + 33.33);
    let w = mix(1. - u, u, o);
    r += fract((q.x + q.y) * q.z) * w.x * w.y * w.z;
  }
  return r;
}

fn skinMatrix(i: u32) -> mat4x4f {
  let j = still[P.still + i].joints;
  let w = unpack4x8unorm(still[P.still + i].weights);
  let b = who * BONES;
  return bones[b + (j & 255u)] * w.x + bones[b + ((j >> 8u) & 255u)] * w.y + bones[b + ((j >> 16u) & 255u)] * w.z + bones[b + ((j >> 24u) & 127u)] * w.w;
}

@compute @workgroup_size(64) fn skin(@builtin(workgroup_id) id: vec3u, @builtin(local_invocation_index) local: u32) {
  let i = vertexOf(id.x, local);
  if (i == NONE) { return; }
  let m = skinMatrix(i);
  let p = (m * vec4f(still[P.still + i].rest, 1.)).xyz;
  let n = normalize((m * vec4f(unpack4x8snorm(still[P.still + i].body).xyz, 0.)).xyz);
  putFour(SKINNED + 2u * P.parity, i, vec4f(p, octPack(n)));
  let detail = (m * vec4f(unpack4x8snorm(still[P.still + i].detail).xyz * 2., 0.)).xyz / P.scale;
  let kept = bitcast<f32>(pack4x8snorm(vec4f(detail * .5, 0.)) | 0x40000000u);
  if (persons[who].fresh == 1u) {
    putFour(SKINNED + 2u * (P.parity ^ 1u), i, vec4f(p, 0.));
    put(X, i, p);
    putFour(SPEED, i, vec4f(0., 0., 0., kept));
  } else {
    state[at(SPEED + 1u, i)].y = bitcast<u32>(kept);
  }
}

@compute @workgroup_size(64) fn predict(@builtin(workgroup_id) id: vec3u, @builtin(local_invocation_index) local: u32) {
  let i = vertexOf(id.x, local);
  if (i == NONE) { return; }
  let x = place(X, i);
  let there = now(i);
  let then_ = before(i).xyz;
  let t0 = mix(then_, there.xyz, S.start);
  let t1 = mix(then_, there.xyz, S.end);
  putFour(AIM, i, vec4f(t1, there.w));
  if (leash(i) <= 0.) { put(A, i, t1); return; }
  let carried = (t1 - t0) / P.h;
  // Air in the weave and rubbing on the skin calm the motion relative to the limb, not the motion of the limb.
  let v = carried + (four(SPEED, i).xyz - carried) * exp(-26. * P.h);
  let n = octOpen(there.w);
  let time = persons[who].time;
  // Gusts as broad as a back and slower than a stride. Finer or quicker ones make a shirt boil like water.
  let gust = .7 + .6 * noise3(vec3f(x.x * 1.6, x.y * 1.2 - time * 1.1, x.z * 1.6 + time * .6));
  let push = dot(persons[who].wind * gust - v, n);
  let a = persons[who].pull + n * clamp(persons[who].drag * push * abs(push), -9., 9.);
  // The leash starts from here, so a jump cut or a long frame can never tear anything loose.
  put(A, i, x + v * P.h + a * P.h * P.h);
}

fn relax(i: u32, src: u32) -> vec3f {
  let aim = four(AIM, i);
  let t = aim.xyz;
  let r = leash(i);
  if (r <= 0.) { return t; }
  var p = place(src, i);
  var push = vec3f(0.);
  var count = 0.;
  for (var k = 0u; k < 16u; k++) {
    let link = links[(P.still + i) * 24u + k];
    let j = link & 0xffffu;
    if (j == NONE) { continue; }
    let d = p - place(src, j);
    let l = max(length(d), 1e-6);
    let c = (l - f32(link >> 16u) * LENGTH * P.scale) / l;
    // Edges resist stretch, less so compression. Long links only resist being folded: they set the size of a fold.
    push -= d * (c * select(select(0., .5, c < 0.), select(.5, 1., c > 0.), k < 8u));
    count += select(.6, 1., k < 8u);
  }
  p += push * (1.29 / max(count, 1.));
  p = mix(p, t, .06);
  // Leash, then the body underneath.
  var o = p - t;
  let far = length(o);
  if (far > r) { o *= r / far; }
  let n = octOpen(aim.w);
  let depth = dot(o, n) + still[P.still + i].gap * P.scale - .0012;
  if (depth < 0.) { o -= n * depth; }
  p = t + o;
  // A raised thigh lifts the hem that hangs over it.
  if ((still[P.still + i].joints >> 31u) == 1u) {
    for (var k = 0u; k < 4u; k += 2u) {
      let a = mix(persons[who].thighs[k + 4u], persons[who].thighs[k], S.end);
      let b = mix(persons[who].thighs[k + 5u], persons[who].thighs[k + 1u], S.end);
      let ab = b.xyz - a.xyz;
      let f = saturate(dot(p - a.xyz, ab) / max(dot(ab, ab), 1e-6));
      let away = p - a.xyz - ab * f;
      let d = max(length(away), 1e-5);
      let room = mix(a.w, b.w, f) - d;
      if (room > 0.) { p += away * (room / d); }
    }
  }
  return p;
}
@compute @workgroup_size(64) fn solveA(@builtin(workgroup_id) id: vec3u, @builtin(local_invocation_index) local: u32) {
  let i = vertexOf(id.x, local);
  if (i != NONE) { put(B, i, relax(i, A)); }
}
@compute @workgroup_size(64) fn solveB(@builtin(workgroup_id) id: vec3u, @builtin(local_invocation_index) local: u32) {
  let i = vertexOf(id.x, local);
  if (i != NONE) { put(A, i, relax(i, B)); }
}

@compute @workgroup_size(64) fn finish(@builtin(workgroup_id) id: vec3u, @builtin(local_invocation_index) local: u32) {
  let i = vertexOf(id.x, local);
  if (i == NONE) { return; }
  let x = place(A, i);
  let v = (x - place(X, i)) / P.h;
  let carried = (now(i).xyz - before(i).xyz) * (S.end - S.start) / P.h;
  let own = v - carried;
  putFour(SPEED, i, vec4f(carried + own * min(1., 3. / max(length(own), 1e-4)), four(SPEED, i).w));
  put(X, i, x);
}

// Into the vertex buffers of one person.
@compute @workgroup_size(64) fn output(@builtin(global_invocation_id) id: vec3u) {
  enter(S.person);
  let i = id.x;
  if (i >= P.count) { return; }
  let p = place(X, i);
  let was = select(vec3f(outPos[i * 3u], outPos[i * 3u + 1u], outPos[i * 3u + 2u]), p, persons[who].fresh == 1u);
  outWas[i * 3u] = was.x; outWas[i * 3u + 1u] = was.y; outWas[i * 3u + 2u] = was.z;
  outPos[i * 3u] = p.x; outPos[i * 3u + 1u] = p.y; outPos[i * 3u + 2u] = p.z;
  var n = vec3f(0.);
  var middle = vec3f(0.);
  var size = 0.;
  for (var k = 16u; k < 24u; k++) {
    let pair = links[(P.still + i) * 24u + k];
    if ((pair & 0xffffu) == NONE) { continue; }
    let a = place(X, pair & 0xffffu) - p;
    let b = place(X, pair >> 16u) - p;
    // Weighted by angle over area, so long thin triangles do not tilt it.
    n += cross(a, b) / max(dot(a, a) * dot(b, b), 1e-14);
    middle += a + b;
    size += length(a) + length(b);
  }
  n = normalize(n + vec3f(0., 1e-12, 0.));
  // How deep the point lies in a fold, by the mean curvature of its surroundings.
  let bowl = dot(middle, n) / max(size, 1e-6);
  let seen = normalize(n + unpack4x8snorm(state[at(SPEED + 1u, i)].y).xyz * 2.);
  outNormal[i] = vec2u(pack2x16snorm(seen.xy), pack2x16snorm(vec2f(seen.z, clamp(bowl * 2., -1., 1.))));
}
