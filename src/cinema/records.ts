/** Shots 5 to 10 of the introduction: hands and a film can, the stair, the roof door, and the runner's first breath of play. */
import * as THREE from 'three/webgpu';
import { CAN, FIST, KEY, LOOSE, mixShape, newShape, OPEN } from '../character/hand';
import { headOf } from '../game/options';
import type { Set } from '../game/stage';
import type { HeroLoader } from '../props/hero';
import { ASSIST, DT } from '../sim/contract';
import { loadSettings } from '../ui/settings';
import { v3 } from '../sim/vec';
import { type Beats, climb } from './annex';
import type { Door } from './door';
import type { Act, Moment, Shot } from './film';
import { along, type Keys } from './operator';
import { hang, type HandKey, held, type Hold, inPalm, Person, standing, tip } from './people';
import { from, type Places } from './places';

/** Smoke out of a flue: burnt paper on a still day. Goes on in every shot that lists it. */
class Smoke implements Act {
  private owed = 0;
  private puffs = 0;
  constructor(private readonly set: Set, private readonly at: { x: number; y: number; z: number }) {}
  reset(): void {}
  /** The plume is there at once: every puff is born somewhere along it, larger and further downwind the higher it is. */
  update(_t: number, dt: number): void {
    this.owed += dt;
    for (; this.owed > 0.04; this.owed -= 0.04) {
      const h = 6.5 * (this.puffs++ * 0.618 % 1) ** 1.4;
      this.set.flow.effects.spawn({ kind: 'smoke', pos: [this.at.x + 0.05 * h * h, this.at.y + 0.1 + h, this.at.z], normal: [0.3, 1, 0.05], strength: 2.4 + h * 0.5, color: [0.09, 0.087, 0.084] });
    }
  }
}

/** The grip of a coin or a spool from above: finger tips on a rim. */
const RIM = mixShape(newShape(), CAN, LOOSE, 0.35);
const PINCH = mixShape(newShape(), KEY, OPEN, 0.45);

export interface Records {
  shots: Shot[];
  moments: Moment[];
  /** Puts the run where shot 9 begins, if the film was left before that. */
  takeOverOnce(): void;
  /** Lets the runner come out of the door unseen, up to a time of the film, for a skip that lands there. */
  comeOut(until: number): void;
  /** Gives everything back to play. */
  release(): void;
}

