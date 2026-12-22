import type { CitySources } from '../audio';
import type { Layout } from '../sim/combat/things';
import type { WorldIndex } from '../sim/load';
import type { NavMap } from '../sim/nav/graph';
import type { V3 } from '../sim/vec';

/** What the dispatcher calls the buildings of world.json: the keys of the `last_seen` pool in docs/story/lines. */
const NAMES: Readonly<Record<string, string>> = {
  q01_1: 'annex', q01_2: 'annex', q02_1: 'relogio', q02_2: 'relogio', q02_3: 'relogio', q02_4: 'relogio', q02_5: 'relogio', q13_1: 'relogio', q23_1: 'lusa', q23_2: 'lusa', q23_3: 'lusa',
  q16_2: 'obra', q04_1: 'museu', q04_2: 'museu', q18_1: 'miramar', q18_2: 'miramar', q25_1: 'hospital', q25_2: 'hospital', q26_1: 'hospital', q05_3: 'hospital', q05_1: 'carpark',
  q51_2: 'customs', q51_3: 'customs', q51_4: 'customs',
};
/** Blocks of flats south of the avenue, and the deck of Linha 2, by the start of their id. */
const FAMILIES: readonly (readonly [RegExp, string])[] = [[/^q(14|15|17|4\d)_/, 'flats'], [/^linha2/, 'viaduct'], [/^mole/, 'mole']];

/** Name of the place a point belongs to, or null where the dispatcher has no name for it. */
export function districtOf(index: Pick<WorldIndex, 'chunks'>): (p: V3) => string | null {
  const places = index.chunks.flatMap((c) => {
    const name = NAMES[c.id] ?? FAMILIES.find(([re]) => re.test(c.id))?.[1];
    return name && c.kind !== 'backdrop' ? [{ name, min: c.min, max: c.max, deck: c.id.startsWith('linha2') }] : [];
  });
  return (p) => {
    // The mole has no building of its own until the pilot station is built.
    if (p.z > 8 && p.x > 620 && p.x < 665) return 'mole';
    return places.find((c) => p.x > c.min[0] - 2 && p.x < c.max[0] + 2 && p.z > c.min[2] - 2 && p.z < c.max[2] + 2 && (!c.deck || p.y > 14))?.name ?? null;
  };
}

const TILE = 12;
/** Height of the street near a point: the lowest open ground within a block, from the navigation map. */
export function streetLevel(map: NavMap): (p: V3) => number {
  const { grid } = map;
  const { min, max } = grid.bounds;
  const nx = Math.ceil((max.x - min.x) / TILE) + 1;
  const nz = Math.ceil((max.z - min.z) / TILE) + 1;
  const own = new Float32Array(nx * nz).fill(Infinity);
  for (let c = 0; c < grid.count; c++) {
    if (!grid.sky[c]) continue;
    const p = grid.at(c);
    const i = Math.floor((p.x - min.x) / TILE) + nx * Math.floor((p.z - min.z) / TILE);
    if (p.y < own[i]!) own[i] = p.y;
  }
  const low = new Float32Array(nx * nz);
  for (let z = 0; z < nz; z++) for (let x = 0; x < nx; x++) {
    let y = Infinity;
    for (let dz = -2; dz <= 2; dz++) for (let dx = -2; dx <= 2; dx++) if (x + dx >= 0 && x + dx < nx && z + dz >= 0 && z + dz < nz) y = Math.min(y, own[x + dx + nx * (z + dz)]!);
    low[x + nx * z] = Number.isFinite(y) ? y : min.y;
  }
  return (p) => low[Math.min(nx - 1, Math.max(0, Math.floor((p.x - min.x) / TILE))) + nx * Math.min(nz - 1, Math.max(0, Math.floor((p.z - min.z) / TILE)))]!;
}

const PLANT: Readonly<Record<string, 'condenser' | 'extract' | 'transformer'>> = {
  ac_old: 'condenser', ac_small: 'condenser', ac_twin: 'condenser', chiller: 'condenser', ahu: 'extract', roof_fan: 'extract', cowl: 'extract', switch_box: 'transformer',
};

/** Everything in the exported city that makes a sound by itself. */
export function soundSources(index: WorldIndex): CitySources {
  const at = (p: readonly [number, number, number], up = 0): V3 => ({ x: p[0], y: p[1] + up, z: p[2] });
  const machines: NonNullable<CitySources['machines']> = [];
  const thin: NonNullable<CitySources['thin']> = [];
  for (const [n, i] of index.instances.entries()) {
    const kind = PLANT[i.prop];
    // Not every condenser runs on a cool afternoon.
    if (kind && (n * 7919) % 10 < 6) machines.push({ kind, at: at(i.pos, 0.5), speed: 0.86 + ((n * 104729) % 28) / 100 });
    if (i.prop === 'yagi') thin.push({ at: at(i.pos, 1.8), diameter: 0.012, length: 1.1, count: 9 });
  }
  const quay = index.chunks.filter((c) => c.id === 'bd_harbour');
  const water = quay.flatMap((c) => Array.from({ length: 12 }, (_, k): V3 => ({ x: c.min[0] + ((k + 0.5) / 12) * (c.max[0] - c.min[0]), y: 1.5, z: -8 })));
  const tram = index.chunks.filter((c) => c.id.startsWith('linha2')).map((c): V3 => ({ x: (c.min[0] + c.max[0]) / 2, y: 17, z: (c.min[2] + c.max[2]) / 2 }));
  return { machines, thin, water, tram };
}

/** Washing lines and breakable panes of world.json. The hunt gives them bodies: panes are not in the static collision. */
export function layoutOf(index: Pick<WorldIndex, 'layout'>): Layout {
  const v = (p: readonly [number, number, number]): V3 => ({ x: p[0], y: p[1], z: p[2] });
  const { lines = [], panes = [] } = index.layout ?? {};
  return { lines: lines.map((l) => ({ a: v(l.a), b: v(l.b) })), panes: panes.map((p) => ({ centre: v(p.centre), normal: v(p.normal), half: p.half })) };
}
