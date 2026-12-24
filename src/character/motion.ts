/**
 * Turns simulation snapshots into a body, frame by frame. See docs/animation.md.
 *
 * Every limb has two targets: a free one (poses.ts) that moves with the trunk, and a bound one fixed to the world where
 * the simulation touches or will touch it. The time to contact blends them. When a hold ends or appears without
 * warning, the difference is carried over with its velocity, so nothing ever jumps and a hand that leaves a wall trails
 * behind the body as a real one does.
 */
import type { CollisionWorld } from '../sim/collision';
import type { Contact, PlayerSnapshot, Verb } from '../sim/contract';
import type { BodyPart } from '../sim/pursuit/contract';
import type { V3 } from '../sim/vec';
import { BODY, gait, RUN } from '../sim/tuning';
import { aperture, applyShape, Grip, LOOSE, mixShape, newShape, OPEN, RUNNING, type Shape } from './hand';
import { Carry, CarryTurn, clamp, clamp01, clampLength, DEG, drift, ease, Follow1, frame, mix, Quaternion, ramp, reject, smooth, softLimit, Sway, Vector3, wrap, X, Y, Z } from './math';
import { type Air, airArm, airLeg, arm as armPose, type ArmPose, balanceArm, carryAirArm, carryArm, type Crossing, isVault, leg as legPose, type LegPose, newArm, newLeg, PLAIN, solePitch, standArm, type Style, swingArm, swingLeg, vaultArm, vaultLeg } from './poses';
import { JOINTS, type ArmRig, jointIndex, type LegRig, PARENTS, Pose, type Rig, type Side, SIDES } from './rig';

const J = {
  root: jointIndex('root'), hips: jointIndex('hips'), spine: ['spine1', 'spine2', 'spine3'].map(jointIndex) as [number, number, number],
  chest: jointIndex('chest'), neck: jointIndex('neck'), head: jointIndex('head'), jaw: jointIndex('jaw'), eyes: [jointIndex('leftEye'), jointIndex('rightEye')] as const,
};
/** Seconds before a planned contact at which a limb sets out for it. */
const REACH = { arm: 0.36, leg: 0.3 };

/** What the hands do on top of the movement: aim, radio, guard. Filled by gestures.ts. */
export interface HandTask {
  /** 0 leaves the hand to the movement. */
  weight: number;
  wrist: Vector3;
  q: Quaternion;
  hinge: Vector3;
  shape: Shape;
}

interface LimbState {
  /** End of the limb (wrist, ankle) from its root joint under the free pose, and how fast that moves. */
  rel: Vector3;
  relV: Vector3;
  relCarry: Carry;
  relQ: Quaternion;
  relTurn: CarryTurn;
  family: string;
  /** Share of the bound target. */
  w: number;
  carry: Carry;
  turn: CarryTurn;
  /** Shown last frame, from the root of the limb. */
  shown: Vector3;
  /** Shown last frame, world space. */
  at: Vector3;
  v: Vector3;
  q: Quaternion;
  /** Axis about which knee or elbow bends. Lateral, so it never lines up with the limb the way a knee direction does. */
  hinge: Vector3;
  hingeTurn: CarryTurn;
  shownHinge: Vector3;
  /** The axis finally used last frame. */
  bend: Vector3;
  /** Travel to a hold that appeared without notice. */
  from: Vector3;
  travel: number;
  travelTime: number;
  /** Going straight from one hold to the next. */
  hop: boolean;
  touching: boolean;
  /** The place it touches, to notice when the simulation moves a hold from one tick to the next. */
  held: Vector3;
  /** Distance to the target that the limb could not cover, metres. */
  miss: number;
  /** Ankle or wrist against shin or forearm, last frame. */
  local: Quaternion;
  /** Seconds the present reach takes from setting out to touching. 0 when nothing is reached for. */
  reach: number;
  /** Last announced contact. The simulation does not repeat an announcement every tick. */
  plan: { contact: Contact; at: number; heard: number } | null;
}
interface LegState extends LimbState {
  free: LegPose;
  rig: LegRig;
  /** Where the sole was put down, relative to the contact of the simulation. */
  pin: Vector3;
  aim: Vector3;
  aimed: boolean;
  /** Normal of the ground under a foot that came down beside the simulated contact. */
  footing: { x: number; y: number; z: number } | null;
  yaw: number;
  stance: number;
  /** Seconds since this foot was set down to get up on. */
  prop: number;
  /** This stance began with a step, not from standing. */
  struck: boolean;
  /** Progress through the swing, 0 toe-off .. 1 touchdown. */
  swing: number;
  /** Seconds since a foot that the simulation still holds had to let go, −1 while it holds. */
  early: number;
}
interface ArmState extends LimbState {
  free: ArmPose;
  rig: ArmRig;
  grip: Grip;
  gripped: boolean;
  /** The shoulder was below the hold when the grip was made: fingers hook over an edge from below and press from above. */
  below: boolean;
  shape: Shape;
  swivel: Follow1;
  task: HandTask;
}

const limb = (): LimbState => ({
  rel: new Vector3(), relV: new Vector3(), relCarry: new Carry(), relQ: new Quaternion(), relTurn: new CarryTurn(), family: '', w: 0, carry: new Carry(), turn: new CarryTurn(),
  shown: new Vector3(), at: new Vector3(), v: new Vector3(), q: new Quaternion(), hinge: new Vector3(1, 0, 0), hingeTurn: new CarryTurn(), shownHinge: new Vector3(1, 0, 0), bend: new Vector3(1, 0, 0), from: new Vector3(), travel: 1, travelTime: 0.2, hop: false, touching: false, held: new Vector3(), local: new Quaternion(), miss: 0, reach: 0, plan: null,
});

/** Lever of a blow from the middle of the chest: metres to the right and up. */
const ARMS_OF: Readonly<Record<BodyPart, readonly [number, number]>> = {
  head: [0, 0.34], chest: [0.05, 0.14], belly: [0.03, -0.16], leftArm: [-0.24, 0.08], rightArm: [0.24, 0.08], leftLeg: [-0.12, -0.5], rightLeg: [0.12, -0.5],
};
const marks = { neck: new Vector3(), eye: new Vector3() };

const t1 = new Vector3();
const t2 = new Vector3();
const t3 = new Vector3();
const t4 = new Vector3();
const t5 = new Vector3();
const t6 = new Vector3();
const q1 = new Quaternion();
const q2 = new Quaternion();
const q3 = new Quaternion();
const q4 = new Quaternion();
const free = new Vector3();
const freeQ = new Quaternion();
const freeHinge = new Vector3();
const bound = new Vector3();
const boundQ = new Quaternion();
const boundHinge = new Vector3();

/** Rotation by yaw about up, pitch forward and roll to the right, all radians. */
function attitude(out: Quaternion, yaw: number, pitch: number, roll: number): Quaternion {
  return out.setFromAxisAngle(Y, yaw).multiply(q4.setFromAxisAngle(X, -pitch)).multiply(q4.setFromAxisAngle(Z, -roll));
}

/** Verbs that go on for a moment after the hands have let go. */
const HOLDS: ReadonlySet<Verb> = new Set<Verb>(['swing', 'zipline', 'underbar', 'hand-over-hand', 'ladder', 'pipe', 'hang', 'lower', 'slide']);
/** Eyes of the simulated runner over the ground, standing. */
export const RUNNER_EYE = 1.66;
/** Progress of a solved movement. Until the first step after it the verb still stands, but its phase already counts strides. */
const done = (s: PlayerSnapshot): number => (s.mode === 'path' ? s.phase : 1);
const CLIMB: ReadonlySet<Verb> = new Set<Verb>(['wall-climb', 'cat-leap', 'mantle', 'climb-up', 'hang', 'shimmy', 'corner', 'ladder', 'catch', 'mount', 'lower', 'pipe']);

export class Motion {
  readonly pose = new Pose();
  readonly legs: Record<Side, LegState>;
  readonly arms: Record<Side, ArmState>;
  /** 1 hands and fingers in full, 0 no geometry queries and fixed hand shapes, for people far away. */
  detail = 1;
  private time = 0;
  private started = false;
  private airTime = 0;
  private lastFoot: Side = 'left';
  private readonly bend = new Follow1();
  private readonly assist = [new Follow1(), new Follow1(), new Follow1()] as const;
  private readonly wanted = new Vector3();
  private readonly headTurn = [new Follow1(), new Follow1()] as const;
  private readonly loose = new Sway(13, 0.5);
  private readonly pelvisTurn = new Follow1();
  private readonly fwd = new Vector3();
  private readonly right = new Vector3();
  private readonly trunk = new Quaternion();
  private readonly travel = new Vector3();
  /** 0..1: how far the arms are carried up into the picture of whoever looks through these eyes. 0 for a body seen from outside. */
  carried = 0;
  private readonly carry = new Follow1();
  /** Lets gestures.ts and the like move a hand after the movement has had its say. */
  work: ((side: Side, shoulder: Vector3, task: HandTask) => void) | null = null;
  /** Posture on top of the simulation's: degrees of lean forward, to the right and of twist; metres lower; 0..1 on one knee. */
  readonly bias = { lean: 0, side: 0, twist: 0, sink: 0, kneel: 0, /** Follow at once instead of easing. */ direct: false };
  private readonly biased = { lean: new Follow1(), side: new Follow1(), twist: new Follow1(), sink: new Follow1(), kneel: new Follow1() };
  private readonly flinch = new Sway(15, 0.42);
  private readonly kicking = { at: new Vector3(), t: 1, side: 'right' as Side };
  /** Middle between the shoulder joints, from the chest joint. */
  private readonly between: Vector3;
  private readonly level = new Quaternion();
  private speed = 0;
  private landing = -1;
  private heard = -1;
  /** Half of the present stance in strides, as the simulation times it. */
  private stanceHalf = 0.18;
  /** Seconds since the body has been running or walking. */
  private striding = 0;
  /** Seconds until the next foot is down. */
  private nextStep = 0.2;
  /** Metres by which a running body is carried lower than the simulation's, so that the legs can reach out in front. */
  readonly sink = new Follow1();
  private readonly tall = new Follow1();
  private readonly standing = new Follow1();