export async function records(set: Set, loader: HeroLoader, places: Places, beats: Beats, door: Door, words: { boiler: number; names: number; dry: number; begin: number }): Promise<Records> {
  const { me, world } = set;
  const [cabinet, can, lid, radio] = await Promise.all([loader.load('cabinet'), loader.load('can'), loader.load('can'), loader.load('radio')]);
  const { left, right } = me.motion.rig.arms;

  // Shot 5 ---------------------------------------------------------------------------------------------------------------
  const { annex_drawer: window } = places;
  const T = (t: number): number => t - words.begin;
  const place = from(window, 0, 0, 0.3);
  cabinet.group.position.set(place.x, place.y, place.z);
  cabinet.group.rotation.y = window.yaw + Math.PI;
  cabinet.slide('drawer', 0.55);
  const stand = standing(world, from(window, 0, 0, -1.08), window.yaw);
  // In front of the eyes: right, up, forward. Raised, as one raises what one wants to see.
  const D = 0.43;
  const low = -0.062;
  const eyes = (at: Hold['at'], fingers: Hold['fingers'], palm: Hold['palm'], shape: Hold['shape'], elbow?: Hold['elbow']): Hold => ({ at, fingers, palm, shape, from: 'eyes', ...(elbow && { elbow }) });
  const cup = eyes([-0.025, low - 0.035, D], [0.86, 0.05, 0.5], [0, 1, 0.05], CAN, [-0.7, -0.9, -0.2]);
  const press = T(words.boiler) + 2.2;
  const turn = T(words.names) - 1.3;
  // The can is gone just before the cut, and the zip closes over the first step.
  const pocket = Math.max(T(words.dry) + 0.75, T(beats.stairs) - 0.8);
  const show = eyes([-0.03, low + 0.02, D - 0.1], [0.95, 0.28, 0.1], [0, 0.22, -0.97], CAN, [-0.75, -0.85, 0]);
  const over = (h: number): Hold => eyes([0.03, low + h, D], [-0.72, -0.12, 0.68], [0, -1, 0.05], RIM, [0.9, -0.5, -0.2]);
  const drawer = eyes([0.17, -0.56, 0.4], [-0.3, -0.75, 0.6], [-0.5, -0.4, -0.7], RIM, [0.8, -0.4, -0.5]);
  const LEFT: HandKey[] = [
    { t: -1, to: cup },
    { t: turn, take: 0.95, to: show },
    { t: turn + 2.6, take: 1.8, to: eyes([-0.02, low + 0.026, D - 0.11], [0.93, 0.34, 0.12], [0.05, 0.16, -0.98], CAN, [-0.75, -0.85, 0]) },
    { t: pocket + 0.75, take: 0.8, to: eyes([0.05, -0.36, 0.1], [0.95, -0.1, 0.1], [0, 0.1, -1], CAN, [-0.8, -0.7, 0.2]) },
    { t: pocket + 1.5, take: 0.5, to: null },
  ];
  const film: Keys = [[0, 1], [0.35, 1], [1.25, 0]];
  const RIGHT: HandKey[] = [
    { t: -1, to: over(0.075) },
    { t: 1.25, take: 0.9, to: over(0.028) },
    { t: 2.1, take: 0.75, to: drawer },
    { t: press - 0.35, take: 0.95, to: over(0.075) },
    { t: press, take: 0.3, to: over(0.03) },
    { t: press + 0.35, take: 0.3, to: { ...over(0.036), shape: OPEN } },
    { t: turn + 0.1, take: 0.9, to: null },
    { t: pocket + 0.9, take: 0.6, to: eyes([0.045, -0.5, 0.16], [-0.8, 0.1, 0.1], [0, -0.2, -1], PINCH, [0.9, -0.6, 0]) },
    { t: pocket + 1.5, take: 0.55, to: eyes([0.05, -0.27, 0.15], [-0.8, 0.2, 0.1], [0, -0.1, -1], PINCH, [0.9, -0.5, 0]) },
  ];
  const label = held(left, 'fingers', 'palm');
  const flat = held(right, '-fingers', '-palm');
  const hands = new Person(me, {
    body: stand, left: LEFT, right: RIGHT, show: true,
    with: (t) => {
      can.slide('film', along(film, t));
      const closed = t >= press;
      can.node('lid').visible = closed;
      lid.group.visible = !closed && t > 2.1;
      can.group.visible = t < pocket + 0.62;
    },
  });
  const hold = (): void => {
    hang(me, 'left', can.group, inPalm(left, v3(-0.066, -0.102, -0.069)), label);
    hang(me, 'right', lid.group, inPalm(right, v3(0.066, -0.102, -0.069)), flat);
    for (const n of ['body', 'film']) lid.node(n).visible = false;
  };

  // Shots 6 to 8 -----------------------------------------------------------------------------------------------------------
  const walk = climb(world, places, beats, headOf(loadSettings()), 1);
  const E = (t: number): number => t - beats.stairs;
  const bar = (angle: number, height = 1.03): THREE.Vector3 => {
    door.open(angle);
    return door.point(0.56, height, -0.1);
  };
  /** Radians the door stands open, by the time of the film: the bar gives, the arm pushes, the wind takes the rest. */
  const swing: Keys = [[beats.push, 0], [beats.push + 0.12, 0.03], [beats.push + 0.95, 1.15], [beats.push + 1.9, 1.95], [beats.push + 2.6, 1.9]];
  const onBar = (t: number): Hold => {
    const p = bar(along(swing, t));
    door.open(along(swing, t));
    return { at: [p.x, p.y, p.z], fingers: [0.9, 0.35, 0.25], palm: [0.55, -0.8, 0], shape: LOOSE, from: 'world', elbow: [-0.35, -0.9, -0.3] };
  };
  const thumb = tip(right, 0, KEY, new THREE.Vector3());
  const upright = held(right, 'fingers', 'thumb');
  const press1 = E(beats.yes);
  const climbHands: HandKey[] = [
    { t: press1 - 0.55, take: 0.85, to: { at: [0.05, -0.3, 0.33], fingers: [-0.88, 0.2, 0.43], palm: [-0.35, 0.35, -0.87], shape: KEY, from: 'eyes', elbow: [0.6, -0.9, -0.2] } },
    { t: press1 + 1.35, take: 0.75, to: null },
    { t: E(beats.push) - 1.1, take: 0.7, to: onBar(0) },
  ];
  const stairs = new Person(me, { body: walk.walk, from: beats.stairs - walk.from, right: climbHands, show: true, eyes: set.camera, with: (t) => {
    radio.slide('key', [0, 0.27].some((d) => t > press1 + d - 0.03 && t < press1 + d + 0.1) ? 1 : 0);
    radio.group.visible = t > press1 - 1.25 && t < press1 + 1;
  } });
  const holdRadio = (): void => {
    const p = thumb.clone().sub(radio.point('key').applyQuaternion(upright));
    hang(me, 'right', radio.group, v3(p.x, p.y, p.z), upright);
  };

  // Shots 9 and 10 ---------------------------------------------------------------------------------------------------------
  let clock = beats.push;
  let taken = false;
  const takeOver = (): void => {
    taken = true;
    const run = set.run!;
    const { assistance = 'light', head } = run.options;
    run.player.become(walk.walk.last);
    run.player.assist = ASSIST[assistance];
    if (head) run.player.headProfile = head;
    run.after = { ...run.after, player: run.player.snapshot() };
    run.before = run.after;
    clock = beats.push;
    set.drive(() => walk.outside((clock += DT)));
  };
  /** The hand stays on the bar while the body already belongs to the run. */
  const leaving = new Person(me, { body: walk.walk, borrowed: true, right: [{ t: -1, to: onBar(0) }, { t: 0.8, take: 0.8, to: onBar(beats.push + 0.8) }, { t: 1.5, take: 0.65, to: null }] });

  const shutter: Act = {
    reset: () => door.open(0),
    update: () => door.open(0),
  };
  const opening = (offset: number): Act => ({ reset: () => {}, update: (t) => door.open(along(swing, beats.push + offset + t)) });
  const begin = (then: () => void): Act => ({ reset: then, update: () => {} });
  const smoke = new Smoke(set, places.boiler_flue.pos);

  return {
    shots: [
      {
        name: '5', at: words.begin, own: true,
        acts: [begin(hold), hands, smoke, { object: cabinet.group, reset: () => {}, update: () => cabinet.update(set.camera) }, { reset: () => {}, update: () => {}, things: [can.group, lid.group, radio.group] }],
        take: {
          rig: 'shoulder', lens: 35, seed: 55, stop: 2.8, place: { x: stand.eye.x, y: stand.eye.y + 0.02, z: stand.eye.z },
          // The hands low in the picture, the window and what comes out of the flue above them.
          // On "boiler" the operator looks up at the smoke, and comes back to the hands.
          subject: (t) => from(window, 0.02, stand.eye.y - window.pos.y - 0.09 + 0.1 * along([[T(words.boiler) - 0.5, 0], [T(words.boiler) + 0.3, 1], [T(words.boiler) + 1.5, 1], [T(words.boiler) + 2.4, 0]], t), 0),
          focus: [[0, D], [T(words.boiler) - 0.1, D], [T(words.boiler) + 0.45, 22], [T(words.boiler) + 1.5, 22], [T(words.boiler) + 2.0, D], [turn, D], [turn + 0.8, D - 0.06]],
        },
      },
      { name: '6', at: beats.stairs, own: true, acts: [begin(holdRadio), stairs, shutter] },
      { name: '9', at: beats.push, live: true, acts: [begin(takeOver), leaving, opening(0)] },
      { name: '10', at: beats.slam, live: true, acts: [opening(beats.slam - beats.push)] },
    ],
    moments: [
      { at: words.begin + 1.15, run: () => void set.audio?.city.prop('can.film') },
      { at: words.begin + press - 0.04, run: () => void set.audio?.city.prop('can.lid') },
      { at: words.begin + turn - 0.7, run: () => void set.audio?.city.prop('can.turn') },
      { at: words.begin + pocket + 0.95, run: () => void set.audio?.city.prop('zip') },
      { at: beats.push, run: () => void set.audio?.city.prop('pushbar', places.annex_roof_door.pos) },
      { at: beats.push + 0.15, run: () => void set.audio?.city.prop('door.wind', places.annex_roof_door.pos) },
    ],
    takeOverOnce: () => {
      if (!taken) takeOver();
    },
    comeOut: (until) => {
      const { player } = set.run!;
      while (clock < until) player.step(walk.outside((clock += DT)));
      set.run!.after = { ...set.run!.after, player: player.snapshot() };
      set.run!.before = set.run!.after;
      me.shown = null;
    },
    release: () => {
      set.drive(null);
      leaving.leave();
      for (const p of [cabinet, can, lid, radio]) p.dispose();
    },
  };
}
