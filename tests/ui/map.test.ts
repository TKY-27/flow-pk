import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { RouteSample } from '../../src/ui/contract';
import { bearing, edge, RoofMap, section, tone } from '../../src/ui/map';

const box = (x0: number, z0: number, x1: number, z1: number): number[] => [x0, z0, x1, z0, x1, z1, x0, z1];
let map: RoofMap;

beforeAll(() => {
  // Node has no canvas, and nothing here looks at the drawn outlines.
  vi.stubGlobal('Path2D', class { moveTo(): void {} lineTo(): void {} closePath(): void {} });
  map = new RoofMap({
    version: 1,
    ground: [[0, 4], [-100, 10]],
    roofs: [
      { p: box(0, -20, 20, 0), y: 20 },
      { p: box(24, -20, 60, 0), y: 24, holes: [box(30, -14, 40, -6)] },
      { p: box(50, -20, 60, 0), y: 40 },
    ],
  });
});

describe('levels', () => {
  it('finds the roof under a point, the street in a lane and in a courtyard', () => {
    expect(map.level(10, -10, 99)).toBe(20);
    expect(map.level(22, -10, 99)).toBeCloseTo(4.6);
    expect(map.level(35, -10, 99)).toBeCloseTo(4.6);
  });

  it('does not put a runner on a roof above them', () => {
    expect(map.level(55, -10, 99)).toBe(40);
    expect(map.level(55, -10, 25)).toBe(24);
  });

  it('is the sea beyond the quay', () => {
    expect(map.level(10, 40, 99)).toBe(0);
  });
});

describe('long section', () => {
  const route: RouteSample[] = [{ pos: { x: 10, y: 20, z: -2 }, t: 0 }, { pos: { x: 19, y: 20, z: -2 }, t: 3 }, { pos: { x: 25, y: 24, z: -2 }, t: 4 }, { pos: { x: 45, y: 24, z: -2 }, t: 9 }];

  it('cuts the lane the runner jumped', () => {
    const cut = section(map, route);
    expect(cut.length).toBe(35);
    expect(cut.profile[5]).toBe(20);
    expect(cut.profile[12]).toBeLessThan(5);
    expect(cut.profile[20]).toBe(24);
  });

  it('places a moment of the run by its time', () => {
    expect(section(map, route).at(6.5)).toEqual({ d: 25, y: 24 });
    expect(section(map, route).at(99)).toEqual({ d: 35, y: 24 });
  });
});

describe('directions, with yaw 0 looking along −Z and turning left', () => {
  const here = { x: 0, y: 0, z: 0 };
  it('is positive to the left', () => {
    expect(bearing(here, 0, { x: 0, y: 0, z: -9 })).toBeCloseTo(0);
    expect(bearing(here, 0, { x: -9, y: 0, z: 0 })).toBeCloseTo(Math.PI / 2);
    expect(bearing(here, Math.PI / 2, { x: 0, y: 0, z: -9 })).toBeCloseTo(-Math.PI / 2);
  });

  it('sends the marker to the nearer side, and lower the further behind the site is', () => {
    expect(edge(1.2, 1).side).toBe(-1);
    expect(edge(-1.2, 1).side).toBe(1);
    expect(edge(2.5, 1).down).toBeGreaterThan(edge(1.2, 1).down);
  });

  it('does not change sides while the site is straight behind', () => {
    expect([3.1, -3.1, 3.0].map((a) => edge(a, 1).side)).toEqual([1, 1, 1]);
  });
});

describe('what a roof is to the runner', () => {
  it.each([[12, 'wall'], [3, 'climb'], [0.6, 'level'], [-1.5, 'level'], [-3.5, 'drop'], [-9, 'deep']] as const)('%f m is a %s', (dy, t) => {
    expect(tone(dy)).toBe(t);
  });
});