  constructor(readonly rig: Rig, private readonly world: CollisionWorld, readonly style: Style = PLAIN, private readonly firstPerson = false) {
    const legState = (side: Side): LegState => ({ ...limb(), free: newLeg(), rig: rig.legs[side], pin: new Vector3(), aim: new Vector3(), aimed: false, footing: null, yaw: 0, stance: 0, prop: 0, struck: false, swing: 0, early: -1 });
    const armState = (side: Side): ArmState => ({
      ...limb(), free: newArm(), rig: rig.arms[side], grip: new Grip(rig.arms[side], rig.scale), gripped: false, below: false, shape: newShape(), swivel: new Follow1(),
      task: { weight: 0, wrist: new Vector3(), q: new Quaternion(), hinge: new Vector3(), shape: newShape() },
    });
    this.between = rig.offsets[rig.arms.left.shoulder]!.clone().add(rig.offsets[rig.arms.left.upper]!).setX(0);
    this.legs = { left: legState('left'), right: legState('right') };
    this.arms = { left: armState('left'), right: armState('right') };
  }

  /** `s` may lie between two ticks. `dt` is the displayed time since the last call. */
  update(s: PlayerSnapshot, dt: number): void {
    // A jump in space is a cut, not a motion.
    const jumped = this.started && t1.set(s.com.x, s.com.y, s.com.z).distanceTo(this.travel) > 1.5 + 25 * dt;
    if (jumped) this.reset();
    this.time += dt;
    this.fwd.set(-Math.sin(s.yaw), 0, -Math.cos(s.yaw));
    this.right.set(Math.cos(s.yaw), 0, -Math.sin(s.yaw));
    this.travel.set(s.com.x, s.com.y, s.com.z);
    this.speed = Math.hypot(s.velocity.x, s.velocity.z);
    const { leftFoot, rightFoot } = s.contacts;
    if (leftFoot.active) this.lastFoot = 'left';
    if (rightFoot.active && (!leftFoot.active || rightFoot.time < leftFoot.time)) this.lastFoot = 'right';
    this.airTime = leftFoot.active || rightFoot.active ? 0 : Math.min(leftFoot.time, rightFoot.time);
    this.striding = s.mode === 'ground' && s.cadence > 0 ? this.striding + dt : 0;
    // At a touchdown the phase tells how long this stance is going to be.
    if (s.mode === 'ground' && s.cadence > 0) {
      const foot = this.lastFoot === 'left' ? leftFoot : rightFoot;
      const at = -wrapPhase(s.phase - (this.lastFoot === 'left' ? 0 : 0.5)) + (foot.time * s.cadence) / 2;
      if (foot.active && foot.time < 0.05) this.stanceHalf = clamp(at, 0.06, 0.3);
    }
    const known = [leftFoot, rightFoot].reduce((m, c) => (!c.active && c.eta >= 0 && (m < 0 || c.eta < m) ? c.eta : m), -1);
    if (known >= 0) this.heard = this.time;
    this.nextStep = known >= 0 ? known : 0.5 / Math.max(1, s.cadence);
    this.landing = known >= 0 ? known : this.airTime > 0 && this.landing >= 0 && this.time - this.heard < 0.09 ? Math.max(0, this.landing - dt) : -1;
    this.loose.step(-s.force.x * 0.6, 9.81 - s.force.y, -s.force.z * 0.6, dt);

    this.rootVelocity.set(s.velocity.x, s.velocity.y, s.velocity.z);
    this.solveTrunk(s, dt);
    const hips = this.pose.p[J.hips]!;
    const under = this.detail > 0 || s.stature < 0.9 ? this.world.raycast({ x: hips.x, y: hips.y + 0.1, z: hips.z }, { x: 0, y: -1, z: 0 }, 1.3) : null;
    this.floor = under ? under.point.y : -Infinity;
    for (const side of SIDES) this.solveLeg(side, s, dt);
    this.wanted.set(0, 0, 0);
    this.carry.to(this.carried, 6, dt);
    for (const side of SIDES) this.solveArm(side, s, dt);
    this.started = true;
  }

  reset(): void {
    this.shown = false;
    this.started = false;
    for (const l of [this.legs.left, this.legs.right, this.arms.left, this.arms.right]) {
      l.carry.clear();
      l.relCarry.clear();
      l.family = '';
      l.touching = false;
      l.travel = 1;
      l.hop = false;
      l.w = 0;
      l.relV.set(0, 0, 0);
      l.v.set(0, 0, 0);
    }
    for (const f of [this.tall, ...Object.values(this.biased), this.bend, ...this.assist, ...this.headTurn, this.pelvisTurn]) f.reset();
  }

  /** The contact as announced, bridging the ticks in which the simulation keeps quiet about it. */
  private announced(l: LimbState, c: Contact): Contact {
    if (c.active) l.plan = null;
    else if (c.eta >= 0) l.plan = { contact: c, at: this.time + c.eta, heard: this.time };
    else if (l.plan && this.time - l.plan.heard < 0.09) return { ...l.plan.contact, eta: Math.max(0, l.plan.at - this.time) };
    else l.plan = null;
    return c;
  }

  /** Share of the way to an announced contact, 0 when it first can be reached for, 1 at the touch. */
  private onTheWay(l: LimbState, eta: number, most: number): number {
    if (eta < 0 || eta > most) {
      l.reach = 0;
      return 0;
    }
    if (l.reach === 0) l.reach = Math.max(eta, 0.05);
    // Limbs are early: they get there with a quarter of the time to spare and wait for the body.
    return ease(clamp01((1 - eta / l.reach) * 1.33));
  }

  /** From one hold straight to the next: rungs, pipes, edges. The way in between does not lead through the free pose. */
  private hopping(l: LimbState, c: Contact, held: boolean): boolean {
    if (c.active || c.eta < 0) l.hop = false;
    else if (held && c.eta > 0 && c.eta < 0.35 && this.started) {
      l.hop = true;
      l.from.copy(l.at);
      l.travel = 0;
      l.travelTime = Math.max(0.05, c.eta);
    }
    return l.hop;
  }

  /** Whether the limb was already on this very place in the last frame. */
  private holding(l: LimbState, c: Contact): boolean {
    const same = l.touching && this.sameSpot(l, c);
    l.held.set(c.point.x, c.point.y, c.point.z);
    return same;
  }
  private sameSpot(l: LimbState, c: Contact): boolean {
    return c.sliding || l.held.distanceTo(t1.set(c.point.x, c.point.y, c.point.z)) < 0.03;
  }

  // For acting.ts ------------------------------------------------------------------------------------------------

  /** Places on the body, this frame. Valid inside `work`. */
  landmarks(side: Side): { chest: Quaternion; neck: Vector3; eye: Vector3; thigh: Vector3; level: Quaternion } {
    const { p, q } = this.pose;
    const chest = q[J.chest]!;
    marks.neck.copy(this.between).applyQuaternion(chest).add(p[J.chest]!);
    marks.eye.copy(this.rig.eye).applyQuaternion(q[J.head]!).add(p[J.head]!);
    return { chest, neck: marks.neck, eye: marks.eye, thigh: p[this.rig.legs[side].thigh]!, level: this.level };
  }
  elbowOf(side: Side): Vector3 {
    return this.pose.p[this.rig.arms[side].fore]!;
  }
  kneeOf(side: Side): Vector3 {
    return this.pose.p[this.rig.legs[side].calf]!;
  }

  /** Something hits one part of the body at `impulse` m/s: the trunk turns away about its middle and swings back. */
  jolt(part: BodyPart | null, impulse: V3): void {
    const [x, y] = part ? ARMS_OF[part] : [0, 0.1];
    t1.copy(this.right).multiplyScalar(x).setY(y);
    t2.set(impulse.x, impulse.y, impulse.z);
    clampLength(t2, 5);
    t1.cross(t2).multiplyScalar(16);
    clampLength(t1, 11);
    this.flinch.hit(t1.x, t1.y, t1.z);
  }

  /** Aims the free foot at a point for a moment. */
  kick(at: V3): void {
    const { kicking, legs } = this;
    kicking.at.set(at.x, at.y, at.z);
    kicking.t = 0;
    kicking.side = legs.left.touching && !legs.right.touching ? 'right' : legs.right.touching && !legs.left.touching ? 'left' : this.lastFoot === 'left' ? 'right' : 'left';
  }

  // Trunk --------------------------------------------------------------------------------------------------------

  /** Degrees by which the spine curls forward between pelvis and chest. */
  private curl(s: PlayerSnapshot): number {
    const folded = 58 * ramp(1 - s.stature, 0.06, 0.55);
    switch (s.verb) {
      case 'roll':
        return 40 + 88 * Math.sin(Math.PI * clamp01(s.phase * 1.25));
      case 'slide':
        return 34;
      case 'hang': case 'shimmy': case 'corner': case 'ladder': case 'pipe':
        return -4;
      case 'swing': case 'underbar':
        return 14;
      case 'kong':
        return 6 + folded * 0.9;
      case 'dash-vault':
        return 26;
      default:
        return folded;
    }
  }

