#!/usr/bin/env node
// Prints what the runner does in gym situations, without a browser.
//   node tests/sim/trace.mjs [name,name|all] [--every N ticks] [--assist off|light|full] [--why]
import { createServer } from 'vite';

const argv = process.argv.slice(2);
const flag = (name, fallback) => {
  const i = argv.indexOf(`--${name}`);
  return i < 0 ? fallback : argv[i + 1];
};
const wanted = argv[0] && !argv[0].startsWith('--') ? argv[0].split(',') : ['all'];
const every = Number(flag('every', 0));

const vite = await createServer({ configFile: false, root: new URL('../..', import.meta.url).pathname, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } });
try {
  const load = (p) => vite.ssrLoadModule(p);
  const { buildGym } = await load('/src/sim/gym.ts');
  const { CollisionWorld } = await load('/src/sim/collision.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { CuePlayer } = await load('/src/sim/replay.ts');
  const { ASSIST } = await load('/src/sim/contract.ts');
  const gym = buildGym();
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  const f = (x, n = 2) => x.toFixed(n).padStart(n + 5);
  for (const s of gym.situations) {
    if (wanted[0] !== 'all' && !wanted.includes(s.name)) continue;
    const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0, assist: ASSIST[flag('assist', 'light')] });
    if (argv.includes('--why')) player.onRefusal = (r) => console.log('     ', r);
    const cues = new CuePlayer(s);
    const verbs = [];
    const notes = [];
    let peak = 0;
    const arm = {};
    const palm = {};
    const feet = [];
    let last = player.snapshot();
    if (every) console.log(`\n${s.name}\n   t     dx     y      dist    vh     vy     force  mode/verb`);
    for (let t = 1; t <= s.seconds * 120; t++) {
      player.step(cues.frame(player.position));
      const p = player.snapshot();
      const move = Math.hypot(p.com.x - last.com.x, p.com.y - last.com.y, p.com.z - last.com.z);
      const allowed = Math.max(Math.hypot(p.velocity.x, p.velocity.y, p.velocity.z), Math.hypot(last.velocity.x, last.velocity.y, last.velocity.z)) / 120 + 0.01;
      if (move > allowed) notes.push(`JUMP ${move.toFixed(3)}>${allowed.toFixed(3)} at ${(t / 120).toFixed(2)}`);
      if (p.mode !== 'down') peak = Math.max(peak, Math.hypot(p.force.x, p.force.y, p.force.z));
      if (player.armStretch > 0) arm[p.verb] = Math.max(arm[p.verb] ?? 0, player.armStretch);
      for (const k of ['leftHand', 'rightHand']) if (last.contacts[k].active && (!p.contacts[k].active || p.contacts[k].time < last.contacts[k].time)) (palm[last.verb] ??= []).push(Math.round(last.contacts[k].time * 1000));
      for (const k of ['leftFoot', 'rightFoot']) {
        const now = p.contacts[k], was = last.contacts[k];
        const ahead = (c, q) => (s.spawn.z - c.point.z) - (s.spawn.z - q.com.z);
        if (now.active && (!was.active || now.time < was.time)) feet.push(`+${ahead(now, p).toFixed(2)}`);
        else if (!now.active && was.active) feet.push(`${ahead(was, last).toFixed(2)}`);
      }
      last = p;
      for (const e of player.drain()) {
        if (e.type === 'verb') verbs.push(`${e.verb}@${(t / 120).toFixed(2)}`);
        else if (e.type === 'landing') notes.push(`land:${e.result}(${e.impact.toFixed(1)})@${(t / 120).toFixed(2)}`);
        else if (e.type === 'stumble' || e.type === 'bump') notes.push(`${e.type}${e.cause ? `:${e.cause}` : ` ${e.speed.toFixed(1)}`}@${(t / 120).toFixed(2)}`);
      }
      if (every && t % every === 0) {
        console.log(f(t / 120), f(p.com.x - s.spawn.x), f(p.com.y - s.spawn.y), f(s.spawn.z - p.com.z), f(Math.hypot(p.velocity.x, p.velocity.z)), f(p.velocity.y), f(p.force.y / 9.81, 1), ` ${p.mode}/${p.verb}`, Object.entries(p.contacts).filter(([, c]) => c.active).map(([k]) => k.replace(/[a-z]+/g, '')).join(''));
      }
    }
    let i = 0;
    for (const v of verbs) if (v.split('@')[0] === s.expect[i]) i++;
    console.log(`${i === s.expect.length ? 'ok  ' : 'MISS'} ${s.name.padEnd(16)} ${verbs.join(' ')}\n       peak ${(peak / 9.81).toFixed(1)} BW  end z ${(s.spawn.z - last.com.z).toFixed(1)} y ${(last.com.y - 0.98).toFixed(2)}  ${notes.slice(0, 9).join(' ')}${Object.keys(arm).length ? `\n       arm ${Object.entries(arm).map(([k, v]) => `${k} ${v.toFixed(2)} m${palm[k] ? ` ${palm[k].slice(0, 4).join('/')} ms` : ''}`).join(', ')}` : ''}${argv.includes('--feet') ? `\n       feet ${feet.join(' ')}` : ''}`);
  }
} finally {
  await vite.close();
}
