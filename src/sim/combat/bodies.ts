import type { Verb } from '../contract';
import type { StrikeKind } from '../pursuit/contract';
import type { Hunt } from '../pursuit/hunt';
import type { Unit } from '../pursuit/unit';
import { BODY } from '../tuning';
import { clamp, distH, dot, len, lenH, mad, mul, norm, sub, v3, yawDir, type V3 } from '../vec';

const VAULTS: ReadonlySet<Verb> = new Set(['speed-vault', 'kong', 'dash-vault', 'lazy-vault', 'step-vault', 'swing']);
/** Impulse in kg m/s that takes most people off their feet, and one after which they stay down. */
const TOPPLE = 150;
const FELL = 330;
/** Metres between the middles of two people who stand or walk: heads lean forward, and a face closer than this fills the picture. */
const ROOM = 0.92;
/** The same for somebody who holds on: an arm's length. */
const ARM = 0.85;
/** Distance at which running into somebody is a collision. */
const TOUCH = 0.72;

/** What happens when people touch. Strikes are not moves of their own: they are parkour that meets a person. */
export function bodies(h: Hunt, strike: boolean): void {
  for (const u of h.units) {
    if (!u.present) continue;
    if (u.state === 'up' && !u.out) meet(h, u, strike);
    else if (u.state !== 'limp') {
      const to = v3(u.player.position.x - h.player.position.x, 0, u.player.position.z - h.player.position.z);
      part(h, u, norm(to, yawDir(h.player.yaw)), lenH(to), ROOM);
    } else if (distH(u.com, h.player.position) < 0.95 && Math.abs(u.com.y - h.player.position.y) < 1.6) u.pin();
  }
  if (h.tick % 2 === 0) jostle(h);
}

function meet(h: Hunt, u: Unit, strike: boolean): void {
  const r = h.player;
  const p = r.position;
  const q = u.player.position;
  const away = v3(q.x - p.x, 0, q.z - p.z);
  const d = lenH(away);
  if (d > 2.4 || Math.abs(q.y - p.y) > 2.6) return;
  const dir = norm(away, yawDir(r.yaw));
  const v = r.velocity;
  const rel = sub(v, u.player.velocity);
  const into = dot(rel, dir);
  const verb = r.verb;
  const soles = p.y - BODY.stand;
  const level = Math.abs(q.y - p.y) < 1.1;
  const pressed = h.tick - h.strikeAt < 40;
  // One body can be run over. Another one right after takes all the way that is left.
  const again = h.tick - h.bumpedAt < 8 * 120;

  if (u.diving > 0) {
    if (d < 0.95 && level) tackled(h, u, dir);
    return;
  }
  if (h.holderOf(u.id)) {
    if (strike) disarmOrShove(h, u, dir, d);
    part(h, u, dir, d, ARM);
    return;
  }
  // The body that is lower has the legs of the other.
  if (r.mode === 'slide' && d < 1.05 && into > 2.2 && soles > q.y - BODY.stand - 0.9 && p.y < q.y + 0.2) {
    hit(h, u, 'slide', mad(mul(dir, 72 * into * 0.62), v3(0, 1, 0), 40), 'leftLeg', 2.6);
    r.push(mul(v, again ? -0.6 : -0.16));
    h.bumpedAt = h.tick;
    return;
  }
  if (r.mode === 'air' && v.y < -2.2 && d < 0.55 && soles > q.y + 0.1 && soles < q.y + 0.95) {
    hit(h, u, 'stomp', mad(mul(norm(v3(v.x, 0, v.z), dir), 60 + lenH(v) * 22), v3(0, 1, 0), v.y * 50), 'chest', 3.4);
    // Somebody else's shoulders are softer than a roof.
    r.push(v3(-v.x * 0.15, -v.y * 0.55, -v.z * 0.15));
    return;
  }
  if (level && into > 1.6 && d < (pressed ? 1.25 : 0.95) && (verb === 'wall-kick' || (r.mode === 'air' && h.tick - h.wallKickAt < 90))) {
    hit(h, u, 'wall-kick', mad(mul(dir, 95 + 72 * into * 0.55), v3(0, 1, 0), 35), 'chest', 3);
    r.push(mul(dir, -into * 0.45));
    return;
  }
  if (into > 2 && d < (pressed ? 1.3 : 1) && VAULTS.has(verb) && q.y > p.y - 1.5) {
    hit(h, u, 'vault-kick', mad(mul(dir, (pressed ? 110 : 60) + 72 * into * 0.5), v3(0, 1, 0), 25), 'chest', 2.6);
    r.push(mul(dir, -into * 0.35));
    return;
  }
  if (strike && level && disarmOrShove(h, u, dir, d)) return;
  if (into < 3.2 || !level || h.tick - h.bumpedAt < 60) {
    part(h, u, dir, d, ROOM);
    return;
  }
  // A fast body takes the other along.
  if (d > TOUCH) return;
  h.bumpedAt = h.tick;
  const impulse = 72 * into * 0.42;
  hit(h, u, 'shoulder', mul(dir, impulse), 'chest', 1.8);
  r.push(mul(dir, -into * (again ? 0.85 : 0.42)));
}