  private solveTrunk(s: PlayerSnapshot, dt: number): void {
    const { rig, pose, style, trunk } = this;
    const { p, q } = pose;
    const striding = s.mode === 'ground' && s.cadence > 0 ? clamp01((this.speed - 0.4) / 1.2) : 0;
    const run = ramp(this.speed, 1.8, 3);
    const w = 2 * Math.PI * s.phase;
    const amount = mix(0.55, mix(0.7, 1, ramp(this.speed, 3.5, 7)), run) * striding;

    // Hips point where the legs go: sideways and backward steps turn them out of the way of the chest.
    let turn = 0;
    if (s.mode === 'ground' && this.speed > 0.6) {
      const angle = wrap(Math.atan2(-s.velocity.x, -s.velocity.z) - s.yaw);
      turn = clamp(Math.abs(angle) > 1.75 ? wrap(angle + Math.PI) : angle, -0.8, 0.8) * 0.65 * clamp01(this.speed / 1.5);
    }
    turn = this.pelvisTurn.to(turn, 9, dt);
    // Walking turns the hip of the leg that reaches forward, running the hip of the leg that swings through.
    const hipTurn = 8 * DEG * amount * style.hipSway * mix(Math.sin(w), Math.cos(w), run);
    const drop = 4.2 * DEG * amount * style.hipSway * Math.cos(w - 0.5);
    const chestTurn = -11.5 * DEG * amount * mix(0.6 * Math.sin(w), Math.cos(w - 0.35), run);

    const curl = this.bend.to(this.curl(s) * DEG, 16, dt);
    const breath = Math.sin(this.time * mix(1.6, 4.6, s.exertion)) * mix(0.6, 1.6, s.exertion) * DEG;
    const { bias, biased } = this;
    const pace = bias.direct ? 60 : 7;
    const lean = biased.lean.to(bias.lean, pace, dt) * DEG;
    const side = biased.side.to(bias.side, 9, dt) * DEG;
    const twist = biased.twist.to(bias.twist, 9, dt) * DEG;
    biased.kneel.to(bias.kneel, 7, dt);
    const hurt = this.flinch.step(0, 0, 0, dt);
    attitude(trunk, s.yaw, s.torsoPitch + style.lean * DEG * striding + lean * 0.7, s.torsoRoll + side);
    this.level.setFromAxisAngle(Y, s.yaw + twist);
    // Nobody stands on two legs evenly: the weight wanders from one to the other, and the hip over it rises.
    const rest = this.standing.to(s.mode === 'ground' && this.speed < 0.3 && s.stature > 0.9 ? 1 : 0, 3, dt);
    const wander = drift(this.time * 0.055, style.seed);
    const slouch = rest * clamp(wander * 2.2, -1, 1);
    const pelvis = q[J.hips]!.copy(trunk).multiply(q1.setFromAxisAngle(X, curl * 0.55 - rest * (2 - 3 * style.bearing) * DEG)).multiply(q1.setFromAxisAngle(Y, turn + hipTurn + slouch * 4 * DEG)).multiply(q1.setFromAxisAngle(Z, -drop + slouch * 4.5 * DEG));
    const chest = q[J.chest]!.copy(trunk).multiply(q1.setFromAxisAngle(X, -curl * 0.45 + breath * 0.5 - lean * 0.3)).multiply(q1.setFromAxisAngle(Y, chestTurn + twist)).multiply(q1.setFromAxisAngle(Z, drop * 0.35 - slouch * 2.6 * DEG));
    // The chest gives way towards what the hands cannot quite reach.
    const [ax, ay, az] = this.assist;
    t1.set(ax.to(this.wanted.x, 17, dt), ay.to(this.wanted.y, 17, dt), az.to(this.wanted.z, 17, dt));
    const angle = t1.length();
    if (angle > 1e-5) chest.premultiply(q1.setFromAxisAngle(t1.multiplyScalar(1 / angle), angle));

    const blow = hurt.length();
    if (blow > 1e-3) {
      chest.premultiply(q1.setFromAxisAngle(t1.copy(hurt).multiplyScalar(1 / blow), blow));
      pelvis.premultiply(q1.setFromAxisAngle(t1, blow * 0.25));
    }

    // The head looks where the player looks, as far as a neck allows, and tucks in when the body goes over.
    const over = Math.sin(clamp(Math.abs(s.torsoPitch) - 1.2, 0, Math.PI * 1.6) / 1.6) * (Math.abs(s.torsoPitch) > 1.2 && s.verb === 'roll' ? 1 : 0);
    const look = this.headTurn[0].to(clamp(wrap(s.viewYaw - s.yaw), -1.25, 1.25), 26, dt);
    const nod = this.headTurn[1].to(clamp(s.viewPitch, -1.05, 1.05), 26, dt);
    const head = attitude(q[J.head]!, s.yaw + look, -nod, 0);
    // It is thrown the other way first when the chest is struck.
    if (blow > 1e-3) head.premultiply(q1.setFromAxisAngle(t1, -blow * 0.35));
    if (over > 0) head.slerp(q2.copy(trunk).multiply(q3.setFromAxisAngle(X, -0.75)), over);
    q[J.neck]!.slerpQuaternions(chest, head, 0.42);
    q[J.spine[0]]!.slerpQuaternions(pelvis, chest, 0.2);
    q[J.spine[1]]!.slerpQuaternions(pelvis, chest, 0.45);
    q[J.spine[2]]!.slerpQuaternions(pelvis, chest, 0.75);

    // Everything hangs from the eyes. A nod moves them on the neck, not the whole body under them, so most of it is left out.
    const calm = q1.slerpQuaternions(chest, head, 0.3);
    const eye = t1.copy(rig.eye).applyQuaternion(calm).add(t2.copy(rig.offsets[J.head]!).applyQuaternion(calm));
    let from = J.neck;
    while (from !== J.hips) {
      const parent = PARENTS[from]!;
      eye.add(t2.copy(rig.offsets[from]!).applyQuaternion(q[parent]!));
      from = parent;
    }
    const sink = this.sink.to(mix(0.03, mix(0.055, 0.075, ramp(this.speed, 4, 7)), run) * striding, 7, dt) + biased.sink.to(bias.sink, bias.direct ? 60 : 7, dt);
    const at = p[J.hips]!.set(s.eye.x, s.eye.y, s.eye.z);
    if (!this.firstPerson) {
      // Seen from outside, a lean moves the head and a tall person is tall.
      const com = t3.set(s.com.x, s.com.y, s.com.z);
      at.sub(com).applyQuaternion(q1.setFromAxisAngle(t2.copy(this.right), -lean * 0.8)).applyQuaternion(q1.setFromAxisAngle(t2.copy(this.fwd), side)).add(com);
      const hands = s.mode === 'hang' || s.mode === 'swing' || s.mode === 'cable' ? -0.6 : 1;
      at.y += this.tall.to((this.rig.eyeHeight - RUNNER_EYE) * hands, 6, dt);
    }
    at.y -= sink;
    at.sub(eye);
    at.addScaledVector(this.right, slouch * (this.firstPerson ? 0.012 : 0.034));
    p[J.root]!.copy(p[J.hips]!).sub(rig.offsets[J.hips]!);
    q[J.root]!.identity();
    for (const j of [...J.spine, J.chest, J.neck, J.head, J.jaw]) pose.place(rig, j);
    q[J.jaw]!.copy(head);
  }

  // Legs ---------------------------------------------------------------------------------------------------------

  private crossing(s: PlayerSnapshot, side: -1 | 1): Crossing {
    const { leftHand, rightHand } = s.contacts;
    const l = leftHand.active || leftHand.eta >= 0;
    const r = rightHand.active || rightHand.eta >= 0;
    if (l || r) this.support = l && r && s.verb !== 'lazy-vault' ? 0 : l && (!r || leftHand.eta < rightHand.eta) ? -1 : 1;
    const c = l && (!r || this.support < 0) ? leftHand : r ? rightHand : null;
    if (c) this.edge.set(c.point.x, c.point.y, c.point.z);
    const past = t1.set(s.com.x, s.com.y, s.com.z).sub(this.edge).dot(this.fwd);
    return { past, speed: this.speed, support: this.support, side, left: s.mode === 'air' ? this.landing : -1, since: this.airTime };
  }
  private support: -1 | 0 | 1 = 1;
  private readonly edge = new Vector3();

  private air(s: PlayerSnapshot, side: Side): Air {
    const { leftFoot, rightFoot } = s.contacts;
    const both = !leftFoot.active && !rightFoot.active && leftFoot.eta >= 0 && rightFoot.eta >= 0;
    return { since: this.airTime, left: this.landing, fall: -s.velocity.y, lead: side !== this.lastFoot, time: this.time, side: side === 'left' ? -1 : 1, both, speed: this.speed };
  }

