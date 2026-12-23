import { describe, expect, it, vi } from 'vitest';
import { ControlState } from '../../src/core/input';
import { NO_INPUT, type PlayerSnapshot } from '../../src/sim/contract';
import type { Body } from '../../src/sim/body';
import { CollisionWorld } from '../../src/sim/collision';
import { buildGym, type GymBuilder, MAT } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { CuePlayer } from '../../src/sim/replay';
import { WallRun } from '../../src/sim/wall';
import { v3 } from '../../src/sim/vec';
import * as env from './envelope';

vi.setConfig({ testTimeout: 60000 });
const pace = (s: PlayerSnapshot): number => Math.hypot(s.velocity.x, s.velocity.z);

describe('details a viewer would miss', () => {
  it('a wall run that finds no wall leaves the view and the ears intact', () => {
    const player = new Player(env.worldOf((g) => g.block(-9, 9, -1, 0, 9, -30, MAT.asphalt)), { at: { x: 0, y: 6, z: 0 }, yaw: 0 });
    const inside = player as unknown as { b: Body; run: unknown };
    inside.b.v = { x: 0, y: 1, z: -5 };
    inside.run = new WallRun(inside.b, { x: 1, y: 0, z: 0 }, 0, 0.5);
    for (let i = 0; i < 240; i++) {
      player.step({ ...NO_INPUT, moveY: 1 });
      const { yaw, pitch, roll } = player.snapshot().head;
      expect([yaw, pitch, roll].every(Number.isFinite), `tick ${i}`).toBe(true);
    }
  });

  it('a hand or foot is announced for the hold it takes next, not for a later one', () => {
    const gym = buildGym();
    const w = new CollisionWorld();
    w.addChunk('gym', gym.mesh, gym.rods);
    for (const lane of ['mantle', 'wall-climb', 'cat-leap', 'ladder', 'pipe']) {
      const s = gym.situations.find((x) => x.name === lane)!;
      const player = new Player(w, { at: s.spawn, yaw: s.yaw ?? 0 });
      const cues = new CuePlayer(s);
      const frames = Array.from({ length: s.seconds * 120 }, () => {
        player.step(cues.frame(player.position));
        return structuredClone(player.snapshot());
      });
      for (const limb of ['leftHand', 'rightHand', 'leftFoot', 'rightFoot'] as const) {
        let checked = 0;
        const wrong = frames.filter((f, i) => {
          const plan = f.contacts[limb];
          const next = frames.slice(i + 1, i + 100).find((n) => n.contacts[limb].active || n.mode !== 'path')?.contacts[limb];
          if (f.mode !== 'path' || plan.active || plan.eta <= 0 || !next?.active) return false;
          checked++;
          return Math.hypot(next.point.x - plan.point.x, next.point.y - plan.point.y, next.point.z - plan.point.z) > 0.05;
        });
        if (lane === 'mantle') expect(checked, `${limb} announced in the mantle`).toBeGreaterThan(10);
        expect(wrong.length, `${lane}, ${limb}: ticks pointing at the wrong hold, of ${checked}`).toBe(0);
      }
    }
  });

  it('a palm stays on the wall for about 1.2 m of a speed vault', () => {
    for (let k = 0; k < 6; k++) {
      const at = 6 + k * 0.3;
      const w = env.worldOf((g) => {
        g.block(-6, 6, -1, 0, 6, -60, MAT.asphalt);
        g.block(-3, 3, 0, 0.95, -at, -at - 0.25, MAT.brick);
      });
      const { snapshots } = env.run(w, 3.6, (s) => ({ ...env.GO, jump: -s.com.z > at - 2.4 && -s.com.z < at }));
      const down = snapshots.filter((s) => s.verb === 'speed-vault' && (s.contacts.leftHand.active || s.contacts.rightHand.active));
      expect(down.length, `wall at ${at}`).toBeGreaterThan(0);
      const metres = (down[0] as PlayerSnapshot).com.z - (down.at(-1) as PlayerSnapshot).com.z;
      expect(metres).toBeGreaterThan(1.05);
      expect(metres).toBeLessThan(1.35);
    }
  });

  it('after a drop of two metres both palms are down 150 to 215 ms after the feet, and the runner goes on', () => {
    const w = env.worldOf((g) => {
      g.block(-3, 3, 0, 2.1, 4, -4, MAT.concrete);
      g.block(-6, 6, -1, 0, 4, -60, MAT.asphalt);
    });
    const { snapshots, events } = env.run(w, 5, () => env.GO, { at: { x: 0, y: 2.1, z: 0 } });
    const land = events.find((e) => e.type === 'landing' && e.point.y < 0.1);
    const slaps = events.filter((e) => e.type === 'hand' && e.kind === 'slap').map((e) => ((e.tick - (land?.tick ?? 0)) / 120) * 1000);
    expect(slaps).toHaveLength(2);
    for (const ms of slaps) expect(ms).toSatisfy((x: number) => x >= 150 && x <= 215);
    expect(pace(snapshots.at(-1) as PlayerSnapshot)).toBeGreaterThan(6);
  });

  it('ducks under a scaffold deck at a run without a press, and climbs stairs at a sprint without a trip', () => {
    const deck = env.worldOf((g) => {
      g.block(-6, 6, -1, 0, 6, -60, MAT.asphalt);
      g.block(-3, 3, 1.32, 1.4, -10, -14, MAT.wood);
    });
    const under = env.run(deck, 6, () => env.GO);
    expect(under.events.filter((e) => e.type === 'bump')).toEqual([]);
    expect(Math.min(...under.snapshots.filter((s) => -s.com.z > 10 && -s.com.z < 14).map(pace))).toBeGreaterThan(3);
    const flight = env.worldOf((g) => {
      g.block(-6, 6, -1, 0, 6, -9, MAT.asphalt);
      g.stairs(-2, 2, -9, 0, 16, 0.175, 0.29);
      g.block(-2, 2, 0, 2.8, -9 - 16 * 0.29, -30, MAT.concrete);
    });
    const up = env.run(flight, 6, () => env.GO);
    expect(up.events.filter((e) => e.type === 'stumble')).toEqual([]);
    expect((up.snapshots.at(-1) as PlayerSnapshot).com.y).toBeGreaterThan(3.5);
  });

  it('a jump pressed in the dip of a landing is kept, not lost', () => {
    for (const after of [0, 0.04, 0.08, 0.14]) {
      let landed = -1;
      const { events } = env.run(env.flat, 6, (s, t) => {
        if (landed < 0 && t > 2.6 && s.mode === 'ground' && s.verb === 'land') landed = t;
        return { ...env.GO, jump: (t > 2 && t < 2.1) || (landed > 0 && t > landed + after && t < landed + after + 0.1) };
      });
      expect(events.filter((e) => e.type === 'takeoff').length, `${after} s after touchdown`).toBe(2);
    }
  });

  it('looking over the shoulder turns the view by more than 120 degrees and the way not at all', () => {
    const { snapshots } = env.run(env.flat, 5, (_, t) => ({ ...env.GO, glance: t > 3 && t < 4 ? 2.45 : 0 }));
    const back = snapshots.slice(3.6 * 120, 4 * 120);
    expect(Math.min(...back.map((s) => s.viewYaw))).toBeGreaterThan(2.1);
    expect(Math.max(...snapshots.map((s) => Math.abs(s.com.x)))).toBeLessThan(0.1);
    expect(Math.min(...back.map(pace))).toBeGreaterThan(6);
    expect(Math.abs((snapshots.at(-1) as PlayerSnapshot).viewYaw)).toBeLessThan(0.05);
  });

  it('the look back is a held button: the mouse then moves the glance, and letting go returns to the way', () => {
    const c = new ControlState();
    c.mouse(-50, 0);
    const before = c.frame(1 / 120);
    c.press('KeyV');
    c.mouse(-40, 0);
    const held = c.frame(1 / 120);
    expect(held.yaw).toBe(before.yaw);
    expect(Math.abs(held.glance)).toBeGreaterThan(2);
    c.release('KeyV');
    expect(c.frame(1 / 120)).toMatchObject({ yaw: before.yaw, glance: 0 });
  });

  it('knocked over without way on, the runner sits down and gets up sideways; at a run they go down forwards', () => {
    const drop = (speed: number): string[] => {
      const w = env.worldOf((g) => {
        g.block(-3, 3, 0, 5.2, 3, -1, MAT.concrete);
        g.block(-6, 6, -1, 0, 4, -60, MAT.asphalt);
      });
      const { events } = env.run(w, 6, (s) => (s.com.y > 6 ? { moveY: speed, sprint: true } : {}), { at: { x: 0, y: 5.2, z: 2 } });
      return events.flatMap((e) => (e.type === 'verb' ? [e.verb] : []));
    };
    expect(drop(0.42)).toContain('back-fall');
    expect(drop(1)).toContain('hard-landing');
  });
});

