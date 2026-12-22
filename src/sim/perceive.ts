import type { CollisionWorld, Hit, Rod } from './collision';
import { BODY, G } from './tuning';
import { add, clamp, cross, dot, len, lenH, mad, mul, norm, sub, UP, v3, type V3 } from './vec';

/**
 * What the runner can tell about the geometry around them. Everything here is measured from the collision
 * mesh (and rods) with casts, so open meshes, overlaps and wrong winding are fine.
 */

const DOWN: V3 = { x: 0, y: -1, z: 0 };
/** Highest ledge a foot simply steps onto. */
export const STEP = 0.42;

export interface Foothold {
  point: V3;
  normal: V3;
  surface: number;
}

/**
 * Support for a ball of the foot near (x, z), looking down from `fromY` to `toY`. A small sphere rather than a
 * ray, so rails and pipes count and seams do not.
 */
export function footAt(world: CollisionWorld, x: number, z: number, fromY: number, toY: number): Foothold | null {
  const r = 0.035;
  const start = { x, y: fromY, z };
  const hit = world.sweep(start, start, r, { x: 0, y: toY + r - fromY, z: 0 });
  if (!hit || hit.dist === 0) return null;
  // On an edge the contact normal tilts, but a sole balanced there still pushes straight up.
  if (hit.face.y <= 0.5 && hit.normal.y < 0.5) return null;
  const normal = hit.face.y > 0.5 ? hit.face : UP;
  return { point: hit.point, normal: { ...normal }, surface: hit.surface };
}

/** Width of the support across `side`, up to 1.2 m, for a foot at `p`. */
export function supportWidth(world: CollisionWorld, p: V3, side: V3): number {
  let width = 0;
  for (const s of [-1, 1]) {
    for (let d = 0.06; d <= 0.6; d += 0.09) {
      const o = mad(p, side, s * d);
      o.y += 0.2;
      if (!world.raycast(o, DOWN, 0.5)) break;
      width += 0.09;
    }
  }
  return Math.min(1.2, width + 0.03);
}

/** One reachable top edge: something hands can hold or a body can cross. */
export interface Ledge {
  /** On the edge, at hand height. */
  point: V3;
  /** Horizontal, out of the wall towards the player. */
  out: V3;
  surface: number;
  /** Free height above the top surface, up to 1.9 m. */
  headroom: number;
}

/**
 * Top edges on a wall. `face` is a point on or near the wall, `inward` points into it.
 * Looks at the wall itself, at sills in front of it and at openings in it. Highest first.
 */
export function ledges(world: CollisionWorld, face: V3, inward: V3, yMin: number, yMax: number): Ledge[] {
  const found: Ledge[] = [];
  // Just behind the face finds rails and thin walls, further in finds set-back tops, in front finds sills.
  // On the face itself lie the tops of sheets without any thickness, such as the panels of a railing.
  for (const inset of [0.024, 0.09, -0.05, 0.003]) {
    const column = mad(face, inward, inset);
    let y = yMax;
    for (let i = 0; i < 8 && y > yMin; i++) {
      const o = { x: column.x, y, z: column.z };
      const hit = world.sweep(o, o, 0.02, { x: 0, y: yMin - y, z: 0 });
      if (!hit) break;
      const top = hit.point.y;
      y = Math.min(y - 0.05, o.y - hit.dist - 0.06);
      if (hit.dist === 0 || (hit.face.y < 0.7 && hit.normal.y < 0.9)) continue;
      const ledge = edgeAt(world, { x: column.x, y: top, z: column.z }, inward, hit.surface);
      if (ledge && !found.some((f) => Math.abs(f.point.y - top) < 0.04)) found.push(ledge);
    }
  }
  return found.sort((a, b) => b.point.y - a.point.y);
}

