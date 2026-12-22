/**
 * The spotting drone: propellers as the shutter sees them, camera that looks where its pilot looks, cable to the hook.
 *
 *   const k = await Kestrel.load(loader, flow);  flow.dynamic.add(k.group);
 *   k.update(snapshot, dt);                      // once per frame with its KestrelSnapshot
 */
import * as THREE from 'three/webgpu';
import type { ClearItem } from '../render/clear';
import type { FlowRenderer } from '../render/renderer';
import type { KestrelSnapshot } from '../sim/pursuit/contract';
import type { HeroLoader, HeroProp } from './hero';
import { rotorDisc, type RotorInfo } from './rotor';

const CORNERS = ['fr', 'fl', 'rr', 'rl'] as const;
const CABLE_STEPS = 24;
const CABLE_SIDES = 5;
const CABLE_R = 0.0028;

export class Kestrel {
  readonly group: THREE.Group;
  private readonly rotors: { info: RotorInfo; prop: THREE.Object3D; disc: ClearItem; name: string; angle: number }[];
  /** World space: it hangs between two moving ends. Added next to the group by the first `update`. */
  private readonly cable: THREE.Mesh;
  private readonly look = new THREE.Vector3();

  constructor(readonly prop: HeroProp, private readonly flow: FlowRenderer) {
    this.group = prop.group;
    this.group.rotation.order = 'YXZ';
    this.rotors = CORNERS.map((c, i) => {
      const name = `rotor_${c}`;
      const info = prop.info.nodes[name] as unknown as RotorInfo;
      const mesh = rotorDisc(info, false);
      mesh.position.y = 0.006;
      prop.node(name).parent!.add(mesh);
      mesh.position.add(prop.node(name).position);
      const disc = flow.clear.add(mesh, 'rotor', [0, 0, 2, info.chord, info.radius, info.root, info.tip_band, 1, 0.024, 0.024, 0.026, 0, 0.72, 0.42, 0.02, 0]);
      return { info, prop: prop.node(`prop_${c}`), disc, name, angle: i * 1.7 };
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array((CABLE_STEPS + 1) * CABLE_SIDES * 3), 3));
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array((CABLE_STEPS + 1) * CABLE_SIDES * 3), 3));
    const idx: number[] = [];
    for (let i = 0; i < CABLE_STEPS; i++) for (let j = 0; j < CABLE_SIDES; j++) {
      const [a, b] = [i * CABLE_SIDES + j, i * CABLE_SIDES + ((j + 1) % CABLE_SIDES)];
      idx.push(a, b, b + CABLE_SIDES, a, b + CABLE_SIDES, a + CABLE_SIDES);
    }
    g.setIndex(idx);
    this.cable = new THREE.Mesh(g, new THREE.MeshStandardNodeMaterial({ color: 0xc89022, roughness: 0.5 }));
    this.cable.frustumCulled = false;
    this.cable.visible = false;
  }

  static async load(loader: HeroLoader, flow: FlowRenderer): Promise<Kestrel> {
    return new Kestrel(await loader.load('kestrel'), flow);
  }

  update(s: Pick<KestrelSnapshot, 'position' | 'yaw' | 'pitch' | 'roll' | 'throttle' | 'gaze' | 'intent' | 'sees' | 'tether'>, dt: number): void {
    const { group, prop } = this;
    group.position.set(s.position.x, s.position.y, s.position.z);
    group.rotation.set(s.pitch, s.yaw, -s.roll); // the simulation counts right side down as positive
    group.updateMatrixWorld(true);
    const dead = s.intent === 'fall' || s.intent === 'wreck';
    const open = this.flow.optics.shutter || 1 / 480;
    for (const r of this.rotors) {
      const w = r.info.speed * (dead ? 0 : 0.55 + 0.55 * s.throttle);
      r.angle = (r.angle + w * dt) % (2 * Math.PI);
      const swept = Math.abs(w) * open;
      const blurred = swept * r.info.radius > r.info.chord * 0.33;
      r.disc.mesh.visible = blurred;
      r.prop.visible = !blurred;
      r.disc.params[0] = r.angle;
      r.disc.params[1] = swept;
      prop.turn(r.name, r.angle);
    }
    // The ball turns towards what the pilot watches, as far as its joints allow.
    if (!dead) {
      this.look.set(s.gaze.x, s.gaze.y, s.gaze.z);
      const eye = group.localToWorld(prop.point('camera'));
      group.worldToLocal(this.look.copy(this.look.lengthSq() <= 1.01 ? eye.clone().add(this.look.clone().multiplyScalar(10)) : this.look)).sub(prop.point('camera'));
      const [yawLo, yawHi] = prop.info.nodes['gimbal_yaw']!.range!;
      const [pitchLo, pitchHi] = prop.info.nodes['gimbal_pitch']!.range!;
      const ease = 1 - Math.exp(-dt * 9);
      const turn = (name: string, to: number): void => {
        const q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(...prop.info.nodes[name]!.axis!), to);
        prop.node(name).quaternion.slerp(q, ease);
      };
      turn('gimbal_yaw', THREE.MathUtils.clamp(Math.atan2(-this.look.x, -this.look.z), yawLo, yawHi));
      turn('gimbal_pitch', THREE.MathUtils.clamp(Math.atan2(this.look.y, Math.hypot(this.look.x, this.look.z)), pitchLo, pitchHi));
    }
    const lit = dead ? 0 : 1;
    prop.lamp('nose_r', lit * 1.5, 0xff2010);
    prop.lamp('nose_l', lit * 1.5, 0xff2010);
    prop.lamp('tail_r', lit * 0.9, 0xffffff);
    prop.lamp('tail_l', lit * 0.9, 0xffffff);
    prop.lamp('laser', lit * (s.sees ? 3 : 0), 0xff2010);
    this.tether(s.tether);
  }

  private tether(t: KestrelSnapshot['tether']): void {
    const hook = this.prop.node('hook');
    this.cable.visible = t !== null;
    if (!t) {
      hook.position.copy(new THREE.Vector3(...this.prop.info.nodes['hook']!.pivot));
      hook.quaternion.identity();
      return;
    }
    if (!this.cable.parent) this.flow.dynamic.add(this.cable);
    const from = this.group.localToWorld(this.prop.point('tether'));
    const to = new THREE.Vector3(t.end.x, t.end.y, t.end.z);
    const along = to.clone().sub(from);
    // Tight when it pulls, otherwise it sags by up to a tenth of its length and shivers with each shock.
    const sag = along.length() * 0.1 * (1 - Math.min(1, t.strain * 1.5));
    const shiver = t.charge > 0.9 ? 0.01 : 0;
    const at = (u: number): THREE.Vector3 => from.clone().addScaledVector(along, u).add(new THREE.Vector3(shiver * Math.sin(u * 40), -4 * sag * u * (1 - u), shiver * Math.cos(u * 33)));
    const [pos, nor] = [this.cable.geometry.getAttribute('position'), this.cable.geometry.getAttribute('normal')];
    const side = new THREE.Vector3();
    const up = new THREE.Vector3();
    const n = new THREE.Vector3();
    for (let i = 0; i <= CABLE_STEPS; i++) {
      const u = i / CABLE_STEPS;
      const p = at(u);
      const d = at(Math.min(1, u + 0.01)).sub(at(Math.max(0, u - 0.01))).normalize();
      side.crossVectors(d, Math.abs(d.y) < 0.95 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0)).normalize();
      up.crossVectors(side, d);
      for (let j = 0; j < CABLE_SIDES; j++) {
        const a = (j / CABLE_SIDES) * 2 * Math.PI;
        n.copy(side).multiplyScalar(Math.cos(a)).addScaledVector(up, Math.sin(a));
        const k = i * CABLE_SIDES + j;
        nor.setXYZ(k, n.x, n.y, n.z);
        pos.setXYZ(k, p.x + n.x * CABLE_R, p.y + n.y * CABLE_R, p.z + n.z * CABLE_R);
      }
    }
    pos.needsUpdate = nor.needsUpdate = true;
    // The hook travels at the end of its cable, points first.
    hook.position.copy(this.group.worldToLocal(to.clone()));
    const local = along.normalize().applyQuaternion(this.group.getWorldQuaternion(new THREE.Quaternion()).invert());
    hook.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, -1), local);
  }

  /** Out of sight until the next `update`. */
  hide(): void {
    this.cable.visible = false;
  }

  dispose(): void {
    this.cable.removeFromParent();
    this.cable.geometry.dispose();
    for (const r of this.rotors) this.flow.clear.remove(r.disc);
    this.prop.dispose();
  }
}
