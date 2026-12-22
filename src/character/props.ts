/**
 * Things people hold, built from profiles in code. Fictional equipment that looks issued and used.
 * Origin: middle of the grip, inside the closed hand. −Z is where it points, +Y up.
 */
import * as THREE from 'three/webgpu';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import type { UnitSnapshot } from '../sim/pursuit/contract';

export type PropKind = Exclude<UnitSnapshot['weapon'], 'none'>;

type Point = readonly [forward: number, up: number];

/** A side view, extruded across to `width` with a small bevel. Millimetres. */
function plate(points: readonly Point[], width: number, bevel = 1.2, x = 0, holes: readonly (readonly Point[])[] = []): THREE.BufferGeometry {
  const shape = new THREE.Shape(points.map(([f, u]) => new THREE.Vector2(f, u)));
  for (const h of holes) shape.holes.push(new THREE.Path(h.map(([f, u]) => new THREE.Vector2(f, u))));
  const g = new THREE.ExtrudeGeometry(shape, { depth: width - 2 * bevel, bevelThickness: bevel, bevelSize: bevel, bevelOffset: -bevel, bevelSegments: 2, curveSegments: 6 });
  g.translate(0, 0, -(width - 2 * bevel) / 2);
  // Forward (+x of the drawing) becomes −Z.
  g.rotateY(Math.PI / 2);
  g.translate(x, 0, 0);
  g.scale(0.001, 0.001, 0.001);
  return g;
}

/** A round part along the pointing direction, from `from` to `to`, with chamfered ends. */
function tube(radius: number, from: number, to: number, up: number, x = 0, sides = 24): THREE.BufferGeometry {
  const c = Math.min(1.4, radius * 0.2);
  const g = new THREE.LatheGeometry([[0, from], [radius - c, from], [radius, from + c], [radius, to - c], [radius - c, to], [0, to]].map(([r, y]) => new THREE.Vector2(r!, y!)), sides);
  g.rotateX(-Math.PI / 2);
  g.translate(x, up, 0);
  g.scale(0.001, 0.001, 0.001);
  return g;
}

const arc = (f: number, u: number, r: number, from: number, to: number, n = 8): Point[] =>
  Array.from({ length: n + 1 }, (_, i) => {
    const a = from + ((to - from) * i) / n;
    return [f + r * Math.cos(a), u + r * Math.sin(a)] as const;
  });

const merge = (list: THREE.BufferGeometry[]): THREE.BufferGeometry => {
  const flat = list.map((g) => {
    const f = g.index ? g.toNonIndexed() : g;
    for (const name of Object.keys(f.attributes)) if (name !== 'position' && name !== 'normal') f.deleteAttribute(name);
    return f;
  });
  const out = mergeGeometries(flat);
  if (!out) throw new Error('Prop parts do not match');
  return out;
};

const material = (color: number, roughness: number, metalness: number): THREE.Material => new THREE.MeshStandardNodeMaterial({ color, roughness, metalness });
let shared: { polymer: THREE.Material; steel: THREE.Material; rubber: THREE.Material; mark: THREE.Material } | null = null;
const materials = (): NonNullable<typeof shared> =>
  (shared ??= { polymer: material(0x17181a, 0.62, 0), steel: material(0x3a3d40, 0.38, 0.9), rubber: material(0x101011, 0.85, 0), mark: material(0xd9dbd6, 0.5, 0) });

