import type { RouteMark, RunResult } from './contract';
import { h, svg } from './dom';
import { INK, MARKER } from './hud';
import type { RoofMap, Section } from './map';

/** What the plan covers: the district and the mole, metres. */
const AREA = { x: -8, z: -704, w: 1012, h: 952 };

/** The roofs of Alvar with one run in ink and, thinner, an older one. */
export function plan(map: RoofMap, run: RunResult, best: RunResult | null, width: number, marker: string): HTMLCanvasElement {
  const dpr = Math.min(devicePixelRatio, 2);
  const canvas = h('canvas', { class: 'run-plan' });
  const k = (width * dpr) / AREA.w;
  canvas.width = Math.round(AREA.w * k);
  canvas.height = Math.round(AREA.h * k);
  canvas.style.width = `${width}px`;
  const c = canvas.getContext('2d') as CanvasRenderingContext2D;
  c.setTransform(k, 0, 0, k, -AREA.x * k, -AREA.z * k);
  for (const r of map.roofs) {
    c.fillStyle = `rgb(18 24 28 / ${(0.07 + Math.min(r.y, 60) / 260).toFixed(3)})`;
    c.fill(r.outline, 'evenodd');
  }
  const trace = (r: RunResult, w: number, style: string): void => {
    c.beginPath();
    for (const { pos } of r.route) c.lineTo(pos.x, pos.z);
    c.lineWidth = (w * dpr) / k;
    c.lineJoin = c.lineCap = 'round';
    c.strokeStyle = style;
    c.stroke();
  };
  if (best) trace(best, 1.5, 'rgb(18 24 28 / .6)');
  trace(run, 7, '#e8eaec');
  trace(run, 3.5, INK);
  const at = (p: { x: number; z: number }, s: number, fill: string): void => {
    const m = (s * dpr) / k;
    c.beginPath();
    c.moveTo(p.x - m, p.z - m * 1.85);
    c.lineTo(p.x + m, p.z - m * 1.85);
    c.lineTo(p.x, p.z - m * 0.15);
    c.closePath();
    c.fillStyle = fill;
    c.fill();
    c.beginPath();
    c.moveTo(p.x - m * 1.35, p.z);
    c.lineTo(p.x + m * 1.35, p.z);
    c.lineWidth = (2.2 * dpr) / k;
    c.strokeStyle = INK;
    c.stroke();
  };
  const first = run.route[0], last = run.route[run.route.length - 1];
  if (first) at(first.pos, 7, INK);
  if (last) at(last.pos, 10, run.outcome === 'extracted' ? marker : INK);
  return canvas;
}

const RANK: Record<RouteMark['kind'], number> = { end: 0, turn: 1, fall: 2, hit: 3, gap: 4, lost: 5, seen: 6 };

/**
 * The long section: the city cut along the run, solid as an architect draws it, with a level mark at every moment worth naming.
 * `words` gives the text of a mark. Marks that would run into a more important one are left out.
 */
export function longSection(cut: Section, run: RunResult, width: number, height: number, u: number, words: (m: RouteMark) => string, figure: (y: number) => string): SVGSVGElement {
  const top = 86 * u, left = 72 * u, right = width - 150 * u;
  const highest = Math.max(30, ...cut.profile);
  const X = (d: number): number => left + (d / Math.max(1, cut.length)) * (right - left);
  const Y = (y: number): number => height - (y / highest) * (height - top);
  let last = cut.profile[0] ?? 0, d = `M0 ${height}V${Y(last).toFixed(1)}`;
  cut.profile.forEach((y, i) => {
    if (Math.abs(y - last) <= 0.25) return;
    d += `H${X(i).toFixed(1)}V${Y(y).toFixed(1)}`;
    last = y;
  });
  const ground = `${d}H${width}V${height}Z`;
  const flight = run.route.map((s, i) => { const p = cut.at(s.t); return `${i ? 'L' : 'M'}${X(p.d).toFixed(1)} ${Y(p.y).toFixed(1)}`; }).join('');

  const taken: [number, number][] = [];
  const labels: string[] = [];
  const pen = document.createElement('canvas').getContext('2d') as CanvasRenderingContext2D;
  pen.font = `500 ${17 * u}px Archivo, sans-serif`;
  for (const m of run.marks.toSorted((a, b) => RANK[a.kind] - RANK[b.kind])) {
    const p = cut.at(m.t), x = X(p.d), y = Y(p.y), name = words(m), end = m.kind === 'end' && run.outcome === 'extracted';
    const span: [number, number] = [x - 12 * u, x + Math.max(pen.measureText(name).width, 60 * u) + 26 * u];
    if (taken.some(([a, b]) => span[0] < b && span[1] > a)) continue;
    taken.push(span);
    const s = end ? 1.4 : 1;
    // Words stand clear of the roofs they pass over; a leader ties them to their level.
    const metres = (v: number): number => Math.round(((v - left) / (right - left)) * cut.length);
    const over = cut.profile.subarray(Math.max(0, metres(span[0])), Math.max(1, metres(span[1])));
    const lift = Math.max(0, y - Y(over.reduce((a, b) => Math.max(a, b), 0))) / u;
    labels.push(`<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${u})"><path d="M${-8 * s} ${-3 - 14 * s}H${8 * s}L0-3Z" class="${end ? 'end' : ''}"/><path d="${lift > 6 ? `M0 ${-16 * s}V${-lift - 6}` : 'M0 0'}M${lift > 6 ? 0 : -12} ${lift > 6 ? -lift - 6 : -1}H${Math.round((span[1] - x) / u - 14)}" class="level"/><text x="${lift > 6 ? 8 : 10 * s + 5}" y="${-lift - 13}" class="figure">${figure(p.y)}</text><text x="${lift > 6 ? 8 : 10 * s + 5}" y="${-lift - 35}">${name.replace(/[<&]/g, '')}</text></g>`);
  }
  return svg(`<svg class="section" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" aria-hidden="true"><path d="${ground}" class="city"/><path d="${flight}" class="flight" stroke-width="${2.4 * u}"/>${labels.join('')}</svg>`);
}

export const markerColour = (name: keyof typeof MARKER): string => (name === 'white' ? INK : MARKER[name]);
