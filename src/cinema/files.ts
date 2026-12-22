import { fetchAsset } from '../core/fetch';
import type { Script } from '../game/dialogue';
import type { Doorway } from './door';
import { type Place, PLACES, type Places } from './places';

/** The recorded lines, or the silent draft with estimated lengths while the voices are being made. */
export async function loadLines(): Promise<Script> {
  const files = import.meta.glob<{ default: Script }>(['../game/story/lines.json', '../game/lines-draft.json']);
  const load = files['../game/story/lines.json'] ?? files['../game/lines-draft.json'];
  if (!load) throw new Error('There is neither lines.json nor its draft');
  return (await load()).default;
}

/** Where things are in the exported city, and the doors that move. */
export async function loadPlaces(): Promise<{ places: Places; doors: Doorway[] }> {
  const file = (await (await fetchAsset('/assets/world/world.json')).json()) as { places?: Record<string, { pos: [number, number, number]; yaw: number }>; doors?: Doorway[] };
  const out: Record<string, Place> = { ...PLACES };
  for (const [name, { pos, yaw }] of Object.entries(file.places ?? {})) out[name] = { pos: { x: pos[0], y: pos[1], z: pos[2] }, yaw };
  return { places: out as Places, doors: (file.doors ?? []).filter((d) => d.prop) };
}
