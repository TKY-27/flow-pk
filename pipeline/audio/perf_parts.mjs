// Where the audio thread's time goes, in CPU seconds of the browser's processes, so that a busy machine distorts it less.
// Each variant renders the same take with one kind of node replaced by a plain gain.
// node pipeline/audio/perf_parts.mjs [--port 5176] [--take run] [--only all,convolver]
import { execFileSync } from 'node:child_process';
import { openGame, parseArgs } from '../../tools/browser.mjs';

const args = parseArgs(process.argv.slice(2));
const take = args.take ?? 'run';

/** CPU seconds used so far by every descendant of this process. */
function cpu() {
  const rows = execFileSync('ps', ['-Ao', 'pid=,ppid=,cputime='], { encoding: 'utf8' }).trim().split('\n').map((l) => l.trim().split(/\s+/));
  const mine = new Set([String(process.pid)]);
  for (let grew = true; grew; ) {
    grew = false;
    for (const [pid, parent] of rows) if (mine.has(parent) && !mine.has(pid)) grew = !!mine.add(pid);
  }
  const seconds = (t) => t.split(/[:-]/).reduce((s, x) => s * 60 + Number(x), 0);
  return rows.filter(([pid]) => mine.has(pid) && pid !== String(process.pid)).reduce((s, [, , t]) => s + seconds(t), 0);
}

const VARIANTS = {
  all: () => undefined,
  convolver: () => { window.ConvolverNode = function (c) { return new GainNode(c); }; },
  hrtf: () => { const P = window.PannerNode; window.PannerNode = function (c, o) { return new P(c, { ...o, panningModel: 'equalpower' }); }; },
  biquad: () => { window.BiquadFilterNode = function (c) { const g = new GainNode(c); return Object.assign(g, { frequency: g.gain.constructor && new ConstantSourceNode(c).offset, Q: new ConstantSourceNode(c).offset }); }; },
  delay: () => { window.DelayNode = function (c) { return Object.assign(new GainNode(c), { delayTime: new ConstantSourceNode(c).offset }); }; },
};

for (const name of args.only ? args.only.split(',') : Object.keys(VARIANTS)) {
  const game = await openGame({ port: args.port && Number(args.port), scene: 'audio', width: 320, height: 180 });
  try {
    await game.page.evaluate(() => window.__flow.advance(0, 1));
    await game.page.evaluate(`(${VARIANTS[name]})()`);
    const t0 = cpu();
    const r = await game.page.evaluate(async (t) => {
      const { seconds, renderMs, log } = await window.__audio.render(t);
      return { seconds, renderMs, update: log.reduce((s, l) => s + l.updateMs, 0) / log.length };
    }, take);
    const used = cpu() - t0;
    console.log(`${name === 'all' ? 'everything' : 'without ' + name}: ${((used / r.seconds) * 100).toFixed(1)}% of one core, main-thread share ${(r.update * 6).toFixed(1)}%`);
  } finally {
    await game.close();
  }
}
