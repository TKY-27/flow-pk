import { describe, expect, it, vi } from 'vitest';
import { ASSIST, type InputFrame, type PlayerSnapshot } from '../../src/sim/contract';
import * as env from './envelope';
import { FRONT, tryWall, wallWorld, type Wall, type Way } from './tops';

vi.setConfig({ testTimeout: 60000 });

const WAYS: Way[] = ['tap', 'jog', 'sprint'];

describe('a wall with a street behind it (MV-1)', () => {
  it.each([0.5, 0.8, 1, 1.2, 1.6, 2.2, 3])('%f m high: one press never ends in the street, however thick the wall, with the stick held forward', (height) => {
    const fell: string[] = [];
    let onTop = 0;
    let tries = 0;
    for (const width of [0.05, 0.2, 0.3, 0.45, 0.6, 1]) {
      for (const way of WAYS) {
        for (const press of [1.1, 1.6, 2.4]) {
          const o = tryWall({ height, width, deep: 14 }, way, press, 4.5);
          tries++;
          if (o.place === 'beyond') fell.push(`${width} m thick, ${way}, pressed ${press} m before`);
          if (o.place === 'top') onTop++;
        }
      }
    }
    expect(fell).toEqual([]);
    // Most presses are answered with a place on top, not with a refusal.
    expect(onTop / tries).toBeGreaterThan(0.75);
  });

  it('passes over when the far side is a drop the legs can take and the player keeps pushing', () => {
    for (const [height, press] of [[1, 1.6], [1.6, 1.3], [2.2, 1.3]] as const) {
      const o = tryWall({ height, width: 0.25, deep: Math.min(2, height + 0.4) }, 'sprint', press);
      expect([height, o.place, o.hurt]).toEqual([height, 'beyond', false]);
    }
  });

  /** Gets the runner onto a parapet 1 m high and 0.3 m thick, then lets go of everything for a moment. */
  const perched = (after: (s: PlayerSnapshot, t: number) => Partial<InputFrame>, wall: Wall = { height: 1, width: 0.3, deep: 14 }, assist = ASSIST.light): PlayerSnapshot[] =>
    env.run(wallWorld(wall), 7, (s, t) => (t < 3 ? { moveY: 1, jump: -s.com.z > FRONT - 1.4 && t < 2.2 } : t < 3.4 ? {} : after(s, t - 3.4)), { assist }).snapshots;
  const end = (s: PlayerSnapshot[]): PlayerSnapshot => s[s.length - 1] as PlayerSnapshot;

  it('stands still on top until told otherwise', () => {
    const s = perched(() => ({}));
    expect(end(s).mode).toBe('ground');
    expect(end(s).com.y).toBeGreaterThan(1.8);
    const rest = s.slice(-240);
    expect(Math.max(...rest.map((q) => Math.hypot(q.velocity.x, q.velocity.z)))).toBeLessThan(0.1);
    expect(end(s).contacts.leftFoot.active && end(s).contacts.rightFoot.active).toBe(true);
  });

  it('from there a player can walk along it, step back down, or choose the street', () => {
    const along = perched((_, t) => ({ yaw: -Math.PI / 2, moveY: t > 0.5 ? 0.6 : 0 }));
    expect(end(along).com.x).toBeGreaterThan(1.5);
    expect(end(along).com.y).toBeGreaterThan(1.7);
    const back = perched(() => ({ moveY: -1 }));
    expect(end(back).com.z).toBeGreaterThan(-FRONT);
    expect(end(back).com.y).toBeLessThan(1.1);
    expect(end(back).com.y).toBeGreaterThan(0.7);
    const over = perched(() => ({ moveY: 1, sprint: true }));
    expect(Math.min(...over.map((q) => q.com.y))).toBeLessThan(-5);
  });
});

describe('the moment of the jump (M1)', () => {
  it.each([400, 300, 200, 100, 30])('a tap %i ms before the edge at a sprint leaves from the last 0.3 m', (ms) => {
    const t = env.takeOffs(ms / 1000);
    expect(t.missed).toBe(0);
    expect(t.close).toBeGreaterThanOrEqual(0.85);
    expect(t.worst).toBeLessThan(0.5);
    // Nobody watching may see the runner surge or brake for it.
    expect(t.surge).toBeLessThan(0.45);
  });

  it('a jogger who presses late still jumps', () => {
    for (const ms of [300, 200, 100]) expect(env.takeOffs(ms / 1000, { moveY: 1 }).missed).toBe(0);
  });
});
