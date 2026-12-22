/**
 * The rescue helicopter as one object: rotors as the shutter sees them, doors, skids under load, live instruments.
 *
 *   const heli = await Gaivota.load(loader, flow);
 *   heli.pose(snapshot.helicopter);          // place and attitude, as src/game/helicopter.ts flies it
 *   heli.update(dt, { speed: 1, load });     // once per frame, after pose()
 *   heli.door('l', 1);
 */
import * as THREE from 'three/webgpu';
import type { ClearItem } from '../render/clear';
import type { FlowRenderer } from '../render/renderer';
import type { HeroLoader, HeroProp } from './hero';

interface RotorInfo {
  pivot: [number, number, number];
  axis: [number, number, number];
  blades: number;
  radius: number;
  chord: number;
  root: number;
  tip_band: number;
  cone: number;
  droop?: number;
  /** rad/s in flight. */
  speed: number;
}

interface Rotor {
  info: RotorInfo;
  node: THREE.Object3D;
  /** Everything that disappears when the disc takes over. */
  solid: THREE.Object3D[];
  disc: ClearItem;
  holder: THREE.Object3D;
  angle: number;
}

export interface Flight {
  /** Rotor speed as a share of flight speed, 0..1. */
  speed: number;
  /** 0..1, how hard the rotor works: coning. */
  load: number;
  /** 0 hanging free .. 1 standing with full weight on the skids. */
  weight: number;
}

/** What the instruments show. Units are those printed on the faces. */
export interface Readings {
  airspeed: number;
  altitude: number;
  climb: number;
  heading: number;
  pitch: number;
  roll: number;
  torque: number;
  fuel: number;
}

const UP = new THREE.Vector3(0, 1, 0);

export class Gaivota {
  readonly group: THREE.Group;
  private readonly main: Rotor;
  private readonly tail: Rotor;
  private readonly doors: Record<'r' | 'l', number> = { r: 0, l: 0 };

  constructor(readonly prop: HeroProp, private readonly flow: FlowRenderer) {
    this.group = prop.group;
    this.group.rotation.order = 'YXZ';
    const blades = [0, 1, 2, 3].map((i) => prop.node(`blade_${i}`));
    this.main = this.rotor('rotor', blades, new THREE.Color(0.036, 0.037, 0.039));
    this.tail = this.rotor('tail_rotor', [], new THREE.Color(0.036, 0.037, 0.039));
  }

  static async load(loader: HeroLoader, flow: FlowRenderer): Promise<Gaivota> {
    return new Gaivota(await loader.load('gaivota'), flow);
  }

  private rotor(name: string, solid: THREE.Object3D[], colour: THREE.Color): Rotor {
    const info = this.prop.info.nodes[name] as unknown as RotorInfo;
    const node = this.prop.node(name);
    const across = name === 'tail_rotor';
    // A shallow cone of rings. The shader draws the blades on it.
    const rings = 10;
    const sides = 48;
    const g = new THREE.BufferGeometry();
    const p: number[] = [];
    const n: number[] = [];
    const uv: number[] = [];
    const idx: number[] = [];
    for (let i = 0; i <= rings; i++) for (let j = 0; j <= sides; j++) {
      const r = info.radius * 1.01 * (0.05 + 0.95 * (i / rings));
      const a = (j / sides) * 2 * Math.PI;
      const h = r * Math.tan(info.cone);
      if (across) p.push(h, r * Math.sin(a), r * Math.cos(a));
      else p.push(r * Math.cos(a), h, -r * Math.sin(a));
      if (across) n.push(-1, 0, 0);
      else n.push(-Math.sin(info.cone) * Math.cos(a), Math.cos(info.cone), Math.sin(info.cone) * Math.sin(a));
      uv.push(j / sides, i / rings);
      if (i < rings && j < sides) {
        const k = i * (sides + 1) + j;
        idx.push(k, k + 1, k + sides + 2, k, k + sides + 2, k + sides + 1);
      }
    }
    g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(n, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial());
    mesh.layers.disableAll();
    const holder = new THREE.Object3D();
    holder.position.copy(node.position);
    if (!across) holder.quaternion.setFromUnitVectors(UP, new THREE.Vector3(...info.axis));
    holder.add(mesh);
    node.parent!.add(holder);
    const disc = this.flow.clear.add(mesh, 'rotor', [
      0, 0, info.blades, info.chord,
      info.radius, info.root, info.tip_band, 1,
      colour.r, colour.g, colour.b, across ? 1 : 0,
      0.70, 0.157, 0.011, 0,
    ]);
    return { info, node, solid: solid.length ? solid : [node], disc, holder, angle: 0 };
  }

  pose(s: { position: { x: number; y: number; z: number }; yaw: number; pitch: number; roll: number }): void {
    this.group.position.set(s.position.x, s.position.y, s.position.z);
    this.group.rotation.set(s.pitch, s.yaw, s.roll);
  }

