import { boot } from './boot';
import type { Ui, UiCommand, UiEvent, UiFrame, UiHost } from './contract';
import { h } from './dom';
import { readKeyboardLayout, withGlyphs } from './glyphs';
import { Hud } from './hud';
import { clock, text, type Key, type Values } from './i18n';
import { RoofMap } from './map';
import { Nav, type NavKey } from './nav';
import { ROWS } from './rows';
import { addRun, loadRuns, saveRuns } from './runs';
import { deadLine, SCREENS, type Screen, type ScreenName, type Shell } from './screens';
import { loadSettings, other, prefersReducedMotion, saveSettings, type Settings } from './settings';

export type { Ui, UiCommand, UiEvent, UiFrame, UiHost } from './contract';

/** Seconds a control must be held to skip a cinematic or restart a run. */
const HOLD = 0.7;
/** Seconds the wall needs to cover the picture. The world may change behind it after that. */
const COVER = 0.13;

export class FlowUi implements Ui, Shell {
  settings: Settings = loadSettings();
  map: RoofMap | null = null;
  readonly runs = loadRuns();
  readonly memory: Shell['memory'];
  runTime = 0;

  private readonly el: HTMLElement;
  private readonly sheet = h('main', { class: 'sheet' });
  private readonly wall = h('div', { class: 'wall' });
  private readonly hold = h('div', { class: 'hold' });
  private readonly dead = h('div', { class: 'dead', role: 'status' });
  readonly hud: Hud;
  private readonly nav: Nav;
  private readonly off = new AbortController();

  private screen: { name: ScreenName; made: Screen } | null = null;
  private here: HTMLElement | null = null;
  /** Where `back` leads, innermost last. Each entry remembers its focused line. */
  private trail: { name: ScreenName; focus: string }[] = [];
  private phase: 'boot' | 'menu' | 'starting' | 'run' | 'cinematic' | 'ended' = 'boot';
  /** The film of a failed run is on. Nobody has to sit through it to try again. */
  private failing = false;
  private held = { time: 0, keys: new Set<string>(), spent: false };
  private capturing: ((input: string | number | null) => void) | null = null;
  private captureUntil = 0;
  private captureTick: ((left: number) => void) | null = null;

  constructor(readonly host: UiHost, root: HTMLElement) {
    this.memory = { runner: host.runners[0]?.id ?? '', difficulty: 'easy', page: 'picture', result: null, runsOf: 'easy' };
    this.hud = new Hud(host, () => ({ settings: this.settings, lang: this.settings.lang, device: this.nav?.device ?? 'desk', reduced: this.reduced }));
    this.nav = new Nav(() => this.modal && !this.capturing, (k) => this.step(k), () => this.deviceChanged());
    this.el = h('div', { class: 'ui' }, this.hud.el, this.hud.subtitle, this.hold, this.dead, this.sheet, this.wall);
    root.append(this.el);
    const signal = this.off.signal;
    addEventListener('resize', () => { this.hud.restyle(); this.redraw(); }, { signal });
    matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', () => this.apply(), { signal });
    addEventListener('keydown', (e) => this.runKey(e), { signal });
    addEventListener('keyup', (e) => this.held.keys.delete(e.code), { signal });
    addEventListener('blur', () => this.held.keys.clear(), { signal });
    this.sheet.addEventListener('pointerover', (e) => {
      const line = (e.target as Element).closest('.row')?.querySelector<HTMLElement>('[data-nav]');
      if (line && line !== this.here) this.choose(line);
    }, { signal });
    this.sheet.addEventListener('focusin', (e) => this.choose((e.target as Element).closest<HTMLElement>('[data-nav]'), false), { signal });
    this.apply();
    boot.bind(this);
    void readKeyboardLayout().then(() => this.deviceChanged());
    RoofMap.load().then((map) => { this.map = map; this.hud.setMap(map); this.redraw(); }, (error: unknown) => console.warn('The roof map is missing; the game runs without it.', error));
  }

  // ---- Shell

  get lang(): Settings['lang'] {
    return this.settings.lang;
  }
  get device(): Nav['device'] {
    return this.nav.device;
  }
  get u(): number {
    return Math.min(2.2, Math.max(0.8, Math.min(innerWidth / 1920, innerHeight / 1080)));
  }
  get reduced(): boolean {
    return prefersReducedMotion(this.settings);
  }
  get modal(): boolean {
    return this.phase === 'menu' || this.phase === 'boot' || (this.phase === 'ended' && this.screen !== null);
  }

