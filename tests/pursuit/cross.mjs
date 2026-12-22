import { run, place, flag, has } from './node.mjs';
// One crossing, step by step: node tests/pursuit/cross.mjs --from x,y,z --to x,y,z --kind jump --run 6 [--city] [--m 0|1|2] [--narrow]
await run(async (load) => {
  const { Player } = await load('/src/sim/player.ts');
  const { Driver, FITNESS } = await load('/src/sim/nav/driver.ts');
  const { world } = await place(load);
  const v = (s) => { const [x, y, z] = s.split(',').map(Number); return { x, y, z }; };
  const off = v(flag('from', '')), at = v(flag('to', ''));
  const d = Math.hypot(at.x - off.x, at.z - off.z), dir = { x: (at.x - off.x) / d, z: (at.z - off.z) / d };
  const r = flag('run', 3), m = flag('m', 0);
  const yaw = Math.atan2(-dir.x, -dir.z);
  const p = new Player(world, { at: { x: off.x - dir.x * r, y: off.y, z: off.z - dir.z * r }, yaw, seed: flag('seed', 1) });
  p.condition = FITNESS[m].condition;
  const why = {};
  p.onRefusal = (s) => { why[s] = (why[s] ?? 0) + 1; };
  const dr = new Driver(); dr.face(yaw);
  dr.follow([{ at, narrow: has('narrow'), cross: { kind: flag('kind', 'climb'), off, gap: Math.max(0, d - 0.5), rise: at.y - off.y, index: 0 } }]);
  for (let t = 1; t < 120 * flag('t', 5) && dr.state === 'going'; t++) {
    const input = dr.frame(p, flag('pace', FITNESS[m].pace));
    p.step(input);
    for (const e of p.drain()) if (['verb', 'landing', 'stumble', 'bump', 'takeoff'].includes(e.type)) console.log((t / 120).toFixed(2), e.type, e.verb ?? e.result ?? e.cause ?? e.speed.toFixed(1), e.from ?? '');
    if (t % flag('every', 12) === 0) console.log((t / 120).toFixed(2), p.mode, p.verb, 'along', ((p.position.x - off.x) * dir.x + (p.position.z - off.z) * dir.z).toFixed(2), 'feet', (p.position.y - 0.98).toFixed(2), 'v', Math.hypot(p.velocity.x, p.velocity.z).toFixed(1), 'jump', input.jump, dr.state);
  }
  console.log(dr.state, why);
});