  update(dt: number, f: Flight): void {
    const open = this.flow.optics.shutter || 1 / 480;
    for (const r of [this.main, this.tail]) {
      const w = r.info.speed * f.speed;
      r.angle = (r.angle + w * dt) % (2 * Math.PI);
      const swept = w * open;
      // Below a third of a chord of travel the turning mesh itself is right.
      const blurred = swept * r.info.radius > r.info.chord * 0.33;
      r.holder.visible = blurred;
      for (const s of r.solid) s.visible = !blurred;
      const a = r.disc.params;
      a[0] = r === this.tail ? Math.PI / 2 - r.angle : r.angle;
      a[1] = swept;
      if (r === this.main || !blurred) r.node.quaternion.setFromAxisAngle(new THREE.Vector3(...r.info.axis), r.angle);
    }
    // At rest the blades hang; lift and speed raise them into a cone.
    const flap = THREE.MathUtils.lerp(this.main.info.droop ?? 0, this.main.info.cone * (0.5 + 0.7 * f.load), Math.min(1, f.speed * f.speed));
    for (let i = 0; i < this.main.info.blades; i++) this.prop.turn(`blade_${i}`, flap);
    for (const side of ['r', 'l'] as const) {
      const [free, full] = this.prop.info.nodes[`skid_${side}`]!.range!;
      this.prop.turn(`skid_${side}`, THREE.MathUtils.lerp(free, full * 0.4, f.weight));
    }
  }

  /** 0 closed .. 1 open. The door first moves out of its frame, then aft along the rails. */
  door(side: 'r' | 'l', share: number): void {
    this.doors[side] = share;
    const name = `door_slide_${side}`;
    this.prop.slide(name, Math.max(0, share - 0.06) / 0.94);
    const out = (this.prop.info.nodes[name] as unknown as { out: [number, number, number] }).out;
    this.prop.node(name).position.x += out[0] * Math.min(1, share / 0.06);
  }

  /** Swings a crew door, 0..1. */
  crewDoor(side: 'r' | 'l', share: number): void {
    const n = `door_crew_${side}`;
    this.prop.turn(n, this.prop.info.nodes[n]!.range![1] * share);
  }

  /** Points a needle at a value printed on its face. */
  needle(name: string, value: number): void {
    const scale = (this.prop.info.nodes[name] as unknown as { scale?: [number, number][] } | undefined)?.scale;
    if (!scale) throw new Error(`"${name}" is not a needle`);
    let i = 1;
    while (i < scale.length - 1 && value > scale[i]![0]) i++;
    const [a, b] = [scale[i - 1]!, scale[i]!];
    this.prop.turn(name, a[1] + ((value - a[0]) / (b[0] - a[0])) * (b[1] - a[1]));
  }

  instruments(r: Readings, f: Flight): void {
    this.needle('needle_airspeed', r.airspeed);
    this.needle('needle_altitude_100', (r.altitude / 100) % 10);
    this.needle('needle_altitude_1000', (r.altitude / 1000) % 10);
    this.needle('needle_climb', THREE.MathUtils.clamp(r.climb / 100, -20, 20));
    this.needle('compass', ((r.heading % 360) + 360) % 360);
    this.needle('horizon', -r.roll);
    this.needle('needle_torque_1', r.torque);
    this.needle('needle_torque_2', r.torque - 1.5);
    this.needle('needle_rotor', 101 * f.speed);
    this.needle('needle_n2', 100.4 * f.speed);
    this.needle('needle_fuel', r.fuel / 100);
    for (const [name, v] of [['needle_tot_1', 5.1 + r.torque * 0.022], ['needle_tot_2', 5.2 + r.torque * 0.022], ['needle_n1_1', 66 + r.torque * 0.31], ['needle_n1_2', 65 + r.torque * 0.31], ['needle_oil_1', 4.1], ['needle_oil_2', 4.3], ['needle_xmsn', 74]] as const) this.needle(name, v * Math.min(1, f.speed * 1.02));
  }

  /** Beacon, navigation and strobe lights by the clock; the cabin lamp and screen as set. */
  lights(time: number, on = true): void {
    const k = on ? 1 : 0;
    const beat = time % 1.1;
    this.prop.lamp('beacon', k * (beat < 0.09 ? 14 : 0.02), 0xff2010);
    this.prop.lamp('strobe', k * (beat > 0.5 && beat < 0.54 ? 60 : 0), 0xffffff);
    this.prop.lamp('nav_l', k * 1.6, 0xff2010);
    this.prop.lamp('nav_r', k * 1.6, 0x20ff60);
    this.prop.lamp('landing', k * 5, 0xfff2dc);
    this.prop.lamp('map', k * 0.42);
  }
}
