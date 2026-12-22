#!/usr/bin/env node
// Does every press lead somewhere? Rule 1 of docs/FUN.md, on real roofs.
//   node tests/sim/answers.mjs [--walls 150] [--hangs 350] [--seed 1] [--hold] [--low 1.7 --high 2.6] [--show 8]
// Walls: a sprint at a real wall, aim held still, one tap of jump 0.6 to 2.2 m before it (or held for a second).
//   Answered means on top or over within 3 s.
// Hangs: thrown at real edges with jump held. Then forward and three taps of jump. Answered means the hang has ended
//   or led more than an arm's length up, down or along within 1.5 s.
import { flag, has, readWorld, run } from '../pursuit/node.mjs';

const REGION = { x: [380, 550], z: [-345, -190] };
await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { ledges, topOf } = await load('/src/sim/perceive.ts');
  const { NO_INPUT } = await load('/src/sim/contract.ts');
  const { Rng } = await load('/src/core/rng.ts');
  const { world } = await loadWorld(readWorld, REGION);
  const down = { x: 0, y: -1, z: 0 };
  const rng = new Rng(flag('seed', 1) * 7919);
  const show = flag('show', 8);
  const place = () => ({ x: rng.range(REGION.x[0] + 5, REGION.x[1] - 5), y: 60, z: rng.range(REGION.z[0] + 5, REGION.z[1] - 5) });
  const heading = (yaw) => ({ x: -Math.sin(yaw), y: 0, z: -Math.cos(yaw) });
  const along = (p, d, s, up = 0) => ({ x: p.x + d.x * s, y: p.y + up, z: p.z + d.z * s });
  const turned = (yaw, by) => yaw + by;

  /** Somebody can stand on it, or pass over it: not the top of a strip along a taller front. */
  function standable(l) {
    const inward = { x: -l.out.x, y: 0, z: -l.out.z };
    const top = topOf(world, l.point, inward);
    const p = along(l.point, inward, Math.min(0.32, Math.max(0.04, top.depth / 2)));
    return (top.depth > 0.35 || top.fall > 0.4) && !world.sweep({ ...p, y: p.y + 0.5 }, { ...p, y: p.y + 1.55 }, 0.2, { x: 0, y: 0.01, z: 0 });
  }

  /** A real wall between `low` and `high` over a clear, level run-up of 7 m. */
  function wall(low, high) {
    for (;;) {
      const top = world.raycast(place(), down, 60);
      if (!top || top.face.y < 0.95 || top.point.y < 4) continue;
      const near = world.raycast({ ...top.point, y: top.point.y + 0.6 }, heading(rng.range(0, 7)), 9);
      if (!near || Math.abs(near.face.y) > 0.2) continue;
      const square = Math.atan2(near.face.x, near.face.z);
      const yaw = turned(square, rng.range(-0.6, 0.6));
      const d = heading(yaw);
      const foot = along(near.point, d, 0, -0.6);
      const edge = ledges(world, near.point, { x: -near.face.x, y: 0, z: -near.face.z }, foot.y + low, foot.y + high).find((l) => l.headroom > 1.7 && standable(l));
      if (!edge) continue;
      const from = along(foot, d, -7.5);
      let clear = !world.sweep({ ...from, y: from.y + 0.55 }, { ...from, y: from.y + 1.5 }, 0.25, { x: d.x * 7.1, y: 0, z: d.z * 7.1 });
      for (let s = 0; s < 7.2 && clear; s += 0.4) {
        const g = world.raycast(along(from, d, s, 0.5), down, 0.8);
        clear = g !== null && Math.abs(g.point.y - foot.y) < 0.08;
      }
      if (clear) return { from, yaw, d, face: near.point, n: near.face, height: edge.point.y - foot.y, y: foot.y };
    }
  }

  const fails = [];
  const hurt = [];
  const n = flag('walls', 150);
  let up = 0;
  let late = 0;
  for (let i = 0; i < n; i++) {
    const w = wall(flag('low', 1.7), flag('high', 2.6));
    const at = rng.range(0.6, 2.2);
    const p = new Player(world, { at: w.from, yaw: w.yaw, seed: i + 1 });
    const verbs = [];
    let pressed = -1;
    let over = false;
    let answered = -1;
    for (let k = 0; k < 6 * 120 && !over; k++) {
      const left = (w.face.x - p.position.x) * w.d.x + (w.face.z - p.position.z) * w.d.z;
      if (pressed < 0 && left < at) pressed = k;
      const since = pressed < 0 ? -1 : (k - pressed) / 120;
      if (since > 3) break;
      const before = p.verb;
      p.step({ ...NO_INPUT, moveY: 1, sprint: true, yaw: w.yaw, pitch: -0.1, jump: since >= 0 && since < (has('hold') ? 1 : 0.12) });
      p.drain();
      if (since >= 0 && p.verb !== before && answered < 0 && !/run|walk|sprint|stumble|stand/.test(p.verb)) answered = since;
      if (since >= 0 && verbs.at(-1) !== p.verb) verbs.push(p.verb);
      const past = (w.face.x - p.position.x) * w.n.x + (w.face.z - p.position.z) * w.n.z;
      over = since >= 0 && (past > 0.45 || p.position.y - 0.98 > w.y + w.height - 0.3) && (p.mode === 'ground' || p.mode === 'air');
    }
    // Over it, and then? A wall must not hide a fall.
    for (let k = 0; k < 240 && over; k++) {
      p.step({ ...NO_INPUT, moveY: 1, sprint: true, yaw: w.yaw, pitch: -0.1 });
      p.drain();
      const past = (w.face.x - p.position.x) * w.n.x + (w.face.z - p.position.z) * w.n.z;
      if (past > 3) break;
      if (p.mode === 'down') {
        hurt.push(`wall ${w.height.toFixed(2)} m, tap at ${at.toFixed(2)} m, from ${w.from.x.toFixed(2)}, ${w.from.y.toFixed(2)}, ${w.from.z.toFixed(2)} yaw ${w.yaw.toFixed(3)}: ${verbs.join(' > ')} > ${p.verb}`);
        break;
      }
    }
    if (over) up++;
    else fails.push(`wall ${w.height.toFixed(2)} m, tap at ${at.toFixed(2)} m, from ${w.from.x.toFixed(2)}, ${w.from.y.toFixed(2)}, ${w.from.z.toFixed(2)} yaw ${w.yaw.toFixed(3)}: ${verbs.join(' > ')}`);
    if (answered < 0 || answered > 0.1) late++;
  }
  console.log(`walls ${flag('low', 1.7)}-${flag('high', 2.6)} m, ${has('hold') ? 'jump held' : 'one tap'}: ${n - up} of ${n} not over in 3 s (${((100 * up) / Math.max(1, n)).toFixed(0)} % answered); no new move within 100 ms: ${late}`);
  for (const f of fails.slice(0, show)) console.log('  ', f);
  console.log(`   ${hurt.length} of those over fell hard within 3 m behind it`);
  for (const f of hurt.slice(0, show)) console.log('  ', f);

  /** A real edge with 3 m of free air in front of it and at least 2.2 m of depth below. */
  function edge() {
    for (;;) {
      const top = world.raycast(place(), down, 60);
      if (!top || top.point.y < 6) continue;
      const near = world.raycast({ ...top.point, y: top.point.y - rng.range(0.1, 4) }, heading(rng.range(0, 7)), 12) ?? world.raycast(along(top.point, heading(rng.range(0, 7)), 14, -rng.range(0.1, 4)), heading(rng.range(0, 7)), 14);
      if (!near || Math.abs(near.face.y) > 0.2) continue;
      const list = ledges(world, near.point, { x: -near.face.x, y: 0, z: -near.face.z }, near.point.y - 1, near.point.y + 2);
      if (list.length === 0) continue;
      const l = rng.pick(list);
      const yaw = Math.atan2(l.out.x, l.out.z);
      const d = heading(yaw);
      const from = along(l.point, d, -3, -1.3);
      if (world.sweep({ ...from, y: from.y - 0.6 }, { ...from, y: from.y + 1.6 }, 0.25, { x: d.x * 2.65, y: 0, z: d.z * 2.65 })) continue;
      if (world.raycast(along(l.point, d, -0.4), down, 2.3)) continue;
      return { l, yaw, d };
    }
  }

  const want = flag('hangs', 350);
  let hung = 0;
  let quick = 0;
  let stuck = 0;
  let dead = 0;
  let roomy = 0;
  let up2 = 0;
  const left = [];
  for (let i = 0; i < want * 4 && hung < want; i++) {
    const e = edge();
    const speed = rng.range(3, 7);
    const t = 2.6 / speed;
    const vy = 9.81 * t - rng.range(1, 4);
    const under = rng.range(0.9, 1.7);
    const at = along(e.l.point, e.d, -3, -under - (vy * t - 4.905 * t * t));
    const p = new Player(world, { at, yaw: e.yaw, seed: i + 1 });
    p.shove({ x: e.d.x * speed, y: vy, z: e.d.z * speed });
    for (let k = 0; k < 200 && p.mode !== 'hang'; k++) {
      p.step({ ...NO_INPUT, yaw: e.yaw, jump: true });
      p.drain();
    }
    if (p.mode !== 'hang') continue;
    hung++;
    for (let k = 0; k < 40; k++) p.step({ ...NO_INPUT, yaw: e.yaw });
    if (p.mode !== 'hang') continue;
    let ended = -1;
    let moved = 0;
    const verbs = [];
    let top2 = -Infinity;
    const hung0 = { ...p.position };
    for (let k = 0; k < 360; k++) {
      p.step({ ...NO_INPUT, moveY: 1, yaw: e.yaw, jump: k % 108 < 14 });
      p.drain();
      if (ended < 0 && p.mode !== 'hang') ended = k / 120;
      top2 = Math.max(top2, p.position.y);
      if (verbs.at(-1) !== p.verb) verbs.push(p.verb);
      if (k < 180) moved = Math.max(moved, Math.hypot(p.position.x - hung0.x, p.position.y - hung0.y, p.position.z - hung0.z));
    }
    if (ended >= 0 && ended < 1.5) quick++;
    if (p.mode === 'hang') stuck++;
    if (e.l.headroom > 1.05 && standable(e.l)) {
      roomy++;
      if (top2 > e.l.point.y + 0.3) up2++;
      else if (has('roomy')) console.log(`   room, not up: ${e.l.point.x.toFixed(2)} ${e.l.point.y.toFixed(2)} ${e.l.point.z.toFixed(2)} ${e.yaw.toFixed(3)} ${p.mode} ${(p.position.y - e.l.point.y).toFixed(1)}`);
    }
    if (moved < 0.35) {
      dead++;
      const top = topOf(world, e.l.point, e.d);
      if (left.length >= show) continue;
      left.push(`from ${hung0.x.toFixed(2)}, ${hung0.y.toFixed(2)}, ${hung0.z.toFixed(2)}: ${verbs.join(' > ')}; edge ${e.l.point.x.toFixed(2)}, ${e.l.point.y.toFixed(2)}, ${e.l.point.z.toFixed(2)} yaw ${e.yaw.toFixed(3)}: headroom ${e.l.headroom.toFixed(2)}, top ${top.depth.toFixed(2)} m deep`);
    }
  }
  console.log(`hangs: ${dead} of ${hung} went nowhere in 1.5 s after forward and jump; ${((100 * quick) / Math.max(1, hung)).toFixed(0)} % had ended by then; ${stuck} hang somewhere after 3 s and three taps; with room above the edge ${up2} of ${roomy} are up`);
  for (const f of left.slice(0, show)) console.log('  ', f);
});
