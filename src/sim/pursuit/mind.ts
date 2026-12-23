import * as M from '../../core/exact';
import type { InputFrame } from '../contract';
import { DT, NO_INPUT } from '../contract';
import { clamp, clamp01, dist, distH, dot, len, lenH, lerp, mad, norm, sub, v3, wrapAngle, yawDir, yawOf, type V3 } from '../vec';
import type { Hunt } from './hunt';
import type { Track } from './senses';
import { feetOf, type Unit } from './unit';

/**
 * What one person does with what they know. Reads tracks, orders and the state of colleagues in view; never the
 * runner. `think` runs a few times per second, `control` every tick.
 */

const REACH = 1.15;
const secs = (s: number): number => Math.round(s * 120);

/** Best knowledge of the runner: own eyes, or what the radio said last. */
export function knowledge(h: Hunt, u: Unit): Track | null {
  const net = h.net.track;
  if (!u.own) return net;
  if (!net) return u.own;
  return u.own.tick >= net.tick - 60 ? u.own : net;
}

export function think(h: Hunt, u: Unit): void {
  if (!u.able || u.stagger > 0 || u.diving > 0) return;
  u.lookAt = null;
  const t = knowledge(h, u);
  // Arms that go out go somewhere.
  if (u.gesture === 'reach' && t) u.target = mad(t.at, { x: 0, y: 1, z: 0 }, 0.25);
  else if (u.kind === 'interceptor') u.target = null;
  if (h.holderOf(u.id)) {
    u.intent = 'grapple';
    if (t) u.lookAt = mad(t.at, { x: 0, y: 1, z: 0 }, 0.6);
    return;
  }
  if (u.resting > 0) {
    u.intent = 'rest';
    u.halt();
    if (t) u.lookAt = t.at;
    return;
  }
  if (u.kind === 'warden' && help(h, u)) return;
  if (u.kind === 'marksman') {
    marksman(h, u, t);
    return;
  }
  // Steps behind: first the head, then the thought.
  if (!u.sees && h.tick - u.startled < secs(0.8) && u.own) {
    u.intent = 'look';
    u.lookAt = u.own.at;
    if (!u.driver.crossing) u.halt();
    return;
  }
  if (h.net.hold && u.order?.kind === 'hide' && u.diving <= 0) {
    obey(h, u, t);
    return;
  }
  if (u.sees && u.own && h.tick >= u.readyAt) {
    if (u.kind === 'interceptor') hunter(h, u, u.own);
    else officer(h, u, u.own);
    return;
  }
  if (u.intent === 'shoot') u.intent = 'chase';
  u.aimT = 0;
  u.target = null;
  if (u.own && h.tick - u.seenTick < secs(9) && u.order?.kind !== 'cover') {
    lost(h, u, u.own);
    return;
  }
  if (u.order && h.net.alarm !== 'quiet') {
    obey(h, u, t);
    return;
  }
  // A sound nobody can explain yet.
  if (u.own && h.tick - u.own.tick < secs(12)) {
    u.intent = 'look';
    u.lookAt = u.own.at;
    if (h.tick - u.own.tick < secs(1.2)) {
      u.act('listen', 1.6);
      u.halt();
      h.speech.say(h.tick, 'patrol', u, u.voice === 'w3' && u.own.at.y > u.com.y + 2 ? ['w3a'] : [], () => u.intent === 'look');
    } else if (!u.driver.crossing && u.goal < 0 && distH(u.com, u.own.at) > 4) u.goTo(h.map.locate(u.own.at));
    return;
  }
  ordinary(h, u);
}

// Chasing ----------------------------------------------------------------------------------------------------------

/** Where the runner will be when somebody at this pace gets there, going on as now. */
function lead(u: Unit, t: Track): V3 {
  const d = dist(u.com, t.at);
  return mad(t.at, t.velocity, clamp(d / Math.max(4, u.pace) - 0.1, 0, 1.3) * 0.7);
}

