import * as THREE from 'three/webgpu';
import type { CollisionWorld } from '../sim/collision';
import type { Contact, PlayerSnapshot } from '../sim/contract';

const UPPER_ARM = 0.3;
const FOREARM = 0.27;
const HAND = 0.17;
const THIGH = 0.45;
const SHIN = 0.46;

/**
 * Plain limbs drawn from the contact data, to judge whether motion and contacts agree. Not the character:
 * limbs without a contact follow simple swings, and planned contacts are reached for as their time comes.
 */
export class DebugFigure {
  readonly group = new THREE.Group();
  private readonly parts = new Map<string, THREE.Mesh>();
  private readonly swing = new Map<string, THREE.Vector3>();
  private readonly skin = new THREE.MeshStandardNodeMaterial({ color: 0xc98f6b, roughness: 0.7 });
  private readonly cloth = new THREE.MeshStandardNodeMaterial({ color: 0x3b4654, roughness: 0.95 });
  private readonly shoe = new THREE.MeshStandardNodeMaterial({ color: 0xe6e4de, roughness: 0.8 });
  private readonly marks = new Map<string, THREE.Mesh>();

  constructor(private readonly firstPerson: boolean) {
    for (const limb of ['leftHand', 'rightHand', 'leftFoot', 'rightFoot']) {
      const mark = new THREE.Mesh(new THREE.SphereGeometry(0.03, 10, 8), new THREE.MeshBasicNodeMaterial({ color: limb.endsWith('Hand') ? 0xff9a1f : 0x18c37e }));
      this.marks.set(limb, mark);
      this.group.add(mark);
    }
  }