  /** Free pose of a leg; returns a name that changes when the pose belongs to a different kind of movement. */
  private legPose(out: LegPose, side: Side, s: PlayerSnapshot, u: number): string {
    const sign = side === 'left' ? -1 : 1;
    if (isVault(s.verb) && s.mode !== 'ground') {
      vaultLeg(out, s.verb, this.crossing(s, sign));
      return 'vault';
    }
    const low = 1 - clamp01((s.stature - 0.4) / 0.6);
    switch (s.mode === 'air' && HOLDS.has(s.verb) ? 'jump' : s.verb) {
      case 'hang': case 'shimmy': case 'corner':
        legPose(out, 16 + sign * 5, 38 + sign * 8, 5, -12);
        return 'hang';
      case 'lower': {
        // Folded under the hips while they cross the edge or the railing on it, then down along the wall.
        const fold = ramp(done(s), 0.2, 0.36) * (1 - ramp(done(s), 0.66, 0.86));
        legPose(out, mix(16 + sign * 5, 88 + sign * 6, fold), mix(38 + sign * 8, 132, fold), mix(5, 9, fold), mix(-12, -26, fold));
        return 'hang';
      }
      case 'cat-leap': case 'catch':
        legPose(out, 62 + sign * 6, 70, 7, 8);
        return 'cat';
      case 'wall-climb': case 'mantle': case 'climb-up': case 'mount': {
        // The free knee comes up over the edge as the body rises.
        const rise = ramp(done(s), 0.35, 0.8);
        legPose(out, mix(30, side === 'right' ? 96 : 22, rise), mix(58, side === 'right' ? 104 : 42, rise), 8, -8);
        return 'climb';
      }
      case 'ladder': case 'pipe':
        legPose(out, 48, 74, 8, 4);
        return 'ladder';
      case 'slide':
        legPose(out, 60, 40, 8, -8);
        return 'slide';
      case 'roll': {
        // Tucked over the shoulder, then one foot comes under the body and the other pushes off behind it.
        const up = ramp(done(s), 0.58, 0.98);
        const lead = side !== this.lastFoot;
        legPose(out, mix(108, lead ? 44 : -10, up), mix(lead ? 118 : 100, lead ? 52 : 46, up), 8, mix(-14, lead ? 4 : -24, up));
        return 'roll';
      }
      case 'swing': case 'underbar': {
        // Legs lead the swing forward and trail on the way back.
        const along = (s.velocity.x * this.fwd.x + s.velocity.z * this.fwd.z) / 3.5;
        const forward = (s.phase - 0.5) * 2;
        legPose(out, 14 + 34 * clamp(along, -0.6, 1) + 30 * Math.max(0, forward) + sign * 3, 26 + 26 * clamp(-along, 0, 1) + 6 * sign, 4, -16);
        return 'swing';
      }
      case 'zipline': case 'hand-over-hand':
        legPose(out, 44 + sign * 4, 58 + sign * 5, 5, -10);
        return 'cable';
      case 'hard-landing': case 'back-fall':
        legPose(out, mix(72, 40, ramp(s.phase, 0.6, 1)), mix(118, 70, ramp(s.phase, 0.6, 1)), 9, -24);
        return 'down';
    }
    if (s.mode === 'wall') {
      const along = u < 1 ? u : 0.5;
      swingLeg(out, along, Math.max(4.5, this.speed));
      return 'wall';
    }
    if (s.mode === 'ground') {
      swingLeg(out, u, Math.max(0.8, this.speed));
      // A lower body needs more bend in both joints to keep the foot off the ground.
      out.thigh += 18 * low;
      out.knee += 26 * low;
      out.toe = this.style.toeOut;
      return s.verb === 'crouch' ? 'low' : 'stride';
    }
    airLeg(out, s.verb, this.air(s, side));
    return `air${s.verb}`;
  }

  private solveLeg(side: Side, s: PlayerSnapshot, dt: number): void {
    const l = this.legs[side];
    const { rig, pose } = this;
    const { rig: r } = l;
    const c = this.announced(l, s.contacts[side === 'left' ? 'leftFoot' : 'rightFoot']);
    const hip = pose.place(rig, r.thigh);
    const stride = s.mode === 'ground' && s.cadence > 0;

    // Where in the stride this leg is.
    const own = wrapPhase(s.phase - (side === 'left' ? 0 : 0.5)); // 0 is the middle of the own stance
    const half = this.stanceHalf;
    if (l.early >= 0) l.early = c.active && this.sameSpot(l, c) ? l.early + dt : -1;
    const grounded = c.active && l.early < 0;
    // The foot that left last, or had to leave early, has a whole step more to go than the other one.
    const left = c.eta >= 0 ? c.eta : this.nextStep + 1 / Math.max(1, s.cadence);
    // The swing takes as long as the other leg gives it, which changes while it lasts.
    if (grounded) l.swing = 0;
    else if (!stride) l.swing = clamp01((l.early >= 0 ? l.early : c.time) / 0.3);
    else {
      if (this.striding < dt * 1.5) l.swing = 0;
      const gone = Math.min(this.striding + 0.09, Math.max(c.active ? 0 : c.time, l.early >= 0 ? l.early : 0));
      l.swing = clamp(gone / Math.max(0.02, gone + left), l.swing, Math.min(1, l.swing + dt / 0.11));
    }
    const u = l.swing;

    // Free target ----------------------------------------------------------------------------------------------
    const family = this.legPose(l.free, side, s, u);
    const f = l.free;
    // Legs swing in an upright frame that shares only part of the trunk's lean.
    const upright = s.mode === 'ground' || s.mode === 'wall' ? 0.1 : family === 'vault' || family === 'roll' || family === 'slide' ? 0.95 : 0.55;
    const yawOnly = attitude(q2, s.yaw + this.pelvisTurn.x, 0, 0);
    const heading = q1.slerpQuaternions(yawOnly, pose.q[J.hips]!, upright);
    if (this.floor > -Infinity) this.clear(f, heading, hip, r, family === 'stride' || family === 'low' ? 0.2 : 0.07);
    const swingQ = q3.copy(heading).multiply(q4.setFromAxisAngle(X, f.thigh * DEG)).multiply(q4.setFromAxisAngle(Z, r.sign * f.out * DEG));
    const thighDir = t1.set(0, -1, 0).applyQuaternion(swingQ);
    const back = t2.set(0, 0, 1).applyQuaternion(swingQ);
    const knee = f.knee * DEG;
    l.relV.copy(l.rel);
    free.copy(thighDir).multiplyScalar(r.thighLength + r.calfLength * Math.cos(knee)).addScaledVector(back, r.calfLength * Math.sin(knee));
    freeHinge.set(-1, 0, 0).applyQuaternion(swingQ);
    freeQ.copy(heading).multiply(q4.setFromAxisAngle(Y, -r.sign * (f.toe + 3) * DEG)).multiply(q4.setFromAxisAngle(X, (f.thigh - f.knee + f.ankle) * DEG)).multiply(q4.setFromAxisAngle(Z, r.sign * f.out * 0.6 * DEG));
    this.settle(l, family, free, freeQ, dt);
    free.add(hip);
    if (!stride && !c.active && this.detail > 0) this.avoid(hip, free, 0.1);

    // Bound target ---------------------------------------------------------------------------------------------
    let w = 0;
    let contact: Contact | null = null;
    const down = c.active && l.early < 0;
    if (down) {
      w = 1;
      contact = c;
      l.stance = stride ? clamp01((own + half) / (2 * half)) : 0;
      // A foot that was standing there already has no heel strike ahead of it.
      if (!l.struck) l.stance = Math.max(l.stance, 0.35);
    } else if (c.eta >= 0 && (stride ? u > 0.4 || c.eta < 0.13 : c.eta < REACH.leg)) {
      // The curve of the swing leads the foot there; when a step comes sooner than a full swing takes, the clock does.
      w = stride ? Math.max(ease((u - 0.4) / 0.6), ease(1 - c.eta / 0.13)) : this.hopping(l, c, l.touching) ? 1 : this.onTheWay(l, c.eta, REACH.leg);
      contact = c;
    }
    // Getting up, the simulation says nothing about feet: they are set down under the hips and stay there.
    const rises = s.mode === 'down' && s.phase > 0.4 && s.stature > 0.38 && this.floor > -Infinity;
    if (!rises) l.prop = 0;
    else if (!contact) {
      if (l.prop === 0) l.aim.copy(hip).addScaledVector(this.fwd, r.sign < 0 ? 0.16 : -0.1).addScaledVector(this.right, r.sign * 0.05).setY(this.floor);
      l.prop += dt;
      l.yaw = s.yaw;
      l.aimed = true;
      Object.assign(this.ground, { x: 0, y: 1, z: 0 });
      w = ease(l.prop / 0.15);
    }
    if (!contact || down || stride) l.reach = 0;
    const wasTouching = c.active ? this.holding(l, c) : l.touching;
    l.touching = down;
    if (contact) {
      const point = t3.set(contact.point.x, contact.point.y, contact.point.z);
      if (down && !wasTouching) l.struck = stride && this.started && this.speed > 0.5;
      if (down && !wasTouching && this.started) {
        // The foot stays where it came down when that is close to where the simulation put it.
        l.pin.copy(l.aimed || l.w > 0.85 ? l.aim : point).sub(point);
        l.footing = null;
        const tight = s.supportWidth < 0.35 || contact.normal.y < 0.6;
        const most = tight ? 0.015 : l.aimed && l.w > 0.6 && this.solid(l, contact) ? 0.7 : 0.06;
        if (l.pin.length() > most) {
          l.pin.set(0, 0, 0);
          l.footing = null;
        }
        l.yaw = s.yaw + this.pelvisTurn.x;
      } else if (!down || contact.sliding) {
        l.pin.set(0, 0, 0);
        l.yaw = s.yaw + this.pelvisTurn.x;
      } else if (Math.abs(wrap(s.yaw - l.yaw)) > 0.7) l.yaw += wrap(s.yaw - l.yaw) * (1 - Math.exp(-6 * dt));
      if (down && contact.normal.y < 0.5 && s.mode !== 'wall') this.brace(l, s, hip, point);
      l.aim.copy(point).add(l.pin);
      // A step that ends somewhere else than announced: the foot is already coming down on its mark.
      l.aimed = stride && !down;
    } else if (w === 0) l.aimed = false;
    const kneel = this.biased.kneel.x;
    if (kneel > 0.01 && side === 'right' && c.active) l.aim.addScaledVector(this.fwd, -0.52 * kneel).addScaledVector(this.right, 0.03 * kneel);
    if (w > 0) this.plant(l, s, contact ? (down && l.footing) || contact.normal : this.ground, hip, down, dt);
    // A leg that has run out of length pushes off before the simulation says so. Better than dragging the toe.
    const far = bound.distanceTo(hip) > (r.thighLength + r.calfLength) * 1.01;

    const { kicking } = this;
    if (kicking.t < 1 && kicking.side === side && !down) {
      kicking.t = Math.min(1, kicking.t + dt / 0.34);
      const out = Math.min(ease(kicking.t / 0.38), smooth((1 - kicking.t) / 0.5));
      // Heel first, sole towards what it meets.
      t3.copy(kicking.at).sub(hip).normalize();
      bound.copy(kicking.at).addScaledVector(t3, -0.09);
      frame(boundQ, t5.copy(Y).addScaledVector(t3, 0.25).negate(), t3.negate()).multiply(FOOT_REST);
      boundHinge.copy(this.right).negate();
      w = Math.max(w, out);
    }
    this.blend(l, w, down && !wasTouching, wasTouching && !down, dt, stride ? 18 : 13, stride ? 2.2 : 4, (r.thighLength + r.calfLength) * 0.9995, 0.3, hip);

    if (down && wasTouching && l.travel >= 1 && !c.sliding && (t1.copy(l.aim).sub(hip).dot(this.fwd) < -0.05 || s.mode === 'ladder')) {
      // So does one whose knee would drag on the floor.
      const kneel = stride && this.pose.p[r.calf]!.y - this.floor < 0.12 && this.floor > -Infinity;
      if (far || kneel) l.early = 0;
    }

    // Bones ----------------------------------------------------------------------------------------------------
    this.steady(l, hip, dt);
    this.twoBone(hip, l.at, l.hinge, r.thighLength, r.calfLength, r.thigh, r.calf, r.thighRest, r.calfRest);
    this.joint(l, r.calf, l.touching ? 4000 : 1500, dt);
    pose.p[r.foot]!.copy(l.at);
    pose.q[r.foot]!.copy(l.q);
    pose.place(rig, r.toes);
    // Toes stay flat on the ground while the heel rises, and bend a little in the air.
    q1.copy(l.q);
    const lift = this.toes[side];
    pose.q[r.toes]!.copy(q1).multiply(q2.setFromAxisAngle(X, lift));
  }
  private readonly toes: Record<Side, number> = { left: 0, right: 0 };
  private readonly ground = { x: 0, y: 1, z: 0 };
  /** Height of what is under the hips, or −Infinity. */
  private floor = -Infinity;

