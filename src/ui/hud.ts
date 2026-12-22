import type { V3 } from '../sim/vec';
import type { Channel, Lang, Projected, PromptId, PursuerView, Speaker, UiFrame, UiHost } from './contract';
import { h, levelMark, svg } from './dom';
import { withGlyphs, type Device } from './glyphs';
import { number, text, type Key } from './i18n';
import type { Roof, RoofMap } from './map';
import type { Settings } from './settings';

export const INK = '#12181c';
export const ENAMEL = '#e8eaec';
export const MARKER = { red: '#e4002b', blue: '#0068e0', yellow: '#ffc21a', white: '#ffffff' } as const;

/** Full-width characters per second a player can read while running; Latin counts letters. Matches docs/story/localisation.md. */
const READING: Record<Lang, number> = { en: 20, ja: 7, 'zh-Hans': 9, 'zh-Hant': 9 };

/** Metres from the runner to the edge of the map, straight ahead and to the side. */
const REACH = { ahead: 78, side: 62 };
/** The levels a roof can lie on, relative to the soles, metres. The upper bound is what a wall climb reaches. */
export type Tone = 'wall' | 'climb' | 'level' | 'drop' | 'deep';
export const tone = (dy: number): Tone => (dy > 3.4 ? 'wall' : dy > 1.2 ? 'climb' : dy > -1.6 ? 'level' : dy > -5.5 ? 'drop' : 'deep');
const FILL: Record<Exclude<Tone, 'wall'>, string> = { climb: '#93a0a6', level: '#ffffff', drop: 'rgb(255 255 255 / .5)', deep: 'rgb(255 255 255 / .2)' };

const wrap = (a: number): number => Math.atan2(Math.sin(a), Math.cos(a));
/** Angle from the view to a point, radians, positive to the left as `yaw` is. */
export const bearing = (from: V3, yaw: number, to: V3): number => wrap(Math.atan2(from.x - to.x, from.z - to.z) - yaw);

/** Where the marker goes when its site is out of view: a side, and how far down the side. */
export function edge(rel: number, last: -1 | 1): { side: -1 | 1; down: number } {
  // Straight behind, the side it came from wins, so the marker does not flicker across the screen.
  const side = Math.abs(rel) > 2.9 ? last : rel > 0 ? -1 : 1;
  return { side, down: Math.min(1, Math.max(0, (Math.abs(rel) - 0.7) / (Math.PI - 0.7))) };
}

interface Settled {
  settings: Settings;
  lang: Lang;
  device: Device;
  reduced: boolean;
}

export class Hud {
  readonly el: HTMLElement;
  private readonly marker: HTMLElement;
  private readonly distance = h('span', { class: 'distance' });
  private readonly canvas = h('canvas', { class: 'map' });
  private readonly ctx = this.canvas.getContext('2d') as CanvasRenderingContext2D;
  private readonly condition = h('i');
  private readonly rounds = h('div', { class: 'rounds' });
  private readonly prompt = h('div', { class: 'prompt' });
  private readonly hurts = h('div', { class: 'hurts' });
  readonly subtitle = h('div', { class: 'subtitle', role: 'log', 'aria-live': 'off' });

  private map: RoofMap | null = null;
  private hatch: CanvasPattern | null = null;
  private readonly screen: Projected = { x: 0, y: 0, behind: false };
  private size = { w: 1, h: 1, u: 1, dpr: 1, inset: 0 };
  private side: -1 | 1 = 1;
  private shown = { distance: -1, rounds: -1, condition: -1, sideways: 0 };
  private line: { text: Record<Lang, string>; speaker: Speaker; channel: Channel; left: number } | null = null;
  private current: PromptId | null = null;
  private last: { yaw: number; pos: V3 } = { yaw: 0, pos: { x: 0, y: 0, z: 0 } };

