import { describe, expect, it } from 'vitest';
import { wayAhead } from '../../src/game/view/guide';
import { v3 } from '../../src/sim/vec';
import { smallHunt } from '../pursuit/small';

describe('the arrows', () => {
  const h = smallHunt(v3(3, 9, 4));
  const at = (x: number, z: number) => v3(x, 9.98, z);

  it('lead over the lane to the goal and say where to jump', () => {
    const way = wayAhead(h.map, at(4, 9), v3(48, 9, 9), h.streetY);
    const last = way.at(-1)!.at;
    expect(Math.hypot(last.x - 48, last.z - 9)).toBeLessThan(2);
    const leaps = way.filter((w) => w.leap && Math.hypot(w.leap.x - w.at.x, w.leap.z - w.at.z) > 1.5);
    expect(leaps.length).toBeGreaterThan(0);
    expect(way.every((w) => w.at.y > 5)).toBe(true);
  });

  it('are not there when the runner stands at the goal', () => {
    expect(wayAhead(h.map, at(48, 9), v3(48, 9, 9), h.streetY)).toEqual([]);
  });
});