function chase(h: Hunt, u: Unit, t: Track): void {
  // Whoever runs alongside goes on doing so until the runner comes within a few steps.
  u.intent = (u.order?.kind === 'cut' || u.order?.kind === 'flank') && !u.arrived ? 'cut' : 'chase';
  u.lookAt = mad(t.at, { x: 0, y: 1, z: 0 }, 0.4);
  const p = u.com;
  const d = distH(p, t.at);
  const level = Math.abs(p.y - t.at.y) < 1.1;
  if (u.intent === 'cut' && d > 8 && u.order) {
    if (u.goal !== u.order.cell) u.goTo(u.order.cell);
    return;
  }
  // Arm's length is near enough. From here on it is up to the hands.
  if (d < 1.15 && level && lenH(t.velocity) < 2.5 && !u.driver.crossing) {
    u.halt();
    return;
  }
  const to = lead(u, t);
  if (d < 11 && level && !u.driver.crossing) {
    const a = h.map.locate(p);
    // Through a runner who runs away, not up to them: whoever brakes for the end of the way stays four metres behind for ever.
    const away = lenH(t.velocity) > 3 && dot(sub(t.at, p), t.velocity) > 0;
    const on = away ? mad(to, norm(v3(to.x - p.x, 0, to.z - p.z)), 4.5) : to;
    for (const goal of [on, to]) {
      const b = h.map.locate(goal);
      if (a < 0 || b < 0 || !h.map.grid.straight(a, b)) continue;
      u.goStraight(goal);
      return;
    }
  }
  if (u.driver.crossing) return;
  const cell = h.map.locate(to);
  if (cell < 0) return;
  const old = u.goal >= 0 ? h.map.grid.at(u.goal) : null;
  const wait = clamp(d * 0.04, 0.4, 1.5);
  if (!old || (distH(old, h.map.grid.at(cell)) > 1.5 + d * 0.12 && h.tick - u.plannedAt > secs(wait))) u.goTo(cell);
  if (u.noWay > 0) blocked(h, u, t);
}

/** No way that this person can or will go. Says so, and leaves it to others. */
function blocked(h: Hunt, u: Unit, t: Track): void {
  u.noWay = 0;
  u.act('radio', 1.4);
  h.net.report(h.tick, t, u);
  u.order = null;
}

/** Interceptors: stay on the heels, dive when it can work, hold when close. */
function hunter(h: Hunt, u: Unit, t: Track): void {
  const p = u.com;
  const d = distH(p, t.at);
  const rise = t.at.y - p.y;
  const grounded = u.player.mode === 'ground';
  if (within(u, t) < REACH && Math.abs(rise) < 0.9 && grounded && u.busy <= 0 && h.grab(u)) u.target = mad(t.at, { x: 0, y: 1, z: 0 }, 0.25);
  if (far(h, u, t, d, 30)) {
    stand(h, u, t);
    return;
  }
  // A dive covers two and a half metres and costs two seconds on the ground: only when closing in on a straight line.
  const closing = dot(sub(u.velocity, t.velocity), norm(sub(t.at, p)));
  const facing = dot(yawDir(u.player.yaw), norm(v3(t.at.x - p.x, 0, t.at.z - p.z)));
  // And never towards a rim: a dive carries two people five metres.
  const way = norm(v3(t.at.x - p.x, 0, t.at.z - p.z));
  if (d > 1.5 && d < 3 && [1.2, 2.6, 4, 5.4].every((x) => !h.rim(t.at, way, x)) && Math.abs(rise) < 0.5 && grounded && facing > 0.92 && lenH(u.velocity) > 4.6 && closing > -0.6 && h.tick >= u.tackleReady && u.busy <= 0 && u.rng.next() < 0.14 + u.nerve * 0.2) {
    u.diving = 0.42;
    u.tackleReady = h.tick + secs(5);
    u.act('tackle', 0.6);
    u.player.push(mad(v3(0, 1.5, 0), norm(sub(mad(t.at, t.velocity, 0.25), p)), 2));
    return;
  }
  if (d < 1.9 && Math.abs(rise) < 1 && u.busy <= 0 && u.weapon === 'baton') {
    u.busy = 1.1;
    u.act('swing', 0.5);
    h.swing(u);
  }
  if (d < 6 && lenH(u.velocity) > 3) h.speech.say(h.tick, 'chase', u, [u.voice === 'i1' ? 'i1a' : 'i2a'], () => u.sees && u.own !== null && dist(u.com, u.own.at) < 7);
  chase(h, u, t);
}

