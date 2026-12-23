/** Everybody in the run: the runner's own body and one body per pursuer, from a pool that is loaded once and used in every run. */
import * as THREE from 'three/webgpu';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { Actor } from '../../character/actor';
import { type CastLoader, Character } from '../../character/assets/cast';
import { PEOPLE } from '../../character/assets/people';
import type { CollisionWorld } from '../../sim/collision';
import type { GameEvent, HumanKind } from '../../sim/pursuit/contract';
import type { V3 } from '../../sim/vec';
import type { Line } from '../dialogue';
import type { Run, RunSnapshot } from '../run';

/** Most people of a kind that the rules can put in the field at once. */
const POOL: Readonly<Record<HumanKind, number>> = { warden: 9, interceptor: 7, marksman: 2 };

export class People {
  readonly group = new THREE.Group();
  /** The player's body. */
  me!: Actor;
  private readonly bodies = new Map<string, Actor>();
  private readonly free: Record<HumanKind, Actor[]> = { warden: [], interceptor: [], marksman: [] };
  private readonly shown = new Map<number, { actor: Actor; kind: HumanKind }>();

  constructor(private readonly cast: CastLoader, private readonly world: CollisionWorld) {}

  async load(): Promise<void> {
    const kinds = Object.keys(POOL) as HumanKind[];
    await Promise.all(kinds.map(async (kind) => {
      const everybody = await Promise.all(PEOPLE[kind].map((id) => this.cast.load(id)));
      for (let i = 0; i < POOL[kind]; i++) {
        const first = everybody[i % everybody.length]!;
        const copy = i < everybody.length ? first : new Character(first.id, SkeletonUtils.clone(first.group) as THREE.Group, first.height);
        const actor = new Actor(copy, this.world, { seed: 1 + i + 10 * kinds.indexOf(kind) });
        actor.group.visible = false;
        this.group.add(actor.group);
        this.free[kind].push(actor);
      }
    }));
  }

  /** Gives the player this body. Bodies stay loaded, so changing back is free. */
  async wear(id: string): Promise<void> {
    let actor = this.bodies.get(id);
    if (!actor) {
      actor = await Actor.create(this.cast, id, this.world, { firstPerson: true });
      this.bodies.set(id, actor);
    }
    this.me?.group.removeFromParent();
    this.me = actor;
    this.group.add(actor.group);
  }

  event(e: GameEvent): void {
    const of = (id: number | 'runner' | null): Actor | undefined => (id === 'runner' ? this.me : id === null ? undefined : this.shown.get(id)?.actor);
    if (e.type === 'setback') this.me.shown = null;
    else if (e.type === 'shot' && e.by === 'runner') this.me.fire();
    else if (e.type === 'strike') {
      of(e.by)?.strike(e.kind, e.at);
      of(e.on)?.hit(null, e.impulse);
    } else if (e.type === 'wounded') of(e.unit)?.hit(e.part, e.impulse);
    else if (e.type === 'hurt' && e.cause !== 'fall') {
      const { com } = this.me.shown ?? {};
      if (!com) return;
      const l = Math.max(0.1, Math.hypot(com.x - e.from.x, com.z - e.from.z));
      const v = 1 + 3 * e.amount;
      this.me.hit(e.part, { x: ((com.x - e.from.x) / l) * v, y: 0, z: ((com.z - e.from.z) / l) * v });
    }
  }

  /** `own` leaves the runner's body to somebody else. */
  update(run: Run, now: RunSnapshot, alpha: number, dt: number, eye: V3, own = false): void {
    if (!own) {
      this.me.runner(now.hunt.runner, dt);
      this.me.update(run.before.player, run.after.player, alpha, dt);
    }
    for (const [id, after] of run.after.units) {
      let slot = this.shown.get(id);
      if (!slot) {
        const actor = this.free[after.kind].pop();
        if (!actor) continue; // more people than the rules allow
        slot = { actor, kind: after.kind };
        this.shown.set(id, slot);
        actor.group.visible = true;
        actor.shown = null; // no blending from the last person this body was
      }
      slot.actor.unit(run.before.units.get(id) ?? after, after, alpha, dt, eye);
    }
    for (const [id, slot] of this.shown) if (!run.after.units.has(id)) this.release(id, slot);
  }

  speak(unit: number, line: Line): void {
    if (line.words) this.shown.get(unit)?.actor.speak(line.words);
  }
  hush(unit: number): void {
    this.shown.get(unit)?.actor.hush();
  }
  /** Where the round that this unit fires is seen to leave the gun. */
  muzzle(unit: number | 'runner'): THREE.Vector3 | null {
    return (unit === 'runner' ? this.me : this.shown.get(unit)?.actor)?.muzzle() ?? null;
  }

  private release(id: number, { actor, kind }: { actor: Actor; kind: HumanKind }): void {
    actor.group.visible = false;
    actor.hush();
    this.free[kind].push(actor);
    this.shown.delete(id);
  }

  reset(): void {
    for (const [id, slot] of this.shown) this.release(id, slot);
  }
}