/** Confirms that a top surface has a free front edge with room for a hand, and locates the edge. */
export function edgeAt(world: CollisionWorld, top: V3, inward: V3, surface: number): Ledge | null {
  const outside = mad(top, inward, -0.3);
  // Room for the hand: nothing in front of or directly above the edge.
  if (!world.clear({ ...outside, y: top.y + 0.09 }, { ...top, y: top.y + 0.09 })) return null;
  const up = world.raycast({ ...top, y: top.y + 0.03 }, UP, 1.9);
  if (up && up.dist < 0.12) return null;
  // A bar over the edge is thinner than the ray is lucky.
  const over = { x: top.x + inward.x * 0.08, y: top.y + 0.2, z: top.z + inward.z * 0.08 };
  const bar = world.sweep(over, over, 0.1, v3(0, 1.6, 0));
  const probe = world.raycast({ ...outside, y: top.y - 0.025 }, inward, 0.5);
  let point = { ...top };
  let out = mul(inward, -1);
  if (probe) {
    const n = norm(v3(probe.face.x, 0, probe.face.z), out);
    if (dot(n, inward) < -0.2) out = n;
    point = { x: probe.point.x, y: top.y, z: probe.point.z };
  }
  // A thin sheet jutting out has no front to find: its edge is where the top ends.
  for (let i = 0; i < 18; i++) {
    const further = mad(point, out, 0.05);
    const more = world.raycast({ ...further, y: top.y + 0.05 }, DOWN, 0.08);
    if (!more) break;
    point = further;
  }
  return { point, out, surface, headroom: Math.min(up ? up.dist + 0.03 : 1.9, bar ? bar.dist + 0.3 : 1.9) };
}

/** What a body finds on an edge once it is up there. */
export interface Top {
  /** Room to stand from the edge inwards, metres, measured up to 3. */
  depth: number;
  /** How far the ground lies below the top on the far side, up to 14. 0 when the top goes on or ends at a wall. */
  fall: number;
}

export function topOf(world: CollisionWorld, edge: V3, inward: V3): Top {
  const at = (d: number, up: number): V3 => ({ x: edge.x + inward.x * d, y: edge.y + up, z: edge.z + inward.z * d });
  const wall = world.raycast(at(-0.05, 0.6), inward, 3.05);
  const end = wall && Math.abs(wall.face.y) < 0.5 ? wall.dist - 0.05 : 3;
  let depth = 0;
  let y = edge.y;
  for (let d = 0.04; d < end; d += d < 1 ? 0.06 : 0.2) {
    const hit = world.raycast({ ...at(d, 0), y: y + 0.45 }, DOWN, 0.75);
    if (!hit) {
      let ground = -Infinity;
      for (const past of [0.2, 0.45, 0.7]) {
        const far = world.raycast({ ...at(d + past, 0), y: y + 0.3 }, DOWN, 14.3);
        if (far) ground = Math.max(ground, far.point.y);
      }
      return { depth, fall: Math.min(14, edge.y - ground) };
    }
    y = hit.point.y;
    depth = d;
  }
  return { depth: end, fall: 0 };
}

/** The ledge nearest to `wantY` in front of a chest at `p`, looking `inward` up to `reach` metres. */
export function ledgeInFront(world: CollisionWorld, p: V3, inward: V3, reach: number, yMin: number, yMax: number): Ledge | null {
  // The wall may be missing at chest height (a slab edge, a rail), so look for it at several heights.
  let best: Ledge | null = null;
  let checked = -1;
  for (let y = yMax - 0.05; y >= yMin - 0.6; y -= 0.22) {
    const hit = world.raycast({ x: p.x, y, z: p.z }, inward, reach);
    if (!hit || Math.abs(hit.dist - checked) < 0.03 || dot(hit.face, inward) > -0.3) continue;
    checked = hit.dist;
    const dir = norm(v3(-hit.face.x, 0, -hit.face.z), inward);
    for (const l of ledges(world, hit.point, dir, yMin, yMax)) {
      if (dot(l.out, inward) < -0.35 && (!best || l.point.y > best.point.y)) best = l;
    }
    if (best) return best;
  }
  return best;
}

export interface Obstacle {
  /** Horizontal distance from the centre of mass to the front face. */
  dist: number;
  /** Edge to cross or grab, when there is one within reach. */
  ledge: Ledge | null;
  /** Top height over the ground in front of it. Infinity when no usable top was found. */
  height: number;
  /** Extent of the top along the direction of travel, up to 3.5 m. */
  depth: number;
  /** Ground behind it, or −Infinity when it is deeper than 14 m. */
  farY: number;
  /** Free height under it, 0 when it stands on the ground. */
  under: number;
  /** Horizontal unit normal of the front, towards the player. */
  out: V3;
  /** Where the front was touched. */
  point: V3;
  surface: number;
}

export interface Ahead {
  /** Ground heights every PROFILE_STEP metres along the way, starting under the body. */
  ground: number[];
  /** Distance at which the ground falls away by more than a step, or null. */
  edge: number | null;
  /** How far it falls there, up to 14 m. */
  drop: number;
  obstacle: Obstacle | null;
}

export const PROFILE_STEP = 0.16;