  t(key: Key, values?: Values): string {
    return text(this.settings.lang, key, values);
  }

  send(command: UiCommand): void {
    this.host.send(command);
  }

  set(change: Partial<Settings>): void {
    const lang = this.settings.lang;
    this.settings = { ...this.settings, ...change };
    saveSettings(this.settings);
    this.send({ type: 'settings', settings: this.settings });
    this.send({ type: 'sound', cue: 'change' });
    this.apply();
    if (change.lang && change.lang !== lang) this.redraw();
  }

  open(name: ScreenName): void {
    if (this.screen) {
      this.trail.push({ name: this.screen.name, focus: this.focusId() });
      this.send({ type: 'sound', cue: 'choose' });
    }
    if (name === 'title') this.trail = [];
    this.phase = 'menu';
    this.show(name);
  }

  back(): void {
    const name = this.screen?.name;
    if (name === 'title' || name === 'memory') return;
    this.send({ type: 'sound', cue: 'back' });
    if (name === 'runner') this.send({ type: 'show-runner', runner: null });
    if (name === 'pause') {
      this.close();
      this.phase = 'run';
      this.send({ type: 'resume' });
      return;
    }
    const to = this.trail.pop();
    if (to) this.show(to.name, to.focus);
  }

  redraw(): void {
    if (this.screen) this.show(this.screen.name, this.focusId(), true);
  }

  start(command: Parameters<Shell['start']>[0]): void {
    if (this.phase === 'starting') return;
    this.phase = 'starting';
    this.failing = false;
    this.held.spent = true;
    this.send({ type: 'sound', cue: 'choose' });
    this.wall.dataset.state = 'in';
    // The game may stall the page while it resets, so it only hears of this once the wall is really up.
    setTimeout(() => {
      this.close();
      this.dead.replaceChildren();
      this.hud.reset();
      this.send(command);
    }, this.reduced ? 60 : COVER * 1000);
  }

  capture(device: 'desk' | 'pad', tick: (secondsLeft: number) => void): Promise<string | number | null> {
    return new Promise((resolve) => {
      const off = new AbortController();
      const done = (v: string | number | null): void => {
        off.abort();
        this.capturing = null;
        this.captureTick = null;
        resolve(v);
      };
      this.capturing = done;
      this.captureUntil = performance.now() + 5000;
      this.captureTick = tick;
      if (device === 'pad') return;
      this.captureUntil = Infinity;
      const options = { signal: off.signal, capture: true };
      addEventListener('keydown', (e) => { e.preventDefault(); e.stopImmediatePropagation(); done(e.code === 'Escape' ? null : e.code); }, options);
      addEventListener('mousedown', (e) => { e.preventDefault(); e.stopImmediatePropagation(); done(`Mouse${e.button}`); }, options);
      addEventListener('contextmenu', (e) => e.preventDefault(), { once: true });
    });
  }

  // ---- Screens

  private focusId(): string {
    return this.here?.dataset.id ?? '';
  }

  /**
   * Makes a line the chosen one. The choice is kept here and not read from the browser's focus,
   * which is gone whenever the window is not in front or the player clicks beside the menu.
   */
  private choose(line: HTMLElement | null, focus = true): void {
    if (!line) return;
    const changed = line !== this.here;
    this.here?.closest('.row')?.classList.remove('on');
    this.here = line;
    line.closest('.row')?.classList.add('on');
    if (focus) line.focus({ preventScroll: true });
    if (changed && line.dataset.id) this.screen?.made.focused?.(line.dataset.id);
  }

  private show(name: ScreenName, focus = '', same = false): void {
    const made = SCREENS[name](this);
    this.screen = { name, made };
    this.el.dataset.screen = name;
    this.sheet.style.setProperty('--w', made.width === null ? '100vw' : `min(${made.width} * var(--u), 100vw)`);
    this.sheet.replaceChildren(h('div', { class: `body on-${name}${same ? '' : ' enters'}` }, ...made.body));
    this.sheet.setAttribute('aria-label', made.body.find((n) => n instanceof HTMLHeadingElement)?.textContent ?? 'FlowPK');
    const lines = [...this.sheet.querySelectorAll<HTMLElement>('[data-nav]')];
    this.here = null;
    this.choose(lines.find((l) => l.dataset.id === focus) ?? lines.find((l) => l.dataset.id === made.focus) ?? lines[0] ?? null);
  }