  /** Feet that only steady a climbing body go where on the wall the leg is comfortably bent, not to the very spot given. */
  private brace(l: LegState, s: PlayerSnapshot, hip: Vector3, point: Vector3): void {
    const reach = (l.rig.thighLength + l.rig.calfLength) * (s.velocity.y > 0.3 ? 0.66 : 0.88);
    const side = Math.hypot(point.x + l.pin.x - hip.x, point.z + l.pin.z - hip.z);
    const lowest = hip.y - Math.sqrt(Math.max(0.04, reach * reach - side * side)) - 0.02;
    const up = lowest - point.y;
    // Once placed the foot stays, unless the leg can no longer reach it.
    if (!l.touching || l.pin.y === 0 || up - l.pin.y > 0.2) l.pin.y = clamp(up, 0, 0.55);
  }

  /** Folds a free leg as far as it takes to keep knee and foot off the floor. */
  private clear(f: LegPose, heading: Quaternion, hip: Vector3, r: LegRig, margin: number): void {
    const room = hip.y - this.floor;
    if (room > r.thighLength + r.calfLength + 0.2) return;
    // Height of a direction at an angle in the plane of the leg: that plane is spanned by these two.
    const down = t1.set(0, -1, 0).applyQuaternion(heading).y;
    const front = t2.set(0, 0, -1).applyQuaternion(heading).y;
    const y = (angle: number): number => down * Math.cos(angle * DEG) + front * Math.sin(angle * DEG);
    const knee = (thigh: number): number => room + r.thighLength * y(thigh) - margin;
    const foot = (thigh: number, bend: number): number => room + r.thighLength * y(thigh) + r.calfLength * y(thigh - bend) - 0.095 - 0.11 * Math.max(0, -Math.sin((thigh - bend + f.ankle) * DEG));
    /** Smallest change that makes `gap` positive, found between two steps so that it varies smoothly. */
    const until = (gap: (d: number) => number, most: number): number => {
      let last = gap(0);
      if (last >= 0) return 0;
      for (let d = 6; d <= most; d += 6) {
        const now = gap(d);
        if (now >= 0) return d - 6 * (now / (now - last));
        last = now;
      }
      return most;
    };
    f.thigh += until((d) => knee(f.thigh + d), 130);
    f.knee = Math.min(150, f.knee + until((d) => foot(f.thigh, f.knee + d), 110));
    if (f.knee > 149) f.thigh += until((d) => foot(f.thigh + d, 150), 60);
  }

  private isBeam(s: PlayerSnapshot): boolean {
    return s.verb === 'balance';
  }

  /** Ankle and sole on the ground, a wall or a rung at `l.aim`. */
  private plant(l: LegState, s: PlayerSnapshot, normal: { x: number; y: number; z: number }, hip: Vector3, down: boolean, dt: number): void {
    const { rig: r } = l;
    const n = t1.set(normal.x, normal.y, normal.z).normalize();
    const yaw = l.yaw - r.sign * (this.isBeam(s) ? -3 : this.style.toeOut * (this.speed > 3 ? 0.4 : 1) + (this.speed < 0.4 ? 5 : 0)) * DEG;
    const toe = t2.set(-Math.sin(yaw), 0, -Math.cos(yaw));
    const wall = n.y < 0.5;
    if (wall) {
      // Sole against the wall, toes up and a little outward.
      const run = Math.abs(toe.dot(n)) < 0.55 && s.mode === 'wall';
      toe.multiplyScalar(run ? 0.75 : 0.12).addScaledVector(Y, run ? 0.65 : 1);
    }
    reject(toe, n).normalize();
    if (wall) {
      // The lower the foot, the more it stands on its toes with the heel away from the wall.
      const steep = ramp(hip.y - l.aim.y, 0.25, 0.75) * (s.mode === 'wall' ? 0.3 : 1);
      const tip = steep * 62 * DEG;
      t5.copy(toe);
      toe.multiplyScalar(Math.cos(tip)).addScaledVector(n, -Math.sin(tip));
      n.multiplyScalar(Math.cos(tip)).addScaledVector(t5, Math.sin(tip));
    }
    // Rest axes of the foot: −Z forward, +Y up.
    const flat = frame(q1, t3.copy(toe).negate(), n).multiply(q4.copy(FOOT_REST));
    const stride = s.mode === 'ground' && s.cadence > 0;
    let pitch = 0;
    if (wall) pitch = -14 * DEG;
    else if (stride) pitch = (down ? solePitch(l.stance, this.speed) : solePitch(0, this.speed)) * DEG;
    else if (s.verb === 'slide') pitch = 20 * DEG;
    else if (this.biased.kneel.x > 0.01 && r.sign > 0) pitch = -62 * DEG * this.biased.kneel.x;
    else if (!down) pitch = -14 * DEG * clamp01(this.airTime * 5);

    const reach = r.thighLength + r.calfLength;
    const toeSide = l === this.legs.left ? 'left' : 'right';
    const joint = t4.copy(l.aim).sub(t5.copy(r.ball).sub(r.toeJoint).applyQuaternion(flat));
    // Rolls over the ball as far as the leg needs to stay on the ground.
    const ankle = (up: number): Vector3 => {
      boundQ.copy(flat).multiply(q2.setFromAxisAngle(X, up));
      if (up > 0) return bound.copy(l.aim).add(t5.copy(r.heel).sub(r.ball).applyQuaternion(flat)).sub(t6.copy(r.heel).applyQuaternion(boundQ));
      return bound.copy(joint).sub(t5.copy(r.toeJoint).applyQuaternion(boundQ));
    };
    ankle(pitch);
    // A foot in front cannot be helped by lifting its heel.
    const trailing = t5.copy(l.aim).sub(hip).dot(this.fwd) < 0.12;
    if (down && trailing && bound.distanceTo(hip) > reach * 0.992) {
      let lo = Math.min(0, pitch);
      let hi = -72 * DEG;
      if (ankle(hi).distanceTo(hip) < reach * 0.992) {
        for (let i = 0; i < 6; i++) {
          const m = (lo + hi) / 2;
          if (ankle(m).distanceTo(hip) > reach * 0.992) lo = m;
          else hi = m;
        }
      }
      pitch = hi;
      ankle(pitch);
    }
    const flex = pitch < 0 ? -pitch * 0.92 : 0;
    this.toes[toeSide] = mix(this.toes[toeSide], Math.min(flex, 58 * DEG), 1 - Math.exp(-90 * dt));
    // Knees go over the toes; deep in a squat they open outward.
    const open = r.sign * (0.06 + 0.3 * (1 - clamp01((s.stature - 0.4) / 0.6)));
    boundHinge.copy(this.right).negate().addScaledVector(this.fwd, open);
    if (!wall) boundHinge.addScaledVector(t5.crossVectors(toe, Y), -0.8);
  }