/** Distance to the runner at the moment when an arm that starts now would close, by what the eyes say of both. */
function within(u: Unit, t: Track): number {
  return distH(mad(u.com, u.velocity, 0.27), mad(t.at, t.velocity, 0.27));
}

/** Not now: no way there in `seconds`, or the dispatcher holds everybody back who is not already at arm's length. */
function far(h: Hunt, u: Unit, t: Track, d: number, seconds: number): boolean {
  if (u.driver.crossing || d < 6) return false;
  if (u.order?.kind === 'cut' || u.order?.kind === 'flank' || u.order?.kind === 'cover') return false;
  return (h.net.hold && d > 12) || h.net.time(u, t.at) > seconds;
}

/** Stays in view of the runner, along the edge if there is one: points, reports, waits for the runner to make a mistake. */
function stand(h: Hunt, u: Unit, t: Track): void {
  u.intent = 'cover';
  u.lookAt = mad(t.at, { x: 0, y: 1, z: 0 }, 0.4);
  u.target = null;
  if (h.tick >= u.shiftAt) {
    const cell = h.vantage(u, mad(t.at, t.velocity, 1.8));
    if (cell >= 0) u.goTo(cell);
    else if (u.goal < 0) u.halt();
    u.shiftAt = h.tick + secs(3.5);
  }
  if (u.gesture !== 'none' || h.tick < u.signAt) return;
  u.signAt = h.tick + secs(u.rng.range(2.2, 5));
  u.act(u.rng.next() < 0.6 ? 'point' : 'radio', 1.5);
}

// Wardens ----------------------------------------------------------------------------------------------------------

/** Wardens: call out, take a stand, fire when allowed, otherwise go after them the way they can. */
function officer(h: Hunt, u: Unit, t: Track): void {
  const p = u.com;
  const d = dist(p, t.at);
  const free = u.player.mode === 'ground' && u.busy <= 0 && Math.abs(t.at.y - p.y) < 0.9;
  if (free && d < 3.4 && dot(sub(t.velocity, u.velocity), norm(sub(p, t.at))) > 3.5 && u.rng.next() < 0.7 - u.nerve) {
    // A clerk at full tilt is not what they signed up for.
    u.busy = 1.4;
    u.recoil = 0.5;
    u.act('duck', 0.6);
    u.halt();
    return;
  }
  // An arm also goes out for somebody who is just too far away.
  if (free && d < 2.6 && within(u, t) < 1.7 && h.grab(u)) {
    u.lookAt = u.target = mad(t.at, { x: 0, y: 1, z: 0 }, 0.25);
    return;
  }
  if (u.reloading > 0) {
    u.intent = 'cover';
    u.lookAt = t.at;
    u.halt();
    return;
  }
  if (u.weapon === 'handgun' && u.rounds === 0) {
    if (u.magazines > 0) {
      u.magazines--;
      u.reloading = 3;
      u.act('reload', 3);
      h.events.push({ type: 'reload', tick: h.tick, by: u.id, phase: 'start' });
      h.speech.say(h.tick, 'reload', u, [`${u.voice}a`], () => u.reloading > 0);
      return;
    }
    u.weapon = 'none';
  }
  if (u.foam > 0 && h.tick % 36 < 12 && launch(h, u, t)) return;
  if (mayShoot(h, u, t, d)) {
    u.intent = 'shoot';
    u.lookAt = t.at;
    u.target = t.at;
    u.halt();
    return;
  }
  u.target = null;
  u.aimT = 0;
  if (far(h, u, t, d, 9)) {
    stand(h, u, t);
    return;
  }
  const stair = u.driver.way.slice(u.driver.index, u.driver.index + 2).some((s) => s.cross?.kind === 'stair');
  if (stair) h.speech.say(h.tick, 'stairs', u, [`${u.voice}a`], () => u.driver.way.some((s) => s.cross?.kind === 'stair') || u.inside !== null);
  const lines = u.voice === 'w1' ? ['w1a'] : u.voice === 'w3' && d < 22 ? ['w3a'] : u.voice === 'w2' && h.stairNear(t.at, 14) ? ['w2a'] : [];
  if (lenH(u.velocity) > 2 && !stair) h.speech.say(h.tick, 'chase', u, lines, () => u.sees);
  chase(h, u, t);
}