  private close(): void {
    this.screen = null;
    this.here = null;
    this.trail = [];
    delete this.el.dataset.screen;
    this.sheet.replaceChildren();
  }

  private step(key: NavKey): void {
    const screen = this.screen;
    if (!screen) return;
    const el = this.here;
    if (el && document.activeElement !== el) el.focus({ preventScroll: true });
    const row = el ? ROWS.get(el) : undefined;
    if (row?.key?.(key)) return;
    if (key !== 'up' && key !== 'down' && screen.made.key?.(key)) return;
    if (key === 'choose') return el?.click();
    if (key === 'back') return this.back();
    const across = el?.closest('[data-col="across"]');
    if (screen.name === 'credits') return void screen.made.key?.(key);
    const languages = el?.closest('.languages');
    const forward = key === 'down' || key === 'right';
    if (key === 'left' || key === 'right') {
      if (!across && !languages) return;
      this.move((across ?? languages) as Element, forward);
    } else this.move(this.sheet, forward);
  }

  private move(within: Element, forward: boolean): void {
    let lines = [...within.querySelectorAll<HTMLElement>('[data-nav]')];
    // The language line counts as one stop on the way down the title.
    if (within === this.sheet) {
      const at = this.here?.closest('.languages');
      lines = lines.filter((l) => !l.closest('.languages') || l === this.here || (!at && l.getAttribute('aria-pressed') === 'true'));
    }
    const i = lines.indexOf(this.here as HTMLElement);
    const next = lines[(i + (forward ? 1 : -1) + lines.length) % lines.length];
    this.choose(next ?? null);
    next?.scrollIntoView({ block: 'nearest' });
    this.send({ type: 'sound', cue: 'move' });
  }

  private deviceChanged(): void {
    this.hud.restyle();
    this.redraw();
    if (this.phase === 'ended' && !this.screen) this.showDead();
  }

  private apply(): void {
    const { lang } = this.settings;
    document.documentElement.lang = lang;
    this.el.lang = lang;
    this.el.classList.toggle('still', this.reduced);
    this.hud.restyle();
    boot.restyle();
  }

  // ---- The game speaks

  event(e: UiEvent): void {
    switch (e.type) {
      case 'loading':
        return boot.progress(e.stage, e.done);
      case 'failed':
        return boot.fail(e.reason);
      case 'ready':
        return void this.ready();
      case 'run-started':
        this.phase = 'run';
        this.close();
        this.dead.replaceChildren();
        this.lift();
        return;
      case 'run-ended':
        return this.ended(e.result);
      case 'cinematic':
        this.held.time = 0;
        this.failing = e.playing && e.failed === true;
        if (!e.playing) {
          if (this.phase === 'cinematic') this.phase = 'run';
          return;
        }
        this.phase = 'cinematic';
        this.close();
        this.dead.replaceChildren();
        this.lift();
        return;
      case 'paused':
        if (this.phase !== 'run' && this.phase !== 'cinematic') return;
        this.phase = 'menu';
        return this.show('pause');
      case 'subtitle':
        return this.hud.showSubtitle(e.speaker, e.channel, e.text, e.seconds);
      case 'subtitle-stop':
        return this.hud.stopSubtitle();
      case 'prompt':
        return this.hud.showPrompt(e.id);
      case 'prompt-done':
        return this.hud.endPrompt(e.id, e.success);
      case 'setback':
        return void this.wall.animate(this.reduced ? [{ transform: 'none', opacity: 1 }, { transform: 'none', opacity: 0 }] : [{ transform: 'none' }, { transform: 'none', offset: 0.3 }, { transform: 'translateY(-101%)' }], { duration: 420, easing: 'ease-in-out' });
      case 'hurt':
        return this.hud.hurt(e.from);
    }
  }

  private async ready(): Promise<void> {
    await boot.finish();
    const little = ((navigator as { deviceMemory?: number }).deviceMemory ?? 8) < 8 && this.settings.quality !== 'low';
    this.open(little ? 'memory' : 'title');
  }

  private lift(): void {
    if (this.wall.dataset.state === 'in') this.wall.dataset.state = 'out';
  }

  private ended(run: Extract<UiEvent, { type: 'run-ended' }>['result']): void {
    this.phase = 'ended';
    this.hud.reset();
    const won = run.outcome === 'extracted';
    const before = won ? addRun(this.runs, run, Date.now()) : (this.runs[run.difficulty][0] ?? null);
    if (won) saveRuns(this.runs);
    this.memory.result = { run, before };
    this.memory.runsOf = run.difficulty;
    this.trail = [];
    if (won) this.show('score');
    else this.showDead();
  }

