import { describe, expect, it, vi } from 'vitest';
import { NO_INPUT } from '../../src/sim/contract';
import { MAT } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { GO, run, worldOf } from './envelope';
import { drop, kept, wall } from './flow';

vi.setConfig({ testTimeout: 60000 });

describe('rule 1: every press leads somewhere', () => {
  it.each([1.7, 2.1, 2.5])('one tap anywhere from 0.6 to 2.2 m before a wall of %f m gets the runner up, at an angle too', (height) => {
    const w = worldOf((g) => {
      g.block(-12, 12, -1, 0, 6, -40, MAT.concrete);
      g.block(-12, 12, 0, height, -9, -30, MAT.concrete);
    });
    for (const yaw of [0, 0.5]) {
      for (let at = 0.6; at < 2.21; at += 0.2) {
        let since = -1;
        const { snapshots } = run(w, 5, (s, t) => {
          if (since < 0 && s.com.z < -9 + at) since = t;
          return { ...GO, yaw, jump: since >= 0 && t < since + 0.12 };
        }, { yaw });
        const pressed = snapshots.findIndex((s) => s.com.z < -9 + at);
        expect(snapshots.slice(pressed, pressed + 14).some((s) => s.mode === 'path'), `${at.toFixed(1)} m, yaw ${yaw}: a move within 0.1 s`).toBe(true);
        expect(snapshots.slice(pressed, pressed + 360).some((s) => s.mode === 'ground' && s.position.y > height - 0.1), `${at.toFixed(1)} m, yaw ${yaw}: up within 3 s`).toBe(true);
      }
    }
  });

  it('a press in a hang goes past what cannot be climbed over: up, along to where there is room, or down', () => {
    const hangs: Record<string, [Parameters<typeof worldOf>[0], (y: number, x: number) => boolean]> = {
      // A cornice half a metre below the top of a parapet.
      cornice: [(g) => {
        g.block(-6, 6, -4, 2.6, -2, -9, MAT.concrete);
        g.block(-6, 6, 2, 2.1, -1.8, -2, MAT.concrete);
      }, (y) => y > 2.5],
      // A sill under a lintel; two metres to the right the wall ends at the height of the sill.
      sill: [(g) => {
        g.block(-6, 6, -4, 2, -2, -9, MAT.concrete);
        g.block(-6, 1.8, 2.5, 7, -2, -9, MAT.concrete);
      }, (y, x) => y > 1.9 && x > 1.5],
      // Nothing above, nothing beside, the ground a metre below the feet.
      strip: [(g) => {
        g.block(-6, 6, -1, 9, -2, -9, MAT.concrete);
        g.block(-0.4, 0.4, 2.2, 2.3, -1.8, -2, MAT.concrete);
        g.block(-6, 6, -2, -1, 6, -9, MAT.asphalt);
      }, (y) => y < -0.9],
    };
    for (const [name, [make, there]] of Object.entries(hangs)) {
      const edge = name === 'strip' ? 2.3 : name === 'cornice' ? 2.1 : 2;
      const p = new Player(worldOf(make), { at: { x: 0, y: edge - 2.2, z: name === 'sill' ? -1.4 : -1.2 } });
      p.shove({ x: 0, y: 1.6, z: -0.6 });
      for (let i = 0; i < 120 && p.mode !== 'hang'; i++) p.step({ ...NO_INPUT, jump: true });
      expect(p.mode, name).toBe('hang');
      let arrived = false;
      for (let i = 0; i < 600 && !arrived; i++) {
        p.step({ ...NO_INPUT, moveY: 1, jump: i > 30 && (i - 30) % 100 < 14 });
        p.drain();
        arrived = there(p.position.y - 0.98, p.position.x) && p.mode === 'ground';
      }
      expect(arrived, `${name}: ends at ${p.position.x.toFixed(1)}, ${(p.position.y - 0.98).toFixed(1)} in ${p.mode}`).toBe(true);
    }
  });
});

describe('rule 2: speed is never lost for nothing', () => {
  it.each(['step-vault', 'speed-vault', 'deep-vault', 'kong', 'roll', 'slide'])('%s keeps at least 95 %% of it', (name) => {
    expect(kept(name).typical).toBeGreaterThan(0.95);
  });

  it('a press at the right moment beats a button held all the way', () => {
    const k = kept('kong');
    expect(k.best).toBeGreaterThan(k.held + 0.03);
  });

  it('a hard landing goes on over both planted palms, and costs a little more with every half metre', () => {
    let last = 1;
    for (const height of [1.5, 2, 2.4, 2.8, 3.4, 4]) {
      const d = drop(height);
      expect(d.kept, `${height} m`).toBeGreaterThan(last - 0.2);
      expect(d.kept, `${height} m`).toBeLessThanOrEqual(last + 0.02);
      expect(d.control, `${height} m`).toBeLessThan(0.3);
      expect(d.halfMs, `${height} m`).toBeLessThan(700);
      if (height > 2.1) {
        expect(d.palmMs, `${height} m`).toBeGreaterThan(125);
        expect(d.palmMs, `${height} m`).toBeLessThan(205);
        expect(d.slideCm, `${height} m`).toBeLessThan(2);
        expect(d.slaps, `${height} m`).toBe(2);
      }
      last = d.kept;
    }
    // From 1.5 m the head sinks no further than in footage.
    expect(drop(1.5).headCm).toBeLessThan(42);
  });

  it('a wall is met with the hands before the chest, over a fifth of a second, and pushed away from again', () => {
    const m = wall();
    expect(m.into).toBeGreaterThan(3);
    expect(m.peakG).toBeLessThan(8);
    expect(m.leadMs).toBeGreaterThan(80);
    expect(m.brakeMs).toBeGreaterThan(120);
    expect(m.pitchDeg).toBeGreaterThan(12);
    expect(m.backCm).toBeGreaterThan(5);
  });
});