/** Reads the way ahead along horizontal unit `dir`: ground, drops, and the first thing a body would run into. */
export function lookAhead(world: CollisionWorld, com: V3, groundY: number, dir: V3, range: number): Ahead {
  const ground = [groundY];
  let edge: number | null = null;
  let drop = 0;
  let y = groundY;
  let free = range;
  for (let d = PROFILE_STEP; d <= range; d += PROFILE_STEP) {
    const from = mad(com, dir, d - PROFILE_STEP);
    // Anything taller than a step stops the walk; the body sweep below finds out what it is.
    if (world.raycast({ x: from.x, y: y + STEP + 0.02, z: from.z }, dir, PROFILE_STEP)) {
      free = d;
      break;
    }
    const x = com.x + dir.x * d;
    const z = com.z + dir.z * d;
    const hit = world.raycast({ x, y: y + STEP + 0.02, z }, DOWN, 14 + STEP);
    const next = hit ? hit.point.y : -Infinity;
    if (next < y - 0.65) {
      edge = d - PROFILE_STEP / 2;
      drop = Math.min(14, y - next);
      break;
    }
    y = next;
    ground.push(y);
  }
  free = Math.min(range, free + 0.4);
  // Sweep the torso along the ground line. Over a drop it carries on level.
  const last = ground.length - 1;
  let from = 0;
  let obstacle: Obstacle | null = null;
  while (from * PROFILE_STEP < free && !obstacle) {
    const to = Math.min(from + 8, Math.max(last, Math.ceil(free / PROFILE_STEP)));
    const y0 = ground[Math.min(from, last)] as number;
    const y1 = ground[Math.min(to, last)] as number;
    const base = mad(com, dir, from * PROFILE_STEP);
    const lo = { x: base.x, y: y0 + STEP + 0.2, z: base.z };
    const hi = { x: base.x, y: y0 + 1.5, z: base.z };
    const move = mul(dir, (to - from) * PROFILE_STEP);
    move.y = y1 - y0;
    const hit = world.sweep(lo, hi, 0.17, move);
    if (hit && hit.normal.y < 0.75) obstacle = inspect(world, com, dir, hit, groundUnder(ground, dot(sub(hit.point, com), dir)));
    from = to;
  }
  return { ground, edge, drop, obstacle };
}

/** Distance to the next edge with more than a step down, on open ground, to within 2 cm. Null when a wall or nothing comes first. */
export function edgeAhead(world: CollisionWorld, com: V3, groundY: number, dir: V3, range: number): number | null {
  const step = 0.4;
  let y = groundY;
  const below = (d: number): number => {
    const hit = world.raycast({ x: com.x + dir.x * d, y: y + STEP + 0.02, z: com.z + dir.z * d }, DOWN, STEP + 0.67);
    return hit ? hit.point.y : -Infinity;
  };
  for (let d = step; d <= range; d += step) {
    if (world.raycast({ x: com.x + dir.x * (d - step), y: y + STEP + 0.02, z: com.z + dir.z * (d - step) }, dir, step)) return null;
    const next = below(d);
    if (next === -Infinity) {
      let [on, off] = [d - step, d];
      while (off - on > 0.02) {
        const mid = (on + off) / 2;
        if (below(mid) === -Infinity) off = mid;
        else on = mid;
      }
      return on;
    }
    y = next;
  }
  return null;
}

const groundUnder = (ground: number[], d: number): number =>
  ground[clamp(Math.floor((d - 0.05) / PROFILE_STEP), 0, ground.length - 1)] as number;

/** Measures the thing a torso sweep touched. */
function inspect(world: CollisionWorld, com: V3, dir: V3, hit: Hit, groundY: number): Obstacle {
  let out = norm(v3(hit.face.x, 0, hit.face.z), norm(v3(hit.normal.x, 0, hit.normal.z), mul(dir, -1)));
  if (dot(out, dir) > -0.05) out = mul(dir, -1);
  let dist = dot(sub(hit.point, com), dir);
  const inward = mul(out, -1);
  let ledge: Ledge | null = null;
  // The lowest top a body fits over is the one to cross.
  for (const l of ledges(world, hit.point, inward, groundY + 0.3, groundY + 3.7)) {
    if (l.headroom >= 0.6) ledge = l;
  }
  let depth = 0;
  let farY = -Infinity;
  if (ledge) {
    const front = ledge.point;
    const y = front.y;
    dist = dot(sub(front, com), dir);
    out = ledge.out;
    const at = (d: number): V3 => mad(front, dir, d);
    for (depth = 0.06; depth < 3.5; depth += 0.12) {
      const o = at(depth);
      o.y = y + 0.4;
      const top = world.raycast(o, DOWN, 0.75);
      if (!top) break;
    }
    const beyond = at(depth + 0.45);
    beyond.y = y + 0.3;
    const far = world.raycast(beyond, DOWN, 14);
    if (far) farY = far.point.y;
  }
  const foot = mad(hit.point, inward, 0.05);
  // Only what is open at the shins has an underside; a ray inside a solid wall would find its top from below.
  const shin = groundY + 0.3;
  const open = world.clear({ ...mad(foot, inward, -0.25), y: shin }, { ...mad(foot, inward, 0.1), y: shin });
  const roof = world.raycast({ x: foot.x, y: groundY + 0.06, z: foot.z }, UP, 3);
  const floor = world.raycast({ x: foot.x, y: groundY + 0.5, z: foot.z }, DOWN, 0.7);
  const under = open && roof && floor && floor.point.y < groundY + 0.12 ? roof.point.y - groundY : 0;
  return {
    dist,
    ledge,
    height: ledge ? ledge.point.y - groundY : Infinity,
    depth,
    farY,
    under,
    out,
    point: hit.point,
    surface: ledge ? ledge.surface : hit.surface,
  };
}