  private showDead(): void {
    const run = this.memory.result?.run;
    if (!run) return;
    this.dead.replaceChildren(h('p', { class: 'word' }, this.t(`score.${run.outcome}`)), h('p', { class: 'time' }, clock(run.time)), h('p', { class: 'again' }, ...deadLine(this)));
  }

  /** Keys that belong to the interface while the player has control. */
  private runKey(e: KeyboardEvent): void {
    // A key the menu has used is spent: the Escape that resumes a run must not pause it again.
    if (e.repeat || e.defaultPrevented || this.modal || this.capturing) return;
    this.held.keys.add(e.code);
    const { desk } = this.settings.bindings;
    if (this.phase === 'ended' || (this.failing && e.code !== desk.pause)) {
      if (e.code === desk.restart || e.code === desk.up || e.code === 'Enter') this.start({ type: 'restart' });
      else if (e.code === desk.pause) this.send({ type: 'quit-to-title' }), this.open('title');
    } else if (e.code === desk.pause && (this.phase === 'run' || this.phase === 'cinematic')) this.send({ type: 'pause' });
    else if (e.code === desk.view && this.phase === 'run') this.set({ view: other(this.settings.view) });
  }

  private padKeys(fresh: readonly number[]): void {
    if (!fresh.length) return;
    const { pad } = this.settings.bindings;
    if (this.phase === 'ended' || (this.failing && !fresh.includes(pad.pause ?? -1))) {
      if (fresh.includes(pad.restart ?? -1) || fresh.includes(pad.up ?? -1)) this.start({ type: 'restart' });
      else if (fresh.includes(pad.pause ?? -1)) this.send({ type: 'quit-to-title' }), this.open('title');
    } else if (fresh.includes(pad.pause ?? -1)) this.send({ type: 'pause' });
    else if (fresh.includes(pad.view ?? -1) && this.phase === 'run') this.set({ view: other(this.settings.view) });
  }

  /** Hold to skip a cinematic, or to restart a run that has gone wrong. */
  private holding(dt: number): void {
    const skipping = this.phase === 'cinematic';
    const name = skipping ? 'up' : 'restart';
    const { desk, pad } = this.settings.bindings;
    const pressed = this.held.keys.has(desk[name] ?? '') || this.nav.pressed.includes(pad[name] ?? -1);
    // One press starts one run. It has to be let go before it can count again.
    if (!pressed) this.held.spent = false;
    const down = pressed && !this.held.spent && (skipping || this.phase === 'run');
    this.held.time = down ? this.held.time + dt : 0;
    const visible = down || skipping;
    const shown = `${name}${this.lang}${this.device}${this.failing}`;
    if (visible !== (this.hold.dataset.state === 'on') || (visible && this.hold.dataset.for !== shown)) {
      this.hold.dataset.state = visible ? 'on' : '';
      if (visible) {
        this.hold.dataset.for = shown;
        this.hold.replaceChildren(h('p', null, ...(this.failing ? deadLine(this) : withGlyphs(skipping ? this.t('skip') : `{@restart} ${this.t('pause.restart')}`, this.settings.bindings, this.device, this.lang))), h('i'));
      }
    }
    this.hold.style.setProperty('--at', String(Math.min(1, this.held.time / HOLD)));
    if (this.held.time < HOLD) return;
    this.held.time = 0;
    this.held.spent = true;
    if (skipping) this.send({ type: 'skip' });
    else this.start({ type: 'restart' });
  }

  frame(f: UiFrame): void {
    const now = performance.now();
    const menu = this.modal;
    const fresh = this.nav.poll(now);
    if (this.capturing) {
      const left = (this.captureUntil - now) / 1000;
      if (fresh.length && this.captureUntil !== Infinity) this.capturing(fresh[0] as number);
      else if (left <= 0) this.capturing(null);
      else if (Number.isFinite(left)) this.captureTick?.(Math.ceil(left));
      return;
    }
    if (!menu) this.padKeys(fresh);
    if (f.runTime !== null) this.runTime = f.runTime;
    const live = this.phase === 'run' || this.phase === 'cinematic';
    this.el.classList.toggle('live', this.phase === 'run');
    this.holding(f.dt);
    if (live) this.hud.frame(f);
  }

  dispose(): void {
    this.off.abort();
    this.nav.dispose();
    this.el.remove();
  }
}