/** Speed is the runner's armour (docs/FUN.md): from 3.8 to 5 m/s, 0..1. Aim opens by the factor below. */
const FAST_ERROR = 6;
/** On one line at one pace it wears off after a second: anybody can lead that. A turn, a vault, a drop, and it is back. */
const fast = (t: Track): number => clamp01((lenH(t.velocity) - 3.8) / 1.2) * (1 - 0.85 * clamp01(((t.steady ?? 0) - 1.2) / 1.5));

function mayShoot(h: Hunt, u: Unit, t: Track, d: number): boolean {
  if (u.weapon !== 'handgun' || u.rounds === 0 || u.share < 0.4 || u.player.mode !== 'ground' || u.duck > 0) return false;
  if (d < 4.5 || d > 42 || !h.gunFree(u)) return false;
  const speed = len(t.velocity);
  // Nobody takes aim at somebody quick and far away, unless they run as if on rails.
  if (speed > h.rules.shootsRunner && d > 15 && (t.steady ?? 0) < 1.5) return false;
  // Decent people think twice, and later than others.
  if (u.voice === 'w1' && u.watch < 2.5) return false;
  if (h.colleagueInLine(u, t.at)) return false;
  if (h.windowBehind(u.eye, t.at)) {
    h.speech.say(h.tick, 'hold_fire', u, u.voice === 'w3' ? [] : [`${u.voice}a`], () => u.sees && u.own !== null && h.windowBehind(u.eye, u.own.at));
    return false;
  }
  return true;
}

/** Foam goes where the runner is about to pass, never onto the runner. */
function launch(h: Hunt, u: Unit, t: Track): boolean {
  if (u.busy > 0 || h.tick < h.foamReady || lenH(t.velocity) < 3) return false;
  const to = mad(t.at, norm(v3(t.velocity.x, 0, t.velocity.z)), lenH(t.velocity) * 2.2 + 3);
  const cell = h.map.grid.near({ ...to, y: feetOf(t.at).y }, 2.5, 1.5, 3);
  if (cell < 0) return false;
  const at = h.map.grid.at(cell);
  const d = dist(u.eye, at);
  if (d < 6 || d > 30 || distH(at, t.at) < 6 || !h.world.clear(u.eye, mad(at, { x: 0, y: 1, z: 0 }, 0.8)) || h.crowded(at, 3.5)) return false;
  u.foam--;
  u.busy = 1.2;
  u.act('foam', 1.1);
  u.lookAt = u.target = at;
  u.halt();
  h.launch(u, at);
  return true;
}

// Out of sight -----------------------------------------------------------------------------------------------------

/** Just lost: go where they went, look there, say so. */
function lost(h: Hunt, u: Unit, t: Track): void {
  const gone = (h.tick - t.tick) / 120;
  u.intent = 'chase';
  // The last thing seen was a direction; a second or two of it is a fair guess.
  const guess = mad(t.at, t.velocity, Math.min(gone, h.rules.predicts ? 1.4 : 0.5));
  if (gone < 0.9) {
    u.lookAt = guess;
    if (!u.driver.crossing) chase(h, u, { ...t, at: guess });
    return;
  }
  if (!h.rules.quiet && gone > 1.6) {
    const lines = u.voice === 'i1' ? (t.velocity.y < -2 ? ['i1a'] : []) : u.voice === 'i2' ? (h.atEdge(t.at) ? ['i2a'] : []) : u.voice === 'w2' ? (h.stairNear(t.at, 12) ? ['w2a'] : []) : [`${u.voice}a`];
    h.speech.say(h.tick, 'lost', u, lines, () => !u.sees);
  }
  if (u.driver.crossing) return;
  if (h.net.time(u, guess) > 30) {
    // Up here, with no way down that he would take: to the edge, and look over it.
    stand(h, u, { ...t, at: guess });
    return;
  }
  const cell = h.map.locate(guess);
  if (cell >= 0 && u.goal !== cell && h.tick - u.plannedAt > secs(1.2) && distH(u.com, h.map.grid.at(cell)) > 2) u.goTo(cell);
  if (distH(u.com, guess) < 3 || u.arrived) {
    u.intent = 'search';
    h.net.clear(h.map.of[h.map.locate(u.com)] ?? 0, h.tick);
    u.seenTick = -1e9;
    if (u.gesture === 'none') u.act('listen', 1.2);
  }
}