/** Two bodies do not share one place, on stairs neither: nobody comes closer than `room`, whoever moves. */
function part(h: Hunt, u: Unit, dir: V3, d: number, room: number): void {
  const r = h.player;
  if (d > room + 0.25 || Math.abs(u.player.position.y - r.position.y) > 1.55) return;
  const most = (d - room) * 14;
  const over = dot(sub(r.velocity, u.player.velocity), dir) - most;
  if (over <= 0) return;
  // Somebody in the middle of a vault cannot give way.
  // Nor does anybody push a runner over a rim by standing there.
  const mine = (r.mode === 'ground' || r.mode === 'air' || r.mode === 'slide') && !h.rim(r.position, mul(dir, -1)) ? 0.5 : 0;
  const dv = Math.min(over, 6);
  r.push(mul(dir, -dv * mine));
  u.player.push(mul(dir, dv * (1 - mine)));
}

/** Hands on somebody in front: take the gun that points at you, or push. */
function disarmOrShove(h: Hunt, u: Unit, dir: V3, d: number): boolean {
  const facing = dot(yawDir(h.view.yaw), dir);
  if (d > 1.3 || facing < 0.55 || h.tick < h.handsReady) return false;
  h.handsReady = h.tick + 54;
  const hold = h.holderOf(u.id);
  const armed = u.weapon === 'handgun' && (u.gesture === 'aim' || u.gesture === 'fire' || u.gesture === 'reload' || h.landedAt > h.tick - 60);
  const impulse = mul(dir, 105 + 72 * Math.max(0, dot(h.player.velocity, dir)) * 0.4);
  if (hold) {
    // Fingers that have closed do not open at one blow. It jars them, and the last one sends the holder reeling.
    hold.blow(0.24 * (0.5 + 0.5 * h.player.condition));
    u.impulse = mul(impulse, 1 / 100);
    h.events.push({ type: 'strike', tick: h.tick, kind: 'shove', by: 'runner', on: u.id, at: { ...u.com }, impulse });
    h.score.struck('shove');
    return true;
  }
  if (armed) {
    // The later, the better it looks. Nothing about it is easier.
    const close = u.fireAt - h.tick;
    if (u.gesture !== 'reload' && close > -20 && close < 50) h.moment('disarm');
    u.weapon = 'none';
    h.takeGun(Math.max(1, Math.min(u.rounds, h.rng.int(h.rules.found[0], h.rules.found[1]))));
    h.score.struck('disarm');
    h.events.push({ type: 'strike', tick: h.tick, kind: 'disarm', by: 'runner', on: u.id, at: { ...u.com }, impulse });
    u.shake(mul(impulse, 1 / 78), 1.5, 'rightArm', h.tick, h.events);
    return true;
  }
  h.events.push({ type: 'strike', tick: h.tick, kind: 'shove', by: 'runner', on: u.id, at: { ...u.com }, impulse });
  u.shake(mul(impulse, 1 / 78), 0.95, 'chest', h.tick, h.events);
  h.score.struck('shove');
  return true;
}

function hit(h: Hunt, u: Unit, kind: StrikeKind, impulse: V3, part: 'chest' | 'leftLeg', limp: number): void {
  const size = len(impulse);
  h.events.push({ type: 'strike', tick: h.tick, kind, by: 'runner', on: u.id, at: { ...u.com }, impulse });
  h.score.struck(kind);
  u.hits++;
  if (size < TOPPLE && kind !== 'slide') {
    u.shake(mul(impulse, 1 / 78), 0.5 + size / 200, part, h.tick, h.events);
    return;
  }
  const out = size > FELL || u.hits >= 3 || (kind !== 'slide' && u.rng.next() < (size - TOPPLE) / (FELL - TOPPLE) - 0.15);
  h.fell(u, impulse, part, limp, out);
}

/** Two people on the floor. The runner is up first, if nobody else is near. */
function tackled(h: Hunt, u: Unit, dir: V3): void {
  u.diving = 0;
  const r = h.player;
  const v = u.player.velocity;
  h.events.push({ type: 'strike', tick: h.tick, kind: 'tackle', by: u.id, on: 'runner', at: { ...r.position }, impulse: mul(v, 78) });
  // A roll or a slide goes under the arms.
  if (r.verb === 'roll' || r.mode === 'slide') {
    h.missed(u);
    return;
  }
  r.knock(mad(mul(v, 0.35), dir, -0.6), 0.25);
  h.hurt(0.1, 'tackle', null, u.com);
  u.fall(mul(v, 20), null, 1.5 + u.rng.next() * 0.7, false, h.tick, h.events);
}

/** Pursuers are in each other's way. */
function jostle(h: Hunt): void {
  const { units } = h;
  for (let i = 0; i < units.length; i++) {
    const a = units[i]!;
    if (!a.able) continue;
    for (let k = i + 1; k < units.length; k++) {
      const b = units[k]!;
      if (!b.able) continue;
      const p = a.player.position;
      const q = b.player.position;
      if (Math.abs(p.x - q.x) > 0.6 || Math.abs(p.z - q.z) > 0.6 || Math.abs(p.y - q.y) > 1.2) continue;
      const d = distH(p, q);
      if (d > 0.55) continue;
      const dir = norm(v3(q.x - p.x, 0, q.z - p.z), v3(1, 0, 0));
      a.player.push(mul(dir, -(0.55 - d) * 1.6));
      b.player.push(mul(dir, (0.55 - d) * 1.6));
      const rel = dot(sub(a.player.velocity, b.player.velocity), dir);
      if (rel < 3.4 || a.stagger > 0 || b.stagger > 0) continue;
      h.events.push({ type: 'reaction', tick: h.tick, unit: a.id, kind: 'collide', at: { ...p }, impulse: mul(dir, rel * 40), part: null });
      a.shake(mul(dir, -rel * 0.3), 0.45, null, h.tick, h.events);
      b.shake(mul(dir, rel * 0.35), 0.6, null, h.tick, h.events);
    }
  }
}
