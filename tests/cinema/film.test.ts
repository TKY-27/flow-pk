/** The sequencer without a picture: what it calls, in which order, and what a skip does. */
import * as THREE from 'three/webgpu';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { type Act, Film } from '../../src/cinema/film';
import { type Set, Stage } from '../../src/game/stage';

vi.mock('../../src/ui/settings', () => ({ loadSettings: () => ({}), prefersReducedMotion: () => false }));

const brief = { rig: 'sticks', place: { x: 0, y: 1, z: 0 }, subject: { x: 0, y: 1, z: -5 }, lens: 35, seed: 1 } as const;

function setUp(): { film: Film; stage: Stage; set: Set; log: string[]; act: Act; eyes: Act } {
  const log: string[] = [];
  const camera = new THREE.PerspectiveCamera(60, 16 / 9);
  const act: Act = { reset: () => log.push('act reset'), update: () => {} };
  const eyes: Act = { reset: () => log.push('eyes reset'), update: (t) => void (t > 0.985 && log.push('drawn at the end')) };
  const set = { camera, playFov: 64, flow: { optics: { shutter: 0.01 }, resetHistory: () => log.push('cut'), dynamic: new THREE.Scene() }, add: () => {}, end: () => stage.stop(false) } as unknown as Set;
  const film = new Film('test', () => Promise.resolve({
    shots: [{ name: 'a', at: 0, take: brief, acts: [act] }, { name: 'b', at: 1, take: brief, acts: [act] }, { name: 'c', at: 2, live: true, acts: [eyes] }],
    moments: [{ at: 0, run: () => log.push('first') }, { at: 1.5, run: () => log.push('middle') }, { at: 2.99, run: () => set.end() }],
    skip: { to: 2, run: () => log.push('landed') },
    finish: (skipped) => log.push(`finish ${skipped}`),
  }));
  const stage = new Stage(() => ({ set, clear: () => log.push('clear') }));
  return { film, stage, set, log, act, eyes };
}

describe('a film', () => {
  beforeEach(() => {
    vi.stubGlobal('requestAnimationFrame', (f: (t: number) => void) => setTimeout(() => f(0), 0));
  });

  const ready = async (film: Film): Promise<void> => {
    while (film.shots.length === 0) await new Promise((r) => setTimeout(r, 1));
    await new Promise((r) => setTimeout(r, 1));
  };

  it('fires a moment at zero, keeps what goes on through a cut, and gives the runner the lens of play', async () => {
    const { film, stage, set, log } = setUp();
    const done = stage.play(film);
    await ready(film);
    stage.frame(1 / 60);
    expect(log).toContain('first');
    for (let i = 0; i < 90; i++) stage.frame(1 / 60);
    expect(film.shot?.name).toBe('b');
    expect(log.filter((l) => l === 'act reset')).toHaveLength(1);
    expect(set.camera.fov).toBeLessThan(40);
    expect(stage.live).toBe(false);
    for (let i = 0; i < 100; i++) stage.frame(1 / 60);
    expect(set.camera.fov).toBe(64);
    expect(log.filter((l) => l === 'first' || l === 'middle')).toEqual(['first', 'middle']);
    expect(await done).toBe(false);
    // The moment that ends the film is the last thing it does, or it would paint over what play has back.
    expect(log).not.toContain('drawn at the end');
    expect(log.slice(-3)).toEqual(['finish false', 'cut', 'clear']);
  });

  it('goes on where a skip lands, without the moments in between, and ends on the second skip', async () => {
    const { film, stage, log } = setUp();
    const done = stage.play(film);
    await ready(film);
    stage.frame(1 / 60);
    stage.skip();
    expect(stage.active).toBe(true);
    expect(stage.live).toBe(true);
    expect(film.shot?.name).toBe('c');
    stage.frame(1 / 60);
    expect(log).toContain('landed');
    expect(log).not.toContain('middle');
    stage.skip();
    expect(await done).toBe(true);
    expect(log).toContain('finish true');
  });

  it('that cannot be loaded ends at once', async () => {
    const { stage } = setUp();
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await stage.play(new Film('broken', () => Promise.reject(new Error('no file'))))).toBe(true);
    expect(quiet).toHaveBeenCalled();
    quiet.mockRestore();
  });
});