function obey(h: Hunt, u: Unit, t: Track | null): void {
  const o = u.order as NonNullable<Unit['order']>;
  if (h.tick > o.until && o.kind !== 'perch') {
    u.order = null;
    return;
  }
  const same = u.goal === o.cell;
  switch (o.kind) {
    case 'press':
      u.intent = 'chase';
      if (t && !same && h.tick - u.plannedAt > secs(1)) u.goTo(o.cell);
      break;
    case 'hide':
    case 'flank':
      u.intent = u.arrived ? 'cover' : 'cut';
      if (!same && !u.arrived) u.goTo(o.cell);
      if (t) u.lookAt = t.at;
      if (u.arrived && u.sees && u.gesture === 'none' && h.tick >= u.signAt) {
        // In the open after all. They let the runner know that they are only waiting.
        u.signAt = h.tick + secs(u.rng.range(2, 4));
        u.act(u.rng.next() < 0.5 ? 'radio' : 'point', 1.4);
      }
      break;
    case 'watch':
      u.intent = u.arrived ? 'cover' : 'cut';
      if (!same && !u.arrived) u.goTo(o.cell);
      if (u.arrived && t) {
        u.lookAt = t.at;
        fidget(h, u, o.cell);
      }
      break;
    case 'cut':
      u.intent = 'cut';
      if (!same && !u.arrived) {
        u.goTo(o.cell);
        const line = u.voice === 'i1' ? 'i1a' : u.voice === 'i2' && h.map.grid.at(o.cell).y < u.com.y - 1.5 ? 'i2a' : '';
        if (line && h.someoneBehind(u)) h.speech.say(h.tick, 'flank', u, [line], () => u.order?.kind === 'cut');
      }
      if (u.arrived) {
        // In place before the runner: quiet, out of sight if possible, facing where they will come from.
        u.intent = 'cover';
        u.halt();
        if (t) u.lookAt = t.at;
        h.speech.say(h.tick, 'ahead', u, u.kind === 'interceptor' ? [`${u.voice}a`] : [], () => u.arrived && u.order?.kind === 'cut');
      }
      break;
    case 'cover':
      if (!same && !u.arrived) u.goTo(o.cell);
      u.intent = u.arrived ? 'cover' : 'cut';
      if (u.arrived && t) {
        u.lookAt = M.sin(h.tick * 0.006 + u.id) > 0.2 ? t.at : null;
        fidget(h, u, o.cell);
      }
      break;
    case 'search': {
      if (!same && !u.arrived) u.goTo(o.cell);
      u.intent = 'search';
      const here = h.map.locate(u.com);
      if (here >= 0) h.net.clear(h.map.of[here]!, h.tick);
      if (u.arrived && u.gesture === 'none') u.act('listen', 1.4);
      const pair = h.units.some((o2) => o2 !== u && o2.able && o2.intent === 'search' && dist(o2.com, u.com) < 14);
      const lines = u.voice === 'w2' ? (pair && h.stairNear(u.com, 14) ? ['w2a'] : []) : u.voice === 'i1' ? (h.plantNear(u.com) ? ['i1a'] : []) : [`${u.voice}a`];
      if (!h.rules.quiet || u.kind === 'warden') h.speech.say(h.tick, 'search', u, lines, () => u.intent === 'search');
      break;
    }
    default:
      u.intent = 'back';
      if (!same && !u.arrived) {
        u.goTo(o.cell);
        h.speech.say(h.tick, 'give_up', u, u.voice === 'i2' ? [] : [`${u.voice}a`], () => u.intent === 'back');
      }
      if (u.arrived) u.order = null;
  }
  if (u.noWay > 0) {
    u.noWay = 0;
    u.order = null;
  }
}

