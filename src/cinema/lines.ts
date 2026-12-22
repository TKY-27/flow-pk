import type { Script } from '../game/dialogue';

/** The recorded lines, or the silent draft with estimated lengths while the voices are being made. */
export async function loadLines(): Promise<Script> {
  const files = import.meta.glob<{ default: Script }>(['../game/story/lines.json', '../game/lines-draft.json']);
  const load = files['../game/story/lines.json'] ?? files['../game/lines-draft.json'];
  if (!load) throw new Error('There is neither lines.json nor its draft');
  return (await load()).default;
}
