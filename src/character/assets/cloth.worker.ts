/** Prepares moving clothes away from the main thread, see cloth-data.ts. */
import { type ClothData, type ClothSource, prepareCloth } from './cloth-data';

export interface ClothJob {
  id: number;
  source: ClothSource;
  ease: readonly number[];
}
export type ClothAnswer = { id: number; cloth: ClothData | null } | { id: number; error: string };

self.onmessage = ({ data: { id, source, ease } }: MessageEvent<ClothJob>): void => {
  try {
    self.postMessage({ id, cloth: prepareCloth(source, ease) } satisfies ClothAnswer);
  } catch (error) {
    self.postMessage({ id, error: error instanceof Error ? error.message : String(error) } satisfies ClothAnswer);
  }
};