/** The ordinary work of the day: a door, a list, a few steps up and down. */
function ordinary(h: Hunt, u: Unit): void {
  u.intent = u.intent === 'back' && !u.arrived ? 'back' : 'post';
  const p = u.com;
  if (distH(p, h.map.grid.at(u.home)) > 14) {
    u.intent = 'back';
    if (u.goal !== u.home) u.goTo(u.home);
    if (u.noWay > 0) {
      u.noWay = 0;
      const here = h.map.locate(p);
      if (here >= 0) u.home = here;
    }
    return;
  }
  if (u.driver.state === 'arrived') {
    if (u.rng.next() < 0.02) stroll(h, u, u.home, 6);
    else if (u.gesture === 'none' && u.rng.next() < 0.02) u.act('radio', u.rng.range(1.5, 3));
  }
  h.ambient(u);
}

/** A few steps around a place. */
function stroll(h: Hunt, u: Unit, cell: number, far: number): void {
  const near = h.map.grid.at(cell);
  const to = h.map.grid.near({ x: near.x + u.rng.range(-far, far), y: near.y, z: near.z + u.rng.range(-far, far) }, 1, 0.5, 0.5);
  if (to >= 0 && h.map.grid.room[to]! >= 2) u.goTo(to);
}

/** Nobody stands like a post while a hunt is on: a step to the side, a look over the edge, a word into the radio. */
function fidget(h: Hunt, u: Unit, cell: number): void {
  if (h.tick < u.signAt || u.driver.state !== 'arrived') return;
  u.signAt = h.tick + secs(u.rng.range(5, 11));
  if (u.rng.next() < 0.6) {
    const keep = u.goal;
    stroll(h, u, cell, 1.3);
    if (u.goal === keep) return;
    // Still at the post, as far as the order goes.
    u.arrived = true;
  } else u.act(u.rng.next() < 0.5 ? 'radio' : 'listen', 1.4);
}

/** A colleague on the ground matters more than a clerk. */
function help(h: Hunt, u: Unit): boolean {
  if (!u.helping) {
    if (u.sees && u.own && dist(u.com, u.own.at) < 6) return false;
    const hurt = h.units.find((o) => o !== u && !o.helped && o.state === 'limp' && (o.out || o.wound !== null) && dist(o.com, u.com) < 16 && h.world.clear(u.eye, mad(o.com, { x: 0, y: 1, z: 0 }, 0.3)));
    if (!hurt) return false;
    hurt.helped = true;
    u.helping = hurt;
    h.speech.say(h.tick, 'colleague_down', u, u.voice === 'w3' && hurt.awake ? ['w3a'] : [`${u.voice}a`], () => u.helping !== null);
  }
  const o = u.helping;
  if (o.state === 'up' && !o.out) {
    u.helping = null;
    return false;
  }
  u.intent = 'help';
  u.lookAt = o.com;
  if (distH(u.com, o.com) > 1.2) {
    const cell = h.map.locate(o.com);
    if (u.goal !== cell && !u.arrived) u.goTo(cell);
    if (u.noWay > 0) {
      u.helping = null;
      u.noWay = 0;
    }
  } else {
    u.halt();
    u.act('kneel', 2);
  }
  return true;
}

// Marksmen ---------------------------------------------------------------------------------------------------------

function marksman(h: Hunt, u: Unit, t: Track | null): void {
  const o = u.order;
  if (o?.kind === 'perch' && !u.settled) {
    u.intent = 'cut';
    if (!u.arrived) {
      if (u.goal !== o.cell) u.goTo(o.cell);
      if (u.noWay > 0) {
        u.noWay = 0;
        o.cell = h.map.locate(u.com);
      }
      return;
    }
    u.halt();
    u.settled = true;
    u.readyAt = h.tick + secs(2.5);
    h.speech.say(h.tick, 'marksman_radio', 'mk', ['set'], () => u.settled && u.able);
  }
  if (!u.settled) return;
  u.halt();
  u.intent = 'cover';
  const from = h.net.track ?? t;
  if (from) u.lookAt = from.at;
  if (u.sees && u.own) {
    u.lookAt = u.own.at;
    u.intent = 'shoot';
  } else if (u.own && h.tick - u.seenTick < secs(3) && h.tick - u.seenTick > 30) {
    h.speech.say(h.tick, 'marksman_radio', 'mk', h.plantNear(u.own.at) ? ['blocked'] : [], () => !u.sees);
  }
  // A position that has been used is a position that is known.
  if (u.fired >= 3 || (u.fired > 0 && h.tick - u.fireAt > secs(20))) {
    u.fired = 0;
    u.settled = false;
    u.arrived = false;
    u.readyAt = h.tick + secs(30);
    u.laser = null;
    const cell = h.perchNear(u);
    if (cell >= 0) u.order = { kind: 'perch', cell, until: Infinity, since: h.tick };
    h.speech.say(h.tick, 'marksman_radio', 'mk', ['move'], () => !u.settled);
  }
}