  constructor(private readonly host: UiHost, private readonly get: () => Settled) {
    // The line under the triangle is the level of the roof it stands on.
    this.marker = h('div', { class: 'marker' }, this.distance, svg('<svg viewBox="-60 -34 120 44"><path class="line" d="M-30 0H30"/><path class="tri" d="M-15-25H15L0-3Z"/></svg>'));
    this.el = h('div', { class: 'hud', 'aria-hidden': 'true' },
      this.marker, this.hurts,
      h('div', { class: 'plan' }, this.canvas, h('div', { class: 'condition' }, this.condition)),
      this.rounds, this.prompt);
    this.restyle();
  }

  setMap(map: RoofMap): void {
    this.map = map;
  }

  /** After a change of size, language, device or settings. */
  restyle(): void {
    const { settings, lang } = this.get();
    const w = innerWidth, hgt = innerHeight, dpr = Math.min(devicePixelRatio, 2);
    const u = parseFloat(getComputedStyle(this.el).getPropertyValue('--px')) || Math.min(2.2, Math.max(0.8, Math.min(w / 1920, hgt / 1080)));
    this.size = { w, h: hgt, u, dpr, inset: Math.max(56 * u, (w - hgt * 2) / 2) };
    const css = Math.round(248 * u);
    this.canvas.width = this.canvas.height = Math.round(css * dpr);
    this.canvas.style.width = this.canvas.style.height = `${css}px`;
    this.hatch = this.makeHatch();
    this.el.style.setProperty('--marker', MARKER[settings.marker]);
    this.shown = { distance: -1, rounds: -1, condition: -1, sideways: 0 };
    this.drawSubtitle();
    if (this.current) this.showPrompt(this.current);
    this.prompt.lang = this.subtitle.lang = lang;
  }

  /** Walls are hatched as on any plan: a tone could be taken for a street. */
  private makeHatch(): CanvasPattern | null {
    const n = Math.max(4, Math.round(5 * this.size.u * this.size.dpr));
    const tile = new OffscreenCanvas(n, n);
    const c = tile.getContext('2d') as OffscreenCanvasRenderingContext2D;
    c.fillStyle = INK;
    c.fillRect(0, 0, n, n);
    c.strokeStyle = 'rgb(232 234 236 / .62)';
    c.lineWidth = n / 5;
    c.beginPath();
    for (const o of [-n, 0, n]) {
      c.moveTo(o - 1, n + 1);
      c.lineTo(o + n + 1, -1);
    }
    c.stroke();
    return this.ctx.createPattern(tile, 'repeat');
  }

  frame(f: UiFrame): void {
    this.last = { yaw: f.player.yaw, pos: f.player.pos };
    this.placeMarker(f);
    this.drawMap(f);
    const condition = Math.round(f.player.condition * 50) / 50;
    if (condition !== this.shown.condition) {
      this.shown.condition = condition;
      this.condition.style.transform = `scaleX(${condition})`;
      this.el.dataset.condition = condition < 0.35 ? 'low' : condition < 1 ? 'hurt' : 'full';
    }
    const rounds = f.rounds ?? -1;
    if (rounds !== this.shown.rounds) {
      this.shown.rounds = rounds;
      this.rounds.replaceChildren(...Array.from({ length: Math.max(0, rounds) }, () => h('i')));
      this.rounds.classList.toggle('empty', rounds === 0);
    }
    if (this.line && (this.line.left -= f.dt) <= 0) this.stopSubtitle();
  }

  private placeMarker(f: UiFrame): void {
    const o = f.objective;
    this.marker.hidden = !o;
    if (!o) return;
    const { w, h: height, u, inset } = this.size;
    this.host.project(o.pos, this.screen);
    const { x, y, behind } = this.screen;
    const out = behind || x < inset || x > w - inset || y < 90 * u || y > height - 150 * u;
    let sideways = 0, px = x, py = y;
    if (out) {
      const rel = bearing(f.player.pos, f.player.yaw, o.pos);
      if (!behind && x >= inset && x <= w - inset) py = Math.min(height - 150 * u, Math.max(90 * u, y));
      else {
        const e = edge(rel, this.side);
        this.side = sideways = e.side;
        px = sideways < 0 ? inset + 24 * u : w - inset - 24 * u;
        py = height * (0.4 + 0.24 * e.down);
      }
    }
    this.marker.style.transform = `translate3d(${px.toFixed(1)}px,${py.toFixed(1)}px,0)`;
    if (sideways !== this.shown.sideways) {
      this.shown.sideways = sideways;
      this.marker.dataset.side = sideways < 0 ? 'left' : sideways > 0 ? 'right' : '';
    }
    const p = f.player.pos;
    const metres = Math.round(Math.hypot(o.pos.x - p.x, o.pos.y - p.y, o.pos.z - p.z));
    if (metres !== this.shown.distance) {
      this.shown.distance = metres;
      const { lang } = this.get();
      this.distance.textContent = text(lang, 'common.metres', { n: number(lang, metres) });
    }
  }