export interface Arc {
  kind: 'land' | 'wall' | 'none';
  /** Flight time until then. */
  time: number;
  /** Centre of mass at that moment. */
  com: V3;
  velocity: V3;
  /** Foothold for a landing, contact for a wall. */
  point: V3;
  normal: V3;
  surface: number;
}

/** Leg length available at touchdown after a flight: feet reach down but are not locked straight. */
export const LAND_LEG = 0.92;
/** Feet can be tucked this far under the body and still take a landing. Closer than that, or less at speed, the shins hit the edge. */
export const landTuck = (v: number): number => 0.6 + clamp((v - 4) * 0.03, 0, 0.12);

/** Flies the body ballistically and reports what it meets first. The live flight uses the same tests. */
export function fly(world: CollisionWorld, p0: V3, v0: V3, tMax: number, step = 0.05): Arc {
  let p = p0;
  let v = v0;
  const h = lenH(v0) > 0.3 ? norm(v3(v0.x, 0, v0.z)) : v3();
  const tuck = landTuck(lenH(v0));
  let dt = step;
  for (let t = 0; t < tMax; t += dt) {
    if (v.y < -9) dt = step / 2;
    const q = { x: p.x + v.x * dt, y: p.y + v.y * dt - 0.5 * G * dt * dt, z: p.z + v.z * dt };
    const move = sub(q, p);
    const wall = world.sweep({ ...p, y: p.y - 0.12 }, { ...p, y: p.y + 0.45 }, BODY.radius, move);
    // The torso arriving before the feet is a crash, whatever way the surface faces.
    if (wall) {
      const f = wall.dist / (len(move) || 1);
      return {
        kind: 'wall',
        time: t + dt * f,
        com: mad(p, move, f),
        velocity: { ...v, y: v.y - G * dt * f },
        point: wall.point,
        normal: wall.normal,
        surface: wall.surface,
      };
    }
    v = { x: v.x, y: v.y - G * dt, z: v.z };
    // In a fast fall one step is longer than the legs' range, so look from where the soles were before it.
    const soles = Math.max(q.y - tuck + 0.05, p.y - LAND_LEG + 0.02);
    p = q;
    if (v.y < 0.4) {
      const lead = clamp(lenH(v) * 0.05, 0, 0.35);
      for (const s of [lead, 0]) {
        const foot = footAt(world, p.x + h.x * s, p.z + h.z * s, soles, p.y - LAND_LEG);
        // Ground seen from inside a slab is no ground: the leg must be able to get there.
        if (foot && foot.normal.y > 0.6 && world.clear(p, { ...foot.point, y: foot.point.y + 0.08 })) {
          return { kind: 'land', time: t + dt, com: p, velocity: v, point: foot.point, normal: foot.normal, surface: foot.surface };
        }
      }
    }
  }
  return { kind: 'none', time: tMax, com: p, velocity: v, point: p, normal: UP, surface: 0 };
}

/** Room around a landing point, metres along ±`dir`, up to 0.9 each way. */
export function room(world: CollisionWorld, p: V3, dir: V3): { before: number; after: number } {
  const probe = (s: number): number => {
    let d = 0;
    for (; d < 0.9; d += 0.12) {
      const o = mad(p, dir, s * (d + 0.12));
      o.y += 0.25;
      if (!world.raycast(o, DOWN, 0.6)) break;
    }
    return d;
  };
  return { before: probe(-1), after: probe(1) };
}