// Every tick -------------------------------------------------------------------------------------------------------

/** Input that replaces walking, or null to follow the way. */
export function control(h: Hunt, u: Unit): InputFrame | null {
  if (u.busy > 0) u.busy -= DT;
  if (u.duck > 0) u.duck -= DT;
  if (u.reloading > 0) {
    u.reloading -= DT;
    if (u.reloading <= 0) {
      u.rounds = 8;
      h.events.push({ type: 'reload', tick: h.tick, by: u.id, phase: 'end' });
    }
  }
  if (!u.able || u.stagger > 0) return null;
  const d = u.driver;
  if (u.diving > 0) {
    u.diving -= DT;
    if (u.diving <= 0) h.missed(u);
    return { ...NO_INPUT, yaw: u.player.yaw, moveY: 1, sprint: true };
  }
  const hold = h.holderOf(u.id);
  if (hold) {
    u.act('hold', 0.3);
    u.target = hold.at;
    return towards(u, hold.at, 0.62);
  }
  if (u.recoil > 0) {
    u.recoil -= DT;
    return { ...d.rest(u.player, u.lookAt, 8), moveY: -0.7 };
  }
  if (h.tick - u.startled < secs(0.8) && !u.sees && !d.crossing) return d.rest(u.player, u.lookAt, 8.5);
  // A figure far away that lifts an arm and does not move: that is what being seen looks like.
  if (u.gesture === 'point' && u.own && !d.crossing && dist(u.com, u.own.at) > 14) return d.rest(u.player, u.lookAt ?? u.own.at, 5);
  if (u.duck > 0 && !d.crossing) return { ...d.rest(u.player, u.lookAt), crouch: true };
  if (u.kind === 'marksman' && u.settled) {
    scope(h, u);
    return { ...d.rest(u.player, u.lookAt, 1.6), crouch: true };
  }
  if (u.intent === 'shoot' && u.own) {
    handgun(h, u, u.own);
    return d.rest(u.player, u.lookAt, 4);
  }
  if (u.resting > 0) return d.crossing ? null : { ...d.rest(u.player, u.lookAt, 2), crouch: false };
  if (u.gesture === 'refuse' || u.gesture === 'listen' || u.gesture === 'kneel') return d.crossing ? null : { ...d.rest(u.player, u.lookAt, 3), crouch: u.gesture === 'kneel' };
  if (d.state !== 'going') return d.rest(u.player, u.lookAt ?? mad(u.eye, u.gaze, 5), 3);
  return null;
}

/** Holds on: stays at arm's length of the point, dragged along if need be. */
function towards(u: Unit, at: V3, arm: number): InputFrame {
  const p = u.player.position;
  const to = v3(at.x - p.x, 0, at.z - p.z);
  const gap = lenH(to) - arm;
  const yaw = yawOf(to);
  if (gap > 0.05) u.player.push(mad(v3(), norm(to), Math.min(9, gap * 26) * DT * 2.2));
  return { ...NO_INPUT, yaw, moveY: clamp(gap * 3, -0.4, 1), sprint: gap > 0.4 };
}

