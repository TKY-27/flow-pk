#!/usr/bin/env node
// Sends people along ways of the built nav file with the real controller and counts what goes wrong.
//   node tests/pursuit/travel.mjs [--trips 60] [--seed 1] [--mover 1] [--show 8]
import { flag, place, run } from './node.mjs';

await run(async (load) => {
  const { Driver, FITNESS } = await load('/src/sim/nav/driver.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { Rng } = await load('/src/core/rng.ts');
  const { world, map, spawn } = await place(load);
  const { grid } = map;
  const rng = new Rng(flag('seed', 1));
  const home = grid.near(spawn, 3, 2, 3);
  console.log('home', JSON.stringify(grid.at(home)), 'tile', map.of[home], 'of', map.size[map.of[home]], 'cells');
  for (const mover of process.argv.includes('--mover') ? [flag('mover', 1)] : [0, 1, 2]) {
    const mask = map.reach(home, mover);
    const cells = [];
    for (let c = 0; c < grid.count; c++) if (mask[map.of[c]] && grid.room[c] >= 2) cells.push(c);
    const roofs = cells.filter((c) => grid.y[c] > 6);
    const out = { trips: 0, arrived: 0, lost: 0, replans: 0, hard: 0, dead: 0, seconds: 0, planned: 0, metres: 0, noWay: 0 };
    let planMs = 0, plans = 0, worst = 0;
    const why = {};
    let crossings = 0;
    const shown = [];
    for (let trip = 0; trip < flag('trips', 30); trip++) {
      const a = rng.pick(roofs.length ? roofs : cells);
      const near = (list) => list.filter((c) => { const p = grid.at(c), q = grid.at(a), d = Math.hypot(p.x - q.x, p.z - q.z); return d > 25 && d < 80; });
      const b = rng.pick(near(rng.next() < 0.7 && roofs.length ? roofs : cells).concat(a));
      const pa = grid.at(a), pb = grid.at(b);
      const player = new Player(world, { at: pa, seed: trip + 1, yaw: rng.range(-3, 3) });
      player.condition = FITNESS[mover].condition;
      const driver = new Driver();
      const bad = new Map();
      let lastGround = '';
      let from = a, way = null, t = 0, tries = 0, inside = 0;
      const plan = () => {
        const s = performance.now();
        way = map.way(from, b, mover, (i) => (bad.get(i) ?? 0) * 8);
        const ms = performance.now() - s; planMs += ms; plans++; worst = Math.max(worst, ms);
        if (way) driver.follow(way.stages);
        return way;
      };
      if (!plan()) { out.noWay++; continue; }
      out.trips++;
      const flood = map.flood(a, mover, Infinity).time[map.of[b]];
      while (t < 90) {
        const stage = driver.stage;
        if (stage?.cross?.kind === 'stair' && Math.hypot(player.position.x - stage.cross.off.x, player.position.z - stage.cross.off.z) < 1) { // travelled out of sight
          t += map.links[stage.cross.index].time[mover]; inside++;
          from = map.links[stage.cross.index].to;
          const fresh = new Player(world, { at: grid.at(from), seed: trip + 1 + inside * 1000 });
          Object.assign(player, fresh); player.condition = FITNESS[mover].condition;
          if (!plan()) break;
          continue;
        }
        const was = driver.index;
        player.step(driver.frame(player, FITNESS[mover].pace));
        t += 1 / 120;
        if (player.mode === 'ground') lastGround = `${player.position.x.toFixed(1)},${(player.position.y - 0.98).toFixed(1)},${player.position.z.toFixed(1)} v ${player.velocity.x.toFixed(1)},${player.velocity.z.toFixed(1)}`;
        if (driver.index !== was && stage?.cross) crossings++;
        for (const e of player.drain()) if (e.type === 'landing' && (e.result === 'hard' || e.result === 'fatal')) {
          out.hard++;
          if (shown.length < flag('show', 8)) shown.push(`hard ${e.impact.toFixed(1)} during ${JSON.stringify(stage?.cross ? { k: stage.cross.kind, gap: stage.cross.gap, rise: +stage.cross.rise.toFixed(1), i: stage.cross.index } : 'walk')} from ${lastGround} fell ${e.drop.toFixed(1)}`);
        }
        if (player.dead) { out.dead++; break; }
        if (driver.state === 'going') continue;
        if (driver.state === 'arrived' && way.done) { out.arrived++; break; }
        if (driver.state === 'lost') {
          out.lost++;
          const k = stage?.cross ? stage.cross.kind : 'walk';
          why[k] = (why[k] ?? 0) + 1;
          if (stage?.cross) bad.set(stage.cross.index, (bad.get(stage.cross.index) ?? 0) + 1);
          const p = player.position;
          if (shown.length < flag('show', 8)) shown.push(`lost ${k} ${stage?.cross ? `gap ${stage.cross.gap.toFixed(1)} rise ${stage.cross.rise.toFixed(1)} risk ${map.links[stage.cross.index].risk[mover].toFixed(2)}` : ''} at ${p.x.toFixed(1)},${(p.y - 0.98).toFixed(1)},${p.z.toFixed(1)} heading ${stage ? `${stage.at.x.toFixed(1)},${stage.at.y.toFixed(1)},${stage.at.z.toFixed(1)}` : ''} mode ${player.mode}`);
          if (++tries > 8) break;
        }
        out.replans++;
        from = map.locate(player.position);
        if (from < 0) { for (let i = 0; i < 60; i++) player.step(driver.rest(player, null)); t += 0.5; from = map.locate(player.position); if (from < 0) break; }
        if (!plan()) break;
      }
      out.seconds += t; out.planned += flood; out.metres += Math.hypot(pa.x - pb.x, pa.z - pb.z);
    }
    console.log(['runner', 'interceptor', 'warden'][mover], `reach ${((100 * roofs.length) / [...grid.y].filter((y, c) => y > 6 && grid.room[c] >= 2).length).toFixed(0)}% of roof cells`, JSON.stringify(Object.fromEntries(Object.entries(out).map(([k, v]) => [k, Math.round(v)]))), 'crossings', crossings, 'lost by', JSON.stringify(why), `plan ${(planMs / plans).toFixed(2)} ms mean, ${worst.toFixed(1)} worst`);
    for (const s of shown) console.log('   ', s);
  }
});