describe('the runner has eyes', () => {
  it('a pole on the line costs neither the speed nor the line; a wall as wide as a door does stop the way', () => {
    const past = (half: number): { slowest: number; aside: number; z: number } => {
      const w = env.worldOf((g) => {
        g.block(-6, 6, -1, 0, 6, -60, MAT.asphalt);
        g.block(-half, half, 0, 3, -14, -14.1, MAT.galvanised);
      });
      const { snapshots } = env.run(w, 4, () => env.GO);
      const near = snapshots.filter((s) => -s.com.z > 11 && -s.com.z < 15);
      return { slowest: Math.min(...near.map(pace)), aside: Math.max(...snapshots.map((s) => Math.abs(s.com.x))), z: -(snapshots.at(-1) as PlayerSnapshot).com.z };
    };
    const pole = past(0.03);
    expect(pole.slowest).toBeGreaterThan(6.3);
    expect(pole.aside).toBeLessThan(0.7);
    expect(pole.z).toBeGreaterThan(20);
    expect(past(0.8).z).toBeLessThan(14);
  });
});

describe('never stuck, never left lying', () => {
  it('walks away from a post that has got inside the body, whatever the side (MV-2)', () => {
    for (const off of [0.01, 0.06, 0.15]) {
      for (const yaw of [0, 1.6, 3.1]) {
        const w = env.worldOf((g) => {
          g.block(-6, 6, -1, 0, 6, -20, MAT.asphalt);
          g.pipe({ x: off, y: 0, z: -0.02 }, { x: off, y: 2.2, z: -0.02 }, 0.03);
        });
        const { snapshots } = env.run(w, 1.5, () => ({ moveY: 1, yaw }), { yaw });
        const { com } = snapshots.at(-1) as PlayerSnapshot;
        expect(Math.hypot(com.x, com.z), `${off} m off, yaw ${yaw}`).toBeGreaterThan(2.5);
      }
    }
  });

  it('gets up again when a roll meets a low wall, and rolls short when the wall is close (MV-3)', () => {
    for (let at = 9; at < 15; at += 0.4) {
      const w = env.worldOf((g) => {
        g.block(-3, 3, 0, 3, 4, -4, MAT.concrete);
        g.block(-6, 6, -1, 0, 4, -60, MAT.asphalt);
        g.block(-3, 3, 0, 0.6, -at, -at - 0.3, MAT.brick);
      });
      const { snapshots } = env.run(w, 6, (s, t) => (t > 5 ? {} : { ...env.GO, crouch: s.mode === 'air' && s.altitude < 1.6 }), { at: { x: 0, y: 3, z: 0 } });
      const end = snapshots.at(-1) as PlayerSnapshot;
      expect([at.toFixed(1), end.mode]).toEqual([at.toFixed(1), 'ground']);
      expect(end.stature, `wall at ${at.toFixed(1)}`).toBeGreaterThan(0.85);
    }
  });

  it('on a wall top, pushing across towards a deep fall waits for the jump, and towards a low one steps down', () => {
    for (const depth of [14, 0.8]) {
      const w = env.worldOf((g) => {
        g.block(-20, 20, -depth - 1, -depth, 20, -20, MAT.asphalt);
        g.block(-0.15, 0.15, -depth, 0, 9, -14, MAT.brick);
      });
      const { snapshots } = env.run(w, 3.5, (_, t) => ({ moveY: 1, sprint: t > 1, yaw: t > 1 ? 1.1 : 0 }));
      // Off a low kerb the runner goes where the player points, also when that is only half across.
      if (depth < 2) expect((env.run(w, 2.2, (_, t) => ({ moveY: 1, yaw: t > 1 ? 0.8 : 0 })).snapshots.at(-1) as PlayerSnapshot).com.x).toBeLessThan(-1);
      const end = snapshots.at(-1) as PlayerSnapshot;
      if (depth > 2) expect(end.com.y, 'still up there').toBeGreaterThan(0.6);
      else expect(end.com.y, 'stepped down').toBeLessThan(0.5);
      if (depth > 2) expect((snapshots[120] as PlayerSnapshot).com.z - end.com.z).toBeLessThan(1.5);
    }
  });

  it('a vault over a parapet at an angle keeps its speed, and never ends in the lane behind it', () => {
    for (let k = 0; k < 10; k++) {
      const at = 12 + k * 0.17;
      const w = env.worldOf((g) => {
        g.block(-30, 9, -18, 0, 6, -at - 0.42, MAT.concrete);
        g.block(-30, 9, 0, 1.05, -at, -at - 0.42, MAT.concrete);
        g.block(-30, 9, -18, -1.7, -at - 3.62, -60, MAT.concrete);
        g.block(-40, 40, -19, -18, 40, -80, MAT.asphalt);
      });
      const { snapshots } = env.run(w, 4.6, (s) => ({ ...env.GO, yaw: 0.65, jump: -s.com.z > at - 3.6 && -s.com.z < at - 2.8 }), { yaw: 0.65, at: { x: 8, y: 0, z: 0 } });
      const speed = snapshots.map((s) => Math.hypot(s.velocity.x, s.velocity.z));
      const lost = snapshots.map((s, i) => (s.verb === 'lazy-vault' ? speed[i - 1]! - speed[i]! : 0));
      expect(Math.max(...lost), `wall at ${at.toFixed(2)}`).toBeLessThan(2);
      expect((snapshots.at(-1) as PlayerSnapshot).com.y, `wall at ${at.toFixed(2)}`).toBeGreaterThan(-4);
    }
  });

  it('catches the edge it comes short of, also with a sill in the wall below', () => {
    for (const sill of [false, true]) {
      const w = env.worldOf((g) => {
        g.block(-9, 9, -20, 0, -4, -30, MAT.concrete);
        if (sill) g.block(-9, 9, -2.15, -2, -3.75, -4, MAT.concrete);
        g.block(-40, 40, -21, -20, 40, -80, MAT.asphalt);
      });
      for (const speed of [4.5, 7.5]) {
        for (const under of [0.9, 1.5]) {
          // Thrown so that the feet are this far below the top when the body meets the wall.
          const t = 3 / speed;
          const vy = -4 + 9.81 * t;
          const player = new Player(w, { at: { x: 0, y: -under - (vy * t - 4.905 * t * t), z: -0.6 } });
          player.shove({ x: 0, y: vy, z: -speed });
          let caught = false;
          for (let i = 0; i < 240; i++) {
            player.step({ ...NO_INPUT, ...env.GO });
            caught ||= player.verb === 'catch' || player.verb === 'mantle';
          }
          expect(caught, `${speed} m/s, ${under} m under${sill ? ', sill' : ''}`).toBe(true);
        }
      }
    }
  });

  it('steps round the end of a railing from standing right in front of it', () => {
    for (const off of [-0.12, 0, 0.12]) {
      const w = env.worldOf((g) => {
        g.block(-6, 6, -1, 0, 9, -40, MAT.asphalt);
        g.block(off - 0.03, off + 0.03, 0, 1.1, -2, -12, MAT.steel);
      });
      const { snapshots } = env.run(w, 2, () => ({ moveY: 1 }), { at: { x: 0, y: 0, z: -1.6 } });
      expect((snapshots.at(-1) as PlayerSnapshot).com.z, `railing ${off} m to the side`).toBeLessThan(-4);
    }
  });

  it('goes over a railing it stands at, onto something behind a gap, instead of hopping into it', () => {
    const w = env.worldOf((g) => {
      g.block(-6, 6, -16, 0, 6, -3, MAT.concrete);
      g.pipe({ x: -5, y: 1, z: -2.9 }, { x: 5, y: 1, z: -2.9 }, 0.024);
      g.pipe({ x: -5, y: 0.5, z: -2.9 }, { x: 5, y: 0.5, z: -2.9 }, 0.02);
      g.block(-1.5, 1.5, -1, -0.5, -4.2, -20, MAT.wood);
      g.block(-40, 40, -17, -16, 40, -60, MAT.asphalt);
    });
    const { snapshots } = env.run(w, 5, (_, t) => ({ moveY: 1, sprint: t > 1.6, jump: t > 1.6 }), { at: { x: 0, y: 0, z: -1.5 } });
    const end = snapshots.at(-1) as PlayerSnapshot;
    expect(end.com.z, 'over the railing').toBeLessThan(-4.2);
    expect(end.com.y, 'on the bridge').toBeGreaterThan(-1);
  });

  it('gets onto a wall it is leaning on, with a street behind it, at the first press', () => {
    for (const height of [0.8, 1.05, 1.4]) {
      for (const yaw of [0, 0.26, 0.52]) {
        for (const settled of [0.6, 1.2, 2]) {
          const w = env.worldOf((g) => {
            g.block(-9, 9, -18, 0, 9, -3, MAT.concrete);
            g.block(-9, 9, 0, height, -2.6, -3, MAT.concrete);
            g.block(-40, 40, -19, -18, 40, -60, MAT.asphalt);
          });
          const { snapshots } = env.run(w, settled + 2, (_, t) => ({ moveY: 1, yaw, jump: t > settled && t < settled + 0.15 }), { yaw, at: { x: 0, y: 0, z: -1.4 } });
          const end = snapshots.at(-1) as PlayerSnapshot;
          expect(end.com.y, `${height} m, yaw ${yaw}, after ${settled} s`).toBeGreaterThan(height + 0.7);
        }
      }
    }
  });

  it('does not let go of an edge into nothing: looking away, a jump press climbs up', () => {
    for (const floor of [-18, -2.6]) {
      const w = env.worldOf((g) => {
        g.block(-9, 9, -19, 0, -3, -12, MAT.concrete);
        g.block(-40, 40, floor - 1, floor, 40, -60, MAT.asphalt);
      });
      const player = new Player(w, { at: { x: 0, y: -1.6, z: -2.55 } });
      let hung = 0;
      for (let i = 0; i < 480; i++) {
        hung = player.mode === 'hang' ? hung + 1 : hung;
        // Turned round in the hang, then jump.
        player.step({ ...NO_INPUT, yaw: hung > 60 ? Math.PI : 0, jump: hung === 0 || (hung > 100 && hung < 110) });
      }
      if (floor < -10) expect(player.position.y, 'on top').toBeGreaterThan(0.5);
      else expect(player.position.z, 'kicked off to the floor').toBeGreaterThan(-2);
    }
  });

  it('does not step onto the railing of a landing in passing, however the stride falls', () => {
    const steps = 5;
    for (const pace of [0.5, 0.7, 1]) {
      for (const back of [0, 0.11, 0.22, 0.33]) {
        // A stair down to a landing 0.85 m deep; its railing has a bar at half height and a drop behind it.
        const w = env.worldOf((g) => {
          g.block(-3, 3, -0.4, 0, 0.85, 0);
          for (let k = 1; k <= steps; k++) g.block(-3, 3, k * 0.19 - 0.05, k * 0.19, 0.85 + k * 0.25, 0.6 + k * 0.25);
          g.block(-3, 3, -0.4, steps * 0.19, 9, 0.85 + steps * 0.25);
          for (const h of [0.525, 1.05]) g.pipe({ x: -3, y: h, z: 0 }, { x: 3, y: h, z: 0 }, 0.018);
          g.block(-9, 9, -13, -12, 12, -12);
        });
        const player = new Player(w, { at: { x: 0, y: steps * 0.19, z: 4.7 + back } });
        for (let i = 0; i < 720; i++) player.step({ ...NO_INPUT, moveY: pace });
        expect(player.position.z, `stick ${pace}, ${back} m further back`).toBeGreaterThan(-0.1);
      }
    }
  });

  it('runs on round the end of a wall it was heading for, instead of bracing against it for ever', () => {
    const w = env.worldOf((g) => {
      g.block(-9, 9, -1, 0, 9, -40, MAT.asphalt);
      g.block(-1.2, 0.02, 0, 3, -0.05, 0.05, MAT.concrete);
    });
    for (const x of [-0.4, -0.2]) {
      for (const swerve of [1.5, 1.2, 0.9, 0.6]) {
        const player = new Player(w, { at: { x, y: 0, z: 5 } });
        for (let i = 0; i < 720; i++) player.step({ ...NO_INPUT, yaw: player.position.z < swerve && player.position.z > -0.1 ? -0.7 : 0, moveY: 1 });
        expect(player.position.z, `from x ${x}, swerve ${swerve} m before it`).toBeLessThan(-12);
      }
    }
  });

  it('takes the parapet it meets in the air and is not kicked off it, whenever jump is pressed', () => {
    for (const [sprint, gaps] of [[false, [1.6, 2.4]], [true, [3.6, 4.8]]] as const) {
      for (const gap of gaps) {
        for (const drop of [0, 0.6, 1.2, 2]) {
          for (const parapet of [0.3, 0.9]) {
            const w = env.worldOf((g) => {
              g.block(-6, 6, -20, 0, 12, 0, MAT.concrete);
              g.block(-6, 6, -20, -drop - parapet, -gap, -gap - 9, MAT.concrete);
              g.block(-6, 6, -drop - parapet, -drop, -gap, -gap - 0.2, MAT.concrete);
              g.block(-30, 30, -21, -20, 30, -40, MAT.asphalt);
            });
            for (const press of [0.05, 0.35, 0.65]) {
              const player = new Player(w, { at: { x: 0, y: 0, z: 6 } });
              let left = 0;
              for (let i = 0; i < 840 && player.position.z > -gap - 1.5; i++) {
                if (player.position.z < 0) left += 1 / 120;
                player.step({ ...NO_INPUT, moveY: 1, sprint, jump: left > press });
              }
              expect(player.position.z, `gap ${gap}, ${drop} m lower, parapet ${parapet}, press after ${press} s`).toBeLessThan(-gap);
              expect(player.position.y, `gap ${gap}, ${drop} m lower, parapet ${parapet}, press after ${press} s`).toBeGreaterThan(-drop - parapet + 0.3);
            }
          }
        }
      }
    }
  });

  it('gets from a balcony to the one below: crouch at the guard goes over it into a hang, crouch again swings in', () => {
    const guards: [string, (g: GymBuilder, y: number) => void][] = [
      ['breast wall', (g, y) => g.block(-3, 3, y, y + 0.8, 0.18, 0, MAT.concrete)],
      ['railing', (g, y) => [0.52, 1.05].forEach((h) => g.pipe(v3(-3, y + h, 0.05), v3(3, y + h, 0.05), 0.02))],
      ['glass', (g, y) => g.block(-3, 3, y, y + 1.1, 0.03, 0, MAT.glass)],
    ];
    for (const [name, guard] of guards) {
      const w = env.worldOf((g) => {
        for (let k = 0; k <= 5; k++) {
          g.block(-3, 3, -3 * k - 0.25, -3 * k, 1.6, 0, MAT.concrete);
          guard(g, -3 * k);
        }
        g.block(-9, 9, -20, 2.8, 9, 1.6, MAT.concrete);
        g.block(-30, 30, -21, -20, 9, -30, MAT.asphalt);
      });
      for (const back of [0.35, 0.6, 0.9]) {
        const player = new Player(w, { at: { x: 0, y: 0, z: back } });
        const seen = new Set<string>();
        for (let i = 0; i < 840; i++) {
          const t = i / 120;
          player.step({ ...NO_INPUT, moveY: t < 1 ? 0.5 : 0, crouch: (t > 0.4 && t < 1) || (t > 4 && t < 4.12) });
          seen.add(player.mode);
        }
        expect(seen.has('hang'), `${name}, ${back} m back: hangs outside`).toBe(true);
        expect(player.mode, `${name}, ${back} m back`).toBe('ground');
        expect(player.position.y, `${name}, ${back} m back: on the next balcony`).toBeCloseTo(-3 + 0.98, 0);
        expect(player.position.z, `${name}, ${back} m back: behind its guard`).toBeGreaterThan(0.3);
      }
    }
  });

  it('goes from sill to sill down a closed front: crouch in the hang lets go and catches the next edge, if there is one in reach', () => {
    const down = (deep: number, every: number): { caught: number; fatal: boolean; feet: number } => {
      const w = env.worldOf((g) => {
        g.block(-4, 4, -20, 0, 6, 0, MAT.concrete);
        if (deep > 0) for (let y = -every; y > -17; y -= every) g.block(-1.5, 1.5, y - 0.08, y, 0, -deep, MAT.concrete);
        g.block(-30, 30, -21, -20, 9, -30, MAT.asphalt);
      });
      const player = new Player(w, { at: { x: 0, y: 0, z: 0.8 } });
      let hung = 0, caught = 0, fatal = false;
      for (let i = 0; i < 1800; i++) {
        const t = i / 120;
        hung = player.mode === 'hang' ? hung + 1 : 0;
        player.step({ ...NO_INPUT, moveY: t < 1.5 ? 0.5 : 0, crouch: (t > 0.6 && t < 1.2) || (hung > 60 && hung < 75) });
        for (const e of player.drain()) {
          if (e.type === 'verb' && e.verb === 'catch') caught++;
          if (e.type === 'landing' && e.result === 'fatal') fatal = true;
        }
      }
      return { caught, fatal, feet: player.position.y - 0.98 };
    };
    for (const [deep, every] of [[0.05, 2.5], [0.05, 3.1], [0.3, 3]] as const) {
      const r = down(deep, every);
      expect(r, `sills of ${deep} m every ${every} m`).toMatchObject({ fatal: false });
      expect(r.caught, `sills of ${deep} m every ${every} m`).toBeGreaterThanOrEqual(5);
      expect(r.feet).toBeCloseTo(-20, 0);
    }
    // Nothing to hold, or too far down: letting go is letting go.
    expect(down(0, 3)).toMatchObject({ caught: 0, fatal: true });
    expect(down(0.05, 3.6)).toMatchObject({ caught: 0, fatal: true });
  });
});