/** Error of a pistol in the hands of a person: settles while standing, grows with breath, range and a moving mark. */
function handgun(h: Hunt, u: Unit, t: Track): void {
  const steady = lenH(u.velocity) < 0.7;
  u.target = t.at;
  if (u.gesture !== 'fire') u.act('aim', 2);
  const off = Math.abs(wrapAngle(yawOf(sub(t.at, u.com)) - u.player.yaw));
  u.aimT = steady && off < 0.5 ? u.aimT + DT : Math.max(0, u.aimT - DT * 2);
  // Every string of shots starts with a warning. The first round follows it by about a second.
  // A string ends when the gun has been quiet for a while; the next one needs a new call.
  if (h.tick - u.warnedAt > secs(4)) {
    if (u.aimT < 0.3) return;
    if (!h.speech.say(h.tick, 'fire_warning', u, [`${u.voice}a`], () => u.intent === 'shoot')) return;
    u.warnedAt = h.tick;
    u.fireAt = h.tick + secs(u.rng.range(0.8, 1.2));
    u.fired = 0;
    return;
  }
  if (h.tick < u.fireAt || !u.sees || u.aimT < 0.4) return;
  u.warnedAt = h.tick;
  u.fireAt = h.tick + secs(u.rng.range(0.55, 1.15) * (u.voice === 'w1' ? 1.5 : 1));
  if (h.colleagueInLine(u, t.at)) return;
  const d = dist(u.eye, t.at);
  const dir = norm(sub(t.at, u.eye));
  const across = len(sub(t.velocity, mad(v3(), dir, dot(t.velocity, dir))));
  let error = h.rules.aim * lerp(2.4, 1, clamp01(u.aimT / 1.6)) * lerp(1.7, 1, u.breath) * (1 + across * 0.16) * (1 + clamp01((d - 12) / 30));
  error /= lerp(0.6, 1, u.share);
  // A pistol over open sights does not keep up with somebody at full speed.
  error *= lerp(1, FAST_ERROR, fast(t));
  // The eye follows late, so a runner who keeps moving across is shot at where they were.
  const aim = mad(t.at, t.velocity, d / 340 - 0.09);
  const wide = u.fired < h.rules.warnings;
  h.fire(u, aim, error, wide);
  u.fired++;
  u.rounds--;
  u.act('fire', 0.25);
}

/** The laser finds, rests, locks, and only then comes the shot, at the place where it locked. */
function scope(h: Hunt, u: Unit): void {
  const t = u.own;
  const from = mad(u.eye, u.gaze, 0.5);
  if (!h.director.allows('gun') && u.aimT < h.rules.laser) {
    // Told to hold: the dot goes away, and that is a relief of its own.
    u.laser = null;
    u.aimT = 0;
    return;
  }
  if (!u.sees || !t || h.tick < u.readyAt) {
    if (u.laser && h.tick - u.seenTick > 40) {
      u.laser = null;
      u.aimT = 0;
    }
    return;
  }
  if (!u.laser) {
    u.laser = { from, to: { ...t.at }, lock: 0 };
    u.aimT = 0;
    h.speech.say(h.tick, 'marksman_radio', 'mk', ['aim'], () => u.laser !== null);
  }
  u.act('aim', 1);
  const l = u.laser;
  l.from = from;
  u.aimT += DT;
  const rest = h.rules.laser;
  if (u.aimT < rest) {
    // A hand that follows: smooth, a little behind.
    const chest = mad(t.at, t.velocity, (h.tick - t.tick) * DT + 0.04);
    l.to = mad(l.to, sub(chest, l.to), 1 - M.exp(-7 * DT));
    l.lock = clamp01(u.aimT / rest) * 0.6;
    return;
  }
  if (l.lock < 1) {
    // Locked: from here on the aim does not move. A third of a second to not be there.
    l.lock = 1;
    const d = dist(from, l.to);
    // It leads a walker well. A sprinter is further than anybody expects.
    l.to = mad(l.to, t.velocity, (0.34 + d / 700) * lerp(1, 0.5, fast(t)));
    u.fireAt = h.tick + secs(0.34);
  }
  if (h.tick < u.fireAt) return;
  // The first round from a new position lands beside the runner: it finds the range, and it is the last warning.
  h.rifle(u, u.fired === 0 ? mad(mad(l.to, norm(v3(t.velocity.x, 0, t.velocity.z), v3(1, 0, 0)), u.rng.range(0.9, 1.5)), v3(0, 1, 0), -0.5) : l.to);
  u.fired++;
  u.laser = null;
  u.aimT = 0;
  u.fireAt = h.tick;
  // Over the railway he has the range to a metre. Elsewhere he has to find it again.
  u.readyAt = h.tick + secs(h.rules.bolt * (h.overlooked ? 1 : 2) * u.rng.range(0.8, 1.2));
}