/** Nearest point on a rod, with the parameter 0..1 along it. */
export function onRod(rod: Rod, p: V3): { point: V3; t: number; dist: number } {
  const d = sub(rod.b, rod.a);
  const t = clamp(dot(sub(p, rod.a), d) / Math.max(1e-9, dot(d, d)), 0, 1);
  const point = mad(rod.a, d, t);
  return { point, t, dist: len(sub(p, point)) };
}

export const rodDir = (rod: Rod): V3 => norm(sub(rod.b, rod.a), UP);

/** A stack of level rungs, read from the rods themselves: at least three above each other at a climbable spacing. */
export interface LadderHold {
  /** Rung centres, lowest first. */
  rungs: V3[];
  /** Horizontal, from the rungs towards the climber. */
  out: V3;
  side: V3;
  width: number;
  surface: number;
  /** A single pipe instead of rungs: hands go round it, feet push against the wall behind. */
  pipe?: boolean;
}

/** A drainpipe or post that hands can close around, from about knee height up to well above the head. */
export function pipeNear(world: CollisionWorld, p: V3, look: V3, reach: number): LadderHold | null {
  let best: LadderHold | null = null;
  let bestDist = reach;
  for (const rod of world.rodsNear(p, reach + 0.3)) {
    const d = rodDir(rod);
    if (Math.abs(d.y) < 0.97 || rod.radius < 0.018 || rod.radius > 0.075) continue;
    const [low, high] = rod.a.y < rod.b.y ? [rod.a, rod.b] : [rod.b, rod.a];
    const away = Math.sqrt((low.x - p.x) ** 2 + (low.z - p.z) ** 2);
    if (away > bestDist || high.y < p.y + 1.3 || low.y > p.y + 0.4) continue;
    const at = { x: low.x, y: p.y, z: low.z };
    let out = norm(v3(p.x - low.x, 0, p.z - low.z), mul(look, -1));
    // The wall it runs down decides which side the body is on.
    const wall = world.raycast(mad(at, out, 0.25), mul(out, -1), 0.7);
    if (wall && Math.abs(wall.face.y) < 0.3 && dot(wall.face, out) > 0.3 && wall.dist > 0.3) out = norm(v3(wall.face.x, 0, wall.face.z));
    if (dot(look, out) > -0.45) continue;
    const rungs: V3[] = [];
    for (let y = low.y + 0.15; y < high.y - 0.05; y += 0.24) rungs.push({ x: low.x + ((high.x - low.x) * (y - low.y)) / (high.y - low.y), y, z: low.z + ((high.z - low.z) * (y - low.y)) / (high.y - low.y) });
    // Something may stand in the way of a body on it, like a downpipe behind a balcony.
    if (rungs.length < 6 || world.blocked(mad(at, out, 0.4), { ...mad(at, out, 0.4), y: p.y + 0.5 }, 0.18)) continue;
    best = { rungs, out, side: norm(cross(UP, out)), width: 0.1, surface: rod.surface, pipe: true };
    bestDist = away;
  }
  return best;
}

export function ladderNear(world: CollisionWorld, p: V3, look: V3, reach: number): LadderHold | null {
  const near = world.rodsNear(p, reach);
  let best: LadderHold | null = null;
  let bestDist = reach;
  for (const rod of near) {
    const d = rodDir(rod);
    if (Math.abs(d.y) > 0.1 || rod.radius > 0.04) continue;
    const mid = mul(add(rod.a, rod.b), 0.5);
    const width = len(sub(rod.b, rod.a));
    const away = Math.sqrt((mid.x - p.x) ** 2 + (mid.z - p.z) ** 2);
    if (away > bestDist || width > 1 || Math.abs(mid.y - p.y) > 1.4) continue;
    const rungs = near
      .filter((r) => Math.abs(rodDir(r).y) < 0.1)
      .map((r) => mul(add(r.a, r.b), 0.5))
      .filter((m) => Math.sqrt((m.x - mid.x) ** 2 + (m.z - mid.z) ** 2) < 0.12)
      .sort((a, b) => a.y - b.y);
    const spaced = rungs.length >= 3 && rungs.every((m, i) => i === 0 || (m.y - rungs[i - 1]!.y > 0.15 && m.y - rungs[i - 1]!.y < 0.5));
    if (!spaced) continue;
    let out = norm(cross(d, UP));
    if (dot(out, sub(p, mid)) < 0) out = mul(out, -1);
    if (dot(look, out) > -0.2) continue;
    best = { rungs, out, side: norm(cross(UP, out)), width, surface: rod.surface };
    bestDist = away;
  }
  return best;
}
