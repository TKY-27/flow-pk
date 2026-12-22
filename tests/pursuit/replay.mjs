#!/usr/bin/env node
// Draws one hunt from above as SVG, and as PNG: who went where, who saw whom, where it went wrong.
//   node tests/pursuit/replay.mjs [--seed 3] [--difficulty normal] [--skill average] [--limit 900] [--t0 0 --t1 900] [--out build/replay]
import { mkdir, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright';
import { flag, place, root, run } from './node.mjs';

const COLOUR = { warden: '#2f6db5', interceptor: '#c8651b', marksman: '#7a3fa0', kestrel: '#1c8f7a' };

await run(async (load) => {
  const { runHunt } = await load('/tests/pursuit/run.ts');
  const here = await place(load);
  const frames = [];
  const marks = [];
  const t0 = flag('t0', 0);
  const t1 = flag('t1', 1e9);
  const report = runHunt(here, flag('seed', 3), flag('difficulty', 'normal'), flag('skill', 'average'), flag('limit', 900), (h, events) => {
    const t = h.seconds;
    if (t < t0 || t > t1) return;
    const p = h.player.position;
    for (const e of events) {
      if (e.type === 'shot') marks.push({ t, kind: e.by === 'runner' ? 'shot-out' : 'shot', a: e.path[0], b: e.path[1] });
      else if (e.type === 'hold' && e.phase !== 'slip') marks.push({ t, kind: `hold-${e.phase}`, at: e.at });
      else if (e.type === 'hurt') marks.push({ t, kind: 'hurt', at: { ...p }, note: `${e.cause} ${e.amount.toFixed(2)}` });
      else if (e.type === 'arrive') marks.push({ t, kind: 'arrive', at: e.at, who: e.kind, note: e.how });
      else if (e.type === 'strike') marks.push({ t, kind: 'strike', at: e.at, note: e.kind });
      else if (e.type === 'reaction' && ['down', 'refuse', 'winded', 'surrender', 'collide'].includes(e.kind)) marks.push({ t, kind: e.kind, at: e.at });
      else if (e.type === 'story' || e.type === 'outcome') marks.push({ t, kind: 'story', at: { ...p }, note: e.beat ?? e.outcome });
      else if (e.type === 'foam' && e.phase === 'swell') marks.push({ t, kind: 'foam', at: e.at });
      else if (e.type === 'speech') marks.push({ t, kind: 'speech', note: `${e.voice}: ${e.pool}${e.lines[0] === 'any' ? '' : ` ${e.lines.join('/')}`}` });
    }
  }, frames);
  const seen = frames.filter((f) => f.t >= t0 && f.t <= t1);
  const { grid } = here.map;
  const all = seen.flatMap((f) => [f.runner, ...f.units.filter((u) => u.intent !== 'inside').map((u) => [u.x, u.y, u.z])]);
  const x0 = Math.min(...all.map((p) => p[0])) - 8;
  const x1 = Math.max(...all.map((p) => p[0])) + 8;
  const z0 = Math.min(...all.map((p) => p[2])) - 8;
  const z1 = Math.max(...all.map((p) => p[2])) + 8;
  const W = 1900;
  const k = Math.min(W / (x1 - x0), 1150 / (z1 - z0));
  const w = (x1 - x0) * k;
  const h = (z1 - z0) * k;
  const X = (x) => ((x - x0) * k).toFixed(1);
  const Z = (z) => ((z - z0) * k).toFixed(1);
  const out = [];
  // Roofs as grey by height, sampled every metre.
  const step = Math.max(2, Math.round(1.6 / k / grid.size) || 2);
  for (let j = 0; j < grid.nz; j += step) {
    let runStart = -1;
    let shade = '';
    const flush = (i) => {
      if (runStart < 0) return;
      const ax = grid.bounds.min.x + runStart * grid.size;
      const bx = grid.bounds.min.x + i * grid.size;
      const az = grid.bounds.min.z + j * grid.size;
      if (bx > x0 && ax < x1 && az > z0 - 1 && az < z1) out.push(`<rect x="${X(ax)}" y="${Z(az)}" width="${((bx - ax) * k + 0.4).toFixed(1)}" height="${(step * grid.size * k + 0.4).toFixed(1)}" fill="${shade}"/>`);
      runStart = -1;
    };
    for (let i = 0; i < grid.nx; i += step) {
      const c = grid.start[j * grid.nx + i];
      const y = c < grid.start[j * grid.nx + i + 1] ? grid.y[c] - grid.bounds.min.y : -1;
      const s = y < 0 ? '#ffffff' : y < 2 ? '#e4e2dc' : `hsl(40 6% ${Math.round(90 - y * 1.25)}%)`;
      if (s !== shade || runStart < 0) {
        flush(i);
        runStart = i;
        shade = s;
      }
    }
    flush(grid.nx);
  }
  const line = (points, colour, width, extra = '') => points.length > 1 && out.push(`<polyline points="${points.map((p) => `${X(p[0])},${Z(p[1])}`).join(' ')}" fill="none" stroke="${colour}" stroke-width="${width}" stroke-linejoin="round" ${extra}/>`);
  const ids = new Map();
  for (const f of seen) for (const u of [...f.units, ...f.kestrels.map((q) => ({ ...q, kind: 'kestrel', state: 'up' }))]) {
    const l = ids.get(u.id) ?? { kind: u.kind, parts: [[]], sees: [] };
    ids.set(u.id, l);
    if (u.intent === 'inside') { if (l.parts.at(-1).length) l.parts.push([]); continue; }
    const last = l.parts.at(-1).at(-1);
    if (last && Math.hypot(last[0] - u.x, last[1] - u.z) > 12) l.parts.push([]);
    l.parts.at(-1).push([u.x, u.z, f.t]);
    if (u.sees && Math.round(f.t * 4) % 12 === 0) out.push(`<line x1="${X(u.x)}" y1="${Z(u.z)}" x2="${X(f.runner[0])}" y2="${Z(f.runner[2])}" stroke="${COLOUR[u.kind]}" stroke-width="0.5" opacity="0.28"/>`);
  }
  for (const [id, l] of ids) {
    for (const part of l.parts) line(part, COLOUR[l.kind], l.kind === 'kestrel' ? 1 : 1.8, `opacity="0.85" ${l.kind === 'kestrel' ? 'stroke-dasharray="3 3"' : ''}`);
    const p = l.parts.find((q) => q.length)?.[0];
    if (p) out.push(`<text x="${X(p[0])}" y="${Z(p[1])}" font-size="10" fill="${COLOUR[l.kind]}">${l.kind[0]}${id}</text>`);
  }
  line(seen.map((f) => [f.runner[0], f.runner[2]]), '#ffffff', 5.5);
  for (let i = 1; i < seen.length; i++) {
    const a = seen[i - 1], b = seen[i];
    out.push(`<line x1="${X(a.runner[0])}" y1="${Z(a.runner[2])}" x2="${X(b.runner[0])}" y2="${Z(b.runner[2])}" stroke="${b.health > 0.7 ? '#111' : b.health > 0.35 ? '#8a1c1c' : '#e4002b'}" stroke-width="2.6"/>`);
    if (Math.floor(b.t / 15) > Math.floor(a.t / 15)) out.push(`<circle cx="${X(b.runner[0])}" cy="${Z(b.runner[2])}" r="2.6" fill="#fff" stroke="#111"/><text x="${(+X(b.runner[0]) + 5).toFixed(1)}" y="${(+Z(b.runner[2]) - 5).toFixed(1)}" font-size="11" font-weight="600">${Math.floor(b.t / 15) * 15}s</text>`);
  }
  for (const m of marks) {
    if (m.kind === 'shot' || m.kind === 'shot-out') out.push(`<line x1="${X(m.a.x)}" y1="${Z(m.a.z)}" x2="${X(m.b.x)}" y2="${Z(m.b.z)}" stroke="${m.kind === 'shot' ? '#e4002b' : '#111'}" stroke-width="0.9"/>`);
    else if (m.at) {
      const [c, g] = { arrive: ['#0a7d32', '▲'], strike: ['#111', '✦'], hurt: ['#e4002b', '●'], 'hold-start': ['#b0007a', '✊'], 'hold-break': ['#b0007a', '○'], 'hold-secured': ['#e4002b', '■'], down: ['#555', '✕'], refuse: ['#946200', '?'], winded: ['#946200', '~'], surrender: ['#555', '⚑'], collide: ['#555', '‖'], story: ['#e4002b', '★'], foam: ['#0091b3', '⬢'] }[m.kind] ?? ['#000', '·'];
      out.push(`<text x="${X(m.at.x)}" y="${Z(m.at.z)}" font-size="${m.kind === 'story' ? 20 : 12}" fill="${c}" text-anchor="middle">${g}</text>`);
      if (m.kind === 'story' || m.kind === 'strike') out.push(`<text x="${(+X(m.at.x) + 8).toFixed(1)}" y="${(+Z(m.at.z) + 12).toFixed(1)}" font-size="10" fill="${c}">${m.note}</text>`);
    }
  }
  for (const s of here.sites) out.push(`<circle cx="${X(s.at.x)}" cy="${Z(s.at.z)}" r="9" fill="none" stroke="#e4002b" stroke-width="2"/>`);
  // Timeline: stress, health, alarm and phase.
  const H = 190;
  const T = (t) => (((t - seen[0].t) / Math.max(1, seen.at(-1).t - seen[0].t)) * (w - 20) + 10).toFixed(1);
  const band = [];
  const ALARM = { quiet: '#dfe9df', contact: '#f3b6b6', pursuit: '#f6d9b4', search: '#e6e2b8', widen: '#e8e8e8' };
  for (let i = 1; i < seen.length; i++) {
    const a = seen[i - 1], b = seen[i];
    band.push(`<rect x="${T(a.t)}" y="0" width="${(T(b.t) - T(a.t) + 0.5).toFixed(2)}" height="18" fill="${ALARM[b.alarm]}"/><rect x="${T(a.t)}" y="20" width="${(T(b.t) - T(a.t) + 0.5).toFixed(2)}" height="8" fill="${{ rest: '#d7e6f5', build: '#f1dfa8', peak: '#df8f7b' }[b.phase]}"/>`);
  }
  const curve = (get, colour) => `<polyline fill="none" stroke="${colour}" stroke-width="1.6" points="${seen.map((f) => `${T(f.t)},${(110 - get(f) * 78).toFixed(1)}`).join(' ')}"/>`;
  band.push(curve((f) => f.stress, '#b04a00'), curve((f) => f.health, '#111'));
  let row = 0;
  for (const m of marks.filter((q) => q.kind === 'speech' && !/doors|chase|regret|last_seen/.test(q.note))) band.push(`<text x="${T(m.t)}" y="${124 + (row++ % 6) * 11}" font-size="9" fill="#333">${m.note}</text>`);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w.toFixed(0)}" height="${(h + H + 26).toFixed(0)}" font-family="Helvetica, Arial, sans-serif"><rect width="100%" height="100%" fill="#fff"/>${out.join('')}<g transform="translate(0 ${(h + 22).toFixed(0)})">${band.join('')}</g><text x="10" y="${(h + 14).toFixed(0)}" font-size="13" font-weight="600">seed ${report.seed}, ${report.difficulty}, ${report.skill} runner: ${report.outcome} after ${report.seconds.toFixed(0)} s. Black: health, orange: stress. Bands: alarm, director phase.</text></svg>`;
  const file = `${root}${flag('out', 'build/replay')}`;
  await mkdir(new URL('.', `file://${file}`), { recursive: true });
  await writeFile(`${file}.svg`, svg);
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ viewport: { width: Math.ceil(w), height: Math.ceil(h + H + 26) } });
    await page.goto(`file://${file}.svg`);
    await page.screenshot({ path: `${file}.png` });
  } finally {
    await browser.close();
  }
  console.log(`${file}.png`, JSON.stringify({ outcome: report.outcome, seconds: Math.round(report.seconds), shots: report.shots, hits: report.hits, grabs: report.grabs, escapes: report.escapes, takedowns: report.takedowns }));
});
