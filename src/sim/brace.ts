import type { Body } from './body';
import { DT } from './contract';
import { BODY } from './tuning';
import { clamp, clamp01, dist, dot, mad, mul, norm, sub, v3, yawOf, yawRight, type V3 } from './vec';

/** With this little space left the chest is stopped even where the hands found nothing to go up against, metres. */
const LAST = 0.2;
/** How far from the wall the chest stops: the eyes stay a forearm away from it. */
const OFF = 0.13;
/** Most the arms and ribs take, m/s². */
const HARD = 130;
/** Slower than this into a wall one just stops. */
const FAST = 2.2;
/** Heights of the two feelers above the centre of mass. A flight of stairs never meets both at once, and what is only in the way of the head one ducks under. */
const FEELERS = [-0.1, -0.35] as const;
const HANDS = [['leftHand', -1], ['rightHand', 1]] as const;

/**
 * Running into something. Both hands go up against it, the arms give, the chest comes after and a small step back
 * follows. The speed goes over the length of the arms instead of in one tick.
 */
export class Brace {
  /** The wall being met: its outward direction, a point on it, and the speed into it at first. */
  private wall: { out: V3; point: V3; speed: number; surface: number } | null = null;
  /** Seconds since the body came to a stop at it. */
  private rest = 0;
  private struck = false;

  /** Acceleration of the arms, to be added to that of the legs. */
  hold(b: Body): V3 {
    if (!this.wall) {
      // Legs drawn up are passing over something, not running into it.
      if (b.speed < FAST || b.tick < b.tucked || b.tick % 3 !== 0) return v3();
      this.look(b, 1.6);
      if (!this.wall) return v3();
    }
    const { out, point } = this.wall;
    const into = -dot(b.v, out);
    const gap = dot(sub(b.p, point), out) - BODY.radius - OFF;
    // Somebody about to climb it wants the speed, and whoever turned away or got past a post has no wall in front.
    const passed = b.tick % 3 === 0 && !FEELERS.some((up) => b.world.raycast({ ...b.p, y: b.p.y + up }, mul(out, -1), 1.9));
    if (gap > 1.7 || into < -0.8 || (b.jumpWanted && gap > 0.3) || this.rest > 0.28 || passed) {
      this.release(b);
      return v3();
    }
    if (this.struck && into < 0.25) {
      // The arms push off again into half a step back.
      const back = this.rest < 0.08 ? mul(out, 2.4 * Math.min(4, this.wall.speed)) : v3();
      this.rest += DT;
      return back;
    }
    if ((!this.struck && gap > LAST) || into < 0.25) return v3();
    if (!this.struck) this.wall.speed = into;
    return mul(out, Math.min((into * into) / (2 * Math.max(gap, 0.05)), into / DT, HARD));
  }

  /** The hands and the chest. After the posture of the stride, which knows nothing of the wall. */
  show(b: Body): void {
    if (!this.wall) return;
    const { out, speed, surface } = this.wall;
    const into = Math.max(0.6, -dot(b.v, out));
    const right = yawRight(yawOf(mul(out, -1)));
    for (const [limb, s] of HANDS) {
      const c = b.contacts[limb];
      const shoulder = b.shoulder(s);
      if (c.active) {
        if (dist(c.point, shoulder) > BODY.arm + 0.06 || this.rest > 0.2) b.lift(limb);
        continue;
      }
      if (this.rest > 0.05) continue;
      const spot = this.spot(b, mad(b.p, right, s * 0.21), shoulder.y - 0.1);
      if (!spot) continue;
      // Down with the elbows still bent, so that they have something to give.
      const eta = (dist(spot, shoulder) - (BODY.arm - 0.03)) / into;
      if (eta > 0.24) continue;
      if (eta > 0 && !this.struck) b.plan(limb, spot, out, surface, eta);
      else if (dist(spot, shoulder) < BODY.arm) {
        b.touch(limb, spot, out, surface, 0.4);
        b.handEvent(limb, 'slap', clamp(speed / 3, 0.6, 1.8));
        if (!this.struck) b.emit({ type: 'bump', tick: b.tick, point: { ...spot }, normal: { ...out }, surface, speed });
        this.struck = true;
      }
    }
    if (!this.struck) return;
    const hard = clamp01((speed - 1.5) / 4);
    b.pitch.to(0.12 + 0.42 * hard * clamp01(1 - this.rest / 0.2), 20);
    b.stature.to(0.95 - 0.1 * hard, 14);
  }

  private release(b: Body): void {
    if (this.struck) for (const [limb] of HANDS) b.lift(limb);
    this.wall = null;
    this.rest = 0;
    this.struck = false;
  }

  private look(b: Body, far: number): void {
    const [hit, lower] = FEELERS.map((up) => b.world.raycast({ ...b.p, y: b.p.y + up }, b.heading, far));
    if (!hit || !lower || Math.abs(hit.dist - lower.dist) > 0.1 || Math.abs(hit.face.y) > 0.35) return;
    const out = norm(v3(hit.face.x, 0, hit.face.z));
    const speed = -dot(b.v, out);
    if (speed > FAST) this.wall = { out, point: hit.point, speed, surface: hit.surface };
  }

  /** Where a hand meets the wall: as high as the shoulder, or lower down where the wall ends sooner. */
  private spot(b: Body, from: V3, high: number): V3 | null {
    const inward = mul((this.wall as { out: V3 }).out, -1);
    for (let y = high; y > high - 0.75; y -= 0.09) {
      const hit = b.world.raycast({ ...from, y }, inward, 1.2);
      if (hit && Math.abs(hit.face.y) < 0.5) return hit.point;
    }
    return null;
  }
}
