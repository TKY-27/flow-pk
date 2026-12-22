import type { CollisionWorld } from '../../src/sim/collision';
import { ASSIST, type InputFrame, type PlayerSnapshot, type SimEvent } from '../../src/sim/contract';
import { MAT } from '../../src/sim/gym';
import { run, worldOf } from './envelope';

/** A wall across the way, `deep` metres of drop behind it. The near ground is at 0, the front of the wall 6 m ahead. */
export interface Wall {
  height: number;
  width: number;
  deep: number;
}
export const FRONT = 6;
export const wallWorld = ({ height, width, deep }: Wall): CollisionWorld =>
  worldOf((g) => {
    g.block(-4, 4, -20, 0, 6, -FRONT, MAT.membrane);
    g.block(-4, 4, -20, height, -FRONT, -FRONT - width, MAT.render);
    g.block(-4, 4, -21, height - deep, -FRONT - width, -40, MAT.concrete);
  });

export type Way = 'tap' | 'jog' | 'sprint';
/** Runs at the wall, asks once with a tap or a hold, and never lets go of the stick. */
export const approach = (way: Way, press: number): ((s: PlayerSnapshot, t: number) => Partial<InputFrame>) => {
  let since = -1;
  return (s, t) => {
    if (since < 0 && -s.com.z > FRONT - press) since = t;
    const held = since >= 0 && t - since < (way === 'tap' ? 0.12 : 1.4);
    return { moveY: 1, sprint: way === 'sprint', jump: held };
  };
};

export interface Outcome {
  /** Where the body ended: before the wall, on top, behind it, or in the depth. */
  place: 'before' | 'top' | 'hang' | 'beyond';
  verbs: string[];
  hurt: boolean;
  snapshots: PlayerSnapshot[];
  events: SimEvent[];
}

export function tryWall(wall: Wall, way: Way, press: number, seconds = 5, assist = ASSIST.light): Outcome {
  const { snapshots, events } = run(wallWorld(wall), seconds, approach(way, press), { assist });
  const end = snapshots.at(-1) as PlayerSnapshot;
  const z = -end.com.z;
  const feet = end.com.y - 0.98;
  const place = end.mode === 'hang' ? 'hang' : z < FRONT - 0.05 ? 'before' : Math.abs(feet - wall.height) < 0.35 && z < FRONT + wall.width + 0.3 ? 'top' : 'beyond';
  return {
    place,
    verbs: events.flatMap((e) => (e.type === 'verb' ? [e.verb] : [])),
    hurt: events.some((e) => e.type === 'landing' && (e.result === 'hard' || e.result === 'fatal')),
    snapshots,
    events,
  };
}