  // Arms ---------------------------------------------------------------------------------------------------------

  private armPose(out: ArmPose, shape: Shape, side: Side, s: PlayerSnapshot): string {
    const sign = side === 'left' ? -1 : 1;
    const { style, time } = this;
    if (isVault(s.verb) && s.mode !== 'ground') {
      vaultArm(out, s.verb, this.crossing(s, sign));
      mixShape(shape, LOOSE, OPEN, 0.55);
      return 'vault';
    }
    switch (s.mode === 'air' && HOLDS.has(s.verb) ? 'jump' : s.verb) {
      case 'balance':
        balanceArm(out, s.sway, s.phase, sign, time);
        mixShape(shape, LOOSE, OPEN, 0.6);
        return 'balance';
      case 'hang': case 'shimmy': case 'corner': case 'cat-leap': case 'catch': case 'ladder': case 'pipe': case 'lower':
        // In flight the hands wait in the upper half of the view, where the eyes already are.
        if (s.verb === 'cat-leap') armPose(out, mix(44, 88, ramp(done(s), 0.1, 0.55)), 12, 12, 34, 90, -30);
        else armPose(out, s.mode === 'path' && s.verb !== 'corner' ? 84 : 128, 14, 10, 46, 86, -14);
        mixShape(shape, LOOSE, OPEN, 0.55);
        return 'overhead';
      case 'wall-climb': case 'mantle': case 'climb-up': case 'mount': {
        const over = ramp(done(s), 0.4, 0.9);
        armPose(out, mix(80, 34, over), mix(12, 22, over), 14, mix(38, 66, over), 90, -28);
        mixShape(shape, LOOSE, OPEN, 0.4);
        return 'climb';
      }
      case 'swing': case 'zipline': case 'hand-over-hand': case 'underbar':
        armPose(out, 158, 8, 0, 24, 84, 0);
        mixShape(shape, LOOSE, OPEN, 0.5);
        return 'overhead';
      case 'slide':
        armPose(out, 40, 36, 20, 60, 108, -16);
        mixShape(shape, LOOSE, OPEN, 0.4);
        return 'slide';
      case 'roll': {
        const open = ramp(done(s), 0.62, 0.95);
        // Over the shoulder the arms lead the way round, bent in front of the face.
        armPose(out, mix(112, 26, open), mix(16, 22, open), 34, mix(58, 82, open), 40, -4);
        shape.set(LOOSE);
        return 'roll';
      }
      case 'hard-landing': case 'back-fall':
        armPose(out, 58, 24, 16, 64, 88, -18);
        mixShape(shape, LOOSE, OPEN, 0.3);
        return 'down';
      case 'wall-run': {
        const wallSide = s.contacts.leftFoot.active ? s.contacts.leftFoot.normal : s.contacts.rightFoot.normal;
        const away = (wallSide.x * this.right.x + wallSide.z * this.right.z) * sign > 0;
        armPose(out, away ? 24 : 44, away ? 62 : 38, 12, away ? 46 : 62, 84, -20);
        mixShape(shape, LOOSE, OPEN, 0.7);
        return 'wall';
      }
    }
    if (s.mode === 'ground') {
      const stand = standArm(armRest, time, style, sign);
      const go = clamp01((this.speed - 0.3) / 0.9);
      if (s.cadence > 0) swingArm(out, (s.phase + (side === 'left' ? 0 : 0.5)) % 1, this.speed, style);
      else Object.assign(out, stand);
      for (const k in out) out[k as keyof ArmPose] = mix(stand[k as keyof ArmPose], out[k as keyof ArmPose], go);
      mixShape(shape, LOOSE, RUNNING, ramp(this.speed, 1.8, 4) * 0.8);
      if (s.verb === 'crouch') {
        out.lift += 16;
        out.elbow += 34;
        out.out += 6;
      } else if (s.verb === 'land' || s.verb === 'stumble') {
        // Arms open to catch the balance, more for a deeper landing.
        const k = clamp01((1 - s.stature) * 2.4 + (s.verb === 'stumble' ? 0.6 : 0)) * (s.verb === 'land' ? 1 : 0.8);
        out.lift += 22 * k;
        out.out += 30 * k;
        out.elbow = mix(out.elbow, 52, k);
        out.palm = mix(out.palm, 82, k);
        mixShape(shape, shape, OPEN, 0.7 * k);
      }
      carryArm(out, this.carry.x, ramp(this.speed, 1.2, 3.5));
      return s.verb === 'land' || s.verb === 'stumble' || s.verb === 'crouch' ? s.verb : 'stride';
    }
    carryAirArm(airArm(out, s.verb, this.air(s, side)), this.carry.x);
    mixShape(shape, LOOSE, OPEN, 0.15 + 0.2 * clamp01(this.airTime * 2));
    return `air${s.verb}`;
  }

  private solveArm(side: Side, s: PlayerSnapshot, dt: number): void {
    const a = this.arms[side];
    const { rig, pose } = this;
    const { rig: r } = a;
    const c = this.announced(a, s.contacts[side === 'left' ? 'leftHand' : 'rightHand']);
    const chest = pose.q[J.chest]!;

    // Free target ----------------------------------------------------------------------------------------------
    const family = this.armPose(a.free, a.shape, side, s);
    const f = a.free;
    // Arms hang from the chest but feel gravity: on a leaning trunk they stay closer to the vertical.
    const hangs = family === 'stride' || family === 'land' || family === 'balance' || family === 'crouch' ? 0.45 : 0.15;
    const base = q1.slerpQuaternions(chest, attitude(q2, s.yaw + this.pelvisTurn.x * 0.3, 0, 0), family === 'roll' || family === 'overhead' || family === 'down' ? 0 : hangs);
    const upper = q3.copy(base).multiply(q4.setFromAxisAngle(X, f.lift * DEG)).multiply(q4.setFromAxisAngle(Z, r.sign * f.out * DEG)).multiply(q4.setFromAxisAngle(Y, r.sign * f.turn * DEG));
    const upperDir = t1.set(0, -1, 0).applyQuaternion(upper);
    const front = t2.set(0, 0, -1).applyQuaternion(upper);
    const elbow = f.elbow * DEG;
    const foreDir = t3.copy(upperDir).multiplyScalar(Math.cos(elbow)).addScaledVector(front, Math.sin(elbow));
    const medial = t4.set(-r.sign, 0, 0).applyQuaternion(upper);
    // Turning the palm down from the handshake position, then bending the wrist.
    medial.applyQuaternion(q4.setFromAxisAngle(foreDir, -r.sign * f.palm * DEG));
    const fingers = t5.copy(foreDir).multiplyScalar(Math.cos(f.wrist * DEG)).addScaledVector(medial, Math.sin(f.wrist * DEG));
    t6.crossVectors(foreDir, medial).multiplyScalar(-r.sign * Math.sin(f.thumb * DEG));
    fingers.add(t6);
    freeQ.copy(frame(q4, fingers, medial)).multiply(r.handRest);
    free.copy(upperDir).multiplyScalar(r.upperLength).addScaledVector(foreDir, r.foreLength);
    freeHinge.set(1, 0, 0).applyQuaternion(upper);
    this.settle(a, family, free, freeQ, dt);

    // Collar bone: rises with the arm and comes forward with a reach.
    const dirIn = t1.copy(a.w > 0.5 && this.started ? t2.copy(a.at).sub(pose.p[r.upper]!) : free).normalize().applyQuaternion(q2.copy(chest).invert());
    const raise = 30 * ramp(-dirIn.y < 1 ? Math.acos(clamp(-dirIn.y, -1, 1)) : 0, 0.7, 2.9) + (this.loose.x.y * 40);
    const forth = mix(17, 30, a.w) * clamp(-dirIn.z, -0.5, 1);
    pose.place(rig, r.shoulder);
    pose.q[r.shoulder]!.copy(chest).multiply(q2.setFromAxisAngle(Y, r.sign * forth * DEG)).multiply(q2.setFromAxisAngle(Z, r.sign * raise * DEG));
    const shoulder = pose.place(rig, r.upper);
    // Loose limbs lag behind a trunk that is thrown about.
    free.add(shoulder).addScaledVector(this.loose.x, family === 'stride' ? 0.35 : 0.8);
    if (!c.active && this.detail > 0) this.avoid(shoulder, free, 0.07);

    // Bound target ---------------------------------------------------------------------------------------------
    const length = (r.upperLength + r.foreLength) * 0.9985;
    let w = 0;
    const wasTouching = c.active ? this.holding(a, c) : a.touching;
    if (c.active || (c.eta >= 0 && c.eta < REACH.arm + 0.1)) {
      const moved = a.grip.point.distanceTo(t1.set(c.point.x, c.point.y, c.point.z)) > 0.004;
      const under = CLIMB.has(s.verb) || s.verb === 'swing' || s.verb === 'zipline' || s.verb === 'underbar' || s.verb === 'hand-over-hand';
      const below = shoulder.y < c.point.y - 0.1;
      const letDown = a.gripped && a.touching && c.active && a.grip.kind === 'press' && under && below && !a.below;
      if (letDown) {
        a.from.copy(a.at);
        a.travel = 0;
        a.travelTime = 0.18;
        a.hop = true;
      }
      // Planned before the body had turned round, the grip is made anew where the palm really arrives.
      const turned = s.verb === 'lower' && c.active && !a.touching;
      if (!a.gripped || letDown || turned || (moved && !c.sliding)) {
        a.below = below;
        // The arm that will hold comes from where the shoulder is by then.
        t2.copy(shoulder);
        if (c.eta > 0) t2.addScaledVector(t3.set(s.velocity.x, s.velocity.y, s.velocity.z), c.eta);
        a.grip.plan(this.world, c.point, c.normal, t2, this.fwd, under);
        a.gripped = true;
        if (c.active && this.detail > 0) a.grip.refine(this.world, true);
      } else if (moved) a.grip.shift(t1);
      if (this.detail > 0) a.grip.refine(this.world, c.active);
      w = c.active || this.hopping(a, c, wasTouching) ? 1 : this.onTheWay(a, c.eta, REACH.arm);
      a.grip.place(shoulder, bound, boundQ);
      if (!c.active) {
        // Comes in from above the surface and only then presses.
        bound.addScaledVector(a.grip.normal, 0.05 * (1 - w) + 0.1 * ease(clamp01(c.eta / 0.12)));
      }
      // Elbows out and back when pressing, down when hanging.
      t2.copy(this.right).multiplyScalar(r.sign * (under ? 0.45 : 0.8)).addScaledVector(Y, under ? -1 : -0.35).addScaledVector(this.fwd, under ? 0.05 : -0.6);
      boundHinge.crossVectors(t2, t1.copy(bound).sub(shoulder).normalize());
    } else a.gripped = false;
    a.touching = c.active;
    if (c.active || c.eta < 0) a.reach = 0;
    const held = a.shape;
    if (w > 0) {
      const spread = aperture(w);
      mixShape(held, held, OPEN, spread);
      mixShape(held, held, a.grip.shape, c.active ? ramp(c.time, -0.02, 0.05) : ramp(w, 0.82, 1) * 0.8);
    }
    this.blend(a, w, c.active && !wasTouching, wasTouching && !c.active, dt, 11, 6, length, 0.14, shoulder);

    // Hands with a job of their own.
    const { task } = a;
    this.work?.(side, shoulder, task);
    if (task.weight > 0) {
      const k = task.weight;
      a.at.lerp(softLimit(t1.copy(task.wrist).sub(shoulder), length, 0.96).add(shoulder), k);
      a.q.slerp(task.q, k);
      a.hinge.lerp(task.hinge, k);
      mixShape(held, held, task.shape, k);
    }

    // What is missing pulls the chest along for the next frame.
    if (w > 0.3) {
      const gap = t1.copy(bound).sub(shoulder);
      const short = gap.length() - length * 0.965;
      if (short > 0) {
        gap.normalize().multiplyScalar(short * w);
        t2.copy(shoulder).sub(pose.p[J.neck]!);
        this.wanted.add(t3.crossVectors(t2, gap).multiplyScalar(1 / Math.max(0.02, t2.lengthSq())));
        softLimit(this.wanted, 0.6, 0.5);
      }
    }
    this.elbow(a, shoulder, dt);
    this.steady(a, shoulder, dt);
    this.twoBone(shoulder, a.at, a.hinge, r.upperLength, r.foreLength, r.upper, r.fore, r.upperRest, r.foreRest);
    this.peel(a, c.active);
    this.joint(a, r.fore, 2000, dt);
    pose.p[r.hand]!.copy(a.at);
    pose.q[r.hand]!.copy(a.q);
    applyShape(pose, r, held);
  }

