#!/usr/bin/env node
// What happens at walls of every height, width and depth behind: node tests/sim/tops-run.mjs [--deep 14,4,2,1] [--why H,W,D,way,press]. `!` marks a hard landing.
import { flag, run } from '../pursuit/node.mjs';

await run(async (load) => {
  const { tryWall, approach, wallWorld } = await load('/tests/sim/tops.ts');
  const why = flag('why', '');
  if (why) {
    const [height, width, deep, way, press] = why.split(',').map((x) => (Number.isNaN(Number(x)) ? x : Number(x)));
    const { Player } = await load('/src/sim/player.ts');
    const { NO_INPUT } = await load('/src/sim/contract.ts');
    const p = new Player(wallWorld({ height, width, deep }), { at: { x: 0, y: 0, z: 0 } });
    p.onRefusal = (r) => console.log('      ', r);
    const input = approach(way, press);
    for (let i = 1; i <= 5 * 120; i++) {
      p.step({ ...NO_INPUT, ...input(p.snapshot(), i / 120) });
      const s = p.snapshot();
      for (const e of p.drain()) if (e.type === 'verb' || e.type === 'landing') console.log((i / 120).toFixed(2), e.type, e.verb ?? `${e.result} ${e.impact.toFixed(1)}`);
      if (i % flag('every', 12) === 0) console.log((i / 120).toFixed(2), s.mode, s.verb, `z ${(-s.com.z).toFixed(2)} y ${(s.com.y - 0.98).toFixed(2)} v ${Math.hypot(s.velocity.x, s.velocity.z).toFixed(1)} vy ${s.velocity.y.toFixed(1)} width ${s.supportWidth.toFixed(2)}`);
    }
    return;
  }
  for (const deep of flag('deep', '14,4,2,1').split(',').map(Number)) {
    for (const way of ['tap', 'jog', 'sprint']) {
      console.log(`\nground ${deep} m below the top behind, ${way}. Rows: height; columns: width 0.05 0.2 0.3 0.6 1.0 2.0; two press distances each`);
      for (const height of [0.5, 0.8, 1, 1.2, 1.6, 2.2, 3]) {
        const cells = [];
        for (const width of [0.05, 0.2, 0.3, 0.6, 1, 2]) {
          for (const press of [2.4, 1.3]) {
            const o = tryWall({ height, width, deep }, way, press);
            const act = o.verbs.filter((v) => !['run', 'sprint', 'walk', 'stand', 'land', 'balance', 'crouch', 'drop', 'fall', 'hang'].includes(v)).slice(0, 2).join('+') || '-';
            const short = act.replace('standing-jump', 'hop').replace('wall-climb', 'wclimb').replace('+hard-landing', '').replace(/(\w)\w+-vault/g, '$1v');
            cells.push(`${o.hurt ? '!' : ''}${{ before: 'near', top: 'TOP', hang: 'hang', beyond: 'far' }[o.place]}:${short}`.padEnd(17));
          }
        }
        console.log(String(height).padEnd(5), cells.join(''));
      }
    }
  }
});
