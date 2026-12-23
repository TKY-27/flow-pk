import { describe, expect, it } from 'vitest';
import { ControlState, DEFAULT_SETTINGS, shapeStick } from '../../src/core/input';

const DT = 1 / 120;

describe('controls', () => {
  it('a tap shorter than a frame still jumps, once', () => {
    const c = new ControlState();
    c.press('Space');
    c.release('Space');
    expect(c.frame(DT).jump).toBe(true);
    expect(c.frame(DT).jump).toBe(false);
  });

  it('a resting stick does nothing and a full one reaches full speed in every direction', () => {
    const { move } = DEFAULT_SETTINGS;
    expect(shapeStick(0.09, -0.08, move)).toEqual({ x: 0, y: 0 });
    for (let a = 0; a < 6.28; a += 0.2) {
      const s = shapeStick(Math.cos(a), Math.sin(a), move);
      expect(Math.hypot(s.x, s.y)).toBeCloseTo(1, 5);
      expect(Math.atan2(s.y, s.x)).toBeCloseTo(Math.atan2(Math.sin(a), Math.cos(a)), 5);
    }
    // No step when leaving the dead zone.
    expect(Math.hypot(...Object.values(shapeStick(move.inner + 0.001, 0, move)))).toBeLessThan(0.02);
  });

  it('diagonal keys are not faster than straight ones', () => {
    const c = new ControlState();
    c.press('KeyW');
    c.press('KeyD');
    const f = c.frame(DT);
    expect(Math.hypot(f.moveX, f.moveY)).toBeCloseTo(1, 5);
  });

  it('follows changed bindings', () => {
    const c = new ControlState();
    c.bindings.jump = ['KeyJ'];
    c.press('Space');
    expect(c.frame(DT).jump).toBe(false);
    c.press('KeyJ');
    expect(c.frame(DT).jump).toBe(true);
  });

  it('turns right with the mouse and the stick, looks up, and stops short of flipping over', () => {
    const c = new ControlState();
    c.mouse(100, -50);
    expect(c.yaw).toBeLessThan(0);
    expect(c.pitch).toBeGreaterThan(0);
    const yaw = c.yaw;
    c.sticks(0, 0, 1, 0);
    c.frame(DT);
    expect(c.yaw).toBeLessThan(yaw);
    expect(c.device).toBe('gamepad');
    c.mouse(0, -1e5);
    expect(c.pitch).toBeLessThan(Math.PI / 2);
  });

  it('can toggle crouch, runs flat out on keys, and forgets everything when the window loses focus', () => {
    const c = new ControlState();
    c.settings.toggleCrouch = true;
    c.press('ShiftLeft');
    c.release('ShiftLeft');
    c.frame(DT);
    expect(c.frame(DT)).toMatchObject({ crouch: true, sprint: false });
    c.press('KeyW');
    expect(c.frame(DT).sprint).toBe(true);
    c.releaseAll();
    expect(c.frame(DT)).toMatchObject({ crouch: false, sprint: false, moveY: 0 });
  });
});