function build(parts: Partial<Record<keyof NonNullable<typeof shared>, THREE.BufferGeometry[]>>): THREE.Group {
  const group = new THREE.Group();
  const kit = materials();
  for (const [name, list] of Object.entries(parts)) {
    const mesh = new THREE.Mesh(merge(list!), kit[name as keyof typeof kit]);
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
  return group;
}

function handgun(): THREE.Group {
  // The slide with its serrations cut into the rear half.
  const slide: Point[] = [[-58, 34], [118, 34], [122, 38], [122, 56], [118, 61], [-52, 61], [-58, 57]];
  const ribs = Array.from({ length: 7 }, (_, i) => plate([[-50 + i * 5, 38], [-47.6 + i * 5, 38], [-47.6 + i * 5, 57], [-50 + i * 5, 57]], 27.6, 0.5));
  const frame: Point[] = [[-60, 26], [-60, 33.5], [112, 33.5], [112, 20], [60, 18], [52, 12], [22, 12], [16, 6], [6, -50], [2, -56], [-42, -50], [-45, -45], [-30, 14], [-44, 20]];
  const guard: Point[] = [[14, 14], [14, 4], ...arc(24, -8, 10, Math.PI, 1.5 * Math.PI, 4), [48, -18], ...arc(50, -8, 10, -Math.PI / 2, 0, 4), [60, 16]];
  const inside: Point[] = [[19, 12], [19, -4], ...arc(26, -7, 7, Math.PI, 1.5 * Math.PI, 4), [46, -14], ...arc(48, -7, 7, -Math.PI / 2, 0, 4), [55, 12]];
  const trigger: Point[] = [[34, 14], [40, 14], [36, 2], [37, -8], [33, -10], [31, 0]];
  return build({
    steel: [plate(slide, 26, 1.6), ...ribs, tube(5.6, 121, 126, 48), plate([[46, 40], [84, 40], [84, 56], [46, 56]], 26.4, 0.4)],
    polymer: [plate(frame, 27, 2.6), plate(guard, 9, 1.4, 0, [inside]), plate([[64, 12], [108, 14], [108, 19], [64, 17]], 20, 1)],
    rubber: [plate([[8, -44], [-34, -40], [-26, 6], [10, 0]], 30.5, 2.8), plate(trigger, 6, 1), tube(4.2, 126, 126.6, 48)],
    mark: [plate([[108, 61], [114, 61], [113, 66], [109, 66]], 3.4, 0.5), plate([[-52, 61], [-45, 61], [-46, 66], [-51, 66]], 4, 0.5, -6), plate([[-52, 61], [-45, 61], [-46, 66], [-51, 66]], 4, 0.5, 6)],
  });
}

function baton(): THREE.Group {
  return build({ rubber: [tube(14.5, -62, 86, 0), tube(17, -66, -58, 0), ...Array.from({ length: 9 }, (_, i) => tube(15.4, -44 + i * 12, -40 + i * 12, 0))], steel: [tube(10.5, 84, 270, 0), tube(8, 268, 430, 0), tube(10, 428, 448, 0)] });
}

function rifle(): THREE.Group {
  const stock: Point[] = [[-60, 52], [-70, 30], [-250, 18], [-262, -30], [-300, -34], [-306, 58], [-240, 58], [-140, 62]];
  const receiver: Point[] = [[-90, 28], [-90, 66], [150, 66], [170, 60], [170, 30], [60, 24], [20, 20], [8, -46], [-28, -44], [-20, 18]];
  const magazine: Point[] = [[84, 26], [124, 26], [130, -34], [94, -38]];
  const fore: Point[] = [[168, 28], [168, 60], [410, 56], [420, 50], [418, 34], [400, 30]];
  return build({
    polymer: [plate(stock, 38, 4), plate(receiver, 40, 3), plate(fore, 44, 6), plate(magazine, 24, 2)],
    steel: [tube(9.5, 410, 760, 50), tube(15, 744, 832, 50), plate([[-80, 66], [150, 66], [150, 72], [-80, 72]], 21, 1), plate([[-20, 72], [0, 72], [0, 92], [-20, 92]], 12, 1.5), plate([[100, 72], [120, 72], [120, 92], [100, 92]], 12, 1.5)],
    rubber: [tube(17, -70, 170, 108), tube(24, 150, 236, 108), tube(21.5, -92, -40, 108), tube(11, 30, 52, 128), plate([[-308, -36], [-300, -36], [-300, 60], [-308, 60]], 40, 3)],
    mark: [tube(20.5, 233, 236.6, 108)],
  });
}

function foam(): THREE.Group {
  return build({
    polymer: [plate([[-250, 20], [-250, 76], [180, 82], [200, 74], [200, 26], [40, 18], [10, 14], [2, -48], [-32, -46], [-24, 14], [-120, 6]], 56, 6), plate([[210, 22], [300, 26], [300, 36], [210, 34]], 46, 3)],
    steel: [tube(31, 190, 420, 52), tube(36, 400, 446, 52), tube(12, 200, 380, 98)],
    rubber: [tube(26, 446, 447, 52), tube(44, -10, 120, -30, 0), plate([[-254, 16], [-246, 16], [-246, 80], [-254, 80]], 58, 4)],
    mark: [tube(44.6, 88, 96, -30), tube(44.6, 14, 22, -30)],
  });
}

const MAKERS: Record<PropKind, () => THREE.Group> = { handgun, baton, rifle, foam };
const made = new Map<PropKind, THREE.Group>();

/** The objects of src/props, as soon as they are loaded. */
export const REAL: Partial<Record<PropKind, () => THREE.Group>> = {};

/** A new instance; geometry and materials are shared. */
export function prop(kind: PropKind): THREE.Group {
  const real = REAL[kind]?.();
  if (real) return real;
  let first = made.get(kind);
  if (!first) made.set(kind, (first = MAKERS[kind]()));
  return first.clone();
}
