import './style.css';
import { LOAD_STAGES, type LoadStage, type UiEvent } from './contract';
import { h, levelMark } from './dom';
import { text, type Key } from './i18n';
import { languages } from './languages';
import { loadSettings, saveSettings, type Settings } from './settings';

type Reason = Extract<UiEvent, { type: 'failed' }>['reason'];
/** Share of the wait each stage usually takes. */
const WEIGHT: Record<LoadStage, number> = { city: 0.55, light: 0.2, people: 0.15, sound: 0.1 };

/**
 * The loading screen. Its picture is already in index.html, so it is on screen before this module arrives;
 * this only adds words, progress and failures. The city is drawn from west to east as it really loads.
 */
class Boot {
  private readonly el = document.getElementById('boot');
  private readonly words = h('div', { class: 'boot-words', role: 'status' });
  private readonly choices = h('div', { class: 'boot-languages' });
  /** Stands where the drawing has got to. */
  private readonly front = h('div', { class: 'boot-front', 'aria-hidden': 'true' });
  private readonly done: Record<LoadStage, number> = { city: 0, light: 0, people: 0, sound: 0 };
  private owner: { settings: Settings; set(change: Partial<Settings>): void } = {
    settings: loadSettings(),
    // Before the interface exists, the choice only has to be remembered and shown.
    set: (change) => {
      this.owner.settings = { ...this.owner.settings, ...change };
      saveSettings(this.owner.settings);
      this.restyle();
    },
  };
  private failed: Reason | null = null;

  constructor() {
    this.el?.append(this.front, this.words, this.choices);
    this.restyle();
  }

  get visible(): boolean {
    return this.el !== null && !this.el.hidden;
  }

  /** From here on the interface owns the settings. */
  bind(owner: Boot['owner']): void {
    this.owner = owner;
    this.restyle();
  }

  restyle(): void {
    if (!this.visible) return;
    const { lang } = this.owner.settings;
    document.documentElement.lang = lang;
    this.choices.replaceChildren(languages(this.owner));
    const say = (key: Key): string => text(lang, key);
    if (this.failed) {
      this.front.replaceChildren();
      this.words.replaceChildren(h('h1', null, say(`boot.${this.failed}`)), h('p', null, say(`boot.${this.failed}.note`)),
        this.failed === 'webgpu' ? '' : h('button', { type: 'button', onclick: () => location.reload() }, say('boot.reload')));
      return;
    }
    const stage = LOAD_STAGES.find((s) => this.done[s] < 1) ?? 'sound';
    this.words.replaceChildren(h('p', { class: 'lead' }, say('boot.headphones')), h('p', { class: 'sr' }, say(`boot.${stage}`)));
    this.front.replaceChildren(h('span', null, say(`boot.${stage}`)), levelMark());
  }

  progress(stage: LoadStage, done: number): void {
    const before = LOAD_STAGES.find((s) => this.done[s] < 1);
    // Progress never runs backwards, whatever the loader reports.
    this.done[stage] = Math.max(this.done[stage], Math.min(1, done));
    this.el?.style.setProperty('--done', LOAD_STAGES.reduce((sum, s) => sum + this.done[s] * WEIGHT[s], 0).toFixed(4));
    if (LOAD_STAGES.find((s) => this.done[s] < 1) !== before) this.restyle();
  }

  fail(reason: Reason): void {
    this.failed = reason;
    // The page about the game takes the place of a game that will not come.
    document.documentElement.classList.toggle('plain', reason === 'webgpu');
    if (this.el) {
      this.el.hidden = false;
      this.el.dataset.state = 'failed';
    }
    this.restyle();
  }

  async finish(): Promise<void> {
    if (!this.el || this.el.hidden) return;
    this.el.style.setProperty('--done', '1');
    this.el.dataset.state = 'leaving';
    await Promise.allSettled(this.el.getAnimations({ subtree: true }).map((a) => a.finished));
    this.el.hidden = true;
  }
}

export const boot = new Boot();

/** Tells a missing browser feature from a defect, for errors thrown while the page starts. */
export function explain(error: unknown): Reason {
  const words = error instanceof Error ? error.message : String(error);
  if (/webgpu|texture compression|adapter/i.test(words)) return 'webgpu';
  return /fetch|network|load failed|\b(404|5\d\d)\b/i.test(words) ? 'network' : 'unknown';
}