  /** Turns the elbow about the line from shoulder to wrist to where the wrist has the least to bend and twist. */
  private elbow(a: ArmState, shoulder: Vector3, dt: number): void {
    const { rig: r } = a;
    const axis = t1.copy(a.at).sub(shoulder);
    const d = clamp(axis.length(), 0.05, (r.upperLength + r.foreLength) * 0.9995);
    axis.normalize();
    const pole = t2.crossVectors(axis, a.hinge);
    if (pole.lengthSq() < 1e-4) return;
    pole.normalize();
    const side = t3.crossVectors(axis, pole);
    const cos = (r.upperLength ** 2 + d * d - r.foreLength ** 2) / (2 * r.upperLength * d);
    const h = r.upperLength * Math.sqrt(Math.max(0, 1 - cos * cos));
    const x = r.upperLength * cos;
    const fingers = t4.copy(r.fingers).applyQuaternion(a.q);
    const palm = t5.copy(r.palm).applyQuaternion(a.q);
    let best = 0;
    for (let i = 0; i < 9; i++) {
      const angle = (i - 4) * SWIVEL;
      const ex = pole.x * Math.cos(angle) + side.x * Math.sin(angle);
      const ey = pole.y * Math.cos(angle) + side.y * Math.sin(angle);
      const ez = pole.z * Math.cos(angle) + side.z * Math.sin(angle);
      // Forearm from the elbow, and the direction the palm faces with the forearm in its middle position.
      const fx = axis.x * (d - x) - ex * h;
      const fy = axis.y * (d - x) - ey * h;
      const fz = axis.z * (d - x) - ez * h;
      const fl = Math.hypot(fx, fy, fz);
      const bend = Math.acos(clamp((fx * fingers.x + fy * fingers.y + fz * fingers.z) / fl, -1, 1));
      // hinge = pole × axis; the neutral palm faces along it (left) or against it (right).
      const hx = ey * axis.z - ez * axis.y;
      const hy = ez * axis.x - ex * axis.z;
      const hz = ex * axis.y - ey * axis.x;
      const twist = Math.acos(clamp(-r.sign * (hx * palm.x + hy * palm.y + hz * palm.z), -1, 1));
      costs[i] = angle * angle * 0.5 + Math.max(0, bend - 0.75) ** 2 * 3 + Math.max(0, twist - 1.2) ** 2 * 3 + twist * twist * 0.08;
      if (costs[i]! < costs[best]!) best = i;
    }
    // Between the samples, so that the elbow does not jump from one to the next.
    const [l, m, n] = [costs[Math.max(0, best - 1)]!, costs[best]!, costs[Math.min(8, best + 1)]!];
    const between = l + n - 2 * m > 1e-9 ? clamp((l - n) / (2 * (l + n - 2 * m)), -0.5, 0.5) : 0;
    const turn = a.swivel.to((best - 4 + between) * SWIVEL, 13, dt);
    pole.multiplyScalar(Math.cos(turn)).addScaledVector(side, Math.sin(turn));
    a.hinge.crossVectors(pole, axis);
  }

  /** A wrist bends back by about 80 degrees. Beyond that the heel of the palm comes up and the fingers stay down. */
  private peel(a: ArmState, down: boolean): void {
    if (!down || a.grip.kind !== 'press') return;
    const { rig: r } = a;
    const fore = t1.copy(a.at).sub(this.pose.p[r.fore]!).normalize();
    const fingers = t2.copy(r.fingers).applyQuaternion(a.q);
    const palm = t3.copy(r.palm).applyQuaternion(a.q);
    const back = Math.atan2(fore.dot(palm), fore.dot(fingers));
    const over = back - 80 * DEG;
    if (over <= 0) return;
    const turn = Math.min(over, 55 * DEG);
    const axis = t4.crossVectors(fingers, palm).normalize();
    const knuckle = t5.copy(r.knuckle).applyQuaternion(a.q).add(a.at);
    a.q.premultiply(q1.setFromAxisAngle(axis, turn));
    a.at.copy(knuckle).sub(t6.copy(r.knuckle).applyQuaternion(a.q));
    for (let f = 1; f < 5; f++) a.shape[f * 3] = a.shape[f * 3]! - turn / DEG;
  }

  // Shared -------------------------------------------------------------------------------------------------------

  /** Keeps a free pose continuous when the kind of movement changes. Works on the limb's end relative to its root. */
  private settle(l: LimbState, family: string, rel: Vector3, q: Quaternion, dt: number): void {
    if (this.started && family !== l.family) {
      t6.copy(l.rel).addScaledVector(l.relV, dt).sub(rel);
      // Off a wall the arm has nothing more to do there.
      l.relCarry.start(t6, clampLength(l.relV, 2.5), l.family === 'wall' ? 20 : 11);
      l.relTurn.start(q4.copy(l.relQ).multiply(q2.copy(q).invert()), 0.3);
    }
    l.family = family;
    rel.add(l.relCarry.step(dt));
    q.premultiply(l.relTurn.step(dt));
    if (dt > 0) {
      t6.copy(rel).sub(l.rel).multiplyScalar(1 / dt);
      if (this.started) l.relV.copy(t6);
      else l.relV.set(0, 0, 0);
    }
    l.rel.copy(rel);
    l.relQ.copy(q);
  }