  private drawMap(f: UiFrame): void {
    const c = this.ctx, n = this.canvas.width, { u, dpr } = this.size;
    const k = n / (2 * REACH.side), cx = n / 2, cy = k * REACH.ahead;
    const { pos, yaw } = f.player;
    const cos = Math.cos(yaw), sin = Math.sin(yaw);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, n, n);
    c.fillStyle = 'rgb(18 24 28 / .66)';
    c.fillRect(0, 0, n, n);
    // Heading up: what is ahead of the runner is at the top.
    c.setTransform(k * cos, k * sin, -k * sin, k * cos, cx - k * (pos.x * cos - pos.z * sin), cy - k * (pos.x * sin + pos.z * cos));
    const far = REACH.ahead * 1.3;
    this.hatch?.setTransform(new DOMMatrix().scale(1 / k));
    const near = (r: Roof): boolean => r.x1 > pos.x - far && r.x0 < pos.x + far && r.z1 > pos.z - far && r.z0 < pos.z + far;
    c.lineWidth = (1.4 * dpr * u) / k;
    // Roofs come sorted from low to high, so whatever is on top is drawn last.
    for (const r of this.map?.roofs ?? []) {
      if (!near(r)) continue;
      const t = tone(r.y - pos.y);
      c.globalCompositeOperation = 'destination-out';
      c.fillStyle = INK;
      c.fill(r.outline, 'evenodd');
      c.globalCompositeOperation = 'source-over';
      if (t !== 'wall' && t !== 'level') {
        c.fillStyle = 'rgb(18 24 28 / .66)';
        c.fill(r.outline, 'evenodd');
      }
      c.fillStyle = t === 'wall' ? (this.hatch ?? INK) : FILL[t];
      c.fill(r.outline, 'evenodd');
      c.strokeStyle = INK;
      c.stroke(r.outline);
    }
    const place = (p: V3): [number, number] => {
      const dx = p.x - pos.x, dz = p.z - pos.z;
      return [cx + k * (dx * cos - dz * sin), cy + k * (dx * sin + dz * cos)];
    };
    c.setTransform(1, 0, 0, 1, 0, 0);
    const s = u * dpr;
    for (const p of f.pursuers) this.drawPursuer(p, place(p.pos), p.pos.y - pos.y, s, n);
    if (f.objective) this.drawSite(place(f.objective.pos), s, n);
    c.fillStyle = INK;
    c.strokeStyle = '#fff';
    c.lineWidth = 2.5 * s;
    c.lineJoin = 'round';
    c.beginPath();
    c.moveTo(cx, cy - 13 * s);
    c.lineTo(cx + 9 * s, cy + 10 * s);
    c.lineTo(cx, cy + 5 * s);
    c.lineTo(cx - 9 * s, cy + 10 * s);
    c.closePath();
    c.stroke();
    c.fill();
  }

  /** Points up when they are above, down when below, round at the same level. Solid while they see the runner. */
  private drawPursuer(p: PursuerView, [x, y]: [number, number], dy: number, s: number, n: number): void {
    const c = this.ctx, m = 11 * s, r = 8 * s;
    const out = x < m || y < m || x > n - m || y > n - m;
    if (out && !p.sees) return;
    x = Math.min(n - m, Math.max(m, x));
    y = Math.min(n - m, Math.max(m, y));
    c.beginPath();
    if (dy > 1.6) c.moveTo(x, y - r * 1.15), c.lineTo(x + r, y + r * 0.8), c.lineTo(x - r, y + r * 0.8);
    else if (dy < -1.6) c.moveTo(x, y + r * 1.15), c.lineTo(x + r, y - r * 0.8), c.lineTo(x - r, y - r * 0.8);
    else c.arc(x, y, r * 0.86, 0, 7);
    c.closePath();
    c.lineJoin = 'miter';
    c.lineWidth = 6 * s;
    c.strokeStyle = p.sees ? '#fff' : INK;
    c.stroke();
    c.fillStyle = p.sees ? INK : '#fff';
    c.fill();
  }

  private drawSite([x, y]: [number, number], s: number, n: number): void {
    const c = this.ctx, m = 17 * s;
    x = Math.min(n - m, Math.max(m, x));
    y = Math.min(n - m * 0.7, Math.max(m * 1.35, y));
    const tri = (): void => {
      c.beginPath();
      c.moveTo(x - 10 * s, y - 17 * s);
      c.lineTo(x + 10 * s, y - 17 * s);
      c.lineTo(x, y - 2 * s);
      c.closePath();
    };
    for (const [w, style] of [[7, INK], [3.4, '#fff']] as const) {
      c.lineWidth = w * s;
      c.strokeStyle = style;
      tri();
      c.stroke();
      c.beginPath();
      c.moveTo(x - 13 * s, y);
      c.lineTo(x + 13 * s, y);
      c.stroke();
    }
    tri();
    c.fillStyle = MARKER[this.get().settings.marker];
    c.fill();
  }

  showSubtitle(speaker: Speaker, channel: Channel, words: Record<Lang, string>, seconds: number): void {
    const { lang } = this.get();
    const spoken = words[lang].replace(/\s/g, '').length;
    this.line = { text: words, speaker, channel, left: Math.max(seconds, spoken / READING[lang], 0.9) };
    this.drawSubtitle();
  }

  stopSubtitle(): void {
    this.line = null;
    this.drawSubtitle();
  }

  private drawSubtitle(): void {
    const { settings, lang } = this.get();
    const l = this.line;
    if (!l || !settings.subtitles) {
      this.subtitle.replaceChildren();
      return;
    }
    this.subtitle.replaceChildren(subtitle(settings, lang, l.speaker, l.channel, l.text[lang]));
  }

  showPrompt(id: PromptId): void {
    const { settings, lang, device } = this.get();
    if (!settings.prompts) return;
    this.current = id;
    this.prompt.replaceChildren(h('p', null, ...withGlyphs(text(lang, `prompt.${id}`), settings.bindings, device, lang)));
    this.prompt.dataset.state = 'on';
  }

  endPrompt(id: PromptId, success: boolean): void {
    if (this.current !== id) return;
    this.current = null;
    this.prompt.dataset.state = success ? 'done' : '';
  }

  hurt(from: V3 | null): void {
    if (!from) return;
    const angle = -bearing(this.last.pos, this.last.yaw, from);
    const mark = h('i', { style: `--a:${angle.toFixed(3)}rad` });
    mark.addEventListener('animationend', () => mark.remove());
    this.hurts.append(mark);
  }

  reset(): void {
    this.stopSubtitle();
    this.current = null;
    this.prompt.dataset.state = '';
    this.hurts.replaceChildren();
  }
}

/** One subtitle as the player will see it. The settings page shows the same thing as its sample. */
export function subtitle(settings: Settings, lang: Lang, speaker: Speaker, channel: Channel, words: string): HTMLElement {
  const name = settings.speakerNames && h('span', { class: 'speaker' }, channel === 'radio' && h('i', { class: 'clicks' }), text(lang, `speaker.${speaker}` as Key));
  return h('p', { lang, 'data-size': settings.subtitleSize, 'data-background': settings.subtitleBackground }, name, h('span', { class: 'words' }, words));
}

export const siteMark = (): SVGSVGElement => levelMark('mark site');