  private bone(name: string, a: THREE.Vector3, b: THREE.Vector3, ra: number, rb: number, material: THREE.Material): void {
    let mesh = this.parts.get(name);
    if (!mesh) {
      mesh = new THREE.Mesh(new THREE.CylinderGeometry(rb, ra, 1, 14), material);
      mesh.castShadow = true;
      this.parts.set(name, mesh);
      this.group.add(mesh);
    }
    const d = b.clone().sub(a);
    const l = Math.max(1e-4, d.length());
    mesh.position.copy(a).addScaledVector(d, 0.5);
    mesh.scale.set(1, l, 1);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.multiplyScalar(1 / l));
  }

  private ball(name: string, at: THREE.Vector3, scale: THREE.Vector3, q: THREE.Quaternion, material: THREE.Material): void {
    let mesh = this.parts.get(name);
    if (!mesh) {
      mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 18, 12), material);
      mesh.castShadow = true;
      this.parts.set(name, mesh);
      this.group.add(mesh);
    }
    mesh.position.copy(at);
    mesh.scale.copy(scale);
    mesh.quaternion.copy(q);
  }

  /** Two-bone solve; returns the middle joint and pulls the end in when it is out of reach. */
  private joint(root: THREE.Vector3, end: THREE.Vector3, l1: number, l2: number, pole: THREE.Vector3): THREE.Vector3 {
    const d = end.clone().sub(root);
    const max = (l1 + l2) * 0.999;
    if (d.length() > max) {
      d.setLength(max);
      end.copy(root).add(d);
    }
    const l = Math.max(0.05, d.length());
    const u = d.clone().multiplyScalar(1 / l);
    const x = (l1 * l1 - l2 * l2 + l * l) / (2 * l);
    const h = Math.sqrt(Math.max(0, l1 * l1 - x * x));
    const side = pole.clone().addScaledVector(u, -pole.dot(u)).normalize();
    return root.clone().addScaledVector(u, x).addScaledVector(side, h);
  }

  pose(s: PlayerSnapshot, _world: CollisionWorld): void {
    const f = new THREE.Vector3(-Math.sin(s.yaw), 0, -Math.cos(s.yaw));
    const r = new THREE.Vector3(Math.cos(s.yaw), 0, -Math.sin(s.yaw));
    const trunk = new THREE.Quaternion().setFromEuler(new THREE.Euler(-s.torsoPitch, s.yaw, -s.torsoRoll, 'YXZ'));
    const up = new THREE.Vector3(0, 1, 0).applyQuaternion(trunk);
    const front = new THREE.Vector3(0, 0, -1).applyQuaternion(trunk);
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(trunk);
    const com = new THREE.Vector3(s.com.x, s.com.y, s.com.z);
    const eye = new THREE.Vector3(s.eye.x, s.eye.y, s.eye.z);
    // Hang the trunk from the eyes, so that what the camera sees belongs to the same body.
    const neck = eye.clone().addScaledVector(up, -0.17).addScaledVector(front, -0.09);
    const hips = com.clone().addScaledVector(up, -0.05).lerp(neck.clone().addScaledVector(up, -0.52), 0.5);
    this.bone('trunk', hips, neck, 0.13, 0.16, this.cloth);
    if (!this.firstPerson) this.ball('head', eye.clone().addScaledVector(front, -0.07).addScaledVector(up, 0.02), new THREE.Vector3(0.085, 0.115, 0.1), trunk, this.skin);

    const phase = 2 * Math.PI * s.phase;
    const speed = Math.hypot(s.velocity.x, s.velocity.z);
    const running = s.mode === 'ground' ? Math.min(1, speed / 5) : 0;
    for (const side of [-1, 1] as const) {
      const name = side < 0 ? 'left' : 'right';
      const gait = Math.cos(phase + (side < 0 ? 0 : Math.PI));
      const swing = Math.sin(phase + (side < 0 ? 0 : Math.PI));

      const shoulder = neck.clone().addScaledVector(right, side * 0.19).addScaledVector(up, -0.04);
      const armRest = shoulder.clone().addScaledVector(up, -0.32).addScaledVector(front, 0.2 + 0.22 * running * swing * side * -1 * -side).addScaledVector(right, side * 0.06).addScaledVector(up, 0.12 * running);
      if (s.mode === 'air' || s.mode === 'path') armRest.addScaledVector(up, 0.28).addScaledVector(right, side * 0.16).addScaledVector(front, 0.1);
      armRest.addScaledVector(right, side * 0.42 * s.armSpread).addScaledVector(up, 0.26 * s.armSpread);
      const hand = this.follow(`${name}Hand`, s.contacts[`${name}Hand`], armRest, 0.28);
      const palm = hand.clone();
      const elbow = this.joint(shoulder, palm, UPPER_ARM, FOREARM + HAND * 0.5, right.clone().multiplyScalar(side * 0.7).addScaledVector(up, -1).addScaledVector(front, -0.5));
      this.bone(`${name}Upper`, shoulder, elbow, 0.05, 0.042, this.cloth);
      this.bone(`${name}Fore`, elbow, palm, 0.04, 0.03, this.skin);
      this.ball(`${name}Palm`, palm, new THREE.Vector3(0.042, 0.022, 0.085), trunk, this.skin);

      const hip = hips.clone().addScaledVector(right, side * 0.09);
      const footRest = hip.clone().addScaledVector(up, -0.72 + 0.06 * running * gait).addScaledVector(f, 0.16 - 0.3 * running * gait);
      if (s.mode !== 'ground') footRest.copy(hip).addScaledVector(up, -0.62).addScaledVector(front, side < 0 ? 0.34 : 0.18);
      const foot = this.follow(`${name}Foot`, s.contacts[`${name}Foot`], footRest, 0.2);
      const c = s.contacts[`${name}Foot`];
      const normal = c.active ? new THREE.Vector3(c.normal.x, c.normal.y, c.normal.z) : up;
      const toe = c.active && c.normal.y < 0.5 ? new THREE.Vector3(0, 1, 0) : f.clone().addScaledVector(normal, -f.dot(normal)).normalize();
      const ankle = foot.clone().addScaledVector(normal, 0.09).addScaledVector(toe, -0.12);
      const knee = this.joint(hip, ankle, THIGH, SHIN, f.clone().addScaledVector(up, 0.25).addScaledVector(r, side * 0.08));
      this.bone(`${name}Thigh`, hip, knee, 0.078, 0.056, this.cloth);
      this.bone(`${name}Shin`, knee, ankle, 0.052, 0.038, this.cloth);
      const q = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(toe.clone().cross(normal).normalize(), normal, toe.clone().negate()));
      this.ball(`${name}Shoe`, ankle.clone().addScaledVector(toe, 0.07).addScaledVector(normal, -0.045), new THREE.Vector3(0.05, 0.045, 0.145), q, this.shoe);
    }
  }

  /** Limb end: pinned while touching, reaching as a planned contact comes near, otherwise easing to rest. */
  private follow(name: string, c: Contact, rest: THREE.Vector3, reachTime: number): THREE.Vector3 {
    const mark = this.marks.get(name) as THREE.Mesh;
    mark.visible = c.active;
    const point = new THREE.Vector3(c.point.x, c.point.y, c.point.z);
    mark.position.copy(point);
    let at = this.swing.get(name);
    if (!at) {
      at = rest.clone();
      this.swing.set(name, at);
    }
    if (c.active) at.copy(point);
    else if (c.eta >= 0 && c.eta < reachTime) at.copy(rest).lerp(point, (1 - c.eta / reachTime) ** 1.5);
    else at.lerp(rest, 0.35);
    return at.clone();
  }
}