  /** Mixes the free and the bound target into what is shown, with momentum across sudden changes. */
  private blend(l: LimbState, w: number, landed: boolean, left: boolean, dt: number, omega: number, carried: number, length: number, shortest: number, root: Vector3): void {
    const before = l.w;
    l.w = w;
    if (w > 0) {
      // Out of reach the limb stretches towards the place and lets it come.
      bound.sub(root);
      if (landed || l.touching) {
        l.miss = Math.max(0, bound.length() - length);
        if (l.miss > 0) bound.setLength(length);
      } else softLimit(bound, length, mix(0.82, 0.985, w));
      bound.add(root);
    } else l.miss = 0;

    const target = t1.copy(free).lerp(bound, w);
    const turn = q1.copy(freeQ);
    if (w > 0) turn.slerp(boundQ, w);
    const hinge = t2.copy(freeHinge).normalize();
    if (w > 0) hinge.multiplyScalar(1 - w).addScaledVector(boundHinge.normalize(), w);

    if (this.started && landed && before > 0.55 && l.at.distanceTo(target) < 0.35) {
      // It was on its way and only the last bit is missing: closes it in a few hundredths of a second.
      l.travel = 1;
      l.carry.start(t3.copy(l.at).sub(target), t4.set(0, 0, 0), l.at.distanceTo(target) < 0.15 ? 50 : 34);
      l.turn.start(q2.copy(l.q).multiply(q3.copy(turn).invert()), 0.06);
    } else if (this.started && landed && l.at.distanceTo(target) > 0.03) {
      // A hold nobody announced: the limb still has to get there.
      l.from.copy(l.at);
      l.travel = 0;
      const far = l.at.distanceTo(target);
      l.travelTime = clamp(0.05 + far * 0.42, 0.06, 0.26);
      l.turn.start(q2.copy(l.q).multiply(q3.copy(turn).invert()), l.travelTime);
      l.carry.clear();
    } else if (this.started && ((left && w < 0.5) || (before - w > 0.25 && !l.touching))) {
      // Takes the speed over the ground along into the free motion.
      t3.copy(l.at).addScaledVector(l.v, dt).sub(target);
      t4.copy(l.v).sub(l.relV).sub(this.rootVelocity);
      l.carry.start(t3, clampLength(t4, carried), omega);
      l.turn.start(q2.copy(l.q).multiply(q3.copy(turn).invert()), 0.24);
    }
    if (l.hop && l.travel === 0) l.turn.start(q2.copy(l.q).multiply(q3.copy(turn).invert()), l.travelTime);
    if (l.travel < 1) {
      l.travel = Math.min(1, l.travel + dt / l.travelTime);
      const k = ease(l.travel);
      const far = l.from.distanceTo(target);
      target.lerpVectors(l.from, target, k);
      target.addScaledVector(Y, Math.min(0.07, far * 0.25) * Math.sin(Math.PI * k));
    }
    target.add(l.carry.step(dt));
    turn.premultiply(l.turn.step(dt));
    // Relative to its root a limb is neither longer than its bones nor faster than a sprinter's foot, nor folded flat.
    target.sub(root);
    if (target.length() < shortest) target.setLength(shortest);
    if (this.started && dt > 0 && (w < 1 || !l.touching || l.travel < 1)) {
      const step = t3.copy(target).sub(l.shown);
      const most = 11 * dt;
      if (step.length() > most) target.copy(l.shown).add(step.setLength(most));
    }
    if (target.length() > length) target.setLength(length);
    else if (target.length() < shortest) target.setLength(shortest);
    l.shown.copy(target);
    target.add(root);
    if (dt > 0 && this.started) l.v.copy(target).sub(l.at).multiplyScalar(1 / dt);
    l.at.copy(target);
    l.q.copy(turn);
    if (hinge.lengthSq() < 0.01) hinge.copy(l.hinge);
    hinge.normalize();
    // A bend axis that turns by more than a joint can in one frame belongs to a new hold or a new movement.
    if (this.started && hinge.dot(l.shownHinge) < 0.9) l.hingeTurn.start(q2.setFromUnitVectors(hinge, l.shownHinge), 0.26);
    l.hinge.copy(hinge.applyQuaternion(l.hingeTurn.step(dt)));
    l.shownHinge.copy(l.hinge);
  }
  private readonly rootVelocity = new Vector3();

  /** Whether the foot has real ground where it is about to come down. Then it stays there, whatever spot the simulation chose. */
  private solid(l: LegState, c: Contact): boolean {
    const hit = this.world.raycast({ x: l.aim.x, y: l.aim.y + 0.2, z: l.aim.z }, { x: 0, y: -1, z: 0 }, 0.3);
    if (!hit || hit.face.y < 0.75 || Math.abs(hit.point.y - l.aim.y) > 0.02 || Math.abs(hit.point.y - c.point.y) > 0.3) return false;
    l.footing = { x: hit.face.x, y: hit.face.y, z: hit.face.z };
    return true;
  }

  /** Limits how fast knee or elbow turns about the line from the root to the end of the limb. */
  private steady(l: LimbState, root: Vector3, dt: number): void {
    const axis = t1.copy(l.at).sub(root).normalize();
    const now = reject(t2.copy(l.hinge), axis);
    const was = reject(t3.copy(l.bend), axis);
    if (now.lengthSq() < 1e-4) now.copy(was);
    if (now.lengthSq() < 1e-6) return;
    now.normalize();
    if (this.started && was.lengthSq() > 0.02) {
      was.normalize();
      const angle = Math.atan2(t4.crossVectors(was, now).dot(axis), was.dot(now));
      const most = 1000 * DEG * dt;
      if (Math.abs(angle) > most) now.copy(was).applyQuaternion(q1.setFromAxisAngle(axis, Math.sign(angle) * most));
    }
    l.hinge.copy(now);
    l.bend.copy(now);
  }

  /** Turns ankle or wrist no faster than a person can, degrees per second. */
  private joint(l: LimbState, parent: number, fastest: number, dt: number): void {
    const bone = this.pose.q[parent]!;
    const local = q1.copy(bone).invert().multiply(l.q);
    const angle = l.local.angleTo(local);
    const most = fastest * DEG * dt;
    if (this.started && dt > 0 && angle > most) local.copy(l.local.slerp(q2.copy(local), most / angle));
    l.local.copy(local);
    l.q.copy(bone).multiply(local);
  }

  /** Keeps a free hand or foot on this side of walls and floors. */
  private avoid(root: Vector3, end: Vector3, margin: number): void {
    const dir = t6.copy(end).sub(root);
    const far = dir.length();
    if (far < 0.05) return;
    dir.multiplyScalar(1 / far);
    const hit = this.world.raycast(root, dir, far + margin);
    if (!hit) return;
    // Slides along the surface at the margin instead of stopping dead.
    const n = hit.face;
    const deep = (end.x - hit.point.x) * n.x + (end.y - hit.point.y) * n.y + (end.z - hit.point.z) * n.z;
    if (deep < margin) end.add(t6.set(n.x, n.y, n.z).multiplyScalar(margin - deep));
  }

  /** Places both bones of a limb whose end is at `end`, bent about `bend`. */
  private twoBone(root: Vector3, end: Vector3, bend: Vector3, l1: number, l2: number, first: number, second: number, rest1: Quaternion, rest2: Quaternion): void {
    const { p, q } = this.pose;
    const axis = t1.copy(end).sub(root);
    const d = clamp(axis.length(), Math.abs(l1 - l2) + 0.02, (l1 + l2) * 0.99995);
    axis.normalize();
    const side = t2.crossVectors(axis, bend);
    if (side.lengthSq() < 1e-8) reject(side.set(0, 0, -1), axis);
    side.normalize();
    const cos = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d);
    const sin = Math.sqrt(Math.max(0, 1 - cos * cos));
    const middle = t3.copy(root).addScaledVector(axis, l1 * cos).addScaledVector(side, l1 * sin);
    const hinge = t4.crossVectors(side, axis);
    p[first]!.copy(root);
    frame(q[first]!, t5.copy(middle).sub(root), hinge).multiply(rest1);
    p[second]!.copy(middle);
    frame(q[second]!, t5.copy(end).sub(middle), hinge).multiply(rest2);
  }

  /** Local rotations of every joint that is not a finger. Roll joints are left to the character. */
  localise(dt = 0): void {
    const { q, local } = this.pose;
    for (const j of BODY_JOINTS) {
      const to = local[j]!.copy(q[PARENTS[j]!]!).invert().multiply(q[j]!);
      const last = this.last[j]!;
      const pace = PACE.get(j);
      // Whatever a plan asks for from one frame to the next, a joint gets there no faster than a person's does.
      if (pace !== undefined && this.shown && dt > 0) {
        const angle = last.angleTo(to);
        if (angle > pace * dt) to.copy(last.slerp(to, (pace * dt) / angle));
      }
      last.copy(to);
    }
    this.shown = true;
  }
  /** Rotations as they were last shown. */
  private readonly last = JOINTS.map(() => new Quaternion());
  private shown = false;
}

/** To −0.5 .. 0.5. */
const wrapPhase = (x: number): number => x - Math.round(x);
const armRest = newArm();
/** Step between the elbow positions that are compared, radians. */
const SWIVEL = 0.26;
const costs = new Float64Array(9);
/** Rest foot: its x axis (from `frame`) is model +Z, its y axis model +Y. */
const FOOT_REST = frame(new Quaternion(), Z, Y).invert();
const BODY_JOINTS = ['hips', 'spine1', 'spine2', 'spine3', 'chest', 'neck', 'head',
  ...SIDES.flatMap((s) => ['Shoulder', 'UpperArm', 'Forearm', 'Hand', 'Thigh', 'Calf', 'Foot', 'Toes'].map((n) => s + n))].map(jointIndex);
/** Radians a second. Sprinting reaches 14 in the hip, 21 in the knee, 19 in the ankle. */
const PACE: ReadonlyMap<number, number> = new Map([
  ...['spine1', 'spine2', 'spine3', 'chest', 'neck', 'head'].map((n) => [n, 9] as const),
  ...SIDES.flatMap((s) => ([['Shoulder', 9], ['UpperArm', 20], ['Forearm', 26], ['Hand', 24], ['Thigh', 19], ['Calf', 27], ['Foot', 24], ['Toes', 24]] as const).map(([n, v]) => [s + n, v] as const)),
].map(([n, v]) => [jointIndex(n), v]));
export { J as TRUNK };
