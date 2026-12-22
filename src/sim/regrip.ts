import type { Body, Hold } from './body';
import { DT, type Limb } from './contract';

interface Move extends Hold {
  weight: number;
  /** Seconds until it arrives. */
  left: number;
}

/** Hands and feet that have let go and are on their way to their next hold, announced all the way. */
export class Regrip {
  private moves: Move[] = [];

  busy(limb?: Limb): boolean {
    return limb ? this.moves.some((m) => m.limb === limb) : this.moves.length > 0;
  }

  send(b: Body, hold: Hold, weight: number, time: number): void {
    b.lift(hold.limb);
    b.plan(hold.limb, hold.point, hold.normal, hold.surface, time);
    this.moves.push({ ...hold, weight, left: time });
  }

  /** Returns the limbs that arrived in this tick. */
  tick(b: Body): Limb[] {
    for (const m of this.moves) {
      m.left -= DT;
      if (m.left > 0) b.plan(m.limb, m.point, m.normal, m.surface, m.left);
      else b.touch(m.limb, m.point, m.normal, m.surface, m.weight);
    }
    const arrived = this.moves.filter((m) => m.left <= 0).map((m) => m.limb);
    this.moves = this.moves.filter((m) => m.left > 0);
    return arrived;
  }
}
