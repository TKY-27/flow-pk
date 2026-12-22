/**
 * The weapons in people's hands. Bodies ask `prop()` in src/character/props.ts for something to hold; once this is loaded they
 * get the real objects from here, and an object that nobody holds any more is handed to the next.
 *
 *   const arms = await Armoury.load(loader);
 *   arms.update(camera, dt);                    // once per frame
 *   arms.held(actor.group)?.point('muzzle')
 */
import * as THREE from 'three/webgpu';
import { REAL } from '../character/props';
import type { HeroId, HeroLoader, HeroProp } from './hero';

const OBJECT = { handgun: 'pistol', rifle: 'rifle', foam: 'launcher', baton: 'baton' } as const satisfies Record<string, HeroId>;

/** Seconds of one shot: the slide is back after the first, home after the second. */
const SLIDE = { back: 0.018, home: 0.055 };
/** Seconds a fired case can be seen, and its speed out of the port. */
const CASE = { life: 1.6, speed: 3.2 };

const at = new THREE.Vector3();

export class Armoury {
  private readonly made: HeroProp[] = [];
  private readonly shots = new Map<HeroProp, number>();
  private readonly cases: { prop: HeroProp; age: number; velocity: THREE.Vector3; spin: THREE.Vector3 }[] = [];

  private constructor(private readonly loader: HeroLoader) {}

  static async load(loader: HeroLoader): Promise<Armoury> {
    await Promise.all([...Object.values(OBJECT), 'case' as const].map((id) => loader.fetch(id)));
    const a = new Armoury(loader);
    for (const [kind, id] of Object.entries(OBJECT)) REAL[kind as keyof typeof OBJECT] = () => a.take(id).group;
    return a;
  }

  /** One that nobody holds, or a new one. */
  take(id: HeroId): HeroProp {
    let p = this.made.find((m) => m.id === id && !m.group.parent);
    if (!p) this.made.push((p = this.loader.make(id)));
    p.group.visible = true;
    return p;
  }

  /** What a body holds. */
  held(body: THREE.Object3D): HeroProp | undefined {
    return this.made.find((m) => {
      for (let o: THREE.Object3D | null = m.group.parent; o; o = o.parent) if (o === body) return true;
      return false;
    });
  }

  /** The rifle at a place in the world, which is how the hunt names who aims. */
  rifleAt(p: { x: number; y: number; z: number }): HeroProp | undefined {
    return this.made.find((m) => m.id === 'rifle' && m.group.parent && m.group.getWorldPosition(at).distanceToSquared(p as THREE.Vector3) < 2.5);
  }

  /** The gun in these hands goes off: its slide runs and the case flies into `world`. */
  fire(body: THREE.Object3D, world: THREE.Object3D): void {
    const gun = this.held(body);
    if (gun?.id !== 'pistol') return;
    this.shots.set(gun, 0);
    const shell = this.take('case');
    world.add(shell.group);
    gun.group.updateWorldMatrix(true, false);
    shell.group.position.copy(gun.group.localToWorld(gun.point('port')));
    gun.group.getWorldQuaternion(shell.group.quaternion);
    const away = gun.point('eject_direction').applyQuaternion(shell.group.quaternion).multiplyScalar(CASE.speed);
    this.cases.push({ prop: shell, age: 0, velocity: away, spin: new THREE.Vector3(31, 9, 17) });
  }

  /** `rounds` is what is left in the gun of the player, whose body is `me`. Lasers are off until somebody lights them for this frame. */
  update(camera: THREE.PerspectiveCamera, dt: number, me: THREE.Object3D, rounds: number | null): void {
    const mine = rounds === null ? undefined : this.held(me);
    for (const p of this.made) {
      if (!p.group.parent) continue;
      p.update(camera);
      if (p.id === 'pistol') {
        const t = this.shots.get(p);
        // An empty gun stays open, which is how its owner learns of it.
        const open = p === mine && rounds === 0 ? 1 : 0;
        const run = t === undefined ? 0 : t < SLIDE.back ? t / SLIDE.back : Math.max(0, 1 - (t - SLIDE.back) / SLIDE.home);
        p.slide('slide', Math.max(open, run));
        p.slide('barrel', Math.max(open, run));
        p.node('magazine').visible = true;
        p.node('round_chambered').visible = !open;
        p.node('round_top').visible = p !== mine || (rounds ?? 0) > 1;
        p.node('round_second').visible = p !== mine || (rounds ?? 0) > 2;
        if (t !== undefined) {
          if (t > SLIDE.back + SLIDE.home) this.shots.delete(p);
          else this.shots.set(p, t + dt);
        }
      } else if (p.id === 'rifle') p.lamp('laser', 0);
    }
    for (let i = this.cases.length - 1; i >= 0; i--) {
      const c = this.cases[i]!;
      c.age += dt;
      c.velocity.y -= 9.81 * dt;
      c.prop.group.position.addScaledVector(c.velocity, dt);
      c.prop.group.rotateX(c.spin.x * dt).rotateY(c.spin.y * dt).rotateZ(c.spin.z * dt);
      if (c.age < CASE.life) continue;
      c.prop.group.removeFromParent();
      this.cases.splice(i, 1);
    }
  }
}
